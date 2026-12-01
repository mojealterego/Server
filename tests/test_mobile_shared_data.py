import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from termux import mobile_smb as smb


class SharedDataTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.node = self.root/'node'; self.node.mkdir(mode=0o700)
        self.data = self.node/'data'; self.data.mkdir(mode=0o700)
        self.samba = self.root/'samba'; self.samba.mkdir(mode=0o700)
        self.models = self.root/'models'; self.models.mkdir(mode=0o700)

    def test_existing_data_is_selected_without_moving_files(self):
        path = self.data/'existing'; path.write_bytes(b'original')
        self.assertEqual(smb.shared_data_root(self.node, self.samba, self.models), self.data)
        self.assertEqual(path.read_bytes(), b'original')

    def test_missing_data_is_not_created(self):
        self.data.rmdir()
        with self.assertRaises(OSError): smb.shared_data_root(self.node, self.samba, self.models)
        self.assertFalse(self.data.exists())

    def test_symlink_data_rejected(self):
        self.data.rmdir(); self.data.symlink_to(self.models)
        with self.assertRaises(ValueError): smb.shared_data_root(self.node, self.samba, self.models)

    def test_symlink_node_root_rejected(self):
        alias = self.root/'alias'; alias.symlink_to(self.node)
        with self.assertRaises(ValueError): smb.shared_data_root(alias, self.samba, self.models)

    def test_permissive_data_rejected(self):
        self.data.chmod(0o755)
        with self.assertRaises(ValueError): smb.shared_data_root(self.node, self.samba, self.models)

    def test_overlap_with_samba_or_models_rejected(self):
        for samba, models in [(self.data, self.models), (self.samba, self.data/'weights'), (self.node, self.models)]:
            with self.assertRaises(ValueError): smb.shared_data_root(self.node, samba, models)

    def test_share_opt_in_and_encryption(self):
        args = (self.samba,self.models,'u0_a1','127.0.0.1',1445)
        self.assertNotIn('[omega-data]', smb.config(*args))
        block = smb.config(*args, shared_data=self.data).split('[omega-data]')[1]
        self.assertIn('path = '+str(self.data), block)
        self.assertIn('server smb encrypt = required', block)
        self.assertIn('guest ok = no', block)
        self.assertIn('read only = no', block)
        self.assertIn('oplocks = no', block)

    def test_shared_path_injection_rejected(self):
        with self.assertRaises(ValueError):
            smb.config(self.samba,self.models,'u0_a1','127.0.0.1',1445,shared_data=Path('/tmp/a\n[evil]'))

    def run_probe(self, corrupt=False, leave_file=False):
        conf=self.samba/'smb.conf'
        def client(conf, auth, work, address, port, share, dialect, protection, command, deny=False):
            parts=command.split()
            if share=='omega-data' and not deny:
                if parts[0]=='put': (self.data/parts[2]).write_bytes(b'bad' if corrupt else (work/'send.bin').read_bytes())
                if parts[0]=='del' and not leave_file: (self.data/parts[1]).unlink()
            if parts[0]=='get': (work/'recv.bin').write_bytes((work/'send.bin').read_bytes())
        with patch.object(smb,'client',side_effect=client) as adapter:
            smb.probe(conf,'u0_a1','test-password','127.0.0.1',1445,shared_data=self.data)
        return adapter.call_args_list

    def test_shared_probe_checks_real_disk_and_encryption(self):
        calls=self.run_probe()
        self.assertEqual(list(self.data.iterdir()),[])
        self.assertTrue(any(c.args[5:8]==('omega-data','SMB3_11','encrypt') and c.args[8].startswith('put ') for c in calls))
        self.assertTrue(any(c.args[5:8]==('omega-data','SMB2_10','sign') and c.args[9] is True for c in calls))

    def test_wrong_local_data_fails_despite_successful_smb_readback(self):
        with self.assertRaisesRegex(RuntimeError,'Shared SMB local read-back mismatch'): self.run_probe(corrupt=True)
        self.assertEqual(list(self.data.iterdir()),[])

    def test_cleanup_must_remove_shared_file(self):
        with self.assertRaisesRegex(RuntimeError,'Shared SMB cleanup'): self.run_probe(leave_file=True)

    def test_local_probe_rejects_symlink(self):
        target=self.data/'other'; target.write_bytes(b'123')
        alias=self.data/'probe'; alias.symlink_to(target)
        with self.assertRaises(OSError): smb.verify_shared_bytes(alias,b'123')


if __name__ == '__main__': unittest.main()
