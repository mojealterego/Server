import hashlib
import unittest

from atlas.super_brain_runtime import (
    KVCache, ResourceLease, RuntimeErrorContract, RuntimeSession,
    fault_matrix, parallel_plan, route_request, runtime_benchmark,
    sandbox_tool_call, stream_tokens,
)


PIN = hashlib.sha256(b"model").hexdigest()


class RuntimeTests(unittest.TestCase):
    def session(self):
        return RuntimeSession(model_pin=PIN, signer_key=b"0123456789abcdef",
                              lease=ResourceLease("lease-1", PIN, {"ram": 100}, 999999999999))

    def test_lifecycle_and_signed_checkpoint_restore(self):
        runtime = self.session()
        self.assertEqual(runtime.load(PIN), "LOADED")
        self.assertEqual(runtime.warmup(probe_ok=True), "WARMED")
        self.assertEqual(runtime.serve(), "SERVING")
        checkpoint = runtime.checkpoint()
        runtime.drain(); runtime.unload()
        self.assertEqual(runtime.restore(checkpoint, now_ns=1), "SERVING")
        checkpoint["state"] = "UNLOADED"
        with self.assertRaises(RuntimeErrorContract): runtime.restore(checkpoint, now_ns=1)

    def test_kv_cache_is_tenant_isolated_and_bounded(self):
        cache = KVCache(max_bytes=8, page_bytes=4)
        cache.put("a", "p", b"1234")
        self.assertIsNone(cache.get("b", "p"))
        self.assertEqual(cache.get("a", "p"), b"1234")
        cache.put("a", "q", b"5678")
        self.assertEqual(cache.status()["bytes"], 8)
        cache.put("a", "r", b"9")
        self.assertEqual(cache.status()["bytes"], 5)

    def test_parallel_plan_and_privacy_routing(self):
        nodes = [{"id": "gpu", "ready": True, "models": [PIN]},
                 {"id": "cpu", "ready": True, "models": [PIN]}]
        plan = parallel_plan(PIN, nodes, strategy="tensor", tensor_count=1,
                             communication_budget_bytes=10)
        self.assertEqual(plan["nodes"], ["cpu", "gpu"])
        selected = route_request({"privacy": "local_only", "model_pin": PIN},
            [{"id": "remote", "state": "READY", "models": [PIN], "locality": "remote", "trust": "trusted"},
             {"id": "local", "state": "READY", "models": [PIN], "locality": "local", "trust": "local"}])
        self.assertEqual(selected["provider"], "local")

    def test_stream_cancel_backpressure_and_sandbox(self):
        self.assertEqual(stream_tokens("a b c", token_budget=3, cancel=lambda: True), [])
        self.assertEqual(stream_tokens("a b c", token_budget=2), ["a", "b"])
        self.assertEqual(sandbox_tool_call("image", {"x": 1}, {"image"})["status"], "ADMITTED")
        with self.assertRaises(RuntimeErrorContract): sandbox_tool_call("shell", {}, {"shell"})

    def test_fault_matrix_and_benchmark_are_explicitly_simulated(self):
        self.assertEqual(len(fault_matrix()), 8)
        self.assertEqual(runtime_benchmark([1, 2, 3])["source"], "SIMULATED")


if __name__ == "__main__": unittest.main()
