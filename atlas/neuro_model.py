"""Offline, research-only admission for Meta FAIR Universal Brain Model.

This module verifies a pinned local checkpoint bundle and a narrow job contract.
It never downloads weights, parses neural recordings, runs inference, or exports data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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
MAX_CHECKPOINT_FILE_BYTES = 16 * 1024**3
CHUNK_BYTES = 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\\Z", re.ASCII)
SHA256 = re.compile(r"[a-f0-9]{64}\\Z", re.ASCII)
REVISION = re.compile(r"[a-f0-9]{40}\\Z", re.ASCII)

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
        "preprocessing": "0.1-75 Hz band-pass; 50/60 Hz notch; robust channel scaling clipped at +/-20",
    },
    "meg": {
        "sample_rate_hz": 200, "window_duration_s": 8,
        "preprocessing": "0.1-75 Hz band-pass; 50/60 Hz notch; robust channel scaling clipped at +/-20",
    },
    "ieeg": {
        "sample_rate_hz": 500, "window_duration_s": 8,
        "preprocessing": "0.1-200 Hz band-pass; 50/60 Hz notch; robust channel scaling clipped at +/-20",
    },
    "fmri": {
        "sample_rate_hz": 1, "window_duration_s": 16,
        "preprocessing": "detrended fsLR 91k grayordinates; z-scored per run/grayordinate",
    },
    "fnirs": {
        "sample_rate_hz": 5, "window_duration_s": 16,
        "preprocessing": "0.01-0.5 Hz band-pass; robust scaling clipped at +/-5; HbO/HbR channel pairs",
    },
}

JOB_FIELDS = {
    "schema", "id", "modality", "model_size", "sample_rate_hz",
    "window_duration_s", "model_revision", "bundle_manifest_sha256",
    "purpose", "privacy_scope", "accelerator", "ram_mb", "min_vram_gb",
    "num_windows", "license_accepted", "commercial_use", "network_access",
    "remote_dispatch", "raw_data_export", "diagnostic_output",
    "clinical_monitoring", "individual_decision", "sensitive_inference",
    "target_validation_complete", "target_validation_sha256",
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
                  "clinical_monitoring", "individual_decision", "sensitive_inference",
                  "target_validation_complete"):
        _require(type(job[field]) is bool, "Invalid policy flag: " + field)
    _require(job["target_validation_complete"],
             "Target population/device/task validation is mandatory before admission")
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


def _reject_symlink_components(path: Path) -> None:
    _require(path.is_absolute() and all(part not in (".", "..") for part in path.parts[1:]),
             "Checkpoint path must be absolute and cannot contain dot segments")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except OSError as exc:
            raise NeuroAdmissionError("Checkpoint path component is unavailable") from exc
        _require(not stat.S_ISLNK(mode), "Symlink path components are refused")


def _hash_regular_file(path: Path) -> tuple[str, int]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise NeuroAdmissionError("Checkpoint file cannot be opened safely") from exc
    try:
        before = os.fstat(fd)
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
                 "Checkpoint file must be a regular, single-link file")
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

    root = Path(checkpoint_dir)
    _reject_symlink_components(root)
    try:
        root_stat = root.stat()
    except OSError as exc:
        raise NeuroAdmissionError("Checkpoint directory unavailable") from exc
    _require(stat.S_ISDIR(root_stat.st_mode) and not root_stat.st_mode & 0o077,
             "Checkpoint directory must be private (mode 0700 or stricter)")
    verified = {}
    for filename in CHECKPOINT_FILES:
        file_hash, size = _hash_regular_file(root / filename)
        _require(file_hash == manifest["files"][filename],
                 "Checkpoint SHA-256 mismatch: " + filename)
        verified[filename] = {"sha256": file_hash, "size_bytes": size}
    return {"manifest_sha256": digest, "files": verified}


def admit_request(
    job: dict[str, Any], manifest: dict[str, Any], checkpoint_dir: str | Path
) -> dict[str, Any]:
    validate_request(job)
    _require(type(manifest) is dict, "Checkpoint manifest must be an object")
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
        "windows": job["num_windows"],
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


def _strict_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def _read_json(path: Path) -> dict[str, Any]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise NeuroAdmissionError("JSON input cannot be opened safely") from exc
    try:
        st = os.fstat(fd)
        _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1
                 and not st.st_mode & 0o022 and st.st_size <= MAX_MANIFEST_BYTES,
                 "JSON input must be a private regular file <= 64 KiB")
        raw = bytearray()
        while len(raw) <= MAX_MANIFEST_BYTES:
            chunk = os.read(fd, min(8192, MAX_MANIFEST_BYTES + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(fd)
        _require((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
                 == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                 "JSON input changed while reading")
        _require(len(raw) <= MAX_MANIFEST_BYTES, "JSON input too large")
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
    _require(type(value) is dict, "JSON input must be an object")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = admit_request(
            _read_json(args.job), _read_json(args.manifest), args.checkpoint_dir
        )
        print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
        return 0 if result["status"] == "PRECHECK_PASS_NOT_EXECUTED" else 2
    except (NeuroAdmissionError, OSError, TypeError, KeyError, ValueError, RecursionError) as exc:
        print("UNIVERSAL BRAIN PREFLIGHT: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
