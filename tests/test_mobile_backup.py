import fcntl
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from termux import mobile_backup as backup


class MobileBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'node'
        self.root.mkdir(mode=0o700)
        self.data = self.root / 'data'
        self.data.mkdir(mode=0o700)
        (self.data / 'photo.jpg').write_bytes(b'photo')
        self.script = Path(self.temp.name) / 'backup.sh'
        self.script.write_text('#!/bin/bash\nset -eu\n[[ -f "$1/photo.jpg" && $# == 3 ]]\npython3 - "$1" <<\'EOF\'\nimport fcntl, sys\nfrom pathlib import Path\nwith (Path(sys.argv[1]).parent / ".node.lock").open("a+") as lock:\n    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)\n    except BlockingIOError: sys.exit(0)\n    sys.exit(99)\nEOF\n')
        self.remotes = ('crypt1:backup', 'crypt2:backup')

    def run_backup(self):
        return backup.run(self.root, self.remotes, self.script)

    def test_backup_holds_actual_node_lock_in_child(self):
        self.assertEqual(self.run_backup(), 0)
        self.assertEqual((self.data / 'photo.jpg').read_bytes(), b'photo')
        with (self.root / '.node.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_running_node_prevents_backup(self):
        with (self.root / '.node.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError): self.run_backup()

    def test_symlink_lock_rejected_without_touching_target(self):
        target = self.root / 'sensitive'; target.write_bytes(b'keep')
        (self.root / '.node.lock').symlink_to(target)
        with self.assertRaises(OSError): self.run_backup()
        self.assertEqual(target.read_bytes(), b'keep')

    def test_hardlinked_lock_rejected(self):
        target = self.root / 'sensitive'; target.write_bytes(b'keep')
        os.link(target, self.root / '.node.lock')
        with self.assertRaises(ValueError): self.run_backup()

    def test_symlink_data_rejected(self):
        self.data.rename(self.root / 'hidden')
        self.data.symlink_to(self.root / 'hidden')
        with self.assertRaises(ValueError): self.run_backup()

    def test_public_root_rejected(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError): self.run_backup()

    def test_child_failure_propagates_and_unlocks(self):
        self.script.write_text('exit 42\n')
        self.assertEqual(self.run_backup(), 42)
        with (self.root / '.node.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_invalid_remotes_rejected(self):
        for remotes in [('crypt1:backup',), ('crypt1:backup','crypt1:other'), ('crypt1:../other','crypt2:backup')]:
            with self.assertRaises(ValueError): backup.run(self.root, remotes, self.script)

    def test_lock_descriptor_avoids_reserved_backup_shell_fd(self):
        from unittest.mock import patch
        original_open = os.open
        def open_at_nine(*args, **kwargs):
            fd = original_open(*args, **kwargs)
            if fd != 9:
                os.dup2(fd, 9); os.close(fd)
            return 9
        with patch.object(backup.os, 'open', side_effect=open_at_nine):
            with patch.object(backup.subprocess, 'run') as child:
                child.return_value.returncode = 0
                self.assertEqual(self.run_backup(), 0)
                self.assertGreaterEqual(child.call_args.kwargs['pass_fds'][0], 10)

    def test_backup_child_inherits_lock_descriptor(self):
        self.script.write_text('python3 - "$1" <<\'EOF\'\nimport os,sys\nfrom pathlib import Path\nexpected = (Path(sys.argv[1]).parent / ".node.lock").stat()\nfor fd in range(3,256):\n    try: st=os.fstat(fd)\n    except OSError: continue\n    if (st.st_dev,st.st_ino)==(expected.st_dev,expected.st_ino): sys.exit(0)\nsys.exit(1)\nEOF\n')
        self.assertEqual(self.run_backup(), 0)
