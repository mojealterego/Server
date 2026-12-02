import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termux import mobile_backup as backup, node_guard as guard


class BackupCrashGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/'data').mkdir(mode=0o700)
        self.script = self.root/'backup.sh'
        self.script.write_text('exit 0\n')
        self.remotes = ('crypt1:data', 'crypt2:data')

    def test_backup_refuses_unclean_shutdown_before_subprocess(self):
        with self.assertRaises(RuntimeError):
            with guard.running(self.root): raise RuntimeError('crash')
        with patch.object(backup.subprocess, 'run') as child:
            with self.assertRaisesRegex(RuntimeError, 'Unclean'):
                backup.run(self.root, self.remotes, self.script)
            child.assert_not_called()

    def test_cli_reports_unclean_shutdown_without_traceback(self):
        with self.assertRaises(RuntimeError):
            with guard.running(self.root): raise RuntimeError('crash')
        self.assertEqual(backup.main(['--root', str(self.root), *self.remotes]), 1)

    def test_backup_after_clean_shutdown(self):
        with guard.running(self.root): pass
        self.assertEqual(backup.run(self.root, self.remotes, self.script), 0)
