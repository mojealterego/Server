import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import replicactl


class ReplicationGcCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.receipts = [self.root / "one.json", self.root / "two.json"]
        self.public_key = "pinned-ed25519-key"
        self.plan = {
            "schema": "omega.atlas.replication-gc-plan.v1",
            "status": "PLAN_ONLY",
            "delete_performed": False,
            "apply_supported": False,
            "replicas": [],
        }

    def invoke(self, args):
        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = replicactl.main(args)
        return code, output.getvalue(), errors.getvalue()

    def test_gc_plan_verifies_every_receipt_and_never_opens_local_vault(self):
        with mock.patch.object(
            replicactl, "Replica",
            side_effect=lambda root, **kwargs: type("ReplicaRef", (), {"root": root})(),
        ), mock.patch.object(
            replicactl, "verify_receipt",
            side_effect=[{"artifact_sha256": "a" * 64}, {"artifact_sha256": "b" * 64}],
        ) as verify, mock.patch.object(
            replicactl, "plan_gc", return_value=self.plan,
        ) as planner, mock.patch.object(
            replicactl, "ArtifactStore",
        ) as store:
            code, output, _ = self.invoke([
                "--remote", "crypt1:omega-cas",
                "--remote", "crypt2:omega-cas",
                "gc-plan",
                "--receipt", str(self.receipts[0]),
                "--receipt", str(self.receipts[1]),
                "--public-key", self.public_key,
                "--complete-retention-set",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(verify.call_count, 2)
        verify.assert_has_calls([
            mock.call(self.receipts[0], self.public_key),
            mock.call(self.receipts[1], self.public_key),
        ])
        self.assertTrue(planner.called)
        self.assertIsNone(planner.call_args.kwargs["retention_set_complete"] if "retention_set_complete" not in planner.call_args.kwargs else planner.call_args.kwargs["retention_set_complete"] is False)
        self.assertEqual(planner.call_args.kwargs["retention_set_complete"], True)
        store.assert_not_called()
        self.assertIn('"delete_performed": false', output)

    def test_gc_plan_requires_explicit_complete_retention_set(self):
        with self.assertRaises(SystemExit):
            replicactl.main([
                "--remote", "crypt1:omega-cas",
                "gc-plan",
                "--receipt", str(self.receipts[0]),
                "--public-key", self.public_key,
            ])

    def test_gc_plan_has_no_apply_or_delete_option(self):
        for command in ("--apply", "--delete", "--force"):
            with self.subTest(command=command), self.assertRaises(SystemExit):
                replicactl.main([
                    "--remote", "crypt1:omega-cas",
                    "gc-plan",
                    "--receipt", str(self.receipts[0]),
                    "--public-key", self.public_key,
                    "--complete-retention-set",
                    command,
                ])

    def test_gc_plan_needs_at_least_one_remote_and_signed_receipt(self):
        with self.assertRaises(SystemExit):
            replicactl.main([
                "gc-plan",
                "--receipt", str(self.receipts[0]),
                "--public-key", self.public_key,
                "--complete-retention-set",
            ])


if __name__ == "__main__":
    unittest.main()
