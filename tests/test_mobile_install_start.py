import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termux import omega_node as node


class InstallStartTests(unittest.TestCase):
    def test_init_run_forwards_same_root_and_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'custom'
            args = ['omega_node','init-run','--root',str(root),'--without-webdav',
                    '--with-ftps','--qualify','--share-data','--smb-port','2445']
            order = []
            with patch.object(sys,'argv',args), patch.object(node,'initialize',side_effect=lambda *a,**kw:order.append('init')) as init, patch.object(node,'supervise',side_effect=lambda *a,**kw:order.append('run') or 0) as run:
                self.assertEqual(node.main(),0)
            self.assertEqual(order,['init','run'])
            init.assert_called_once_with(root,without_webdav=True)
            self.assertEqual(run.call_args.args,(root,))
            self.assertTrue(run.call_args.kwargs['without_webdav'])
            self.assertTrue(run.call_args.kwargs['with_ftps'])
            self.assertTrue(run.call_args.kwargs['with_qualification'])
            self.assertTrue(run.call_args.kwargs['share_data'])
            self.assertEqual(run.call_args.kwargs['smb_port'],2445)

    def test_failed_initialization_never_starts_services(self):
        with patch.object(sys,'argv',['omega_node','init-run']), patch.object(node,'initialize',side_effect=RuntimeError('init failed')), patch.object(node,'supervise') as run:
            self.assertEqual(node.main(),1)
            run.assert_not_called()

    def test_run_does_not_initialize(self):
        with patch.object(sys,'argv',['omega_node','run']), patch.object(node,'initialize') as init, patch.object(node,'supervise',return_value=0):
            self.assertEqual(node.main(),0)
            init.assert_not_called()

    def test_init_does_not_start_services(self):
        with patch.object(sys,'argv',['omega_node','init']), patch.object(node,'initialize') as init, patch.object(node,'supervise') as run:
            self.assertEqual(node.main(),0)
            init.assert_called_once()
            run.assert_not_called()


class InstallerShellTests(unittest.TestCase):
    def run_installer(self, *args):
        import json
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base/'home'; home.mkdir()
            (home/'storage/shared/1.GGUF-UNCENSORED').mkdir(parents=True)
            binaries = base/'bin'; binaries.mkdir()
            logfile = base/'calls.jsonl'
            fixture = base/'termux'; fixture.mkdir()
            script = fixture/'install-termux.sh'
            original = Path(__file__).resolve().parents[1]/'termux/install-termux.sh'
            # Replace only the Android environment guard; all installer control
            # flow and argument forwarding are exercised through actual Bash.
            script.write_text(original.read_text().replace('/data/data/com.termux/files/usr',str(fixture)))
            for name in ('pkg','ssh-keygen','rclone','htpasswd','smbd','smbclient','smbpasswd','testparm'):
                stub = binaries/name; stub.write_text('#!/bin/sh\nexit 0\n'); stub.chmod(0o755)
            stub = binaries/'python'
            stub.write_text('#!'+sys.executable+'\nimport os,sys,json\nwith open(os.environ["CALL_LOG"],"a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n')
            stub.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH=str(binaries)+os.pathsep+os.environ['PATH'], CALL_LOG=str(logfile))
            result = subprocess.run(['bash',str(script),*args],env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            return [json.loads(line) for line in logfile.read_text().splitlines()]

    def test_shell_start_uses_single_init_run_with_original_options(self):
        options = ['--root','/custom path','--without-webdav','--share-data','--qualify']
        calls = self.run_installer('--start',*options)
        node_calls = [c[1:] for c in calls if c[0].endswith('/omega_node.py')]
        self.assertEqual(node_calls,[['init-run',*options]])

    def test_shell_install_only_initializes(self):
        calls = self.run_installer()
        node_calls = [c[1:] for c in calls if c[0].endswith('/omega_node.py')]
        self.assertEqual(node_calls,[['init']])
