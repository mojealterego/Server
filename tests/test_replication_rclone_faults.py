"""Local Rclone process fault injection for the replicated CAS adapter."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest

from atlas.replication import Missing, Replica, ReplicationError


FAKE_RCLONE = r'''#!/usr/bin/env python3
import os
import shutil
import sys
import time
from pathlib import Path

root = Path(os.environ["OMEGA_FAKE_RCLONE_ROOT"])
mode = os.environ.get("OMEGA_FAKE_RCLONE_MODE", "normal")
args = sys.argv[1:]

def remote_path(value):
    name, tail = value.split(":", 1)
    return root / name / tail

if args[0] == "cat":
    if mode == "offline":
        sys.exit(10)
    if mode == "hang":
        time.sleep(10)
    target = remote_path(args[1])
    if not target.is_file():
        sys.exit(3)
    sys.stdout.buffer.write(target.read_bytes())
    sys.exit(0)
elif args[0] == "copyto":
    source = Path(args[1])
    target = remote_path(args[2])
    target.parent.mkdir(parents=True, exist_ok=True)
    if mode == "partial":
        target.write_bytes(b"partial-remote-object")
        sys.exit(1)
    if "--immutable" in args and target.exists():
        sys.exit(5)
    shutil.copyfile(source, target)
    sys.exit(0)
sys.exit(70)
'''


class ReplicationRcloneFaultTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        binary_dir = self.root / "bin"
        binary_dir.mkdir(mode=0o700)
        executable = binary_dir / "rclone"
        executable.write_text(FAKE_RCLONE, encoding="utf-8")
        executable.chmod(0o700)
        self.env = {
            **os.environ,
            "OMEGA_FAKE_RCLONE_ROOT": str(self.root / "cloud"),
            "OMEGA_FAKE_RCLONE_MODE": "normal",
        }
        self.remote = "crypt1:omega-cas"
        self.replica = Replica(self.remote, rclone=str(executable), env=self.env, timeout=2)
        self.payload = b"immutable-replication-fixture"
        self.key = "blocks/" + hashlib.sha256(self.payload).hexdigest()
        self.target = self.root / "cloud" / "crypt1" / "omega-cas" / self.key

    def mode(self, value: str) -> None:
        self.env["OMEGA_FAKE_RCLONE_MODE"] = value

    def test_missing_object_uploads_immutably_and_verifies_readback(self) -> None:
        self.assertTrue(self.replica.ensure(self.key, self.payload))
        self.assertEqual(self.target.read_bytes(), self.payload)
        self.assertFalse(self.replica.ensure(self.key, self.payload))
        self.assertEqual(self.replica.read(self.key, len(self.payload)), self.payload)

    def test_offline_remote_error_is_not_treated_as_missing(self) -> None:
        self.mode("offline")
        with self.assertRaisesRegex(ReplicationError, "Remote read failed"):
            self.replica.ensure(self.key, self.payload)
        self.assertFalse(self.target.exists())

    def test_partial_upload_is_never_replaced_after_ambiguous_failure(self) -> None:
        self.mode("partial")
        with self.assertRaisesRegex(ReplicationError, "Remote upload failed"):
            self.replica.ensure(self.key, self.payload)
        self.assertEqual(self.target.read_bytes(), b"partial-remote-object")
        self.mode("normal")
        with self.assertRaisesRegex(ReplicationError, "Existing remote object differs"):
            self.replica.ensure(self.key, self.payload)
        self.assertEqual(self.target.read_bytes(), b"partial-remote-object")

    def test_remote_response_bound_is_enforced(self) -> None:
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_bytes(b"oversized")
        with self.assertRaisesRegex(ReplicationError, "exceeds bound"):
            self.replica.read(self.key, 2)

    def test_remote_read_timeout_kills_stalled_child(self) -> None:
        self.mode("hang")
        started = time.monotonic()
        with self.assertRaisesRegex(ReplicationError, "Remote read timeout"):
            self.replica.read(self.key, 1024)
        self.assertLess(time.monotonic() - started, 4.0)


if __name__ == "__main__":
    unittest.main()
