import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch, MagicMock
from termux import mobile_smb as smb


class ManagedSmbTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.home = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        (self.home/'storage/shared/1.GGUF-UNCENSORED').mkdir(parents=True)
        for target, kwargs in [
            ('Path.home', {'return_value': self.home}),
            ('os.geteuid', {'return_value': os.geteuid()}),
            ('shutil.which', {'return_value': '/usr/bin/samba'}),
            ('sys.stdin.isatty', {'return_value': True}),
            ('getpass.getpass', {'return_value': 'a'*16}),
            ('subprocess.check_output', {'return_value': 'u0_a1'}),
            ('subprocess.run', {}),
            ('socket.socket', {}),
            ('socket.create_connection', {}),
            ('probe', {}),
            ('os.killpg', {}),
        ]:
            setattr(self, target.replace('.', '_'), self.stack.enter_context(patch('termux.mobile_smb.'+target, **kwargs)))
        self.stack.enter_context(patch.dict(os.environ, {'TERMUX_VERSION': 'test'}))
        # The real private-directory checks still run with the actual UID.
        if os.getuid() == 0:
            self.os_geteuid.return_value = 1000
            self.stack.enter_context(patch.object(smb,'private_dir', side_effect=lambda p:p.mkdir(mode=0o700,exist_ok=True)))
        self.proc = MagicMock(); self.proc.poll.return_value = None; self.proc.pid = 12345
        self.popen = self.stack.enter_context(patch.object(smb.subprocess,'Popen',return_value=self.proc))

    def test_managed_yields_only_after_probe_and_reaps_on_exit(self):
        with smb.managed('127.0.0.1',1445,False) as proc:
            self.assertIs(proc,self.proc)
            self.probe.assert_called_once()
            self.os_killpg.assert_not_called()
        self.os_killpg.assert_called_once()
        self.proc.wait.assert_called_with(timeout=5)

    def test_probe_failure_cleans_process_before_return(self):
        self.probe.side_effect = RuntimeError('wire failure')
        with self.assertRaisesRegex(RuntimeError,'wire failure'):
            with smb.managed('127.0.0.1',1445,False): self.fail('yielded failed service')
        self.os_killpg.assert_called_once()

    def test_supervisor_exception_reaps_samba(self):
        with self.assertRaisesRegex(RuntimeError,'peer service failure'):
            with smb.managed('127.0.0.1',1445,False): raise RuntimeError('peer service failure')
        self.os_killpg.assert_called_once()

    def test_standalone_uses_managed(self):
        with patch.object(smb,'managed') as service:
            proc = service.return_value.__enter__.return_value
            proc.wait.return_value=0
            smb.run('127.0.0.1',1445,False)
            service.assert_called_once_with('127.0.0.1',1445,False)
            proc.wait.assert_called_once_with()

    def test_standalone_exit_failure(self):
        with patch.object(smb,'managed') as service:
            service.return_value.__enter__.return_value.wait.return_value=1
            with self.assertRaisesRegex(RuntimeError,'exited'): smb.run('127.0.0.1',1445,False)

if __name__ == '__main__': unittest.main()
