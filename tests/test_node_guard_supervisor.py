import contextlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch
from termux import node_guard as guard, omega_node as node


class SupervisorCrashGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / guard.MARKER
        (self.root/'data').mkdir(mode=0o700)
        (self.root/'authorized_keys').write_text('ssh-ed25519 test\n')
        (self.root/'host_ed25519').write_text('test')
        (self.root/'webdav.htpasswd').write_text('omega:hash\n')
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        arbiter = types.SimpleNamespace(OmegaResourceArbiter=MagicMock(), AndroidProbe=MagicMock(), Job=MagicMock())
        self.stack.enter_context(patch.dict(sys.modules, {'resource_arbiter':arbiter}))
        self.stack.enter_context(patch.object(node.shutil, 'which', return_value='/usr/bin/rclone'))
        self.stack.enter_context(patch.object(node, 'ensure_ports_free'))
        cmd = [sys.executable, '-c', 'import time; time.sleep(60)']
        self.stack.enter_context(patch.object(node, 'sftp_command', return_value=cmd))
        self.stack.enter_context(patch.object(node, 'webdav_command', return_value=cmd))
        self.children = []
        popen = subprocess.Popen
        def spawn(*args, **kwargs):
            child = popen(*args, **kwargs)
            self.children.append(child)
            return child
        self.stack.enter_context(patch.object(node.subprocess, 'Popen', side_effect=spawn))
        self.addCleanup(self.reap)

    def reap(self):
        for child in self.children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()

    def run_node(self, **kw):
        return node.supervise(self.root, bind='127.0.0.1', model=None, threads=4,
                              context=2048, without_webdav=False, **kw)

    def test_marker_exists_before_peer_readiness_and_clears_after_sigterm(self):
        def ready(*args):
            self.assertTrue(self.marker.exists())
            return True
        with patch.object(node, 'wait_transport', side_effect=ready), patch.object(node.time, 'sleep', side_effect=lambda _:os.kill(os.getpid(), signal.SIGTERM)):
            self.assertEqual(self.run_node(), 0)
        self.assertEqual(len(self.children), 2)
        self.assertTrue(all(c.poll() is not None for c in self.children))
        self.assertFalse(self.marker.exists())

    def test_unclean_marker_prevents_new_supervisor_start(self):
        with self.assertRaises(RuntimeError):
            with guard.running(self.root): raise RuntimeError('crash')
        with patch.object(node, 'wait_transport', side_effect=RuntimeError('unexpected startup')):
            with self.assertRaisesRegex(RuntimeError, 'Unclean'):
                self.run_node()
        self.assertEqual(self.children, [])

    def test_controlled_readiness_failure_cleans_marker_and_process(self):
        with patch.object(node, 'wait_transport', side_effect=RuntimeError('probe failed')):
            with self.assertRaisesRegex(RuntimeError, 'probe failed'):
                self.run_node()
        self.assertEqual(len(self.children), 1)
        self.assertTrue(all(c.poll() is not None for c in self.children))
        self.assertFalse(self.marker.exists())

    def test_failed_managed_service_cleanup_preserves_marker(self):
        @contextlib.contextmanager
        def service(*args, **kwargs):
            proc = MagicMock(); proc.poll.return_value = None
            try:
                yield proc
            finally:
                self.assertTrue(self.marker.exists())
                raise RuntimeError('cleanup failed')
        smb = types.SimpleNamespace(binding=lambda addr, port, allow: addr, managed=service)
        with patch.dict(sys.modules, {'mobile_smb':smb}), patch.object(node, 'wait_transport', return_value=True), patch.object(node.time, 'sleep', side_effect=lambda _:os.kill(os.getpid(), signal.SIGTERM)):
            with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
                self.run_node(with_smb=True)
        self.assertTrue(self.marker.exists())
        self.assertTrue(all(c.poll() is not None for c in self.children))

    def test_supervisor_rejects_symlink_lock_before_launch(self):
        target = self.root/'sensitive'; target.write_bytes(b'keep')
        (self.root/'.node.lock').symlink_to(target)
        with patch.object(node, 'wait_transport', side_effect=RuntimeError('unexpected startup')):
            with self.assertRaises(OSError): self.run_node()
        self.assertEqual(self.children, [])
        self.assertEqual(target.read_bytes(), b'keep')

    def test_supervisor_rejects_hardlinked_lock_before_launch(self):
        target = self.root/'sensitive'; target.write_bytes(b'keep')
        os.link(target, self.root/'.node.lock')
        with patch.object(node, 'wait_transport', side_effect=RuntimeError('unexpected startup')):
            with self.assertRaisesRegex(ValueError, 'Unsafe node lock'): self.run_node()
        self.assertEqual(self.children, [])

    def test_supervisor_respects_existing_exclusive_lock(self):
        import fcntl
        with (self.root/'.node.lock').open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, 'already active'): self.run_node()
        self.assertEqual(self.children, [])

    def test_uncertain_managed_start_failure_preserves_marker(self):
        @contextlib.contextmanager
        def service(*args, **kwargs):
            raise RuntimeError('uncertain startup cleanup')
            yield
        smb = types.SimpleNamespace(binding=lambda addr, port, allow: addr, managed=service)
        with patch.dict(sys.modules, {'mobile_smb':smb}):
            with self.assertRaisesRegex(RuntimeError, 'uncertain startup cleanup'):
                self.run_node(with_smb=True)
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.children, [])
