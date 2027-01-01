from __future__ import annotations

import hashlib
import sys
import unittest

from atlas.owned_runtime import ContainerSpec, MobileProfile, OmegaMobileHIL, OmegaOwnedRuntime, OwnedRuntimeError


class OwnedRuntimeTests(unittest.TestCase):
    def test_offline_runtime_executes_without_shell(self):
        spec = ContainerSpec("probe", (sys.executable, "-c", "print('ok')"), "a" * 64)
        result = OmegaOwnedRuntime().run(spec)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["evidence"], "EMULATED")
        self.assertIn("ok", result["output"])

    def test_shell_entrypoint_and_external_network_are_rejected(self):
        with self.assertRaises(OwnedRuntimeError):
            ContainerSpec("bad", ("sh", "-c", "echo bad"), "a" * 64).validate()
        with self.assertRaises(OwnedRuntimeError):
            ContainerSpec("bad", (sys.executable, "-c", "pass"), "a" * 64, network="PUBLIC").validate()

    def test_timeout_and_output_bound_are_deterministic(self):
        timeout = ContainerSpec("slow", (sys.executable, "-c", "import time; time.sleep(1)"), "a" * 64, timeout_s=0.1)
        self.assertEqual(OmegaOwnedRuntime().run(timeout)["status"], "TIMEOUT")
        loud = ContainerSpec("loud", (sys.executable, "-c", "print('x' * 100)"), "a" * 64, output_limit=10)
        self.assertTrue(OmegaOwnedRuntime().run(loud)["output_truncated"])


class MobileHILTests(unittest.TestCase):
    def setUp(self):
        self.hil = OmegaMobileHIL(MobileProfile("sim-s24", 35, "arm64-v8a", frozenset({"repo:read"})))
        self.artifact = b"apk-fixture"
        self.sha = hashlib.sha256(self.artifact).hexdigest()

    def test_lifecycle_and_scoped_action(self):
        self.hil.install(self.artifact, self.sha); self.hil.boot(); self.hil.grant("repo:read")
        self.assertEqual(self.hil.run("read-metadata", "repo:read")["status"], "PASS")
        report = self.hil.report()
        self.assertEqual(report["status"], "PASS-SIM")
        self.assertEqual(report["physical_hil"], "NOT_RUN")

    def test_wrong_artifact_and_scope_fail_closed(self):
        with self.assertRaises(OwnedRuntimeError): self.hil.install(self.artifact, "0" * 64)
        self.hil.install(self.artifact, self.sha); self.hil.boot()
        with self.assertRaises(OwnedRuntimeError): self.hil.grant("repo:write")

    def test_global_stop_blocks_future_work(self):
        self.hil.install(self.artifact, self.sha); self.hil.boot(); self.hil.stop()
        self.assertEqual(self.hil.run("dangerous", None)["status"], "BLOCKED")
        self.assertEqual(self.hil.report()["state"], "STOPPED")

