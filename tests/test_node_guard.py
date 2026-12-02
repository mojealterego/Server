import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from termux import node_guard as guard


class NodeGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / guard.MARKER

    def test_normal_shutdown_clears_marker(self):
        with guard.running(self.root):
            self.assertTrue(self.marker.is_file())
            self.assertEqual(self.marker.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(RuntimeError): guard.ensure_quiescent(self.root)
        self.assertFalse(self.marker.exists())
        guard.ensure_quiescent(self.root)

    def test_failed_cleanup_keeps_marker(self):
        with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
            with guard.running(self.root):
                raise RuntimeError('cleanup failed')
        with self.assertRaisesRegex(RuntimeError, 'Unclean'):
            guard.ensure_quiescent(self.root)

    def test_actual_process_crash_keeps_marker_after_lock_release(self):
        code = ('import fcntl, os, sys\nfrom pathlib import Path\n'
                'from termux.node_guard import running\nroot=Path(sys.argv[1])\n'
                'with (root/".node.lock").open("a+") as lock:\n'
                ' fcntl.flock(lock, fcntl.LOCK_EX)\n'
                ' with running(root): os._exit(47)\n')
        result = subprocess.run([sys.executable, '-c', code, str(self.root)], timeout=5)
        self.assertEqual(result.returncode, 47)
        with (self.root/'.node.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, 'Unclean'):
                guard.ensure_quiescent(self.root)

    def test_different_boot_allows_recovery(self):
        old = '00000000-0000-4000-8000-000000000001'
        new = '00000000-0000-4000-8000-000000000002'
        with patch.object(guard, 'boot_id', return_value=old):
            with self.assertRaises(RuntimeError):
                with guard.running(self.root): raise RuntimeError('crash')
        with patch.object(guard, 'boot_id', return_value=new):
            guard.ensure_quiescent(self.root)
            self.assertFalse(self.marker.exists())
            with guard.running(self.root): self.assertTrue(self.marker.exists())

    def test_unknown_boot_fails_closed(self):
        with patch.object(guard, 'boot_id', return_value=None):
            with self.assertRaises(RuntimeError):
                with guard.running(self.root): raise RuntimeError('crash')
            with self.assertRaisesRegex(RuntimeError, 'Unclean'):
                guard.ensure_quiescent(self.root)
        with patch.object(guard, 'boot_id', return_value='00000000-0000-4000-8000-000000000002'):
            with self.assertRaisesRegex(RuntimeError, 'Unclean'):
                guard.ensure_quiescent(self.root)

    def test_unsafe_marker_is_not_followed(self):
        target = self.root/'secret'; target.write_bytes(b'keep')
        self.marker.symlink_to(target)
        with self.assertRaises(OSError): guard.ensure_quiescent(self.root)
        self.assertEqual(target.read_bytes(), b'keep')

    def test_invalid_marker_cannot_be_treated_as_clean(self):
        self.marker.write_bytes(b'not a boot id\n'); self.marker.chmod(0o600)
        with self.assertRaises(ValueError): guard.ensure_quiescent(self.root)

    def test_unsafe_root_rejected(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError): guard.ensure_quiescent(self.root)

    def test_replaced_marker_not_removed_on_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            with guard.running(self.root):
                self.marker.rename(self.root/'old')
                self.marker.write_text('-\n'); self.marker.chmod(0o600)
        self.assertTrue(self.marker.exists())

    def test_controlled_failure_can_clear_after_explicit_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, 'service failed'):
            with guard.running(self.root) as cleaned:
                cleaned()
                raise RuntimeError('service failed')
        self.assertFalse(self.marker.exists())

    def test_cleanup_order_keeps_marker_until_all_resources_close(self):
        from contextlib import ExitStack
        with ExitStack() as guard_stack, ExitStack() as resources:
            cleaned = guard_stack.enter_context(guard.running(self.root))
            resources.callback(lambda: self.assertTrue(self.marker.exists()))
            resources.close()
            cleaned()
        self.assertFalse(self.marker.exists())

    def test_resource_cleanup_failure_leaves_marker(self):
        from contextlib import ExitStack
        def fail():
            raise RuntimeError('resource cleanup failed')
        with self.assertRaisesRegex(RuntimeError, 'resource cleanup failed'):
            with ExitStack() as guard_stack, ExitStack() as resources:
                cleaned = guard_stack.enter_context(guard.running(self.root))
                resources.callback(fail)
                resources.close()
                cleaned()
        self.assertTrue(self.marker.exists())
