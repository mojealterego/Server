import hashlib
import tempfile
import unittest
from pathlib import Path

from atlas.model_mesh import (
    CONTRACT_SCHEMA, MANIFEST_SCHEMA, ModelMeshError, LlamaCppAdapter,
    OllamaAdapter, OpenAICompatibleAdapter, deterministic_transport,
    default_contract, default_manifest, stage_cache, validate_adapter_contract,
    validate_model_manifest, adapter_inventory, exponential_backoff,
    redact_auth_headers, validate_remote_endpoint,
)


def contract(provider="llama.cpp", locality="local"):
    return default_contract(provider, "model-q4", provider + ".v1", locality=locality,
                            cost_class="FREE_LOCAL" if locality == "local" else "UNKNOWN")


class ModelMeshTests(unittest.TestCase):
    def test_contract_and_manifest_are_versioned_and_fail_closed(self):
        self.assertEqual(validate_adapter_contract(contract())["schema"], CONTRACT_SCHEMA)
        self.assertEqual(validate_model_manifest(default_manifest("model-q4"))["schema"], MANIFEST_SCHEMA)
        bad = contract(); bad["capabilities"] = []
        with self.assertRaises(ModelMeshError): validate_adapter_contract(bad)

    def test_two_local_adapters_run_deterministically_with_idempotency(self):
        key = hashlib.sha256(b"request-1").hexdigest()
        for cls, provider in ((LlamaCppAdapter, "llama.cpp"), (OllamaAdapter, "ollama")):
            adapter = cls(contract(provider), default_manifest("model-q4"), deterministic_transport(provider))
            self.assertEqual(adapter.probe().state, "READY")
            first = adapter.generate("hello", idempotency_key=key)
            self.assertEqual(first, adapter.generate("different", idempotency_key=key))
            self.assertTrue(adapter.cancel(key))
        llama = LlamaCppAdapter(contract(), default_manifest("model-q4"),
                                deterministic_transport("llama.cpp"))
        self.assertEqual(llama.stream("hello world", idempotency_key=key),
                         ["[llama.cpp]", "hello", "world"])

        ollama = OllamaAdapter(contract("ollama"), default_manifest("model-q4"),
                               deterministic_transport("ollama"))
        self.assertEqual(ollama.inventory()["queue"], {"running": 0, "pending": 0})

    def test_remote_requires_explicit_opt_in(self):
        with self.assertRaises(ModelMeshError):
            OpenAICompatibleAdapter(contract("openai-compatible", "remote"),
                                    default_manifest("remote-model"),
                                    deterministic_transport("remote"))
        adapter = OpenAICompatibleAdapter(
            contract("openai-compatible", "remote"), default_manifest("remote-model"),
            deterministic_transport("remote"), remote_consent=True,
            allowlist=("api.example.test",), endpoint="https://api.example.test/v1",
        )
        self.assertEqual(adapter.probe().state, "READY")

    def test_transformers_offline_and_onnx_diagnostics(self):
        with self.assertRaises(ModelMeshError):
            from atlas.model_mesh import TransformersAdapter
            TransformersAdapter(contract("transformers-hf"), default_manifest("model-q4"),
                                deterministic_transport("transformers"), offline=False)
        from atlas.model_mesh import OnnxRuntimeAdapter
        adapter = OnnxRuntimeAdapter(contract("onnxruntime", "local"),
                                     default_manifest("model-q4", fmt="onnx"),
                                     deterministic_transport("onnxruntime"))
        self.assertEqual(adapter.diagnostics()["unsupported"], [])

    def test_timeout_transitions_health_offline(self):
        adapter = LlamaCppAdapter(contract(), default_manifest("model-q4"),
                                  deterministic_transport("llama.cpp", fail_health=True))
        self.assertEqual(adapter.probe().state, "OFFLINE")

    def test_cache_is_content_addressed_and_atomic(self):
        payload = b"model-bytes"
        manifest = default_manifest("model-q4")
        manifest["sha256"] = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            result = stage_cache(Path(directory), manifest, payload)
            self.assertEqual(result["status"], "STAGED")
            self.assertTrue((Path(directory) / manifest["sha256"]).is_file())
            self.assertEqual(stage_cache(Path(directory), manifest, payload)["status"], "ALREADY_PRESENT")

    def test_remote_policy_retry_backoff_and_credential_redaction(self):
        self.assertEqual(validate_remote_endpoint("https://api.example.test/v1",
                                                  ("api.example.test",)),
                         "https://api.example.test/v1")
        with self.assertRaises(ModelMeshError):
            validate_remote_endpoint("https://evil.example.test", ("api.example.test",))
        with self.assertRaises(ModelMeshError):
            validate_remote_endpoint("http://api.example.test", ("api.example.test",))
        self.assertEqual(exponential_backoff(3), 0.8)
        self.assertEqual(redact_auth_headers({"Authorization": "secret", "x": "ok"}),
                         {"Authorization": "<redacted>", "x": "ok"})

    def test_adapter_inventory_does_not_claim_hardware(self):
        inventory = adapter_inventory()
        self.assertEqual(inventory["llama.cpp"], "SIMULATED_LOCAL_QUALIFIED")
        self.assertEqual(inventory["mlx"], "NOT_IMPLEMENTED")


if __name__ == "__main__":
    unittest.main()
