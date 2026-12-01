import contextlib
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from termux import mobile_smb, omega_node as node


class SharedSupervisorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/'data').mkdir(mode=0o700)
        (self.root/'authorized_keys').write_text('ssh-ed25519 test\n')
        (self.root/'host_ed25519').write_text('test')
        (self.root/'webdav.htpasswd').write_text('omega:hash\n')
        arbiter = types.SimpleNamespace(OmegaResourceArbiter=MagicMock(), AndroidProbe=MagicMock(), Job=MagicMock())
        self.stack = contextlib.ExitStack(); self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(sys.modules, {'resource_arbiter':arbiter, 'mobile_smb':mobile_smb}))
        self.stack.enter_context(patch.object(node.shutil,'which',return_value='/usr/bin/rclone'))
        self.stack.enter_context(patch.object(node,'ensure_ports_free'))
        self.stack.enter_context(patch.object(node,'wait_transport',return_value=True))
        command = [sys.executable,'-c','import time; time.sleep(60)']
        self.stack.enter_context(patch.object(node,'sftp_command',return_value=command))
        self.stack.enter_context(patch.object(node,'webdav_command',return_value=command))
        self.children = []
        popen = subprocess.Popen
        def spawn(*args, **kwargs):
            child = popen(*args, **kwargs); self.children.append(child); return child
        self.stack.enter_context(patch.object(node.subprocess,'Popen',side_effect=spawn))
        self.addCleanup(self.reap)

    def reap(self):
        import os
        for child in self.children:
            if child.poll() is None:
                os.killpg(child.pid,signal.SIGKILL); child.wait()

    def run_node(self, **kw):
        return node.supervise(self.root, bind='127.0.0.1', model=None, threads=4,
                              context=2048, without_webdav=False, **kw)

    def test_share_opt_in_passes_exact_root_and_cleans_real_peers(self):
        for enabled in (False, True):
            calls=[]
            @contextlib.contextmanager
            def service(*args, **kwargs):
                calls.append((args,kwargs))
                proc=MagicMock(); proc.poll.return_value=1
                yield proc
            with patch.object(mobile_smb,'managed',service):
                with self.assertRaisesRegex(RuntimeError,'SMB exited'):
                    self.run_node(with_smb=True, share_data=enabled)
            self.assertEqual(calls,[(('127.0.0.1',1445,False), {'node_root':self.root} if enabled else {})])
        self.assertEqual(len(self.children),4)
        self.assertTrue(all(child.poll() is not None for child in self.children))

    def test_sharing_without_smb_rejected(self):
        with self.assertRaisesRegex(ValueError,'SMB'):
            self.run_node(with_smb=False,share_data=True)
        self.assertEqual(self.children,[])

    def test_cli_passes_share_data_explicitly(self):
        for argv, enabled in [(['omega_node','run'],False),(['omega_node','run','--share-data'],True)]:
            with patch.object(sys,'argv',argv), patch.object(node,'supervise',return_value=0) as call:
                self.assertEqual(node.main(),0)
                self.assertEqual(call.call_args.kwargs['share_data'],enabled)


if __name__ == '__main__': unittest.main()
