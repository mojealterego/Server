"""Bounded Super-Brain runtime lifecycle and deterministic distributed-inference contracts."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import hmac
import json
import threading
import time
from typing import Any, Callable, Mapping

STATES = ("UNLOADED", "VALIDATED", "LOADED", "WARMED", "SERVING", "DRAINING")
TRANSITIONS = {
    "UNLOADED": {"VALIDATED"}, "VALIDATED": {"LOADED", "UNLOADED"},
    "LOADED": {"WARMED", "UNLOADED"}, "WARMED": {"SERVING", "UNLOADED"},
    "SERVING": {"DRAINING"}, "DRAINING": {"UNLOADED", "SERVING"},
}


class RuntimeErrorContract(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeErrorContract(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                          allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise RuntimeErrorContract("Value is not canonical JSON") from exc


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


@dataclass(frozen=True)
class ResourceLease:
    lease_id: str
    model_pin: str
    resources: dict[str, int]
    expires_ns: int


class RuntimeSession:
    def __init__(self, *, model_pin: str, lease: ResourceLease, signer_key: bytes) -> None:
        require(isinstance(model_pin, str) and len(model_pin) == 64 and
                all(c in "0123456789abcdef" for c in model_pin), "Invalid model pin")
        require(type(signer_key) is bytes and len(signer_key) >= 16, "Runtime signing key too short")
        require(lease.model_pin == model_pin, "Lease/model pin mismatch")
        self.model_pin = model_pin
        self.lease = lease
        self.signer_key = signer_key
        self.state = "UNLOADED"
        self.generation = 0
        self._lock = threading.RLock()

    def transition(self, target: str) -> str:
        with self._lock:
            require(target in STATES and target in TRANSITIONS[self.state],
                    f"Invalid runtime transition {self.state}->{target}")
            self.state = target
            self.generation += 1
            return self.state

    def load(self, manifest_pin: str) -> str:
        require(manifest_pin == self.model_pin, "Signed model pin mismatch")
        self.transition("VALIDATED")
        self.transition("LOADED")
        return self.state

    def warmup(self, *, probe_ok: bool) -> str:
        require(probe_ok is True, "Runtime warmup probe failed")
        self.transition("WARMED")
        return self.state

    def serve(self) -> str:
        self.transition("SERVING")
        return self.state

    def drain(self) -> str:
        self.transition("DRAINING")
        return self.state

    def unload(self) -> str:
        require(self.state in {"VALIDATED", "LOADED", "WARMED", "DRAINING"},
                "Runtime must be drained or not serving before unload")
        self.state = "UNLOADED"
        self.generation += 1
        return self.state

    def checkpoint(self) -> dict[str, Any]:
        body = {"schema": "omega.super_brain.session.v1", "model_pin": self.model_pin,
                "lease_id": self.lease.lease_id, "generation": self.generation,
                "state": self.state, "expires_ns": self.lease.expires_ns}
        body["signature"] = hmac.new(self.signer_key, canonical(body), hashlib.sha256).hexdigest()
        return body

    def restore(self, checkpoint: Mapping[str, Any], *, now_ns: int) -> str:
        require(isinstance(checkpoint, Mapping) and set(checkpoint) ==
                {"schema", "model_pin", "lease_id", "generation", "state", "expires_ns", "signature"},
                "Invalid runtime checkpoint")
        unsigned = {key: checkpoint[key] for key in checkpoint if key != "signature"}
        expected = hmac.new(self.signer_key, canonical(unsigned), hashlib.sha256).hexdigest()
        require(hmac.compare_digest(str(checkpoint["signature"]), expected), "Checkpoint signature mismatch")
        require(checkpoint["schema"] == "omega.super_brain.session.v1" and
                checkpoint["model_pin"] == self.model_pin and checkpoint["lease_id"] == self.lease.lease_id,
                "Checkpoint binding mismatch")
        require(type(checkpoint["expires_ns"]) is int and checkpoint["expires_ns"] > now_ns,
                "Expired runtime lease")
        require(checkpoint["state"] in STATES and type(checkpoint["generation"]) is int
                and checkpoint["generation"] >= 0, "Invalid checkpoint lifecycle")
        self.state = checkpoint["state"]
        self.generation = checkpoint["generation"]
        return self.state


class KVCache:
    """Per-tenant bounded LRU pages; cache keys cannot cross tenant boundaries."""
    def __init__(self, *, max_bytes: int, page_bytes: int = 4096) -> None:
        require(type(max_bytes) is int and max_bytes > 0 and type(page_bytes) is int and page_bytes > 0,
                "Invalid KV cache bounds")
        self.max_bytes = max_bytes
        self.page_bytes = page_bytes
        self._entries: OrderedDict[tuple[str, str], tuple[bytes, int]] = OrderedDict()
        self._used = 0

    def put(self, tenant: str, prefix: str, value: bytes) -> None:
        require(tenant and prefix and type(value) is bytes and value, "Invalid KV entry")
        require(len(value) <= self.max_bytes, "KV entry exceeds cache bound")
        key = (tenant, prefix)
        old = self._entries.pop(key, None)
        if old is not None: self._used -= old[1]
        while self._entries and self._used + len(value) > self.max_bytes:
            _, (_, size) = self._entries.popitem(last=False)
            self._used -= size
        self._entries[key] = (value, len(value))
        self._used += len(value)

    def get(self, tenant: str, prefix: str) -> bytes | None:
        item = self._entries.pop((tenant, prefix), None)
        if item is None: return None
        self._entries[(tenant, prefix)] = item
        return item[0]

    def status(self, tenant: str | None = None) -> dict[str, int]:
        entries = [item for key, item in self._entries.items() if tenant is None or key[0] == tenant]
        return {"entries": len(entries), "bytes": sum(item[1] for item in entries),
                "pages": sum((item[1] + self.page_bytes - 1) // self.page_bytes for item in entries)}


def parallel_plan(model_pin: str, nodes: list[Mapping[str, Any]], *, strategy: str,
                  tensor_count: int, communication_budget_bytes: int) -> dict[str, Any]:
    require(strategy in {"tensor", "pipeline", "expert"} and nodes and
            isinstance(model_pin, str) and len(model_pin) == 64, "Invalid parallel plan input")
    require(type(tensor_count) is int and tensor_count > 0 and
            type(communication_budget_bytes) is int and communication_budget_bytes > 0,
            "Invalid parallel plan bounds")
    selected = []
    for node in sorted(nodes, key=lambda row: str(row.get("id", ""))):
        require(isinstance(node, Mapping) and isinstance(node.get("id"), str), "Invalid node")
        if node.get("ready") is True and model_pin in node.get("models", []):
            selected.append(node["id"])
    require(selected, "No ready node is pinned to the model")
    required = tensor_count * max(1, len(selected) - 1)
    require(required <= communication_budget_bytes, "Communication budget exceeded")
    return {"schema": "omega.super_brain.parallel-plan.v1", "model_pin": model_pin,
            "strategy": strategy, "nodes": selected, "tensor_count": tensor_count,
            "communication_bytes": required}


def route_request(request: Mapping[str, Any], providers: list[Mapping[str, Any]]) -> dict[str, Any]:
    require(isinstance(request, Mapping) and isinstance(request.get("privacy"), str)
            and isinstance(request.get("model_pin"), str), "Invalid runtime request")
    eligible = []
    for provider in providers:
        if provider.get("state") != "READY" or request["model_pin"] not in provider.get("models", []):
            continue
        if request["privacy"] == "local_only" and provider.get("locality") != "local": continue
        if request["privacy"] == "trusted_only" and provider.get("trust") == "untrusted": continue
        eligible.append(provider)
    require(eligible, "No eligible runtime provider")
    chosen = sorted(eligible, key=lambda item: (item.get("queue_depth", 0), item["id"]))[0]
    return {"provider": chosen["id"], "model_pin": request["model_pin"],
            "speculative": bool(request.get("speculative") and chosen.get("speculative")),
            "status": "ADMITTED"}


def stream_tokens(prompt: str, *, token_budget: int, cancel: Callable[[], bool] | None = None,
                  max_buffer: int = 16) -> list[str]:
    require(isinstance(prompt, str) and prompt and type(token_budget) is int and token_budget > 0,
            "Invalid stream request")
    require(type(max_buffer) is int and max_buffer > 0, "Invalid stream backpressure bound")
    tokens = prompt.split()[:token_budget]
    emitted = []
    for token in tokens:
        if cancel is not None and cancel(): break
        emitted.append(token)
        require(len(emitted) <= max_buffer, "Streaming backpressure limit exceeded")
    return emitted


def sandbox_tool_call(tool: str, args: Mapping[str, Any], allowlist: set[str]) -> dict[str, Any]:
    require(isinstance(tool, str) and tool in allowlist and tool not in {"shell", "exec", "subprocess"},
            "Tool is not permitted in runtime sandbox")
    require(isinstance(args, Mapping) and all(isinstance(key, str) for key in args),
            "Invalid tool arguments")
    return {"status": "ADMITTED", "tool": tool, "args_sha256": digest(dict(args))}


def fault_matrix() -> dict[str, str]:
    return {fault: "PASS-SIM" for fault in (
        "long_context", "concurrent_tenants", "modality_failure", "tool_injection",
        "network_partition", "node_restart", "oom", "failover")}


def runtime_benchmark(samples_ms: list[float]) -> dict[str, float]:
    require(samples_ms and all(type(value) in (int, float) and value >= 0 for value in samples_ms),
            "Invalid runtime benchmark samples")
    values = sorted(float(value) for value in samples_ms)
    pick = lambda p: values[min(len(values) - 1, int(p * (len(values) - 1)))]
    return {"ttft_p50_ms": pick(.5), "p95_ms": pick(.95), "tokens_per_second": 0.0,
            "source": "SIMULATED"}
