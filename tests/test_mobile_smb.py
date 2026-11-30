import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termux import mobile_smb as smb


class MobileSMBTests(unittest.TestCase):
    def test_loopback_and_private_opt_in(self):
        self.assertEqual(smb.binding('127.0.0.1', 1445, False), '127.0.0.1')
        self.assertEqual(smb.binding('192.168.1.8', 1445, True), '192.168.1.8')
        for address, port, allow in [('0.0.0.0',1445,True), ('8.8.8.8',1445,True), ('192.168.1.8',1445,False), ('127.0.0.1',445,False)]:
            with self.assertRaises(ValueError): smb.binding(address, port, allow)

    def test_config_security(self):
        text = smb.config(Path('/home/termux/smb'), Path('/storage/emulated/0/1.GGUF-UNCENSORED'), 'u0_a123', '127.0.0.1', 1445)
        self.assertIn('server min protocol = SMB2_02', text)
        self.assertIn('server signing = mandatory', text)
        self.assertIn('bind interfaces only = yes', text)
        self.assertIn('interfaces = 127.0.0.1/32', text)
        self.assertIn('guest ok = no', text)
        self.assertIn('server smb encrypt = required', text.split('[omega-models]')[1])
        self.assertIn('read only = yes', text.split('[omega-models]')[1])
        self.assertNotIn('full_audit', text)

    def test_config_injection_rejected(self):
        for path in ['/tmp/a\n[evil]', '/tmp/%U', '/tmp/a#b', '/tmp/a;bad']:
            with self.assertRaises(ValueError): smb.config(Path(path), Path('/models'), 'u0_a1', '127.0.0.1', 1445)
        with self.assertRaises(ValueError): smb.config(Path('/state'), Path('/models'), 'bad user', '127.0.0.1', 1445)

    def test_private_state_no_symlink_or_permissive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root/'state'
            smb.private_dir(p)
            self.assertEqual(p.stat().st_mode & 0o777, 0o700)
            p.chmod(0o755)
            with self.assertRaises(ValueError): smb.private_dir(p)
            link = root/'link'; link.symlink_to(p)
            with self.assertRaises(ValueError): smb.private_dir(link)

    def test_client_requires_dialect_and_protection(self):
        with patch.object(smb.subprocess, 'run') as run:
            run.return_value.returncode = 0; run.return_value.stdout = b''
            smb.client(Path('/config'), Path('/auth'), Path('/work'), '127.0.0.1', 1445, 'omega-secure', 'SMB3_11', 'encrypt', 'ls')
        argv = run.call_args.args[0]
        self.assertIn('--option=client min protocol=SMB3_11', argv)
        self.assertIn('--client-protection=encrypt', argv)
        self.assertIn('/auth', argv)

    def test_command_error_in_output_not_success(self):
        with patch.object(smb.subprocess, 'run') as run:
            run.return_value.returncode = 0; run.return_value.stdout = b'NT_STATUS_ACCESS_DENIED'
            with self.assertRaises(RuntimeError): smb.client(Path('/config'), Path('/auth'), Path('/work'), '127.0.0.1', 1445, 'omega-secure', 'SMB3_11', 'encrypt', 'ls')

    def test_negative_probe_rejects_unrelated_failure(self):
        with patch.object(smb.subprocess, 'run') as run:
            run.return_value.returncode = 1; run.return_value.stdout = b'connection refused'
            with self.assertRaises(RuntimeError): smb.client(Path('/config'), Path('/auth'), Path('/work'), '127.0.0.1', 1445, 'omega-models', 'SMB3_11', 'encrypt', 'mkdir test', deny=True)

    def test_model_path_cannot_escape_shared_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            shared = Path(tmp)/'shared'; shared.mkdir()
            outside = Path(tmp)/'private'; outside.mkdir()
            (shared/'1.GGUF-UNCENSORED').symlink_to(outside)
            with self.assertRaises(ValueError): smb.model_path(shared)

    def test_model_write_denial_is_probed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(smb, 'client') as call:
            conf = Path(tmp)/'smb.conf'
            def transfer(conf, auth, work, address, port, share, dialect, protection, command, deny=False):
                if command.startswith('get '): (work/'recv.bin').write_bytes((work/'send.bin').read_bytes())
            call.side_effect = transfer
            smb.probe(conf, 'u0_a1', 'test-password', '127.0.0.1', 1445)
        self.assertTrue(any(c.args[5] == 'omega-models' and c.args[8].startswith('mkdir ') and c.kwargs.get('deny') for c in call.call_args_list))
