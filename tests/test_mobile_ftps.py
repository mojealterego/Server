"""FTPS credential and TLS setup tests; actual FTP engine is device-qualified."""
import io
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from termux import mobile_ftps as ftps


class FTPSSetupTests(unittest.TestCase):
    def test_password_bounds(self):
        for value in ('short', 'a'*129, 'a'*16+'\n', 'ą'*20):
            with self.assertRaises(ValueError):
                ftps.validate_password(value)
        self.assertEqual(ftps.validate_password('A1'*16),'A1'*16)

    def test_certificate_pair_stable_and_private(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cert, key = ftps.ensure_tls(root)
            original = cert.read_bytes()
            self.assertEqual(key.stat().st_mode & 0o777, 0o600)
            self.assertEqual(cert.stat().st_mode & 0o777, 0o600)
            self.assertEqual(ftps.ensure_tls(root), (cert,key))
            self.assertEqual(cert.read_bytes(),original)
            self.assertIsInstance(ftps.client_context(cert),ssl.SSLContext)

    def test_tls_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'ftps-tls').symlink_to(root)
            with self.assertRaises(ValueError): ftps.ensure_tls(root)

    def test_tls_rejects_incomplete_pair(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'ftps-tls').mkdir(mode=0o700)
            with self.assertRaises((ValueError,OSError)): ftps.ensure_tls(root)

    def test_data_directory_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'data').symlink_to(root)
            with self.assertRaises(ValueError): ftps.data_directory(root)

    def test_data_directory_is_existing_private_root(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'data').mkdir(mode=0o700)
            self.assertEqual(ftps.data_directory(root),root/'data')

    def test_stdin_password_no_trailing_input(self):
        for payload in ('a'*16+'\nextra', 'a'*129+'\n', 'a'*16):
            with self.assertRaises(ValueError): ftps.read_password(io.StringIO(payload))
        self.assertEqual(ftps.read_password(io.StringIO('a'*16+'\n')),'a'*16)

    def test_plaintext_login_must_fail(self):
        with patch.object(ftps.ftplib,'FTP') as ftp:
            ftp.return_value.__enter__.return_value.login.return_value='230 OK'
            with self.assertRaisesRegex(RuntimeError,'Plaintext'): ftps.reject_plaintext(2121)

    def test_plaintext_denied_with_expected_code(self):
        with patch.object(ftps.ftplib,'FTP') as ftp:
            ftp.return_value.__enter__.return_value.login.side_effect=ftps.ftplib.error_perm('550 SSL/TLS required')
            ftps.reject_plaintext(2121)

    def test_tls_transfer_integrity_failure_still_cleans(self):
        session=Mock();session.retrbinary.side_effect=lambda command, callback:callback(b'wrong')
        with self.assertRaisesRegex(RuntimeError,'integrity'):
            ftps.transfer(session)
        session.delete.assert_called_once()
