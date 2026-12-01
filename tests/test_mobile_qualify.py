"""Actual HTTP fixture transfers plus a controlled OpenSSH client adapter."""
import base64
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import tempfile
import socket
import threading
import unittest
from unittest.mock import patch, Mock
from termux import mobile_qualify as qualify


@contextlib.contextmanager
def webdav(corrupt=False, lose_ack=False):
    files = {}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def reply(self, status, data=b''):
            self.send_response(status); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        def allowed(self):
            if self.headers.get('Authorization') == 'Basic '+base64.b64encode(b'omega:correct-password').decode(): return True
            self.reply(401); return False
        def do_PUT(self):
            if self.allowed():
                files[self.path]=self.rfile.read(int(self.headers['Content-Length']))
                if lose_ack:
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.close_connection=True
                else:
                    self.reply(201)
        def do_GET(self):
            if self.allowed(): self.reply(200,b'bad' if corrupt else files[self.path])
        def do_DELETE(self):
            if self.allowed():
                self.reply(204 if files.pop(self.path,None) is not None else 404)
    server=HTTPServer(('127.0.0.1',0),Handler)
    worker=threading.Thread(target=server.serve_forever,daemon=True); worker.start()
    try: yield server.server_port,files
    finally: server.shutdown(); server.server_close(); worker.join(3)


class QualifyTests(unittest.TestCase):
    def test_webdav_roundtrip_cleans_fixture(self):
        with webdav() as (port,files):
            qualify.webdav_transfer('correct-password',port=port)
            self.assertEqual(files,{})

    def test_webdav_wrong_password_fails(self):
        with webdav() as (port,files):
            with self.assertRaises(RuntimeError): qualify.webdav_transfer('wrong-password',port=port)
            self.assertEqual(files,{})

    def test_webdav_corrupt_readback_fails_and_cleans(self):
        with webdav(True) as (port,files):
            with self.assertRaisesRegex(RuntimeError,'integrity'): qualify.webdav_transfer('correct-password',port=port)
            self.assertEqual(files,{})

    def test_webdav_lost_ack_cleans_disposable_file(self):
        with webdav(lose_ack=True) as (port,files):
            with self.assertRaisesRegex(RuntimeError,'acknowledgement lost'):
                qualify.webdav_transfer('correct-password',port=port)
            self.assertEqual(files,{})

    def test_sftp_rejects_public_address(self):
        with self.assertRaises(ValueError):
            qualify.sftp_argv('sftp','8.8.8.8',2022,Path('/keys/client'),Path('/keys/known'))

    def test_sftp_command_pins_host_and_disables_password(self):
        argv=qualify.sftp_argv('sftp','127.0.0.1',2022,Path('/keys/client'),Path('/keys/known'))
        self.assertIn('StrictHostKeyChecking=yes',argv)
        self.assertIn('UserKnownHostsFile=/keys/known',argv)
        self.assertIn('PasswordAuthentication=no',argv)
        self.assertIn('BatchMode=yes',argv)
        self.assertIn('omega@127.0.0.1',argv)

    def test_sftp_roundtrip_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); host=root/'host'; host.write_text('test'); host.chmod(0o600)
            key=root/'client'; key.write_text('test'); key.chmod(0o600)
            calls=[]
            def run(argv,**kwargs):
                calls.append(kwargs['input']); work=kwargs['cwd']
                if 'get ' in kwargs['input']:
                    (work/'recv.bin').write_bytes((work/'send.bin').read_bytes())
                return Mock(returncode=0)
            with patch.object(qualify.shutil,'which',return_value='/bin/sftp'), patch.object(qualify.subprocess,'check_output',return_value='ssh-ed25519 AAAA test\n'), patch.object(qualify.subprocess,'run',side_effect=run):
                qualify.sftp_transfer(host,key,'127.0.0.1',2022)
            self.assertEqual(len(calls),2); self.assertTrue(calls[1].startswith('rm omega-qualify-'))

    def test_sftp_rejects_untrusted_key_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); key=root/'key'; key.write_text('test'); key.chmod(0o600)
            symlink=root/'link'; symlink.symlink_to(key)
            with self.assertRaises(ValueError): qualify.sftp_transfer(symlink,key,'127.0.0.1',2022)
