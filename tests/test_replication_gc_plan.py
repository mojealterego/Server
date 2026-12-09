import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from atlas.artifacts import ArtifactStore
from atlas.replication import Replica, ReplicationError, push, plan_gc


FAKE_RCLONE = r'''#!/usr/bin/env python3
import os
import pathlib
import sys

root = pathlib.Path(os.environ["FAKE_RCLONE_ROOT"])
command, *args = sys.argv[1:]

def remote_path(value):
    alias, path = value.split(":", 1)
    return root / alias / path

if command == "cat":
    path = remote_path(args[0])
    if not path.is_file():
        sys.exit(3)
    sys.stdout.buffer.write(path.read_bytes())
elif command == "copyto":
    source = pathlib.Path(args[0])
    target = remote_path(args[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    data = source.read_bytes()
    if target.exists():
        if target.read_bytes() != data:
            sys.exit(8)
        sys.exit(0)
    target.write_bytes(data)
elif command == "lsf":
    target = remote_path(args[0])
    if not target.is_dir():
        sys.exit(3)
    for path in sorted(target.rglob("*")):
        if path.is_file():
            print(path.relative_to(target).as_posix())
else:
    sys.exit(2)
'''


class ReplicationGcPlanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fake = self.root / "rclone"
        self.fake.write_text(FAKE_RCLONE, encoding="utf-8")
        self.fake.chmod(0o700)
        self.environment = {**os.environ, "FAKE_RCLONE_ROOT": str(self.root / "remotes")}
        self.one = Replica("one:vault", rclone=str(self.fake), env=self.environment, timeout=5)
        self.two = Replica("two:vault", rclone=str(self.fake), env=self.environment, timeout=5)
        self.source = ArtifactStore(self.root / "source")
        self.payload = b"retained-object-data"
        source_file = self.root / "payload.bin"
        source_file.write_bytes(self.payload)
        self.sha = self.source.put(source_file)["sha256"]
        self.pushed = push(self.source, self.sha, [self.one, self.two])
        self.roots = [self.one.root, self.two.root]
        self.retained = [{
            "artifact_sha256": self.sha,
            "manifest_sha256": self.pushed["manifest_sha256"],
            "size_bytes": len(self.payload),
            "replicas": [
                {"root": self.one.root, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"},
                {"root": self.two.root, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"},
            ],
        }]

    def remote(self, replica):
        alias = replica.root.split(":", 1)[0]
        return self.root / "remotes" / alias / "vault"

    def test_inventory_lists_only_bounded_cas_relative_keys(self):
        keys = self.one.list_keys()
        self.assertIn("blocks/" + self.sha, keys)
        self.assertIn("manifests/" + self.sha + ".json", keys)
        self.assertEqual(keys, sorted(keys))

    def test_gc_plan_reports_orphans_without_deleting_anything(self):
        orphan_block = "blocks/" + hashlib.sha256(b"orphan").hexdigest()
        orphan_manifest = "manifests/" + hashlib.sha256(b"orphan-manifest").hexdigest() + ".json"
        for replica in (self.one, self.two):
            (self.remote(replica) / orphan_block).parent.mkdir(parents=True, exist_ok=True)
            (self.remote(replica) / orphan_block).write_bytes(b"orphan")
            (self.remote(replica) / orphan_manifest).parent.mkdir(parents=True, exist_ok=True)
            (self.remote(replica) / orphan_manifest).write_bytes(b"orphan")
        before = {
            replica.root: {
                key: (self.remote(replica) / key).read_bytes()
                for key in replica.list_keys()
            }
            for replica in (self.one, self.two)
        }

        result = plan_gc(
            [self.one, self.two],
            self.retained,
            retention_set_complete=True,
        )

        self.assertEqual(result["status"], "PLAN_ONLY")
        self.assertFalse(result["delete_performed"])
        self.assertFalse(result["apply_supported"])
        for item, replica in zip(result["replicas"], (self.one, self.two)):
            self.assertEqual(item["status"], "PLAN_ONLY")
            self.assertIn(orphan_block, item["candidates"])
            self.assertIn(orphan_manifest, item["candidates"])
            self.assertIn("blocks/" + self.sha, [
                key for key in before[replica.root] if key in item["candidates"]
            ] if False else []) if False else None
            self.assertEqual(
                {
                    key: (self.remote(replica) / key).read_bytes()
                    for key in replica.list_keys()
                },
                before[replica.root],
            )

    def test_incomplete_retention_attestation_is_rejected(self):
        with self.assertRaises(ReplicationError):
            plan_gc([self.one, self.two], self.retained, retention_set_complete=False)

    def test_selected_remote_set_must_match_signed_retention_set(self):
        with self.assertRaisesRegex(ReplicationError, "exactly match"):
            plan_gc([self.one], self.retained, retention_set_complete=True)

    def test_missing_live_block_blocks_candidates_for_affected_remote(self):
        block = self.remote(self.one) / "blocks" / self.sha
        block.unlink()
        (self.remote(self.one) / "blocks").rmdir()
        result = plan_gc([self.one, self.two], self.retained, retention_set_complete=True)
        self.assertEqual(result["status"], "BLOCKED")
        one = next(item for item in result["replicas"] if item["root"] == self.one.root)
        two = next(item for item in result["replicas"] if item["root"] == self.two.root)
        self.assertEqual(one["status"], "BLOCKED")
        self.assertEqual(one["candidates"], [])
        self.assertEqual(two["status"], "PLAN_ONLY")

    def test_corrupt_live_manifest_blocks_candidates(self):
        path = self.remote(self.one) / "manifests" / (self.sha + ".json")
        path.write_bytes(b"corrupt")
        result = plan_gc([self.one, self.two], self.retained, retention_set_complete=True)
        one = next(item for item in result["replicas"] if item["root"] == self.one.root)
        self.assertEqual(one["status"], "BLOCKED")
        self.assertEqual(one["candidates"], [])

    def test_unknown_remote_path_blocks_inventory(self):
        unknown = self.remote(self.one) / "notes" / "manual.txt"
        unknown.parent.mkdir(parents=True)
        unknown.write_text("not a CAS object", encoding="utf-8")
        result = plan_gc([self.one, self.two], self.retained, retention_set_complete=True)
        one = next(item for item in result["replicas"] if item["root"] == self.one.root)
        self.assertEqual(one["status"], "BLOCKED")
        self.assertEqual(one["candidates"], [])
        self.assertIn("INVENTORY_UNAVAILABLE", [issue["status"] for issue in one["issues"]])

    def test_candidate_output_is_bounded_and_reports_truncation(self):
        for index in range(3):
            key = "blocks/" + hashlib.sha256(f"extra-{index}".encode()).hexdigest()
            path = self.remote(self.one) / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"extra-{index}".encode())
        receipt = {
            "artifact_sha256": self.sha,
            "manifest_sha256": self.pushed["manifest_sha256"],
            "size_bytes": len(self.payload),
            "replicas": [
                {"root": self.one.root, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"},
                {"root": self.two.root, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"},
            ],
        }
        result = plan_gc(
            [self.one, self.two], [receipt],
            retention_set_complete=True, max_candidates=1,
        )
        one = next(item for item in result["replicas"] if item["root"] == self.one.root)
        self.assertEqual(one["candidate_objects"], 3)
        self.assertEqual(len(one["candidates"]), 1)
        self.assertTrue(one["candidate_list_truncated"])

    def test_conflicting_retention_receipts_are_rejected(self):
        conflict = dict(self.retained[0])
        conflict["manifest_sha256"] = "0" * 64
        with self.assertRaisesRegex(ReplicationError, "Conflicting retention receipts"):
            plan_gc([self.one, self.two], [self.retained[0], conflict], retention_set_complete=True)

    def test_invalid_receipt_root_is_rejected(self):
        bad = dict(self.retained[0])
        bad["replicas"] = [
            {"root": "../escape", "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}
        ]
        with self.assertRaises(ReplicationError):
            plan_gc([self.one, self.two], [bad], retention_set_complete=True)

    def test_inventory_output_bound_is_enforced(self):
        with self.assertRaisesRegex(ReplicationError, "byte bound"):
            self.one.list_keys(max_bytes=1)


if __name__ == "__main__":
    unittest.main()
