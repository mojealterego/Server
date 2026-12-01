import contextlib
import io
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock
from termux import omega_node as node, mobile_smb


class SupervisorSmbTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/'data').mkdir()
        (self.root/'authorized_keys').write_text('ssh-ed25519 test\n')
        (self.root/'host_ed25519').write_text('test')
        (self.root/'webdav.htpasswd').write_text('omega:hash\n')
        module = types.SimpleNamespace(OmegaResourceArbiter=MagicMock(), AndroidProbe=MagicMock(), Job=MagicMock())
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules, {'resource_arbiter':module, 'mobile_smb':mobile_smb}).start()
        patch.object(node.shutil,'which',return_value='/usr/bin/rclone').start()
        patch.object(node,'ensure_ports_free').start()
        patch.object(node,'wait_transport',return_value=True).start()
        command = [sys.executable,'-c','import time; time.sleep(60)']
        patch.object(node,'sftp_command',return_value=command).start()
        patch.object(node,'webdav_command',return_value=command).start()
        self.children = []
        popen = subprocess.Popen
        def spawn(*args, **kwargs):
            child = popen(*args, **kwargs); self.children.append(child); return child
        patch.object(node.subprocess,'Popen',side_effect=spawn).start()
        self.addCleanup(self.reap)

    def reap(self):
        for child in self.children:
            if child.poll() is None:
                os.killpg(child.pid,signal.SIGKILL); child.wait()

    def supervise(self, **kw):
        return node.supervise(self.root, bind='127.0.0.1', model=None, threads=4,
                              context=2048, without_webdav=False, **kw)

    def test_smb_exit_stops_actual_peer_processes(self):
        lifecycle = []
        @contextlib.contextmanager
        def service(*args):
            lifecycle.append(('start',args))
            proc = MagicMock(); proc.poll.return_value=1
            try: yield proc
            finally: lifecycle.append(('stop',None))
        with patch.object(mobile_smb,'managed',service):
            with self.assertRaisesRegex(RuntimeError,'SMB'): self.supervise(with_smb=True)
        self.assertEqual(len(self.children),2)
        self.assertTrue(all(c.poll() is not None for c in self.children))
        self.assertEqual(lifecycle,[('start',('127.0.0.1',1445,False)),('stop',None)])

    def test_failed_smb_start_launches_no_peers(self):
        @contextlib.contextmanager
        def service(*args):
            raise RuntimeError('SMB probe failed')
            yield
        with patch.object(mobile_smb,'managed',service):
            with self.assertRaisesRegex(RuntimeError,'probe failed'): self.supervise(with_smb=True)
        self.assertEqual(self.children,[])

    def test_sigterm_stops_smb_and_peers(self):
        lifecycle=[]
        @contextlib.contextmanager
        def service(*args):
            proc=MagicMock(); proc.poll.return_value=None
            try: yield proc
            finally: lifecycle.append('stop')
        with patch.object(mobile_smb,'managed',service), patch.object(node.time,'sleep',side_effect=lambda _:os.kill(os.getpid(),signal.SIGTERM)):
            self.assertEqual(self.supervise(with_smb=True),0)
        self.assertEqual(lifecycle,['stop'])
        self.assertEqual(len(self.children),2)
        self.assertTrue(all(c.poll() is not None for c in self.children))

    def test_opt_out_preserves_existing_services(self):
        with patch.object(mobile_smb,'managed') as service, patch.object(node.time,'sleep',side_effect=lambda _:os.kill(os.getpid(),signal.SIGTERM)):
            self.assertEqual(self.supervise(with_smb=False),0)
            service.assert_not_called()
        self.assertEqual(len(self.children),2)

    def test_peer_readiness_failure_cleans_samba_and_children(self):
        lifecycle = []
        @contextlib.contextmanager
        def service(*args):
            try:
                yield MagicMock()
            finally:
                lifecycle.append('stop')
        with patch.object(mobile_smb, 'managed', service), patch.object(node, 'wait_transport', side_effect=RuntimeError('readiness failure')):
            with self.assertRaisesRegex(RuntimeError, 'readiness failure'):
                self.supervise(with_smb=True)
        self.assertEqual(lifecycle, ['stop'])
        self.assertEqual(len(self.children), 1)
        self.assertIsNotNone(self.children[0].poll())

    def test_rejects_port_collision(self):
        with self.assertRaisesRegex(ValueError,'port'): self.supervise(with_smb=True,smb_port=2022)
        self.assertEqual(self.children,[])

    def test_cli_default_and_opt_out(self):
        for argv, enabled in [(['omega_node','run'],True),(['omega_node','run','--without-smb'],False)]:
            with patch.object(sys,'argv',argv), patch.object(node,'supervise',return_value=0) as call:
                self.assertEqual(node.main(),0)
                self.assertEqual(call.call_args.kwargs['with_smb'],enabled)

    def test_status_reports_custom_smb_endpoint(self):
        with patch.object(node.socket,'socket') as sock, contextlib.redirect_stdout(io.StringIO()) as out:
            sock.return_value.__enter__.return_value.connect_ex.return_value=0
            node.status(smb_bind='127.0.0.2',smb_port=2445)
        self.assertIn('smb:2445 LISTENING',out.getvalue())
        self.assertIn(('127.0.0.2',2445), [c.args[0] for c in sock.return_value.__enter__.return_value.connect_ex.call_args_list])

class SupervisorFTPSIntegrationTests(unittest.TestCase):
    setUp = SupervisorSmbTests.setUp
    reap = SupervisorSmbTests.reap
    supervise = SupervisorSmbTests.supervise
    def test_ftps_service_exit_closes_smb_and_peers(self):
        from termux import mobile_ftps
        lifecycle=[]
        @contextlib.contextmanager
        def smb(*args):
            proc=MagicMock(); proc.poll.return_value=None
            try: yield proc
            finally: lifecycle.append('smb-stop')
        @contextlib.contextmanager
        def ftps(*args):
            proc=MagicMock(); proc.poll.return_value=1
            try: yield proc
            finally: lifecycle.append('ftps-stop')
        with patch.dict(sys.modules, {'mobile_ftps':mobile_ftps}), patch.object(mobile_smb,'managed',smb), patch.object(mobile_ftps,'managed',ftps):
            with self.assertRaisesRegex(RuntimeError,'FTPS'): self.supervise(with_smb=True,with_ftps=True)
        self.assertEqual(lifecycle,['ftps-stop','smb-stop'])
        self.assertEqual(len(self.children),2)
        self.assertTrue(all(c.poll() is not None for c in self.children))

    def test_ftps_start_failure_prevents_peer_launch(self):
        from termux import mobile_ftps
        @contextlib.contextmanager
        def service(*args):
            raise RuntimeError('FTPS probe failed')
            yield
        with patch.dict(sys.modules, {'mobile_ftps':mobile_ftps}), patch.object(mobile_ftps,'managed',service):
            with self.assertRaisesRegex(RuntimeError,'probe failed'): self.supervise(with_ftps=True)
        self.assertEqual(self.children,[])

class SupervisorQualificationTests(unittest.TestCase):
    setUp = SupervisorSmbTests.setUp
    reap = SupervisorSmbTests.reap
    supervise = SupervisorSmbTests.supervise

    def test_auth_failure_stops_started_peers(self):
        from termux import mobile_qualify
        with patch.dict(sys.modules, {'mobile_qualify':mobile_qualify}), patch.object(mobile_qualify,'qualify',side_effect=RuntimeError('auth failure')):
            with self.assertRaisesRegex(RuntimeError,'auth failure'):
                self.supervise(with_qualification=True)
        self.assertEqual(len(self.children),2)
        self.assertTrue(all(c.poll() is not None for c in self.children))

    def test_cli_enables_qualification(self):
        with patch.object(sys,'argv',['omega_node','run','--qualify']), patch.object(node,'supervise',return_value=0) as call:
            self.assertEqual(node.main(),0)
        self.assertTrue(call.call_args.kwargs['with_qualification'])

if __name__ == '__main__': unittest.main()
