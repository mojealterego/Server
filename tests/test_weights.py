import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from atlas.weights import (
    WeightError, approval_gate, create_training_run, inspect_weights,
    license_gate, parse_safetensors, qualify_quantization, sign_manifest,
    stage_shards, validate_split_manifest, validate_weight_manifest,
    verify_signed_manifest, parse_gguf,
)


def manifest(shard):
    base = {"schema": "omega.super_brain.weights.v1", "model_id": "sb-test",
            "architecture": "transformer", "revision": "abcdef1234567",
            "canonical_source": "local://fixture", "license_spdx": "MIT",
            "commercial_use": True, "lineage": ["fixture-source@abcdef1"],
            "tokenizer_sha256": "1" * 64, "context_limit": 4096,
            "parameter_count": 4, "tensor_layout": "row-major",
            "quantization": "NONE", "shards": [shard]}
    base["manifest_sha256"] = hashlib.sha256(json.dumps(base, sort_keys=True,
        separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return base


class WeightTests(unittest.TestCase):
    def test_gguf_header_and_tensor_table_are_parsed(self):
        raw = bytearray(b"GGUF" + struct.pack("<IQQ", 3, 1, 0))
        name = b"tensor"
        raw.extend(struct.pack("<Q", len(name)) + name)
        raw.extend(struct.pack("<I", 1))
        raw.extend(struct.pack("<Q", 2))
        raw.extend(struct.pack("<I", 0) + struct.pack("<Q", 32))
        raw.extend(b"\x00" * (32 - len(raw)) + b"\x00" * 8)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "tiny.gguf"
            path.write_bytes(raw)
            parsed = parse_gguf(path)
        self.assertEqual(parsed["version"], 3)
        self.assertEqual(parsed["tensors"][0]["shape"], [2])

    def test_safetensors_header_and_tensor_shape_are_parsed(self):
        header = {"x": {"dtype": "F32", "shape": [2], "data_offsets": [0, 8]}}
        raw = json.dumps(header, separators=(",", ":")).encode()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "tiny.safetensors"
            path.write_bytes(struct.pack("<Q", len(raw)) + raw + b"\x00" * 8)
            parsed = parse_safetensors(path)
        self.assertEqual(parsed["tensors"][0]["name"], "x")
        self.assertEqual(parsed["tensors"][0]["data_bytes"], 8)

    def test_manifest_signature_license_and_atomic_shard_stage(self):
        payload = b"shard-data-0001"
        shard = {"name": "model-00001.safetensors", "size_bytes": len(payload),
                 "sha256": hashlib.sha256(payload).hexdigest(), "alignment": 1}
        model = manifest(shard)
        envelope = sign_manifest(model, b"0123456789abcdef")
        self.assertEqual(verify_signed_manifest(envelope, b"0123456789abcdef")["model_id"], "sb-test")
        self.assertEqual(license_gate(model, commercial=True), "ALLOWED")
        with tempfile.TemporaryDirectory() as root:
            source, cache = Path(root) / "source", Path(root) / "cache"
            source.mkdir(); cache.mkdir(); (source / shard["name"]).write_bytes(payload)
            result = stage_shards(model, source, cache)
            self.assertEqual(result["status"], "STAGED")
            self.assertTrue((cache / shard["sha256"]).is_file())

    def test_split_manifest_and_training_run_are_deterministic(self):
        splits = {"train": ["a", "b"], "validation": ["c"], "test": ["d"]}
        self.assertEqual(validate_split_manifest(splits)["test"], ["d"])
        run = create_training_run("run-1", {"optimizer": "adam", "lr": 1e-4}, splits, seed=7)
        self.assertEqual(run.receipt()["seed"], 7)
        with self.assertRaises(WeightError):
            validate_split_manifest({"train": ["a"], "validation": ["a"], "test": ["b"]})

    def test_quantization_and_approval_require_explicit_evidence(self):
        result = qualify_quantization({"quality_delta": -0.01, "memory_peak_bytes": 10,
            "tokens_per_second": 3.0, "energy_joules": 2.0}, source="SIMULATED")
        self.assertEqual(result["status"], "QUALIFIED_SIM")
        model = manifest({"name": "a", "size_bytes": 1, "sha256": "2" * 64, "alignment": 1})
        with self.assertRaises(WeightError):
            approval_gate(manifest=model, evaluation={"held_out": True}, approved_by="engineer")


if __name__ == "__main__": unittest.main()
