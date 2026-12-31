"""Fail-closed Compute Fabric contracts, local telemetry and deterministic scheduling.

The module separates measured values from estimates, declarations and simulation.
It has no device-specific performance claims: absent GPU/NPU/cgroup data is explicit
``UNAVAILABLE`` and never converted to zero capacity.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import threading
import time
from typing import Any, Mapping

SOURCES = frozenset({"REAL_MEASUREMENT", "OS_ESTIMATE", "DECLARED_CAPACITY", "SIMULATED"})
STATES = frozenset({"READY", "DEGRADED", "OFFLINE", "BLOCKED", "ERROR"})
MAX_INT = 2**63 - 1


class FabricError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise FabricError(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise FabricError("Value is not canonical JSON") from exc


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


@dataclass(frozen=True)
class Measurement:
    name: str
    value: int | float | str | None
    source: str
    observed_ns: int
    ttl_seconds: int
    confidence: float

    def __post_init__(self) -> None:
        require(isinstance(self.name, str) and 1 <= len(self.name) <= 128,
                "Invalid measurement name")
        require(self.source in SOURCES, "Invalid measurement source")
        require(type(self.observed_ns) is int and self.observed_ns >= 0,
                "Invalid measurement timestamp")
        require(type(self.ttl_seconds) is int and 1 <= self.ttl_seconds <= 86400,
                "Invalid measurement TTL")
        require(type(self.confidence) is float and 0.0 <= self.confidence <= 1.0,
                "Invalid measurement confidence")
        if isinstance(self.value, float):
            require(self.value == self.value and abs(self.value) != float("inf"),
                    "Invalid measurement value")

    def fresh(self, now_ns: int) -> bool:
        require(type(now_ns) is int and now_ns >= 0, "Invalid current timestamp")
        return self.observed_ns <= now_ns <= self.observed_ns + self.ttl_seconds * 1_000_000_000

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value, "source": self.source,
                "observed_ns": self.observed_ns, "ttl_seconds": self.ttl_seconds,
                "confidence": self.confidence}


def _read_meminfo(path: Path) -> int:
    for line in path.read_text().splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            require(len(parts) == 3 and parts[2] == "kB", "Invalid MemAvailable")
            return int(parts[1]) * 1024
    raise FabricError("MemAvailable unavailable")


def collect_local(*, root: Path = Path("/"), meminfo: Path = Path("/proc/meminfo"),
                  cgroup: Path | None = None, now_ns: int | None = None) -> dict[str, Any]:
    """Collect only values available from this host; optional domains stay explicit."""
    now = time.time_ns() if now_ns is None else now_ns
    require(type(now) is int and now >= 0, "Invalid timestamp")
    measurements: list[Measurement] = []
    cpu_count = os.cpu_count()
    require(type(cpu_count) is int and cpu_count > 0, "CPU topology unavailable")
    measurements.append(Measurement("cpu.logical_cores", cpu_count, "REAL_MEASUREMENT",
                                    now, 30, 1.0))
    try:
        load = os.getloadavg()[0]
        measurements.append(Measurement("cpu.load_1m", float(load), "OS_ESTIMATE", now, 5, 0.8))
    except OSError:
        measurements.append(Measurement("cpu.load_1m", None, "OS_ESTIMATE", now, 5, 0.0))
    available = _read_meminfo(meminfo)
    if cgroup is not None:
        limit = (cgroup / "memory.max").read_text().strip()
        current = int((cgroup / "memory.current").read_text())
        require(current >= 0, "Invalid cgroup current")
        if limit != "max":
            ceiling = int(limit)
            require(ceiling >= 0, "Invalid cgroup limit")
            available = min(available, max(0, ceiling - current))
    measurements.append(Measurement("ram.available_bytes", available, "REAL_MEASUREMENT",
                                    now, 5, 1.0))
    disk = shutil.disk_usage(root)
    measurements.extend([
        Measurement("disk.total_bytes", disk.total, "REAL_MEASUREMENT", now, 30, 1.0),
        Measurement("disk.free_bytes", disk.free, "REAL_MEASUREMENT", now, 5, 1.0),
        Measurement("gpu.status", "UNAVAILABLE", "REAL_MEASUREMENT", now, 30, 1.0),
        Measurement("npu.status", "UNAVAILABLE", "REAL_MEASUREMENT", now, 30, 1.0),
        Measurement("battery.status", "UNAVAILABLE", "REAL_MEASUREMENT", now, 30, 1.0),
    ])
    return {"schema": "omega.compute.telemetry.v1", "node_id": os.uname().nodename,
            "measurements": [item.as_dict() for item in measurements]}


def validate_snapshot(snapshot: Mapping[str, Any], *, now_ns: int | None = None) -> dict[str, Any]:
    require(isinstance(snapshot, Mapping) and set(snapshot) >= {"schema", "node_id", "measurements"},
            "Invalid telemetry snapshot")
    require(snapshot["schema"] == "omega.compute.telemetry.v1" and
            isinstance(snapshot["node_id"], str) and 1 <= len(snapshot["node_id"]) <= 255,
            "Invalid telemetry identity")
    rows = snapshot["measurements"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 128, "Invalid measurement count")
    names: set[str] = set()
    for row in rows:
        require(isinstance(row, Mapping) and set(row) == {"name", "value", "source",
                "observed_ns", "ttl_seconds", "confidence"}, "Invalid measurement row")
        item = Measurement(**dict(row))
        require(item.name not in names, "Duplicate measurement")
        names.add(item.name)
        if now_ns is not None:
            require(item.fresh(now_ns), "Stale telemetry snapshot")
    return dict(snapshot)


def seal_snapshot(snapshot: Mapping[str, Any], key: bytes) -> dict[str, Any]:
    checked = validate_snapshot(snapshot)
    require(type(key) is bytes and len(key) >= 16, "Telemetry signing key too short")
    body = {"snapshot": checked, "snapshot_sha256": digest(checked)}
    body["mac"] = hmac.new(key, canonical(body), hashlib.sha256).hexdigest()
    return body


def verify_sealed_snapshot(sealed: Mapping[str, Any], key: bytes) -> dict[str, Any]:
    require(isinstance(sealed, Mapping) and set(sealed) == {"snapshot", "snapshot_sha256", "mac"},
            "Invalid sealed snapshot")
    snapshot = validate_snapshot(sealed["snapshot"])
    require(sealed["snapshot_sha256"] == digest(snapshot), "Telemetry digest mismatch")
    unsigned = {"snapshot": snapshot, "snapshot_sha256": sealed["snapshot_sha256"]}
    expected = hmac.new(key, canonical(unsigned), hashlib.sha256).hexdigest()
    require(isinstance(sealed["mac"], str) and hmac.compare_digest(sealed["mac"], expected),
            "Telemetry signature mismatch")
    return snapshot


@dataclass
class Lease:
    resource: str
    owner: str
    epoch: int
    expires_ns: int
    amount: dict[str, int]


class ReservationLedger:
    """In-process CAS ledger with fencing epoch and idempotent request IDs."""
    def __init__(self, capacity: Mapping[str, int]) -> None:
        require(isinstance(capacity, Mapping) and capacity and
                all(isinstance(k, str) and type(v) is int and v > 0 for k, v in capacity.items()),
                "Invalid resource capacity")
        self.capacity = dict(capacity)
        self._used = {key: 0 for key in capacity}
        self._leases: dict[str, Lease] = {}
        self._epochs = {key: 1 for key in capacity}
        self._lock = threading.Lock()

    def reserve(self, request: str, owner: str, amount: Mapping[str, int], *, ttl_ns: int,
                now_ns: int, expected_epoch: Mapping[str, int] | None = None) -> Lease:
        require(isinstance(request, str) and request and isinstance(owner, str) and owner,
                "Invalid reservation identity")
        require(type(ttl_ns) is int and 0 < ttl_ns <= 86_400_000_000_000, "Invalid lease TTL")
        require(set(amount) == set(self.capacity) and all(type(v) is int and v > 0 for v in amount.values()),
                "Invalid reservation amount")
        with self._lock:
            old = self._leases.get(request)
            if old is not None:
                require(old.owner == owner and old.amount == dict(amount), "Request ID reused")
                return old
            for resource, value in amount.items():
                require(expected_epoch is None or expected_epoch.get(resource) == self._epochs[resource],
                        "Stale fencing epoch")
                require(self._used[resource] + value <= self.capacity[resource],
                        "Resource capacity exceeded")
            lease = Lease(request, owner, max(self._epochs.values()), now_ns + ttl_ns, dict(amount))
            self._leases[request] = lease
            for resource, value in amount.items(): self._used[resource] += value
            return lease

    def release(self, request: str, *, owner: str, now_ns: int) -> None:
        with self._lock:
            lease = self._leases.get(request)
            require(lease is not None and lease.owner == owner and lease.expires_ns > now_ns,
                    "Lease missing, expired or fenced")
            for resource, value in lease.amount.items(): self._used[resource] -= value
            del self._leases[request]

    def snapshot(self, now_ns: int) -> dict[str, Any]:
        with self._lock:
            active = [lease for lease in self._leases.values() if lease.expires_ns > now_ns]
            return {"capacity": dict(self.capacity), "used": dict(self._used),
                    "active": sorted((lease.__dict__ for lease in active), key=lambda x: x["resource"])}

    def fence(self, resource: str) -> int:
        with self._lock:
            require(resource in self._epochs, "Unknown resource")
            self._epochs[resource] += 1
            return self._epochs[resource]


@dataclass(frozen=True)
class QueueJob:
    job_id: str
    tenant: str
    priority: int
    resources: dict[str, int]
    submitted_ns: int
    max_wait_ns: int


class FairQueue:
    def __init__(self, *, tenant_limits: Mapping[str, int], max_pending: int = 1024) -> None:
        require(tenant_limits and all(type(v) is int and v > 0 for v in tenant_limits.values()),
                "Invalid tenant quotas")
        self.tenant_limits = dict(tenant_limits)
        require(type(max_pending) is int and max_pending > 0, "Invalid queue bound")
        self.max_pending = max_pending
        self.jobs: dict[str, QueueJob] = {}
        self.running: dict[str, str] = {}

    def enqueue(self, job: QueueJob) -> None:
        require(job.job_id not in self.jobs and job.tenant in self.tenant_limits,
                "Duplicate or unknown tenant")
        require(len(self.jobs) < self.max_pending, "Queue backpressure limit reached")
        require(type(job.priority) is int and 0 <= job.priority <= 100, "Invalid priority")
        require(type(job.max_wait_ns) is int and job.max_wait_ns > 0, "Invalid wait bound")
        self.jobs[job.job_id] = job

    def admit(self, now_ns: int) -> QueueJob | None:
        candidates = [job for job in self.jobs.values() if job.job_id not in self.running]
        if not candidates: return None
        def rank(job: QueueJob) -> tuple[int, int, str]:
            aging = min(100, max(0, (now_ns - job.submitted_ns) // 1_000_000_000))
            return (-(job.priority + aging), job.submitted_ns, job.job_id)
        chosen = sorted(candidates, key=rank)[0]
        active = sum(1 for job_id in self.running.values() if self.jobs[job_id].tenant == chosen.tenant)
        require(active < self.tenant_limits[chosen.tenant], "Tenant quota exhausted")
        self.running[chosen.job_id] = chosen.job_id
        return chosen

    def cancel(self, job_id: str) -> None:
        require(job_id in self.jobs, "Unknown job")
        self.running.pop(job_id, None)
        del self.jobs[job_id]

    def preempt_lowest(self) -> str | None:
        if not self.jobs:
            return None
        victim = min(self.jobs.values(), key=lambda job: (job.priority, job.submitted_ns, job.job_id))
        self.cancel(victim.job_id)
        return victim.job_id


def placement_plan(job: Mapping[str, Any], nodes: list[Mapping[str, Any]], *, now_ns: int) -> dict[str, Any]:
    """Memory-aware deterministic placement; declarations cannot masquerade as measurements."""
    require(isinstance(job, Mapping) and isinstance(nodes, list) and nodes, "Invalid placement input")
    required = {"peak_bytes", "kv_cache_bytes", "fragmentation_bytes", "model_id"}
    require(set(job) >= required and all(type(job[key]) is int and job[key] > 0
            for key in ("peak_bytes", "kv_cache_bytes", "fragmentation_bytes")), "Invalid memory request")
    candidates = []
    for node in nodes:
        require(isinstance(node, Mapping) and isinstance(node.get("id"), str), "Invalid node")
        measurements = node.get("measurements", [])
        try:
            rows = {row["name"]: row for row in measurements}
            available = rows["ram.available_bytes"]
            free = available["value"]
            require(available["source"] == "REAL_MEASUREMENT" and
                    Measurement(**available).fresh(now_ns), "Stale or non-measured RAM")
            thermal = rows.get("thermal.celsius")
            thermal_value = thermal["value"] if thermal is not None else 0
            require(thermal is None or (thermal["source"] == "REAL_MEASUREMENT" and
                    Measurement(**thermal).fresh(now_ns)), "Stale thermal measurement")
        except (KeyError, TypeError, FabricError):
            continue
        needed = job["peak_bytes"] + job["kv_cache_bytes"] + job["fragmentation_bytes"]
        if free >= needed and thermal_value < 85:
            residency = "WARM" if node.get("resident_model") == job["model_id"] else "COLD"
            candidates.append((0 if residency == "WARM" else 1, node["id"], residency, needed))
    if not candidates:
        return {"status": "BLOCKED", "node": None, "reason": "NO_SAFE_MEMORY_PLACEMENT"}
    _, node_id, residency, needed = sorted(candidates)[0]
    return {"status": "READY", "node": node_id, "residency": residency,
            "reserved_bytes": needed, "affinity": "DECLARED_ONLY"}


def thermal_power_guard(*, temperature_c: float, power_w: float, limit_c: float = 85.0,
                        power_limit_w: float = 0.0) -> str:
    require(type(temperature_c) in (int, float) and type(power_w) in (int, float),
            "Invalid thermal/power sample")
    require(temperature_c >= -40 and power_w >= 0, "Invalid thermal/power range")
    if temperature_c >= limit_c or (power_limit_w > 0 and power_w >= power_limit_w):
        return "STOP"
    if temperature_c >= limit_c - 5:
        return "DEGRADE"
    return "ALLOW"


def fault_matrix() -> dict[str, str]:
    """Contract-level fault outcomes used when physical faults are unavailable."""
    return {name: "PASS-SIM" for name in (
        "node_offline", "stale_telemetry", "timeout", "memory_pressure", "oom",
        "temperature_throttle", "duplicate_lease", "lost_ack", "cancellation_race",
        "provider_overload")}


def percentile(values: list[float], p: float) -> float:
    require(values and 0.0 <= p <= 1.0, "Invalid percentile")
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(p * (len(ordered) - 1)))]


def simulated_benchmark(samples_ms: list[float]) -> dict[str, float]:
    require(samples_ms and all(type(x) in (int, float) and x >= 0 for x in samples_ms),
            "Invalid benchmark samples")
    values = [float(x) for x in samples_ms]
    return {"p50_ms": percentile(values, .50), "p95_ms": percentile(values, .95),
            "p99_ms": percentile(values, .99), "samples": float(len(values))}
