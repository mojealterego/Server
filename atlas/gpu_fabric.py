"""Fail-closed GPU inventory, vGPU profile and license admission.

This module is an offline policy engine. It does not configure NVIDIA drivers,
MIG, hypervisors, Docker, license servers or physical devices.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from typing import Any

SCHEMA = "omega.gpu.inventory.v1"
REQUEST_SCHEMA = "omega.gpu.request.v1"
MAX_AGE_SECONDS = 300
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
BLACKWELL_SERVER = "NVIDIA RTX PRO 6000 Blackwell Server Edition"
RTX6000_ADA = "NVIDIA RTX 6000 Ada"
SUPPORTED_GPU_MODELS = frozenset({BLACKWELL_SERVER, RTX6000_ADA})

# SUMS categories mapped from NVIDIA's phase comparison and lifecycle documentation.
# MS retains maintenance fixes and KB self-help, but not updates/enhancements or technical support.
SUPPORT_CAPABILITIES = {
    "FS": {"feature_enhancements": True, "major_releases": True,
           "new_hypervisors_guest_os": True, "maintenance_fixes": True,
           "security_updates": True, "technical_support": True,
           "knowledge_base_self_help": True},
    "EFS": {"feature_enhancements": True, "major_releases": True,
            "new_hypervisors_guest_os": True, "maintenance_fixes": True,
            "security_updates": True, "technical_support": True,
            "knowledge_base_self_help": True},
    "MS": {"feature_enhancements": False, "major_releases": False,
           "new_hypervisors_guest_os": False, "maintenance_fixes": True,
           "security_updates": True, "technical_support": False,
           "knowledge_base_self_help": True},
    "EOSL": {"feature_enhancements": False, "major_releases": False,
             "new_hypervisors_guest_os": False, "maintenance_fixes": False,
             "security_updates": False, "technical_support": False,
             "knowledge_base_self_help": True},
}
# Explicit withdrawals recorded in the supplied NVIDIA vGPU 21.0 release notes.
# This is a deny-list only, not a complete supported-hypervisor matrix.
WITHDRAWN_HYPERVISORS_BY_BRANCH = {
    "21.0": frozenset({
        "Microsoft Azure Local 12.2504",
        "Red Hat OpenShift Virtualization 4.16",
        "Red Hat OpenShift Virtualization 4.15",
    }),
}

# Source: NVIDIA Virtual GPU Types Reference, pp. 42-50 (uploaded 2026-12-13).
# MIG and time-sliced profiles are deliberately separate entries.
PROFILES = {
    "DC-4-96Q MIG": {"mode": "vgpu_mig", "vram_gb": 96, "license": ("vWS",),
                     "mig_profile": "4g.96gb+gfx", "max_per_gpu": 1},
    "DC-2-48Q MIG": {"mode": "vgpu_mig", "vram_gb": 48, "license": ("vWS",),
                     "mig_profile": "2g.48gb+gfx", "max_per_gpu": 1},
    "DC-4-48Q MIG": {"mode": "vgpu_mig", "vram_gb": 48, "license": ("vWS",),
                     "mig_profile": "4g.96gb+gfx", "max_per_gpu": 2},
    "DC-4-32Q MIG": {"mode": "vgpu_mig", "vram_gb": 32, "license": ("vWS",),
                     "mig_profile": "4g.96gb+gfx", "max_per_gpu": 3},
    "DC-1-24Q MIG": {"mode": "vgpu_mig", "vram_gb": 24, "license": ("vWS",),
                     "mig_profile": "1g.24gb+gfx", "max_per_gpu": 1},
    "DC-2-24Q MIG": {"mode": "vgpu_mig", "vram_gb": 24, "license": ("vWS",),
                     "mig_profile": "2g.48gb+gfx", "max_per_gpu": 2},
    "DC-4-24Q MIG": {"mode": "vgpu_mig", "vram_gb": 24, "license": ("vWS",),
                     "mig_profile": "4g.96gb+gfx", "max_per_gpu": 4},
    "DC-2-16Q MIG": {"mode": "vgpu_mig", "vram_gb": 16, "license": ("vWS",),
                     "mig_profile": "2g.48gb+gfx", "max_per_gpu": 3},
    "DC-1-12Q MIG": {"mode": "vgpu_mig", "vram_gb": 12, "license": ("vWS",),
                     "mig_profile": "1g.24gb+gfx", "max_per_gpu": 2},
    "DC-2-12Q MIG": {"mode": "vgpu_mig", "vram_gb": 12, "license": ("vWS",),
                     "mig_profile": "2g.48gb+gfx", "max_per_gpu": 4},
    "DC-1-8Q MIG": {"mode": "vgpu_mig", "vram_gb": 8, "license": ("vWS",),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 3},
    "DC-1-6Q MIG": {"mode": "vgpu_mig", "vram_gb": 6, "license": ("vWS",),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 4},
    "DC-1-4Q MIG": {"mode": "vgpu_mig", "vram_gb": 4, "license": ("vWS",),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 6},
    "DC-1-3Q MIG": {"mode": "vgpu_mig", "vram_gb": 3, "license": ("vWS",),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 8},
    "DC-1-2Q MIG": {"mode": "vgpu_mig", "vram_gb": 2, "license": ("vWS",),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 12},
    "DC-96Q": {"mode": "vgpu_timesliced", "vram_gb": 96, "license": ("vWS",),
               "max_per_gpu": 1},
    "DC-48Q": {"mode": "vgpu_timesliced", "vram_gb": 48, "license": ("vWS",),
               "max_per_gpu": 2},
    "DC-32Q": {"mode": "vgpu_timesliced", "vram_gb": 32, "license": ("vWS",),
               "max_per_gpu": 3},
    "DC-24Q": {"mode": "vgpu_timesliced", "vram_gb": 24, "license": ("vWS",),
               "max_per_gpu": 4},
    "DC-16Q": {"mode": "vgpu_timesliced", "vram_gb": 16, "license": ("vWS",),
               "max_per_gpu": 6},
    "DC-12Q": {"mode": "vgpu_timesliced", "vram_gb": 12, "license": ("vWS",),
               "max_per_gpu": 8},
    "DC-8Q": {"mode": "vgpu_timesliced", "vram_gb": 8, "license": ("vWS",),
              "max_per_gpu": 12},
    "DC-6Q": {"mode": "vgpu_timesliced", "vram_gb": 6, "license": ("vWS",),
              "max_per_gpu": 16},
    "DC-4Q": {"mode": "vgpu_timesliced", "vram_gb": 4, "license": ("vWS",),
              "max_per_gpu": 24},
    "DC-3Q": {"mode": "vgpu_timesliced", "vram_gb": 3, "license": ("vWS",),
              "max_per_gpu": 32},
    "DC-3B": {"mode": "vgpu_timesliced", "vram_gb": 3, "license": ("vPC", "vWS"),
              "max_per_gpu": 32},
    "DC-2B": {"mode": "vgpu_timesliced", "vram_gb": 2, "license": ("vPC", "vWS"),
              "max_per_gpu": 32},
    "DC-1-3B MIG": {"mode": "vgpu_mig", "vram_gb": 3, "license": ("vPC", "vWS"),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 8},
    "DC-1-2B MIG": {"mode": "vgpu_mig", "vram_gb": 2, "license": ("vPC", "vWS"),
                    "mig_profile": "1g.24gb+gfx", "max_per_gpu": 12},
}


# NVIDIA RTX 6000 Ada profiles from Virtual GPU Types Reference, pp. 72-76.
# Ada has Q/B/A vGPU profiles here; these are time-sliced, not Blackwell MIG profiles.
PROFILES.update({
    "RTX 6000 Ada-48Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 48,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 1
    },
    "RTX 6000 Ada-24Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 24,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 2
    },
    "RTX 6000 Ada-16Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 16,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 2
    },
    "RTX 6000 Ada-12Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 12,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 4
    },
    "RTX 6000 Ada-8Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 8,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 4
    },
    "RTX 6000 Ada-6Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 6,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 8
    },
    "RTX 6000 Ada-4Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 4,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 8
    },
    "RTX 6000 Ada-3Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 3,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-2Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 2,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-1Q": {
        "mode": "vgpu_timesliced",
        "vram_gb": 1,
        "license": [
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-3B": {
        "mode": "vgpu_timesliced",
        "vram_gb": 3,
        "license": [
            "vPC",
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-2B": {
        "mode": "vgpu_timesliced",
        "vram_gb": 2,
        "license": [
            "vPC",
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-1B": {
        "mode": "vgpu_timesliced",
        "vram_gb": 1,
        "license": [
            "vPC",
            "vWS"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-48A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 48,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 1
    },
    "RTX 6000 Ada-24A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 24,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 2
    },
    "RTX 6000 Ada-16A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 16,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 2
    },
    "RTX 6000 Ada-12A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 12,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 4
    },
    "RTX 6000 Ada-8A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 8,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 4
    },
    "RTX 6000 Ada-6A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 6,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 8
    },
    "RTX 6000 Ada-4A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 4,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 8
    },
    "RTX 6000 Ada-3A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 3,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-2A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 2,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    },
    "RTX 6000 Ada-1A": {
        "mode": "vgpu_timesliced",
        "vram_gb": 1,
        "license": [
            "vApps"
        ],
        "gpu_model": "NVIDIA RTX 6000 Ada",
        "max_per_gpu": 16
    }
})


class GPUAdmissionError(ValueError):
    """Invalid or unsafe GPU inventory/request."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise GPUAdmissionError(message)


def _integer(value: Any, minimum: int = 0, maximum: int = 2**63 - 1) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _identifier(value: Any) -> bool:
    return isinstance(value, str) and ID.fullmatch(value) is not None


def canonical_digest(value: dict) -> str:
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (TypeError, ValueError, OverflowError) as exc:
        raise GPUAdmissionError("Invalid inventory encoding") from exc
    return hashlib.sha256(raw).hexdigest()


def validate_inventory(
    inventory: dict, now: int, *, max_age: int = MAX_AGE_SECONDS,
    allow_unknown_license: bool = False,
) -> dict:
    _require(_integer(now, 1) and _integer(max_age, 1, 86400), "Invalid time bounds")
    _require(type(inventory) is dict and set(inventory) == {
        "schema", "observed_at", "license", "host_compatibility", "gpus"
    } and inventory["schema"] == SCHEMA, "Invalid GPU inventory schema")
    _require(_integer(inventory["observed_at"], 1) and
             0 <= now - inventory["observed_at"] <= max_age, "GPU inventory stale or from the future")
    license_doc = inventory["license"]
    _require(type(license_doc) is dict and set(license_doc) == {
        "edition", "state", "valid_from", "valid_until", "seats_total", "seats_used"
    }, "Invalid license record")
    valid_states = ("ENTITLED", "ACTIVE", "EXPIRED", "UNKNOWN")
    _require(license_doc["edition"] in ("vWS", "vPC", "vApps", "none") and
             license_doc["state"] in valid_states and
             (allow_unknown_license or license_doc["state"] != "UNKNOWN"),
             "Invalid license state")
    _require(_integer(license_doc["valid_from"], 0) and
             _integer(license_doc["valid_until"], 0) and
             _integer(license_doc["seats_total"], 0, 1000000) and
             _integer(license_doc["seats_used"], 0, 1000000) and
             license_doc["seats_used"] <= license_doc["seats_total"] and
             license_doc["valid_until"] > license_doc["valid_from"],
             "Invalid license limits")
    compatibility = inventory["host_compatibility"]
    _require(type(compatibility) is dict and set(compatibility) == {
        "status", "matrix_sha256", "hypervisor_release", "vgpu_manager_release",
        "vgpu_branch", "support_phase", "support_phase_verified",
        "hypervisor_support", "support_evidence_sha256"
    }, "Invalid host compatibility evidence")
    _require(compatibility["status"] in ("VERIFIED", "UNVERIFIED", "INCOMPATIBLE") and
             isinstance(compatibility["matrix_sha256"], str) and
             SHA256.fullmatch(compatibility["matrix_sha256"]) is not None and
             isinstance(compatibility["hypervisor_release"], str) and
             1 <= len(compatibility["hypervisor_release"]) <= 128 and
             isinstance(compatibility["vgpu_manager_release"], str) and
             1 <= len(compatibility["vgpu_manager_release"]) <= 128,
             "Invalid host compatibility evidence")
    _require(isinstance(compatibility["vgpu_branch"], str) and
             re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}(?:-[0-9]{1,3})?", compatibility["vgpu_branch"]) is not None and
             compatibility["support_phase"] in ("FS", "EFS", "MS", "EOSL", "UNKNOWN") and
             type(compatibility["support_phase_verified"]) is bool and
             compatibility["hypervisor_support"] in ("SUPPORTED", "WITHDRAWN", "UNKNOWN") and
             isinstance(compatibility["support_evidence_sha256"], str) and
             SHA256.fullmatch(compatibility["support_evidence_sha256"]) is not None,
             "Invalid NVIDIA vGPU lifecycle evidence")
    gpus = inventory["gpus"]
    _require(type(gpus) is list and 1 <= len(gpus) <= 128, "Expected 1..128 GPU records")
    ids = set()
    cuda_indices = set()
    required_gpu_fields = {
        "id", "node_id", "model", "mode", "profile", "vram_gb", "free_vram_gb",
        "active_vgpus", "numa_node", "driver_version", "hypervisor",
        "health", "mig_profile",
    }
    for gpu in gpus:
        _require(
            type(gpu) is dict
            and set(gpu) in (required_gpu_fields, required_gpu_fields | {"cuda_device_index"}),
            "Invalid GPU record fields",
        )
        _require(_identifier(gpu["id"]) and gpu["id"] not in ids and _identifier(gpu["node_id"]), "Invalid or duplicate GPU ID/node")
        ids.add(gpu["id"])
        if "cuda_device_index" in gpu:
            _require(_integer(gpu["cuda_device_index"], 0, 127),
                     "CUDA-visible device index must be an integer in 0..127")
            index_key = (gpu["node_id"], gpu["cuda_device_index"])
            _require(index_key not in cuda_indices,
                     "Duplicate CUDA-visible device index on one ATLAS node")
            cuda_indices.add(index_key)
        _require(gpu["model"] in SUPPORTED_GPU_MODELS, "Unsupported or unverified GPU model")
        _require(gpu["mode"] in ("passthrough", "vgpu_mig", "vgpu_timesliced"),
                 "Invalid GPU mode")
        _require(_integer(gpu["vram_gb"], 1, 1024) and
                 _integer(gpu["free_vram_gb"], 0, gpu["vram_gb"]) and
                 _integer(gpu["active_vgpus"], 0, 1024) and
                 _integer(gpu["numa_node"], 0, 255), "Invalid GPU capacity or NUMA data")
        _require(isinstance(gpu["driver_version"], str) and
                 re.fullmatch(r"[0-9]{2,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?", gpu["driver_version"]),
                 "Invalid NVIDIA driver version")
        _require(gpu["hypervisor"] in ("kvm", "bare_metal", "vmware", "xen", "unknown") and
                 gpu["health"] in ("healthy", "degraded", "failed", "unknown"),
                 "Invalid GPU health or hypervisor")
        _require(gpu["hypervisor"] != "unknown" or compatibility["status"] != "VERIFIED",
                 "Unknown hypervisor cannot be marked compatible")
        if gpu["mode"] == "passthrough":
            _require(gpu["profile"] is None and gpu["mig_profile"] is None,
                     "Passthrough cannot carry a vGPU profile")
        else:
            _require(gpu["profile"] is None or isinstance(gpu["profile"], str), "Invalid GPU profile value")
            profile = PROFILES.get(gpu["profile"])
            _require(profile is not None and profile["mode"] == gpu["mode"] and
                     profile.get("gpu_model", BLACKWELL_SERVER) == gpu["model"],
                     "GPU model/profile/mode mismatch or unsupported profile")
            _require(gpu["vram_gb"] >= profile["vram_gb"], "Physical GPU memory below profile size")
            if gpu["mode"] == "vgpu_mig":
                _require(gpu["mig_profile"] == profile["mig_profile"],
                         "MIG profile does not match the NVIDIA profile table")
            else:
                _require(gpu["mig_profile"] is None, "Time-sliced GPU cannot carry MIG profile")
    return inventory


def admit(inventory: dict, request: dict, now: int, *, max_age: int = MAX_AGE_SECONDS) -> dict:
    """Return READY/BLOCKED placement proposal; never performs device mutations."""
    validate_inventory(
        inventory, now, max_age=max_age,
        allow_unknown_license=(
            isinstance(inventory, dict)
            and isinstance(inventory.get("license"), dict)
            and inventory["license"].get("state") == "UNKNOWN"
            and isinstance(request, dict)
            and request.get("mode") == "passthrough"
        ),
    )
    _require(type(request) is dict and set(request) == {
        "schema", "id", "node_id", "mode", "profile", "min_vram_gb", "license_edition",
        "numa_node", "allow_passthrough", "requires_new_features",
        "requires_new_hypervisor_support"
    } and request["schema"] == REQUEST_SCHEMA, "Invalid GPU request schema")
    _require(_identifier(request["id"]) and _identifier(request["node_id"]) and request["mode"] in (
        "passthrough", "vgpu_mig", "vgpu_timesliced") and
        _integer(request["min_vram_gb"], 1, 1024) and
        (request["numa_node"] is None or _integer(request["numa_node"], 0, 255)) and
        type(request["allow_passthrough"]) is bool and
        type(request["requires_new_features"]) is bool and
        type(request["requires_new_hypervisor_support"]) is bool,
        "Invalid GPU request values")
    _require(request["license_edition"] in ("vWS", "vPC", "vApps", "none"),
             "Invalid requested license edition")
    profile = None
    if request["mode"] == "passthrough":
        _require(request["profile"] is None and request["allow_passthrough"],
                 "Passthrough is not permitted by request")
        _require(request["license_edition"] == "none", "vGPU license is not required for passthrough")
    else:
        _require(isinstance(request["profile"], str), "Invalid requested profile")
        profile = PROFILES.get(request["profile"])
        _require(profile is not None and profile["mode"] == request["mode"],
                 "Unsupported profile for requested GPU mode")
        _require(profile["vram_gb"] >= request["min_vram_gb"],
                 "Profile VRAM below requested minimum")
        _require(request["license_edition"] in profile["license"],
                 "Requested license does not authorize this vGPU profile")
    lic = inventory["license"]
    if request["mode"] != "passthrough":
        if lic["state"] != "ACTIVE":
            return {"status": "BLOCKED", "reason": "LICENSE_NOT_ACTIVE",
                    "request_id": request["id"], "candidates": []}
        if not lic["valid_from"] <= now < lic["valid_until"]:
            return {"status": "BLOCKED", "reason": "LICENSE_OUTSIDE_VALIDITY",
                    "request_id": request["id"], "candidates": []}
        if lic["edition"] not in profile["license"] or lic["edition"] != request["license_edition"]:
            return {"status": "BLOCKED", "reason": "LICENSE_EDITION_MISMATCH",
                    "request_id": request["id"], "candidates": []}
        if lic["seats_used"] >= lic["seats_total"]:
            return {"status": "BLOCKED", "reason": "LICENSE_SEATS_EXHAUSTED",
                    "request_id": request["id"], "candidates": []}
    compatibility = inventory["host_compatibility"]
    if compatibility["status"] != "VERIFIED":
        reason = "HOST_COMPATIBILITY_INCOMPATIBLE" if compatibility["status"] == "INCOMPATIBLE" else "HOST_COMPATIBILITY_UNVERIFIED"
        return {"status": "BLOCKED", "reason": reason,
                "request_id": request["id"], "candidates": []}
    if request["mode"] != "passthrough":
        withdrawn = WITHDRAWN_HYPERVISORS_BY_BRANCH.get(
            compatibility["vgpu_branch"], frozenset()
        )
        if compatibility["hypervisor_release"] in withdrawn:
            return {"status": "BLOCKED", "reason": "HYPERVISOR_SUPPORT_WITHDRAWN",
                    "request_id": request["id"], "candidates": []}
        if (compatibility["status"] != "VERIFIED" or
                not compatibility["support_phase_verified"] or
                compatibility["support_phase"] == "UNKNOWN" or
                compatibility["hypervisor_support"] == "UNKNOWN"):
            return {"status": "BLOCKED", "reason": "VGPU_LIFECYCLE_UNVERIFIED",
                    "request_id": request["id"], "candidates": []}
        if compatibility["support_phase"] == "EOSL":
            return {"status": "BLOCKED", "reason": "VGPU_SUPPORT_EOSL",
                    "request_id": request["id"], "candidates": []}
        if compatibility["hypervisor_support"] == "WITHDRAWN":
            return {"status": "BLOCKED", "reason": "HYPERVISOR_SUPPORT_WITHDRAWN",
                    "request_id": request["id"], "candidates": []}
        if compatibility["hypervisor_support"] != "SUPPORTED":
            return {"status": "BLOCKED", "reason": "HYPERVISOR_SUPPORT_UNVERIFIED",
                    "request_id": request["id"], "candidates": []}
        if compatibility["support_phase"] == "MS" and request["requires_new_features"]:
            return {"status": "BLOCKED", "reason": "VGPU_MAINTENANCE_NO_NEW_FEATURES",
                    "request_id": request["id"], "candidates": []}
        if compatibility["support_phase"] == "MS" and request["requires_new_hypervisor_support"]:
            return {"status": "BLOCKED", "reason": "VGPU_MAINTENANCE_NO_NEW_HYPERVISORS",
                    "request_id": request["id"], "candidates": []}
    candidates = []
    for gpu in inventory["gpus"]:
        if (gpu["health"] != "healthy" or gpu["mode"] != request["mode"] or
                gpu["node_id"] != request["node_id"]):
            continue
        if request["numa_node"] is not None and gpu["numa_node"] != request["numa_node"]:
            continue
        required_free_vram_gb = max(
            request["min_vram_gb"],
            profile["vram_gb"] if profile is not None else request["min_vram_gb"],
        )
        if gpu["free_vram_gb"] < required_free_vram_gb:
            continue
        if profile is not None:
            if gpu["profile"] != request["profile"]:
                continue
            limit = profile.get("max_per_gpu", profile.get("max_per_instance", 1))
            if gpu["active_vgpus"] >= limit:
                continue
        candidates.append({
            "gpu_id": gpu["id"], "node_id": gpu["node_id"], "numa_node": gpu["numa_node"],
            "cuda_device_index": gpu.get("cuda_device_index"),
            "profile": gpu["profile"], "mode": gpu["mode"],
            "available_vram_gb": gpu["free_vram_gb"],
            "decision_basis": "OBSERVED_INVENTORY_NOT_DEVICE_ATTESTATION"
        })
    candidates.sort(key=lambda row: (-row["available_vram_gb"], row["numa_node"], row["gpu_id"]))
    if not candidates:
        return {"status": "BLOCKED", "reason": "NO_ELIGIBLE_GPU",
                "request_id": request["id"], "candidates": []}
    return {"status": "READY", "reason": "POLICY_ADMISSION_ONLY",
            "request_id": request["id"], "inventory_sha256": canonical_digest(inventory),
            "candidate": candidates[0], "candidates": candidates}



def plan_with_gpu(tasks: list[dict], nodes: list[dict], catalog: dict,
                  inventory: dict, gpu_requests: dict, now: int) -> dict:
    """Bind GPU admission to ATLAS's selected node; still advisory, never a reservation."""
    from .planner import plan as cpu_plan

    _require(isinstance(tasks, list) and len(tasks) <= 256, "Invalid task list")
    _require(type(gpu_requests) is dict and len(gpu_requests) <= 256,
             "GPU request map must be an object with at most 256 entries")
    _require(all(type(value) is dict for value in gpu_requests.values()),
             "GPU request values must be objects")
    result = cpu_plan(tasks, nodes, catalog)
    task_ids = {task["id"] for task in tasks}
    _require(set(gpu_requests) <= task_ids, "GPU request references an unknown task")
    for task in tasks:
        _require(type(task.get("requires_gpu", False)) is bool,
                 "requires_gpu must be boolean")
    by_task = {task["id"]: task for task in tasks}
    for stage in result["stages"]:
        task = by_task[stage["id"]]
        gpu_request = gpu_requests.get(stage["id"])
        if stage["status"] != "READY":
            continue
        if task.get("requires_gpu", False) and gpu_request is None:
            stage.update({"status": "BLOCKED_GPU", "node": None,
                          "reasons": ["GPU_REQUEST_MISSING"]})
            continue
        if gpu_request is None:
            continue
        bound_request = dict(gpu_request)
        bound_request["node_id"] = stage["node"]
        try:
            decision = admit(inventory, bound_request, now)
        except (GPUAdmissionError, TypeError, KeyError, ValueError):
            decision = {"status": "BLOCKED", "reason": "GPU_INVENTORY_INVALID",
                        "request_id": gpu_request.get("id", "unknown"), "candidates": []}
        stage["gpu_admission"] = decision
        if decision["status"] != "READY":
            stage.update({"status": "BLOCKED_GPU", "node": None,
                          "reasons": ["GPU_" + decision["reason"]]})
        else:
            stage["gpu"] = decision["candidate"]
            stage["gpu_inventory_sha256"] = decision["inventory_sha256"]
    result["ready"] = sum(stage["status"] == "READY" for stage in result["stages"])
    result["blocked"] = sum(stage["status"] != "READY" for stage in result["stages"])
    result["gpu_admission_scope"] = "ADVISORY_ONLY_NOT_RESERVED"
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--now", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        def read(path: Path) -> dict:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                         getattr(os, "O_NONBLOCK", 0))
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise GPUAdmissionError("JSON input must be a regular file")
                raw = bytearray()
                while len(raw) <= 1024 * 1024:
                    chunk = os.read(fd, min(65536, 1024 * 1024 + 1 - len(raw)))
                    if not chunk:
                        break
                    raw.extend(chunk)
                if len(raw) > 1024 * 1024:
                    raise GPUAdmissionError("JSON input exceeds 1 MiB")
            finally:
                os.close(fd)
            def unique(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise GPUAdmissionError("Duplicate JSON field")
                    result[key] = value
                return result
            return json.loads(raw, object_pairs_hook=unique)
        result = admit(read(args.inventory), read(args.request), args.now)
        print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
        return 0 if result["status"] == "READY" else 2
    except (GPUAdmissionError, OSError, UnicodeError, json.JSONDecodeError,
            TypeError, KeyError, RecursionError) as exc:
        print("GPU ADMISSION: " + str(exc), file=__import__("sys").stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
