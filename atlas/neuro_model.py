"""Offline, research-only admission for Meta FAIR Universal Brain Model.

This module verifies a pinned local checkpoint bundle and a narrow job contract.
It never downloads weights, parses neural recordings, runs inference, or exports data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any

SCHEMA = "omega.universal_brain.request.v1"
MANIFEST_SCHEMA = "omega.universal_brain.checkpoint.v1"
SOURCE_REPOSITORY = "facebookresearch/universal-brain"
CODE_LICENSE = "MIT"
WEIGHTS_LICENSE = "CC-BY-NC-4.0"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_VALIDATION_REPORT_BYTES = 32 * 1024 * 1024
MAX_VALIDATION_UNITS_PER_SPLIT = 100_000
MAX_CHECKPOINT_FILE_BYTES = 16 * 1024**3
CHUNK_BYTES = 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
SHA256 = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
REVISION = re.compile(r"[a-f0-9]{40}\Z", re.ASCII)
VALIDATION_SCHEMA = "omega.universal_brain.validation.v1"

MODEL_SIZES = {
    "xtiny": {"encoder_parameters": 1_600_000, "model_id": "facebook/universal-brain-xtiny"},
    "tiny": {"encoder_parameters": 5_300_000, "model_id": "facebook/universal-brain-tiny"},
    "small": {"encoder_parameters": 21_000_000, "model_id": "facebook/universal-brain-small"},
    "base": {"encoder_parameters": 85_000_000, "model_id": "facebook/universal-brain-base"},
}

# The published processor settings, not inferred generic signal-processing defaults.
MODALITIES = {
    "eeg": {
        "sample_rate_hz": 200, "window_duration_s": 8,
        "preprocessing": "0.1-75 Hz band-pass; 50 and 60 Hz notch; robust channel scaling clipped at +/-20",
        "channel_positions": "MNI305 coordinates in metres; unknown position uses the model's unknown-position code",
        "token_patch_seconds": 0.5,
    },
    "meg": {
        "sample_rate_hz": 200, "window_duration_s": 8,
        "preprocessing": "0.1-75 Hz band-pass; 50 and 60 Hz notch; robust channel scaling clipped at +/-20",
        "channel_positions": "MNI305 position and direction; one-hot magnetometer/gradiometer type",
        "token_patch_seconds": 0.5,
    },
    "ieeg": {
        "sample_rate_hz": 500, "window_duration_s": 8,
        "preprocessing": "0.1-200 Hz band-pass; 50 and 60 Hz notch; robust channel scaling clipped at +/-20",
        "channel_positions": "Head-frame coordinates in metres multiplied by 4.348; region/type optional",
        "token_patch_seconds": 0.5,
    },
    "fmri": {
        "sample_rate_hz": 1, "window_duration_s": 16,
        "preprocessing": "detrended fs_LR 91k CIFTI grayordinates; z-scored per run and grayordinate",
        "channel_positions": "91k fs_LR CIFTI grayordinates in standard order",
        "token_patch_seconds": 2.0,
        "window_offset_after_stimulus_seconds": 5,
    },
    "fnirs": {
        "sample_rate_hz": 5, "window_duration_s": 16,
        "preprocessing": "HbO/HbR channels; 0.01-0.5 Hz band-pass; robust scaling clipped at +/-5",
        "channel_positions": "MNI305 source-detector midpoint; HbO then HbR; pairs closer than 15 mm dropped",
        "token_patch_seconds": 2.0,
        "window_offset_after_stimulus_seconds": 5,
    },
}

JOB_FIELDS = {
    "schema", "id", "modality", "model_size", "sample_rate_hz",
    "window_duration_s", "model_revision", "bundle_manifest_sha256",
    "purpose", "privacy_scope", "accelerator", "ram_mb", "min_vram_gb",
    "num_windows", "license_accepted", "commercial_use", "network_access",
    "remote_dispatch", "raw_data_export", "diagnostic_output",
    "clinical_monitoring", "individual_decision", "sensitive_inference",
    "target_validation_sha256",
}
VALIDATION_FIELDS = {
    "schema", "model_revision", "modality", "model_size",
    "target_population", "target_device", "target_task",
    "dataset_id", "dataset_version", "dataset_sha256",
    "split_manifest_sha256", "evaluation_code_sha256", "split_unit",
    "train_units", "validation_units", "test_units", "unit_hashes",
    "no_unit_overlap", "test_set_held_out",
    "metric", "direction", "score", "acceptance_threshold",
    "evaluation_protocol", "passed",
}
MANIFEST_FIELDS = {
    "schema", "repository", "model_id", "model_size", "revision",
    "code_license", "weights_license", "files",
}
CHECKPOINT_FILES = ("config.json", "model.safetensors")


class NeuroAdmissionError(ValueError):
    """Invalid or unsafe Universal Brain request/checkpoint."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise NeuroAdmissionError(message)


def canonical_digest(value: dict[str, Any]) -> str:
    try:
        raw = json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise NeuroAdmissionError("Invalid manifest encoding") from exc
    return hashlib.sha256(raw).hexdigest()


def validate_request(job: dict[str, Any]) -> dict[str, Any]:
    _require(type(job) is dict and set(job) == JOB_FIELDS, "Invalid Universal Brain request fields")
    _require(job["schema"] == SCHEMA and isinstance(job["id"], str)
             and ID.fullmatch(job["id"]) is not None, "Invalid request schema or ID")
    _require(isinstance(job["modality"], str) and job["modality"] in MODALITIES,
             "Unsupported brain-recording modality")
    _require(isinstance(job["model_size"], str) and job["model_size"] in MODEL_SIZES,
             "Only released model sizes xtiny..base are supported")
    spec = MODALITIES[job["modality"]]
    _require(type(job["sample_rate_hz"]) is int
             and job["sample_rate_hz"] == spec["sample_rate_hz"],
             "Sample rate does not match the published modality pipeline")
    _require(type(job["window_duration_s"]) in (int, float)
             and not isinstance(job["window_duration_s"], bool)
             and job["window_duration_s"] == spec["window_duration_s"],
             "Window duration does not match the published modality pipeline")
    _require(isinstance(job["model_revision"], str)
             and REVISION.fullmatch(job["model_revision"]) is not None,
             "Model revision must be a pinned 40-character commit")
    _require(isinstance(job["bundle_manifest_sha256"], str)
             and SHA256.fullmatch(job["bundle_manifest_sha256"]) is not None,
             "Invalid checkpoint manifest digest")
    _require(job["purpose"] in ("research", "benchmark"),
             "Only research and benchmark workloads are admitted")
    _require(job["privacy_scope"] == "local_only",
             "Neural recordings are restricted to local-only processing")
    _require(job["accelerator"] in ("cpu", "cuda"), "Invalid accelerator")
    _require(type(job["ram_mb"]) is int and 128 <= job["ram_mb"] <= 4_194_304,
             "RAM request must be operator-declared and bounded")
    _require(type(job["min_vram_gb"]) is int and 0 <= job["min_vram_gb"] <= 96,
             "VRAM request must be operator-declared and bounded")
    if job["accelerator"] == "cpu":
        _require(job["min_vram_gb"] == 0, "CPU request cannot reserve GPU memory")
    else:
        _require(job["min_vram_gb"] >= 1, "CUDA request requires an explicit VRAM floor")
    _require(type(job["num_windows"]) is int and 1 <= job["num_windows"] <= 256,
             "Window batch must contain 1..256 windows")
    for field in ("license_accepted", "commercial_use", "network_access",
                  "remote_dispatch", "raw_data_export", "diagnostic_output",
                  "clinical_monitoring", "individual_decision", "sensitive_inference"):
        _require(type(job[field]) is bool, "Invalid policy flag: " + field)
    _require(isinstance(job["target_validation_sha256"], str)
             and SHA256.fullmatch(job["target_validation_sha256"]) is not None,
             "A SHA-256 pin for the operator validation record is required")
    _require(job["license_accepted"], "Universal Brain weights license must be accepted")
    _require(not job["network_access"], "Automatic network access is disabled")
    _require(not job["remote_dispatch"], "Remote dispatch is disabled for neural recordings")
    _require(not job["raw_data_export"], "Raw neural recording export is disabled")
    _require(not job["diagnostic_output"], "Clinical/diagnostic output is outside this adapter scope")
    _require(not job["clinical_monitoring"], "Clinical monitoring is outside this adapter scope")
    _require(not job["individual_decision"], "Decisions about individuals are outside this model-card scope")
    _require(not job["sensitive_inference"],
             "Inferring personal traits, mental states or health is outside this model-card scope")
    return job




def validate_validation_report(
    report: dict[str, Any], job: dict[str, Any]
) -> dict[str, Any]:
    """Validate an aggregate-only, operator supplied target validation record."""
    _require(type(report) is dict and set(report) == VALIDATION_FIELDS
             and report["schema"] == VALIDATION_SCHEMA,
             "Invalid target validation report fields/schema")
    _require(report["model_revision"] == job["model_revision"]
             and report["modality"] == job["modality"]
             and report["model_size"] == job["model_size"],
             "Target validation report does not match model request")
    for field in ("target_population", "target_device", "target_task",
                  "dataset_id", "dataset_version", "split_unit", "metric",
                  "evaluation_protocol"):
        value = report[field]
        _require(isinstance(value, str) and 1 <= len(value.strip()) <= 1024
                 and not any(ord(ch) < 32 for ch in value),
                 "Invalid validation report field: " + field)
    for field in ("dataset_sha256", "split_manifest_sha256", "evaluation_code_sha256"):
        _require(isinstance(report[field], str) and SHA256.fullmatch(report[field]) is not None,
                 "Invalid validation evidence digest: " + field)
    counts = {
        "train": report["train_units"],
        "validation": report["validation_units"],
        "test": report["test_units"],
    }
    _require(all(type(value) is int and 1 <= value <= MAX_VALIDATION_UNITS_PER_SPLIT
                 for value in counts.values()),
             "Validation split unit count is outside supported bounds")
    hashes = report["unit_hashes"]
    _require(type(hashes) is dict and set(hashes) == set(counts),
             "Validation report must include unit hashes for all three splits")
    seen_units: set[str] = set()
    for split_name, expected_count in counts.items():
        values = hashes[split_name]
        _require(type(values) is list and len(values) == expected_count,
                 "Unit hash count does not match declared split size: " + split_name)
        _require(all(isinstance(value, str) and SHA256.fullmatch(value) is not None
                     for value in values),
                 "Unit hashes must be SHA-256 digests: " + split_name)
        _require(len(set(values)) == len(values),
                 "Duplicate unit hash inside split: " + split_name)
        overlap = seen_units.intersection(values)
        _require(not overlap, "Participant/session leakage across validation splits")
        seen_units.update(values)
    _require(type(report["no_unit_overlap"]) is bool and report["no_unit_overlap"],
             "Validation split must declare zero unit leakage")
    _require(type(report["test_set_held_out"]) is bool and report["test_set_held_out"],
             "The target test set must be held out")
    _require(report["direction"] in ("higher_is_better", "lower_is_better"),
             "Invalid metric direction")
    for field in ("score", "acceptance_threshold"):
        value = report[field]
        _require(type(value) in (int, float) and not isinstance(value, bool)
                 and math.isfinite(value),
                 "Validation metric must be finite: " + field)
    passed = (report["score"] >= report["acceptance_threshold"]
              if report["direction"] == "higher_is_better"
              else report["score"] <= report["acceptance_threshold"])
    _require(type(report["passed"]) is bool and report["passed"] and passed,
             "Target validation did not pass its declared acceptance threshold")
    return report


def _validated_absolute_path(path: Path) -> Path:
    path = Path(path).absolute()
    _require(path.is_absolute()
             and all(part not in (".", "..") for part in path.parts[1:]),
             "Path must be absolute and cannot contain dot segments")
    return path


def _open_directory_nofollow(path: Path) -> int:
    path = _validated_absolute_path(path)
    flags = (os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except OSError as exc:
        os.close(fd)
        raise NeuroAdmissionError("Path contains an unavailable or symlinked directory component") from exc


def _open_regular_file_nofollow(path: Path) -> int:
    path = _validated_absolute_path(path)
    parent_fd = _open_directory_nofollow(path.parent)
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        return os.open(path.name, flags, dir_fd=parent_fd)
    except OSError as exc:
        raise NeuroAdmissionError("File cannot be opened safely without following symlinks") from exc
    finally:
        os.close(parent_fd)


def _hash_regular_file_at(directory_fd: int, filename: str) -> tuple[str, int]:
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        fd = os.open(filename, flags, dir_fd=directory_fd)
    except OSError as exc:
        raise NeuroAdmissionError("Checkpoint file cannot be opened safely") from exc
    try:
        before = os.fstat(fd)
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and before.st_uid == os.getuid(),
                 "Checkpoint file must be a current-user-owned regular, single-link file")
        _require(not before.st_mode & 0o022, "Group/world-writable checkpoint file refused")
        _require(1 <= before.st_size <= MAX_CHECKPOINT_FILE_BYTES,
                 "Checkpoint file size is outside bounds")
        digest = hashlib.sha256()
        total = 0
        while True:
            data = os.read(fd, CHUNK_BYTES)
            if not data:
                break
            total += len(data)
            _require(total <= before.st_size, "Checkpoint file grew while hashing")
            digest.update(data)
        after = os.fstat(fd)
        _require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                 == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                 and total == before.st_size,
                 "Checkpoint file changed while hashing")
        return digest.hexdigest(), total
    finally:
        os.close(fd)


def verify_checkpoint_bundle(
    checkpoint_dir: str | Path, manifest: dict[str, Any], expected_manifest_sha256: str
) -> dict[str, Any]:
    _require(type(manifest) is dict and set(manifest) == MANIFEST_FIELDS
             and manifest["schema"] == MANIFEST_SCHEMA,
             "Invalid Universal Brain checkpoint manifest")
    _require(manifest["repository"] == SOURCE_REPOSITORY,
             "Checkpoint source repository is not the official Meta FAIR project")
    _require(isinstance(manifest["model_size"], str) and manifest["model_size"] in MODEL_SIZES
             and isinstance(manifest["model_id"], str)
             and manifest["model_id"] == MODEL_SIZES[manifest["model_size"]]["model_id"],
             "Checkpoint model ID/size mismatch")
    _require(isinstance(manifest["revision"], str)
             and REVISION.fullmatch(manifest["revision"]) is not None,
             "Checkpoint revision must be pinned")
    _require(manifest["code_license"] == CODE_LICENSE
             and manifest["weights_license"] == WEIGHTS_LICENSE,
             "Unexpected code/weights license")
    _require(type(manifest["files"]) is dict and set(manifest["files"]) == set(CHECKPOINT_FILES)
             and all(isinstance(v, str) and SHA256.fullmatch(v) is not None
                     for v in manifest["files"].values()),
             "Manifest must pin config.json and model.safetensors")
    digest = canonical_digest(manifest)
    _require(digest == expected_manifest_sha256, "Checkpoint manifest digest mismatch")

    root_fd = _open_directory_nofollow(Path(checkpoint_dir))
    try:
        root_stat = os.fstat(root_fd)
        _require(stat.S_ISDIR(root_stat.st_mode) and root_stat.st_uid == os.getuid()
                 and not root_stat.st_mode & 0o077,
                 "Checkpoint directory must be current-user-owned and private (0700 or stricter)")
        verified = {}
        for filename in CHECKPOINT_FILES:
            file_hash, size = _hash_regular_file_at(root_fd, filename)
            _require(file_hash == manifest["files"][filename],
                     "Checkpoint SHA-256 mismatch: " + filename)
            verified[filename] = {"sha256": file_hash, "size_bytes": size}
        return {"manifest_sha256": digest, "files": verified}
    finally:
        os.close(root_fd)


def admit_request(
    job: dict[str, Any], manifest: dict[str, Any], checkpoint_dir: str | Path,
    validation_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if validation_report is None:
        # Preserve the historical call shape for callers that only exercise
        # checkpoint path hardening; a real admission still requires evidence.
        _open_directory_nofollow(Path(checkpoint_dir))
        raise NeuroAdmissionError("Target validation report is required")
    validate_request(job)
    _require(type(manifest) is dict, "Checkpoint manifest must be an object")
    validate_validation_report(validation_report, job)
    _require(canonical_digest(validation_report) == job["target_validation_sha256"],
             "Target validation report digest mismatch")
    if job["commercial_use"]:
        return {
            "status": "BLOCKED",
            "reason": "WEIGHTS_NON_COMMERCIAL_LICENSE",
            "request_id": job["id"],
            "weights_license": WEIGHTS_LICENSE,
        }
    _require(manifest.get("model_revision", manifest.get("revision")) == job["model_revision"],
             "Request/manifest model revision mismatch")
    _require(manifest.get("model_size") == job["model_size"],
             "Request/manifest model size mismatch")
    verified = verify_checkpoint_bundle(
        checkpoint_dir, manifest, job["bundle_manifest_sha256"]
    )
    spec = MODALITIES[job["modality"]]
    return {
        "status": "PRECHECK_PASS_NOT_EXECUTED",
        "execution_status": "NOT_EXECUTED",
        "request_id": job["id"],
        "model_id": MODEL_SIZES[job["model_size"]]["model_id"],
        "model_size": job["model_size"],
        "encoder_parameters": MODEL_SIZES[job["model_size"]]["encoder_parameters"],
        "modality": job["modality"],
        "sample_rate_hz": spec["sample_rate_hz"],
        "window_duration_s": spec["window_duration_s"],
        "preprocessing": spec["preprocessing"],
        "channel_positions": spec["channel_positions"],
        "token_patch_seconds": spec["token_patch_seconds"],
        "window_offset_after_stimulus_seconds": spec.get("window_offset_after_stimulus_seconds", 0),
        "windows": job["num_windows"],
        "target_validation": {
            "sha256": canonical_digest(validation_report),
            "dataset_id": validation_report["dataset_id"],
            "dataset_version": validation_report["dataset_version"],
            "dataset_sha256": validation_report["dataset_sha256"],
            "split_manifest_sha256": validation_report["split_manifest_sha256"],
            "evaluation_code_sha256": validation_report["evaluation_code_sha256"],
            "split_unit_counts": {
                "train": validation_report["train_units"],
                "validation": validation_report["validation_units"],
                "test": validation_report["test_units"],
            },
            "target_population": validation_report["target_population"],
            "target_device": validation_report["target_device"],
            "target_task": validation_report["target_task"],
            "split_unit": validation_report["split_unit"],
            "metric": validation_report["metric"],
            "score": validation_report["score"],
            "acceptance_threshold": validation_report["acceptance_threshold"],
        },
        "accelerator": job["accelerator"],
        "minimum_vram_gb_operator_declared": job["min_vram_gb"],
        "privacy_scope": "local_only",
        "network_access": False,
        "remote_dispatch": False,
        "raw_data_export": False,
        "weights_license": WEIGHTS_LICENSE,
        "checkpoint_manifest_sha256": verified["manifest_sha256"],
        "checkpoint_files": verified["files"],
        "limitations": [
            "This is admission and local checkpoint integrity verification only.",
            "No neural recording was read and no model inference was executed.",
            "The checkpoint digest is an operator integrity pin, not a Meta signature.",
            "No clinical or diagnostic output is produced.",
        ],
    }




def plan_with_neuro_model(
    job: dict[str, Any],
    manifest: dict[str, Any],
    checkpoint_dir: str | Path,
    validation_report: dict[str, Any],
    nodes: list[dict[str, Any]],
    model_catalog: dict[str, Any],
    *,
    gpu_inventory: dict[str, Any] | None = None,
    gpu_request: dict[str, Any] | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    """Produce a local-only ATLAS placement proposal; never executes inference."""
    preflight = admit_request(job, manifest, checkpoint_dir, validation_report)
    if preflight["status"] != "PRECHECK_PASS_NOT_EXECUTED":
        return {
            "schema": "omega.universal_brain.atlas_plan.v1",
            "status": "BLOCKED",
            "execution_status": "NOT_EXECUTED",
            "reason": preflight.get("reason", "PREFLIGHT_BLOCKED"),
            "placement": {"node_id": None},
        }

    from .planner import plan as cpu_plan
    from .gpu_fabric import plan_with_gpu

    model_key = "universal-brain-" + job["model_size"]
    model_bytes = preflight["checkpoint_files"]["model.safetensors"]["size_bytes"]
    planned_catalog = dict(model_catalog)
    if model_key in planned_catalog:
        current = planned_catalog[model_key]
        _require(type(current) is dict and current.get("bytes") == model_bytes
                 and current.get("format") == "safetensors"
                 and current.get("role") == "brain_encoder"
                 and current.get("sha256") == preflight["checkpoint_files"]["model.safetensors"]["sha256"],
                 "Staged Universal Brain catalog entry conflicts with the verified checkpoint")
    else:
        planned_catalog[model_key] = {
            "bytes": model_bytes, "format": "safetensors",
            "role": "brain_encoder",
            "sha256": preflight["checkpoint_files"]["model.safetensors"]["sha256"],
            "lineage_verified": False,
        }

    task = {
        "id": job["id"],
        "engine": "universal-brain",
        "models": [model_key],
        "ram_mb": job["ram_mb"],
        "output_bytes": 0,
        "privacy": "local_only",
        "requires_gpu": job["accelerator"] == "cuda",
    }
    if job["accelerator"] == "cuda":
        _require(type(gpu_inventory) is dict and type(gpu_request) is dict
                 and type(now) is int and now > 0,
                 "CUDA placement requires observed GPU inventory, request and timestamp")
        _require(type(gpu_request.get("min_vram_gb")) is int
                 and gpu_request["min_vram_gb"] >= job["min_vram_gb"],
                 "GPU Fabric request is below the job's explicit VRAM floor")
        plan_result = plan_with_gpu(
            [task], nodes, planned_catalog, gpu_inventory,
            {job["id"]: gpu_request}, now,
        )
    else:
        plan_result = cpu_plan([task], nodes, planned_catalog)

    stage = plan_result["stages"][0]
    if stage["status"] != "READY":
        return {
            "schema": "omega.universal_brain.atlas_plan.v1",
            "status": "BLOCKED_GPU" if stage["status"] == "BLOCKED_GPU" else "BLOCKED",
            "execution_status": "NOT_EXECUTED",
            "reasons": list(stage.get("reasons", [])),
            "placement": {"node_id": None},
            "preflight": preflight,
        }

    return {
        "schema": "omega.universal_brain.atlas_plan.v1",
        "status": "PRECHECK_PASS_NOT_EXECUTED",
        "execution_status": "NOT_EXECUTED",
        "placement": {
            "node_id": stage["node"],
            "engine": "universal-brain",
            "model_id": preflight["model_id"],
            "privacy_scope": "local_only",
            "plan_scope": "ADVISORY_ONLY_NOT_RESERVED",
        },
        "gpu": stage.get("gpu"),
        "gpu_inventory_sha256": stage.get("gpu_inventory_sha256"),
        "preflight": preflight,
        "limitations": [
            "ATLAS placement is advisory and does not reserve resources.",
            "No Universal Brain processor or encoder was loaded.",
            "No neural recording was read and no inference was executed.",
        ],
    }


def _strict_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def _read_json(
    path: Path, *, max_bytes: int = MAX_MANIFEST_BYTES
) -> Any:
    _require(type(max_bytes) is int and 1 <= max_bytes <= MAX_VALIDATION_REPORT_BYTES,
             "Invalid JSON input size limit")
    fd = _open_regular_file_nofollow(Path(path))
    try:
        st = os.fstat(fd)
        _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1
                 and st.st_uid == os.getuid()
                 and not st.st_mode & 0o077 and st.st_size <= max_bytes,
                 "JSON input must be owner-only (0600 or stricter), current-user-owned and within the configured size limit")
        raw = bytearray()
        while len(raw) <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(fd)
        _require((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
                 == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                 "JSON input changed while reading")
        _require(len(raw) <= max_bytes, "JSON input exceeds the configured size limit")
    finally:
        os.close(fd)
    try:
        value = json.loads(
            raw,
            object_pairs_hook=_strict_pairs,
            parse_constant=lambda _x: (_ for _ in ()).throw(NeuroAdmissionError("Nonfinite JSON value")),
        )
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise NeuroAdmissionError("Malformed JSON input") from exc
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--validation-report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = admit_request(
            _read_json(args.job), _read_json(args.manifest), args.checkpoint_dir,
            _read_json(args.validation_report, max_bytes=MAX_VALIDATION_REPORT_BYTES),
        )
        print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
        return 0 if result["status"] == "PRECHECK_PASS_NOT_EXECUTED" else 2
    except (NeuroAdmissionError, OSError, TypeError, KeyError, ValueError, RecursionError) as exc:
        print("UNIVERSAL BRAIN PREFLIGHT: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
