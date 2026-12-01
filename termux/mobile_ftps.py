#!/usr/bin/env python3
"""Opt-in mobile FTPS. Explicit TLS on control and data, loopback only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ftplib
import getpass
import io
import os
from pathlib import Path
import re
import secrets
import signal
import ssl
import stat
import subprocess
import sys
import tempfile
import time

USER = 'omega-ftps'
PORT = 2121
PASSIVE = range(50000, 50008)
HOST = '127.0.0.1'


def validate_password(password: str) -> str:
    if not re.fullmatch(r'[A-Za-z0-9]{16,128}', password):
        raise ValueError('FTPS password must contain 16..128 ASCII letters/digits')
    return password


def read_password(stream) -> str:
    value = stream.read(130)
    if not value.endswith('\n'):
        raise ValueError('Invalid password input')
    return validate_password(value[:-1])


def private_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('FTPS requires owner-private non-symlink directories')


def data_directory(root: Path) -> Path:
    private_directory(root)
    data = root/'data'
    private_directory(data)
    return data


def private_file(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
        raise ValueError('Unsafe FTPS TLS file')


def ensure_tls(root: Path) -> tuple[Path, Path]:
    private_directory(root)
    directory = root/'ftps-tls'
    if not directory.exists() and not directory.is_symlink():
        with tempfile.TemporaryDirectory(prefix='.ftps-stage-', dir=root) as work:
            stage = Path(work)/'tls'; stage.mkdir(mode=0o700)
            cert = stage/'cert.pem'; key = stage/'key.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','365',
                            '-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1',
                            '-keyout',str(key),'-out',str(cert)], check=True, timeout=30,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for path in (cert,key): path.chmod(0o600)
            os.rename(stage,directory)
    private_directory(directory)
    cert = directory/'cert.pem'; key = directory/'key.pem'
    for path in (cert,key): private_file(path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert,key)
    return cert,key


def client_context(cert: Path) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=str(cert))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def reject_plaintext(port: int) -> None:
    with ftplib.FTP(timeout=3) as client:
        client.connect(HOST,port)
        try:
            # Never transmit an actual secret on a plaintext connection.
            client.login(USER,'not-a-real-password')
        except ftplib.error_perm as exc:
            if 'TLS' not in str(exc).upper() and 'SSL' not in str(exc).upper():
                raise RuntimeError('Plaintext refusal not attributable to TLS policy') from exc
        else:
            raise RuntimeError('Plaintext FTPS login was accepted')


def transfer(client) -> None:
    name = 'omega-ftps-probe-' + secrets.token_hex(16)
    data = secrets.token_bytes(1024)
    received = bytearray()
    def collect(chunk):
        if len(received)+len(chunk) > len(data):
            raise RuntimeError('FTPS readback integrity mismatch')
        received.extend(chunk)
    try:
        client.storbinary('STOR '+name,io.BytesIO(data))
        client.retrbinary('RETR '+name,collect)
        if received != data:
            raise RuntimeError('FTPS readback integrity mismatch')
    finally:
        client.delete(name)


def probe(cert: Path, password: str, port: int = PORT) -> None:
    reject_plaintext(port)
    with ftplib.FTP_TLS(context=client_context(cert),timeout=5) as client:
        client.connect(HOST,port); client.login(USER,password)
        try:
            client.prot_c()
            client.nlst()
        except ftplib.error_perm:
            pass
        else:
            raise RuntimeError('Unencrypted FTPS data was accepted')
        client.prot_p()
        transfer(client)


def serve(root: Path, password: str) -> None:
    from OpenSSL import SSL
    from pyftpdlib.authorizers import DummyAuthorizer
    from pyftpdlib.handlers import TLS_FTPHandler
    from pyftpdlib.servers import FTPServer
    data = data_directory(root)
    cert,key = ensure_tls(root)
    tls = SSL.Context(SSL.TLS_SERVER_METHOD)
    tls.set_min_proto_version(SSL.TLS1_2_VERSION)
    tls.use_certificate_file(str(cert)); tls.use_privatekey_file(str(key)); tls.check_privatekey()
    auth = DummyAuthorizer()
    auth.add_user(USER,validate_password(password),str(data),perm='elradfmw')

    class Handler(TLS_FTPHandler):
        # Active FTP is not needed for the loopback file service.
        def ftp_PORT(self, line): self.respond('502 Active mode disabled')
        def ftp_EPRT(self, line): self.respond('502 Active mode disabled')

    Handler.authorizer = auth
    Handler.ssl_context = tls
    Handler.tls_control_required = True
    Handler.tls_data_required = True
    Handler.passive_ports = list(PASSIVE)
    Handler.permit_foreign_addresses = False
    Handler.permit_privileged_ports = False
    Handler.timeout = 60
    server = FTPServer((HOST,PORT),Handler)
    server.max_cons = 8; server.max_cons_per_ip = 4
    try: server.serve_forever()
    finally: server.close_all()


@contextmanager
def managed(root: Path):
    # Check imports before asking for credentials or launching a peer.
    from OpenSSL import SSL
    from pyftpdlib.handlers import TLS_FTPHandler
    if not SSL or not TLS_FTPHandler:
        raise RuntimeError('FTPS dependencies unavailable')
    data_directory(root)
    cert,_ = ensure_tls(root)
    if not sys.stdin.isatty():
        raise RuntimeError('FTPS requires interactive enrollment')
    password = validate_password(getpass.getpass('FTPS password: '))
    if password != getpass.getpass('Repeat FTPS password: '):
        raise ValueError('FTPS password mismatch')
    process = subprocess.Popen([sys.executable,str(Path(__file__).resolve()),str(root)],
                               stdin=subprocess.PIPE,start_new_session=True)
    try:
        process.stdin.write((password+'\n').encode('ascii')); process.stdin.close()
        deadline = time.monotonic()+15
        while True:
            if process.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('FTPS service failed to start')
            try:
                probe(cert,password)
                break
            except ConnectionRefusedError:
                time.sleep(0.25)
        del password
        if process.poll() is not None:
            raise RuntimeError('FTPS service exited during qualification')
        print(f'FTPS probe PASS: {HOST}:{PORT}, user={USER}, trust certificate={cert}',flush=True)
        yield process
    finally:
        try: os.killpg(process.pid,signal.SIGTERM)
        except ProcessLookupError: pass
        try: process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGKILL); process.wait()


def main() -> int:
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    try:
        serve(args.root,read_password(sys.stdin))
        return 0
    except (ImportError,OSError,ValueError,RuntimeError) as exc:
        print(f'FTPS FAILED: {exc}',file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
