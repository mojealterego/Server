"""Server Ultra planning contracts; no workload execution or remote writes."""
from __future__ import annotations
import hashlib
import json
import re
from typing import Any

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
KINDS = {"cpu", "gpu", "npu", "llm", "remote_llm", "simulator"}
PROVIDERS = ("llama.cpp", "Ollama", "vLLM", "Transformers", "ONNX Runtime",
             "OpenAI-compatible", "Hugging Face Hub", "MLX", "ExecuTorch",
             "Qualcomm QNN", "Intel Lava", "ATLAS simulator")


class UltraError(ValueError):
    pass


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise UltraError(message)


def _int(value: Any, minimum: int = 0, maximum: int = 2**63 - 1) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _id(value: Any) -> bool:
    return type(value) is str and ID.fullmatch(value) is not None


def _digest(doc: dict) -> str:
    try:
        raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError) as exc:
        raise UltraError("Invalid canonical JSON") from exc
    return hashlib.sha256(raw).hexdigest()


def _resources(doc: Any) -> list[dict]:
    _need(isinstance(doc, dict) and set(doc) == {"schema", "resources"}
          and doc["schema"] == "omega.server_ultra.resources.v1", "Invalid resources schema")
    rows = doc["resources"]
    _need(isinstance(rows, list) and 1 <= len(rows) <= 1024, "Expected 1..1024 resources")
    seen = set()
    for r in rows:
        fields = {"id", "kind", "memory_bytes", "available_memory_bytes", "compute_units",
                  "max_concurrency", "online", "zero_cost", "trust_domain", "capabilities"}
        _need(isinstance(r, dict) and set(r) == fields, "Invalid resource fields")
        _need(_id(r["id"]) and r["id"] not in seen
              and type(r["kind"]) is str and r["kind"] in KINDS,
              "Invalid resource identity or kind")
        seen.add(r["id"])
        _need(_int(r["memory_bytes"], 1) and _int(r["available_memory_bytes"])
              and r["available_memory_bytes"] <= r["memory_bytes"]
              and _int(r["compute_units"], 1) and _int(r["max_concurrency"], 1, 65536),
              "Invalid resource capacity")
        _need(type(r["online"]) is bool and type(r["zero_cost"]) is bool
              and _id(r["trust_domain"]), "Invalid resource policy")
        caps = r["capabilities"]
        _need(isinstance(caps, list) and len(caps) <= 128 and
              all(_id(c) for c in caps) and len(set(caps)) == len(caps),
              "Invalid capabilities")
    return rows


def _workloads(doc: Any) -> list[dict]:
    _need(isinstance(doc, dict) and set(doc) == {"schema", "workloads"}
          and doc["schema"] == "omega.server_ultra.workloads.v1", "Invalid workloads schema")
    rows = doc["workloads"]
    _need(isinstance(rows, list) and 1 <= len(rows) <= 4096, "Expected 1..4096 workloads")
    seen = set()
    for w in rows:
        fields = {"id", "memory_bytes", "min_compute_units", "concurrency",
                  "privacy", "zero_cost_only", "capabilities"}
        _need(isinstance(w, dict) and set(w) == fields, "Invalid workload fields")
        _need(_id(w["id"]) and w["id"] not in seen, "Invalid or duplicate workload ID")
        seen.add(w["id"])
        _need(_int(w["memory_bytes"], 1) and _int(w["min_compute_units"], 1)
              and _int(w["concurrency"], 1, 65536), "Invalid workload capacity")
        _need(type(w["privacy"]) is str
              and w["privacy"] in {"local_only", "trusted_only", "any"}
              and type(w["zero_cost_only"]) is bool, "Invalid workload policy")
        caps = w["capabilities"]
        _need(isinstance(caps, list) and len(caps) <= 128 and
              all(_id(c) for c in caps) and len(set(caps)) == len(caps),
              "Invalid workload capabilities")
    return rows


def plan_compute(workloads_document: Any, resources_document: Any) -> dict:
    workloads = _workloads(workloads_document)
    resources = _resources(resources_document)
    mem = {r["id"]: r["available_memory_bytes"] for r in resources}
    slots = {r["id"]: r["max_concurrency"] for r in resources}
    placements, unplaced = [], []
    for w in sorted(workloads, key=lambda x: (-x["memory_bytes"], -x["min_compute_units"], x["id"])):
        candidates = []
        for r in resources:
            if not r["online"] or r["compute_units"] < w["min_compute_units"]:
                continue
            if mem[r["id"]] < w["memory_bytes"] or slots[r["id"]] < w["concurrency"]:
                continue
            if not set(w["capabilities"]).issubset(r["capabilities"]):
                continue
            if w["zero_cost_only"] and not r["zero_cost"]:
                continue
            # local_only is a trust-boundary requirement, not a provider-name heuristic.
            # A resource may be remote even when its kind is "gpu", "llm" or "simulator".
            if w["privacy"] == "local_only" and r["trust_domain"] != "local":
                continue
            # Fail closed: only explicitly recognized trusted zones are eligible.
            # Unknown labels must never inherit trusted status by default.
            if w["privacy"] == "trusted_only" and r["trust_domain"] not in {"local", "trusted"}:
                continue
            candidates.append((r["kind"] == "remote_llm", -r["compute_units"],
                               mem[r["id"]] - w["memory_bytes"], r["id"], r))
        if not candidates:
            unplaced.append({"workload_id": w["id"], "status": "UNPLACED_NO_SAFE_CAPACITY"})
            continue
        r = min(candidates)[-1]
        mem[r["id"]] -= w["memory_bytes"]
        slots[r["id"]] -= w["concurrency"]
        placements.append({"workload_id": w["id"], "resource_id": r["id"],
                           "status": "PLACEMENT_PROPOSAL_ONLY",
                           "reserved_memory_bytes": w["memory_bytes"],
                           "reserved_concurrency": w["concurrency"],
                           "remaining_memory_bytes": mem[r["id"]],
                           "remaining_concurrency": slots[r["id"]]})
    return {"schema": "omega.server_ultra.compute_plan.v1",
            "status": "PLANNED" if not unplaced else ("PARTIAL" if placements else "NO_CAPACITY"),
            "execution_started": False, "placements": placements, "unplaced": unplaced,
            "resources_sha256": _digest(resources_document),
            "workloads_sha256": _digest(workloads_document),
            "provider_adapters": [{"name": p, "status": "ADAPTER_CONTRACT_ONLY"} for p in PROVIDERS]}


def plan_smbv_volume(total_bytes: int, chunk_bytes: int, copies: int, targets: list[dict]) -> dict:
    _need(_int(total_bytes, 1), "Volume size must be positive")
    _need(_int(chunk_bytes, 1048576, 67108864), "Chunk size must be 1..64 MiB")
    _need(_int(copies, 2, 3), "SMBv requires 2 or 3 copies")
    _need(isinstance(targets, list) and len(targets) >= copies, "Insufficient SMBv targets")
    selected, ids, domains = [], set(), set()
    for t in targets:
        fields = {"id", "failure_domain", "available_bytes", "dialect", "protection", "online"}
        _need(isinstance(t, dict) and set(t) == fields, "Invalid SMBv target fields")
        _need(_id(t["id"]) and _id(t["failure_domain"]) and t["id"] not in ids
              and t["failure_domain"] not in domains, "Duplicate target or failure domain")
        _need(_int(t["available_bytes"]) and type(t["online"]) is bool, "Invalid target capacity")
        _need(t["dialect"] == "SMB3_11" and t["protection"] == "encrypt" and t["online"],
              "SMBv requires online encrypted SMB3.1.1 targets")
        ids.add(t["id"]); domains.add(t["failure_domain"]); selected.append(t)
        if len(selected) == copies:
            break
    _need(all(t["available_bytes"] >= total_bytes for t in selected),
          "Insufficient capacity on one or more SMBv targets")
    return {"schema": "omega.server_ultra.smbv_plan.v1", "status": "PLAN_ONLY",
            "writes_performed": False, "protocol": "SMB3_11", "protection": "encrypt",
            "layout": "CAS_CHUNKS_WITH_INDEPENDENT_FULL_COPIES",
            "logical_bytes": total_bytes, "chunk_bytes": chunk_bytes,
            "chunk_count": (total_bytes + chunk_bytes - 1) // chunk_bytes,
            "copy_count": copies, "reserved_physical_bytes": total_bytes * copies,
            "targets": [{"id": t["id"], "failure_domain": t["failure_domain"]} for t in selected],
            "note": "Planning only; no SMB negotiation, write, RAID or erasure coding."}


def weight_shards(total_weight_bytes: int, shard_count: int, alignment_bytes: int = 4096) -> dict:
    _need(_int(total_weight_bytes, 1), "Weight size must be positive")
    _need(_int(shard_count, 1, 4096), "Shard count must be 1..4096")
    _need(_int(alignment_bytes, 1, 1048576) and
          alignment_bytes & (alignment_bytes - 1) == 0, "Alignment must be a power of two")
    base, remainder = divmod(total_weight_bytes, shard_count)
    logical = [base + (i < remainder) for i in range(shard_count)]
    reserved = [((n + alignment_bytes - 1) // alignment_bytes) * alignment_bytes for n in logical]
    return {"schema": "omega.server_ultra.weight_shards.v1", "status": "ESTIMATE_ONLY",
            "logical_weight_bytes": total_weight_bytes, "shard_count": shard_count,
            "alignment_bytes": alignment_bytes, "shard_logical_bytes": logical,
            "shard_reserved_bytes": reserved, "reserved_total_bytes": sum(reserved),
            "padding_bytes": sum(reserved) - total_weight_bytes, "weights_created": False}


def architecture_manifest() -> dict:
    return {"schema": "omega.server_ultra.architecture.v1", "name": "Server Ultra",
            "status": "ARCHITECTURE_AND_PLANNING_LAYER",
            "planes": {"control": ["repository_registry", "model_registry", "policy_engine",
                                   "scheduler", "audit"],
                       "compute": ["CPU", "GPU", "NPU", "LLM", "Super-Brain", "APEX-TWIN"],
                       "data": ["CAS", "Merkle", "SMB3 encrypted volumes", "replication", "recovery"],
                       "observability": ["p50_p95_p99", "tokens_per_second", "memory_peak",
                                         "thermal_events", "queue_wait", "storage_integrity"]},
            "existing_subsystems_reused": ["provider_registry", "capacity_fabric", "gpu_fabric",
                "storage_fabric", "storage_cache", "replication_mesh", "smb_channel_sim",
                "super_brain", "dint_calibration", "dint_routing"],
            "model_adapters": [{"name": p, "status": "ADAPTER_CONTRACT_ONLY"} for p in PROVIDERS],
            "super_brain": {"weights_status": "NOT_PRESENT",
                            "training_status": "NOT_IMPLEMENTED_AS_FULL_SCALE_TRAINING",
                            "deployment_status": "RESEARCH_ONLY"},
            "smbv": {"meaning": "Server Multi-Backend Volume", "backing_protocol": "SMB3_11 encrypted",
                     "layout": "CAS chunks plus independent full copies", "writes_enabled": False},
            "execution": {"automatic_execution": False, "production_acceptance": False}}
