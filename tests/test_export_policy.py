import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from atlas.export_policy import (
    ExportPolicyError,
    SCHEMA,
    authorize_export,
)
from atlas.phaselease import LeaseStore, LeaseError
from atlas.phaseshift import compile_workflow


CATALOG = {
    "model": {
        "bytes": 128,
        "format": "gguf",
        "role": "llm",
        "lineage_verified": True,
    }
}
NODES = [{
    "id": "phone",
    "trust": "local",
    "capabilities": ["llama"],
    "models": ["model"],
    "ram_available_mb": 8192,
    "ram_headroom_mb": 512,
    "disk_free_bytes": 1024 * 1024,
    "thermal_c": 35.0,
    "priority": 0,
}]


class FakeLeaseStore:
    def __init__(self, privacy="any"):
        self.privacy = privacy

    def export_privacy(self, sha):
        if sha != hashlib.sha256(b"artifact").hexdigest():
            raise LeaseError("untracked")
        return {
            "artifact_sha256": sha,
            "plan_sha256": "a" * 64,
            "privacy": self.privacy,
            "task_ids": ["task"],
        }


class Replica:
    def __init__(self, root):
        self.root = root


class ExportPolicyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.sha = hashlib.sha256(b"artifact").hexdigest()
        self.remotes = [Replica("crypt1:omega-cas"), Replica("crypt2:omega-cas")]
        self.policy_path = self.root / "remote-policy.json"

    def write_policy(self, remotes=None, *, mode=0o600):
        payload = {
            "schema": SCHEMA,
            "remotes": remotes or {
                "crypt1:omega-cas": "trusted",
                "crypt2:omega-cas": "trusted",
            },
        }
        self.policy_path.write_text(json.dumps(payload), encoding="utf-8")
        self.policy_path.chmod(mode)
        return self.policy_path

    def test_any_privacy_allows_explicit_remote_export_without_remote_policy(self):
        result = authorize_export(FakeLeaseStore("any"), self.sha, self.remotes)
        self.assertEqual(result["privacy"], "any")
        self.assertEqual(result["remote_trust"], "not_required")
        self.assertEqual(result["authorized_remotes"], [r.root for r in self.remotes])

    def test_local_only_is_always_blocked(self):
        with self.assertRaisesRegex(ExportPolicyError, "local_only"):
            authorize_export(FakeLeaseStore("local_only"), self.sha, self.remotes, remote_policy=self.write_policy())

    def test_unknown_workflow_privacy_is_rejected(self):
        with self.assertRaisesRegex(ExportPolicyError, "Unknown workflow privacy"):
            authorize_export(FakeLeaseStore("unknown"), self.sha, self.remotes)

    def test_trusted_only_requires_policy(self):
        with self.assertRaisesRegex(ExportPolicyError, "requires an explicit"):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes)

    def test_trusted_only_accepts_exact_trusted_remote_roots(self):
        result = authorize_export(
            FakeLeaseStore("trusted_only"), self.sha, self.remotes,
            remote_policy=self.write_policy(),
        )
        self.assertEqual(result["remote_trust"], "trusted")

    def test_untrusted_remote_is_blocked(self):
        path = self.write_policy({"crypt1:omega-cas": "trusted", "crypt2:omega-cas": "untrusted"})
        with self.assertRaisesRegex(ExportPolicyError, "untrusted"):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=path)

    def test_policy_must_match_exact_remote_roots_no_missing_or_extra(self):
        for mapping in (
            {"crypt1:omega-cas": "trusted"},
            {
                "crypt1:omega-cas": "trusted",
                "crypt2:omega-cas": "trusted",
                "crypt3:other": "trusted",
            },
        ):
            with self.subTest(mapping=mapping):
                path = self.write_policy(mapping)
                with self.assertRaisesRegex(ExportPolicyError, "exactly match"):
                    authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=path)

    def test_duplicate_remote_root_is_blocked(self):
        with self.assertRaisesRegex(ExportPolicyError, "Duplicate"):
            authorize_export(
                FakeLeaseStore("any"),
                self.sha,
                [Replica("crypt1:omega-cas"), Replica("crypt1:omega-cas")],
            )

    def test_invalid_or_empty_remote_set_is_blocked(self):
        for remotes in ([], [Replica("../escape")], [Replica(None)]):
            with self.subTest(remotes=remotes), self.assertRaises(ExportPolicyError):
                authorize_export(FakeLeaseStore("any"), self.sha, remotes)

    def test_remote_policy_duplicate_json_fields_are_rejected(self):
        self.policy_path.write_text(
            '{"schema":"' + SCHEMA + '","schema":"' + SCHEMA +
            '","remotes":{"crypt1:omega-cas":"trusted","crypt2:omega-cas":"trusted"}}',
            encoding="utf-8",
        )
        self.policy_path.chmod(0o600)
        with self.assertRaisesRegex(ExportPolicyError, "Duplicate JSON"):
            authorize_export(
                FakeLeaseStore("trusted_only"), self.sha, self.remotes,
                remote_policy=self.policy_path,
            )

    def test_remote_policy_symlink_hardlink_and_unsafe_permissions_are_rejected(self):
        self.write_policy()
        link = self.root / "policy-link.json"
        link.symlink_to(self.policy_path)
        with self.assertRaises(ExportPolicyError):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=link)
        hardlink = self.root / "policy-hardlink.json"
        os.link(self.policy_path, hardlink)
        with self.assertRaises(ExportPolicyError):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=hardlink)
        hardlink.unlink()
        self.policy_path.chmod(0o644)
        with self.assertRaises(ExportPolicyError):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=self.policy_path)

    def test_remote_policy_oversize_invalid_schema_or_trust_is_rejected(self):
        self.policy_path.write_bytes(b"x" * (64 * 1024 + 1))
        self.policy_path.chmod(0o600)
        with self.assertRaises(ExportPolicyError):
            authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=self.policy_path)
        for payload in (
            {"schema": "wrong", "remotes": {"crypt1:omega-cas": "trusted", "crypt2:omega-cas": "trusted"}},
            {"schema": SCHEMA, "remotes": {"crypt1:omega-cas": "local", "crypt2:omega-cas": "trusted"}},
            {"schema": SCHEMA, "remotes": []},
        ):
            with self.subTest(payload=payload):
                self.write_policy(payload.get("remotes") if isinstance(payload.get("remotes"), dict) else {})
                self.policy_path.write_text(json.dumps(payload), encoding="utf-8")
                self.policy_path.chmod(0o600)
                with self.assertRaises(ExportPolicyError):
                    authorize_export(FakeLeaseStore("trusted_only"), self.sha, self.remotes, remote_policy=self.policy_path)

    def _workflow(self, jobs):
        document = compile_workflow(jobs, NODES, CATALOG, horizon=4)
        self.assertTrue(document["admitted"])
        return document

    def _job(self, privacy, task_id="task", dependencies=None):
        value = {
            "id": task_id,
            "engine": "llama",
            "models": ["model"],
            "ram_mb": 100,
            "duration_slots": 1,
            "privacy": privacy,
            "output_bytes": 1024,
        }
        if dependencies is not None:
            value["depends_on"] = dependencies
        return value

    def test_lease_store_retrieves_privacy_only_for_completed_artifact(self):
        jobs = [self._job("trusted_only")]
        document = self._workflow(jobs)
        output = self.root / "result.bin"
        output.write_bytes(b"artifact")
        database = self.root / "leases.sqlite"
        with LeaseStore(database, document, jobs, NODES, CATALOG) as leases:
            claim = leases.claim("task", "phone", now=100, ttl=20)
            with self.assertRaisesRegex(LeaseError, "no completed"):
                leases.export_privacy(self.sha)
            leases.complete("task", "phone", claim["token"], claim["epoch"], output, now=101)
            result = leases.export_privacy(self.sha)
        self.assertEqual(result["privacy"], "trusted_only")
        self.assertEqual(result["task_ids"], ["task"])

    def test_lease_store_denies_untracked_and_invalid_digests(self):
        jobs = [self._job("any")]
        document = self._workflow(jobs)
        with LeaseStore(self.root / "leases.sqlite", document, jobs, NODES, CATALOG) as leases:
            with self.assertRaises(LeaseError):
                leases.export_privacy("0" * 64)
            for invalid in ("", "A" * 64, None, True):
                with self.subTest(invalid=invalid), self.assertRaises(LeaseError):
                    leases.export_privacy(invalid)

    def test_lease_store_applies_strictest_privacy_to_shared_artifact(self):
        jobs = [self._job("any", "public"), self._job("local_only", "private")]
        document = self._workflow(jobs)
        output = self.root / "shared.bin"
        output.write_bytes(b"artifact")
        database = self.root / "leases.sqlite"
        with LeaseStore(database, document, jobs, NODES, CATALOG) as leases:
            for task_id, now in (("public", 100), ("private", 102)):
                claim = leases.claim(task_id, "phone", now=now, ttl=20)
                leases.complete(task_id, "phone", claim["token"], claim["epoch"], output, now=now + 1)
            result = leases.export_privacy(self.sha)
        self.assertEqual(result["privacy"], "local_only")
        self.assertEqual(result["task_ids"], ["private", "public"])

    def test_lease_store_rejects_artifact_provenance_from_another_workflow(self):
        jobs = [self._job("any")]
        document = self._workflow(jobs)
        output = self.root / "result.bin"
        output.write_bytes(b"artifact")
        database = self.root / "leases.sqlite"
        with LeaseStore(database, document, jobs, NODES, CATALOG) as leases:
            claim = leases.claim("task", "phone", now=100, ttl=20)
            leases.complete("task", "phone", claim["token"], claim["epoch"], output, now=101)
            leases.conn.execute(
                """INSERT INTO leases
                   (plan_hash,task_id,node_id,epoch,token_hash,expires_at,state,output_sha256)
                   VALUES (?,?,?,?,?,?,?,?)""",
                ("b" * 64, "foreign", "phone", 1, "x" * 64, 200, "COMPLETED", self.sha),
            )
            with self.assertRaisesRegex(LeaseError, "another workflow"):
                leases.export_privacy(self.sha)

    def test_lease_store_rejects_retired_workflow(self):
        jobs = [self._job("any")]
        document = self._workflow(jobs)
        output = self.root / "result.bin"
        output.write_bytes(b"artifact")
        database = self.root / "leases.sqlite"
        with LeaseStore(database, document, jobs, NODES, CATALOG) as leases:
            claim = leases.claim("task", "phone", now=100, ttl=20)
            leases.complete("task", "phone", claim["token"], claim["epoch"], output, now=101)
            leases.conn.execute(
                "INSERT INTO retired_plans(plan_hash,successor_hash,payload) VALUES(?,?,?)",
                (leases.plan_hash, "c" * 64, "{}"),
            )
            with self.assertRaisesRegex(LeaseError, "Retired workflow"):
                leases.export_privacy(self.sha)


if __name__ == "__main__":
    unittest.main()
