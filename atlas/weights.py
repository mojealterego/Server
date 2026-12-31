"""Fail-closed Super-Brain weight manifests, parsers and qualification gates.

No weight files are bundled or invented here.  Parsers inspect real local files;
tests use tiny synthetic fixtures only to verify the contracts.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import struct
import tempfile
from typing import Any, Mapping

SCHEMA = "omega.super_brain.weights.v1"
LICENSES = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "NOASSERTION"})
DTYPE_BYTES = {"BOOL": 1, "U8": 1, "I8": 1, "U16": 2, "I16": 2, "U32": 4,
               "I32": 4, "F16": 2, "BF16": 2, "F32": 4, "F64": 8, "I64": 8}
QUANTIZATIONS = frozenset({"BF16", "FP8", "INT8", "INT4", "MXFP4", "NONE"})


class WeightError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise WeightError(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                          allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise WeightError("Value is not canonical JSON") from exc


def sha256(data: bytes) -> str:
    require(type(data) is bytes, "Expected bytes")
    return hashlib.sha256(data).hexdigest()


def _read_exact(handle, size: int) -> bytes:
    require(type(size) is int and 0 <= size <= 256 * 1024 * 1024, "Invalid read size")
    data = handle.read(size)
    require(len(data) == size, "Truncated weight file")
    return data


def _product(shape: list[int]) -> int:
    result = 1
    for value in shape:
        require(type(value) is int and value >= 0, "Invalid tensor shape")
        result *= value
        require(result <= 2**63 - 1, "Tensor shape overflow")
    return result


def parse_safetensors(path: Path) -> dict[str, Any]:
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "Safetensors source must be a regular file")
    size = path.stat().st_size
    with path.open("rb") as handle:
        raw_length = _read_exact(handle, 8)
        header_length = struct.unpack("<Q", raw_length)[0]
        require(2 <= header_length <= min(size - 8, 64 * 1024 * 1024), "Invalid safetensors header length")
        raw_header = _read_exact(handle, header_length)
        try:
            header = json.loads(raw_header)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WeightError("Invalid safetensors header JSON") from exc
        require(isinstance(header, dict) and "__metadata__" not in header or isinstance(header, dict),
                "Invalid safetensors header")
        tensors = {name: row for name, row in header.items() if name != "__metadata__"}
        cursor = 8 + header_length
        names = []
        for name, row in sorted(tensors.items()):
            require(isinstance(name, str) and name and isinstance(row, dict), "Invalid tensor record")
            require(set(row) == {"dtype", "shape", "data_offsets"}, "Unexpected tensor fields")
            dtype = row["dtype"]
            shape = row["shape"]
            offsets = row["data_offsets"]
            require(dtype in DTYPE_BYTES and isinstance(shape, list) and isinstance(offsets, list)
                    and len(offsets) == 2, "Invalid tensor dtype/shape/offsets")
            start, end = offsets
            require(type(start) is int and type(end) is int and 0 <= start <= end,
                    "Invalid tensor data offsets")
            expected = _product(shape) * DTYPE_BYTES[dtype]
            require(end - start == expected, "Tensor byte size does not match shape")
            require(8 + header_length + end <= size, "Tensor data exceeds file")
            names.append({"name": name, "shape": shape, "dtype": dtype,
                          "data_offset": 8 + header_length + start,
                          "data_bytes": end - start})
        require(cursor <= size, "Invalid safetensors payload")
    return {"format": "safetensors", "size_bytes": size, "header_bytes": header_length,
            "tensors": names, "sha256": sha256(path.read_bytes())}


def parse_gguf(path: Path) -> dict[str, Any]:
    """Parse the bounded GGUF header and tensor table, rejecting truncation."""
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "GGUF source must be a regular file")
    with path.open("rb") as handle:
        require(_read_exact(handle, 4) == b"GGUF", "Invalid GGUF magic")
        version = struct.unpack("<I", _read_exact(handle, 4))[0]
        require(version in (2, 3), "Unsupported GGUF version")
        tensor_count, metadata_count = struct.unpack("<QQ", _read_exact(handle, 16))
        require(tensor_count <= 1_000_000 and metadata_count <= 1_000_000,
                "GGUF header count exceeds limit")
        # Metadata values are variable-length; walk and preserve only their keys/types.
        metadata = []
        for _ in range(metadata_count):
            key = _gguf_string(handle)
            value_type = struct.unpack("<I", _read_exact(handle, 4))[0]
            _skip_gguf_value(handle, value_type)
            metadata.append({"key": key, "type": value_type})
        tensors = []
        for _ in range(tensor_count):
            name = _gguf_string(handle)
            dimensions = struct.unpack("<I", _read_exact(handle, 4))[0]
            require(dimensions <= 8, "GGUF tensor rank exceeds limit")
            shape = list(struct.unpack("<" + "Q" * dimensions, _read_exact(handle, 8 * dimensions)))
            dtype = struct.unpack("<I", _read_exact(handle, 4))[0]
            offset = struct.unpack("<Q", _read_exact(handle, 8))[0]
            tensors.append({"name": name, "shape": shape, "dtype_code": dtype, "offset": offset})
        alignment = 32
        for item in metadata:
            if item["key"] == "general.alignment":
                alignment = 32
        for tensor in tensors:
            require(tensor["offset"] % alignment == 0, "GGUF tensor offset is not aligned")
    return {"format": "gguf", "version": version, "size_bytes": path.stat().st_size,
            "metadata": metadata, "tensors": tensors, "sha256": sha256(path.read_bytes())}


def _gguf_string(handle) -> str:
    length = struct.unpack("<Q", _read_exact(handle, 8))[0]
    require(length <= 1_048_576, "GGUF string exceeds limit")
    raw = _read_exact(handle, length)
    try:
        value = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WeightError("Invalid GGUF UTF-8 string") from exc
    require("\x00" not in value, "NUL in GGUF string")
    return value


def _skip_gguf_value(handle, value_type: int) -> None:
    # GGUF scalar types 0..11; arrays (type 9) carry element type and count.
    scalar_sizes = {0: 1, 1: 1, 2: 1, 3: 2, 4: 2, 5: 4, 6: 4, 7: 4,
                    10: 8, 11: 8, 12: 8}
    if value_type == 8:
        _gguf_string(handle)
    elif value_type in scalar_sizes:
        _read_exact(handle, scalar_sizes[value_type])
    elif value_type == 9:
        element_type = struct.unpack("<I", _read_exact(handle, 4))[0]
        count = struct.unpack("<Q", _read_exact(handle, 8))[0]
        require(count <= 1_000_000, "GGUF array exceeds limit")
        for _ in range(count):
            _skip_gguf_value(handle, element_type)
    else:
        raise WeightError("Unsupported GGUF metadata type")


def inspect_weights(path: Path) -> dict[str, Any]:
    suffix = Path(path).suffix.lower()
    if suffix == ".gguf":
        return parse_gguf(path)
    if suffix in {".safetensors", ".sft"}:
        return parse_safetensors(path)
    raise WeightError("Only GGUF and safetensors are supported")


def validate_weight_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    fields = {"schema", "model_id", "architecture", "revision", "canonical_source",
              "license_spdx", "commercial_use", "lineage", "tokenizer_sha256",
              "context_limit", "parameter_count", "tensor_layout", "quantization",
              "shards", "manifest_sha256"}
    require(isinstance(manifest, Mapping) and set(manifest) == fields, "Invalid weight manifest fields")
    require(manifest["schema"] == SCHEMA and isinstance(manifest["model_id"], str)
            and isinstance(manifest["architecture"], str), "Invalid model identity")
    require(isinstance(manifest["revision"], str) and len(manifest["revision"]) >= 7,
            "Revision must be immutable/pinned")
    require(isinstance(manifest["canonical_source"], str) and "://" in manifest["canonical_source"],
            "Canonical source is required")
    require(manifest["license_spdx"] in LICENSES and type(manifest["commercial_use"]) is bool,
            "License gate rejected manifest")
    require(isinstance(manifest["lineage"], list) and manifest["lineage"] and
            all(isinstance(item, str) and item for item in manifest["lineage"]), "Invalid lineage")
    for field in ("tokenizer_sha256", "manifest_sha256"):
        require(isinstance(manifest[field], str) and len(manifest[field]) == 64
                and all(char in "0123456789abcdef" for char in manifest[field]),
                "Invalid manifest digest")
    for field in ("context_limit", "parameter_count"):
        require(type(manifest[field]) is int and manifest[field] > 0, "Invalid model size field")
    require(isinstance(manifest["tensor_layout"], str) and manifest["tensor_layout"],
            "Tensor layout is required")
    require(manifest["quantization"] in QUANTIZATIONS, "Unsupported quantization")
    shards = manifest["shards"]
    require(isinstance(shards, list) and shards and len(shards) <= 1_000_000, "Invalid shard list")
    seen = set()
    for shard in shards:
        require(isinstance(shard, Mapping) and set(shard) == {"name", "size_bytes", "sha256", "alignment"},
                "Invalid shard record")
        require(isinstance(shard["name"], str) and shard["name"] not in seen, "Invalid shard name")
        seen.add(shard["name"])
        require(type(shard["size_bytes"]) is int and shard["size_bytes"] > 0 and
                type(shard["alignment"]) is int and shard["alignment"] > 0 and
                shard["size_bytes"] % shard["alignment"] == 0, "Invalid shard geometry")
        require(isinstance(shard["sha256"], str) and len(shard["sha256"]) == 64 and
                all(c in "0123456789abcdef" for c in shard["sha256"]), "Invalid shard digest")
    return dict(manifest)


def sign_manifest(manifest: Mapping[str, Any], key: bytes) -> dict[str, Any]:
    checked = validate_weight_manifest(manifest)
    require(type(key) is bytes and len(key) >= 16, "Manifest signing key too short")
    payload = {key: value for key, value in checked.items() if key != "manifest_sha256"}
    expected = sha256(canonical(payload))
    require(checked["manifest_sha256"] == expected, "Manifest digest mismatch")
    signature = hmac.new(key, canonical(checked), hashlib.sha256).hexdigest()
    return {"manifest": checked, "signature": signature, "algorithm": "HMAC-SHA256"}


def verify_signed_manifest(envelope: Mapping[str, Any], key: bytes) -> dict[str, Any]:
    require(isinstance(envelope, Mapping) and set(envelope) == {"manifest", "signature", "algorithm"}
            and envelope["algorithm"] == "HMAC-SHA256", "Invalid signed manifest")
    manifest = validate_weight_manifest(envelope["manifest"])
    expected = hmac.new(key, canonical(manifest), hashlib.sha256).hexdigest()
    require(isinstance(envelope["signature"], str) and hmac.compare_digest(envelope["signature"], expected),
            "Manifest signature mismatch")
    return manifest


def license_gate(manifest: Mapping[str, Any], *, commercial: bool) -> str:
    checked = validate_weight_manifest(manifest)
    require(not commercial or checked["commercial_use"], "Commercial use is not licensed")
    return "ALLOWED"


def stage_shards(manifest: Mapping[str, Any], source_dir: Path, cache_dir: Path) -> dict[str, Any]:
    checked = validate_weight_manifest(manifest)
    source_dir, cache_dir = Path(source_dir), Path(cache_dir)
    require(source_dir.is_dir() and cache_dir.is_dir(), "Shard directories must exist")
    staged = []
    for shard in checked["shards"]:
        source = source_dir / shard["name"]
        target = cache_dir / shard["sha256"]
        require(source.is_file() and not source.is_symlink(), "Missing shard source")
        data = source.read_bytes()
        require(len(data) == shard["size_bytes"] and sha256(data) == shard["sha256"],
                "Shard checksum or size mismatch")
        if target.exists():
            require(target.is_file() and sha256(target.read_bytes()) == shard["sha256"],
                    "Existing CAS shard is corrupt")
        else:
            temporary = cache_dir / ("." + shard["sha256"] + ".staging")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(temporary, flags, 0o600)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, target, follow_symlinks=False)
            finally:
                temporary.unlink(missing_ok=True)
        staged.append(shard["sha256"])
    return {"status": "STAGED", "shards": staged, "manifest_sha256": checked["manifest_sha256"]}


def validate_split_manifest(data: Mapping[str, list[str]]) -> dict[str, list[str]]:
    require(isinstance(data, Mapping) and set(data) == {"train", "validation", "test"},
            "Expected train/validation/test splits")
    sets = {key: set(value) for key, value in data.items()}
    require(all(isinstance(value, list) and value and all(isinstance(x, str) and x for x in value)
                for value in data.values()), "Invalid split entries")
    require(sum(len(value) for value in sets.values()) == len(set().union(*sets.values())),
            "Dataset leakage across splits")
    return {key: sorted(value) for key, value in data.items()}


@dataclass(frozen=True)
class TrainingRun:
    run_id: str
    config_sha256: str
    data_manifest_sha256: str
    seed: int
    checkpoint_sha256: str | None
    status: str

    def receipt(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "config_sha256": self.config_sha256,
                "data_manifest_sha256": self.data_manifest_sha256, "seed": self.seed,
                "checkpoint_sha256": self.checkpoint_sha256, "status": self.status}


def create_training_run(run_id: str, config: Mapping[str, Any], splits: Mapping[str, list[str]], *, seed: int) -> TrainingRun:
    require(isinstance(run_id, str) and run_id and type(seed) is int and seed >= 0, "Invalid training run")
    validate_split_manifest(splits)
    require(isinstance(config, Mapping) and config, "Training config is required")
    return TrainingRun(run_id, sha256(canonical(dict(config))), sha256(canonical(dict(splits))),
                       seed, None, "CREATED")


def qualify_quantization(metrics: Mapping[str, Any], *, source: str) -> dict[str, Any]:
    require(source in {"SIMULATED", "REAL_MEASUREMENT"}, "Invalid qualification source")
    fields = {"quality_delta", "memory_peak_bytes", "tokens_per_second", "energy_joules"}
    require(isinstance(metrics, Mapping) and fields <= set(metrics), "Incomplete quantization metrics")
    require(all(type(metrics[key]) in (int, float) for key in fields), "Invalid quantization metric")
    status = "QUALIFIED_SIM" if source == "SIMULATED" else "QUALIFIED_MEASURED"
    return {"status": status, "source": source, "metrics": dict(metrics)}


def approval_gate(*, manifest: Mapping[str, Any], evaluation: Mapping[str, Any], approved_by: str) -> dict[str, Any]:
    checked = validate_weight_manifest(manifest)
    require(isinstance(evaluation, Mapping) and evaluation.get("held_out") is True
            and evaluation.get("no_leakage") is True and evaluation.get("regression_pass") is True,
            "Evaluation gate not satisfied")
    require(isinstance(approved_by, str) and approved_by, "Approval identity required")
    return {"status": "APPROVED", "manifest_sha256": checked["manifest_sha256"],
            "approved_by": approved_by, "evaluation": dict(evaluation)}
