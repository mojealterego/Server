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
        code, output, _ = self.invoke([
            "--vault", str(self.vault), "--remote", "crypt1:omega-cas",
            "push", self.sha, "--allow-export", "--receipt", str(self.receipt),
            "--signing-key", str(self.key),
        ])
        self.assertEqual(code, 0)
        push.assert_called_once()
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
