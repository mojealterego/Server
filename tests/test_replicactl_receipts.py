import contextlib
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import replicactl


class ReplicactlReceiptCLITests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.vault = self.root / "vault"
        self.key = self.root / "signer.pem"
        self.receipt = self.root / "receipt.json"
        self.workflow_paths = [self.root / name for name in ("tasks.json", "nodes.json", "catalog.json", "plan.json", "leases.sqlite")]
        self.remote_policy = self.root / "remote-policy.json"
        self.sha = hashlib.sha256(b"artifact").hexdigest()
        self.manifest_sha = hashlib.sha256(b"manifest").hexdigest()
        self.public_key = "MCowBQYDK2VwAyEA" + ("A" * 40)
        self.push_result = {
            "sha256": self.sha,
            "manifest_sha256": self.manifest_sha,
            "size_bytes": 8,
            "replicas": [],
        }

    def invoke(self, args):
        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = replicactl.main(args)
        return code, output.getvalue(), errors.getvalue()

    def workflow_args(self):
        names = ("--workflow-tasks", "--workflow-nodes", "--workflow-catalog", "--workflow-plan", "--workflow-db")
        return [item for name, path in zip(names, self.workflow_paths) for item in (name, str(path))]

    def patch_runtime(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(replicactl, "ArtifactStore"))
        stack.enter_context(mock.patch.object(replicactl, "Replica", return_value=object()))
        return stack

    def test_keygen_needs_no_vault_or_remote(self):
        with mock.patch.object(replicactl, "generate_key", return_value={
            "algorithm": "Ed25519", "public_key": self.public_key
        }) as keygen:
            code, output, _ = self.invoke(["keygen", "--key", str(self.key)])
        self.assertEqual(code, 0)
        self.assertEqual(keygen.call_args.args, (self.key,))
        self.assertIn(self.public_key, output)

    def test_push_writes_receipt_only_after_successful_push(self):
        stack = self.patch_runtime()
        push = stack.enter_context(mock.patch.object(replicactl, "push", return_value=self.push_result))
        sign = stack.enter_context(mock.patch.object(replicactl, "write_receipt"))
        admission = stack.enter_context(mock.patch.object(replicactl, "_workflow_privacy_context", return_value={
            "artifact_sha256": self.sha, "plan_sha256": "a" * 64, "privacy": "any",
            "task_ids": ["task"], "authorized_remotes": ["crypt1:omega-cas"],
            "remote_trust": "not_required",
        }))
        code, output, _ = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            *self.workflow_args(),
            "push", self.sha, "--allow-export", "--receipt", str(self.receipt),
            "--signing-key", str(self.key),
        ])
        self.assertEqual(code, 0)
        push.assert_called_once()
        admission.assert_called_once()
        sign.assert_called_once_with(self.receipt, self.push_result, self.key)
        self.assertIn(str(self.receipt), output)

    def test_push_refuses_unpaired_receipt_options_before_export(self):
        stack = self.patch_runtime()
        push = stack.enter_context(mock.patch.object(replicactl, "push", return_value=self.push_result))
        code, _, error = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "push", self.sha, "--allow-export", "--receipt", str(self.receipt),
        ])
        self.assertEqual(code, 1)
        self.assertIn("--receipt and --signing-key", error)
        push.assert_not_called()

    def test_push_refuses_missing_workflow_context_before_transfer(self):
        stack = self.patch_runtime()
        push = stack.enter_context(mock.patch.object(replicactl, "push", return_value=self.push_result))
        code, _, error = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "push", self.sha, "--allow-export",
        ])
        self.assertEqual(code, 1)
        self.assertIn("--workflow-tasks", error)
        push.assert_not_called()

    def test_push_privacy_denial_prevents_any_remote_transfer(self):
        stack = self.patch_runtime()
        admission = stack.enter_context(mock.patch.object(
            replicactl, "_workflow_privacy_context",
            side_effect=ValueError("local_only artifact cannot be exported"),
        ))
        push = stack.enter_context(mock.patch.object(replicactl, "push", return_value=self.push_result))
        code, _, error = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            *self.workflow_args(), "push", self.sha, "--allow-export",
        ])
        self.assertEqual(code, 1)
        self.assertIn("local_only", error)
        admission.assert_called_once()
        push.assert_not_called()

    def test_workflow_json_reader_rejects_duplicate_fields(self):
        path = self.workflow_paths[0]
        path.write_text('{"privacy":"any","privacy":"local_only"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            replicactl._read_workflow_json(path)

    def test_workflow_json_reader_rejects_symlink_and_oversize(self):
        target = self.workflow_paths[0]
        target.write_text("{}", encoding="utf-8")
        link = self.root / "workflow-link.json"
        link.symlink_to(target)
        with self.assertRaises(ValueError):
            replicactl._read_workflow_json(link)
        target.write_bytes(b"x" * (8 * 1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            replicactl._read_workflow_json(target)

    def test_repair_admits_privacy_before_remote_changes_without_local_vault(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(replicactl, "Replica", side_effect=lambda root, **kwargs: type("R", (), {"root": root})()))
        order = []
        stack.enter_context(mock.patch.object(replicactl, "_workflow_privacy_context", side_effect=lambda *a, **k: (order.append("admit") or {"privacy": "any"})))
        repair = stack.enter_context(mock.patch.object(replicactl, "repair_missing", side_effect=lambda *a, **k: (order.append("repair") or {"status": "VERIFIED"})))
        code, output, _ = self.invoke([
            "--remote", "crypt1:omega-cas", *self.workflow_args(),
            "repair", self.sha, "--manifest-sha256", self.manifest_sha, "--allow-export",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(order, ["admit", "repair"])
        self.assertEqual(repair.call_args.kwargs["expected_size"], None)
        self.assertIn('"status": "VERIFIED"', output)

    def test_repair_receipt_requires_exact_signed_remote_roots(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(replicactl, "Replica", side_effect=lambda root, **kwargs: type("R", (), {"root": root})()))
        verify = stack.enter_context(mock.patch.object(replicactl, "verify_receipt", return_value={
            "manifest_sha256": self.manifest_sha, "size_bytes": 8,
            "replicas": [{"root": "crypt1:omega-cas"}],
        }))
        admission = stack.enter_context(mock.patch.object(replicactl, "_workflow_privacy_context"))
        repair = stack.enter_context(mock.patch.object(replicactl, "repair_missing"))
        code, _, error = self.invoke([
            "--remote", "crypt1:omega-cas", "--remote", "crypt2:omega-cas",
            *self.workflow_args(), "repair", self.sha, "--receipt", str(self.receipt),
            "--public-key", self.public_key, "--allow-export",
        ])
        self.assertEqual(code, 1)
        self.assertIn("exactly match the signed receipt", error)
        verify.assert_called_once()
        admission.assert_not_called()
        repair.assert_not_called()

    def test_repair_receipt_binds_size_and_exact_targets(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(replicactl, "Replica", side_effect=lambda root, **kwargs: type("R", (), {"root": root})()))
        stack.enter_context(mock.patch.object(replicactl, "verify_receipt", return_value={
            "manifest_sha256": self.manifest_sha, "size_bytes": 8,
            "replicas": [{"root": "crypt1:omega-cas"}],
        }))
        stack.enter_context(mock.patch.object(replicactl, "_workflow_privacy_context", return_value={"privacy": "any"}))
        repair = stack.enter_context(mock.patch.object(replicactl, "repair_missing", return_value={"status": "VERIFIED"}))
        code, _, _ = self.invoke([
            "--remote", "crypt1:omega-cas", *self.workflow_args(),
            "repair", self.sha, "--receipt", str(self.receipt),
            "--public-key", self.public_key, "--allow-export",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(repair.call_args.args[1], self.manifest_sha)
        self.assertEqual(repair.call_args.kwargs["expected_size"], 8)

    def test_pull_verifies_receipt_and_passes_manifest_and_size_pins(self):
        stack = self.patch_runtime()
        verify = stack.enter_context(mock.patch.object(replicactl, "verify_receipt", return_value={
            "manifest_sha256": self.manifest_sha, "size_bytes": 8
        }))
        pull = stack.enter_context(mock.patch.object(replicactl, "pull", return_value={"status": "REPLICATED"}))
        code, _, _ = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "pull", self.sha, "--receipt", str(self.receipt), "--public-key", self.public_key,
        ])
        self.assertEqual(code, 0)
        verify.assert_called_once_with(
            self.receipt, self.public_key, expected_artifact_sha256=self.sha
        )
        self.assertEqual(pull.call_args.kwargs["expected_size"], 8)
        self.assertEqual(pull.call_args.args[2], self.manifest_sha)

    def test_pull_legacy_manifest_pin_remains_supported(self):
        stack = self.patch_runtime()
        pull = stack.enter_context(mock.patch.object(replicactl, "pull", return_value={"status": "REPLICATED"}))
        verify = stack.enter_context(mock.patch.object(replicactl, "verify_receipt"))
        code, _, _ = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "pull", self.sha, "--manifest-sha256", self.manifest_sha,
        ])
        self.assertEqual(code, 0)
        verify.assert_not_called()
        self.assertIsNone(pull.call_args.kwargs["expected_size"])

    def test_pull_invalid_receipt_arguments_fail_before_transfer(self):
        stack = self.patch_runtime()
        pull = stack.enter_context(mock.patch.object(replicactl, "pull", return_value={"status": "REPLICATED"}))
        code, _, error = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "pull", self.sha, "--receipt", str(self.receipt),
        ])
        self.assertEqual(code, 1)
        self.assertIn("requires --receipt and --public-key", error)
        pull.assert_not_called()


if __name__ == "__main__":
    unittest.main()
