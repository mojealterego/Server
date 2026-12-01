#!/usr/bin/env python3
"""Authenticated on-device file transfer acceptance for SFTP and WebDAV."""
from __future__ import annotations

import base64
import getpass
from http.client import HTTPConnection, HTTPException
import ipaddress
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import tempfile


def webdav_transfer(password: str, *, port: int = 8081) -> None:
    if not password or len(password.encode('utf-8')) > 1024 or any(c in password for c in '\r\n'):
        raise ValueError('Invalid WebDAV password')
    authorization = 'Basic '+base64.b64encode(('omega:'+password).encode()).decode('ascii')
    name = '/omega-qualify-'+secrets.token_hex(16)
    payload = secrets.token_bytes(1024)

    def request(method, body=None):
        conn = HTTPConnection('127.0.0.1',port,timeout=5)
        headers = {'Authorization':authorization,'Connection':'close'}
        if method == 'PUT': headers['If-None-Match'] = '*'
        try:
            conn.request(method,name,body=body,headers=headers)
            response=conn.getresponse()
            return response.status,response.read(len(payload)+1) if method=='GET' else b''
        finally:
            conn.close()

    try:
        status,_ = request('PUT',payload)
    except (OSError,HTTPException) as exc:
        try:
            cleanup,_ = request('DELETE')
            if cleanup not in (200,204,404):
                raise RuntimeError('WebDAV cleanup uncertain for '+name)
        except (OSError,HTTPException) as cleanup_exc:
            raise RuntimeError('WebDAV cleanup uncertain for '+name) from cleanup_exc
        raise RuntimeError('WebDAV upload acknowledgement lost') from exc
    if status not in (201,204):
        raise RuntimeError(f'WebDAV upload rejected: HTTP {status}')
    try:
        status,received = request('GET')
        if status != 200 or received != payload:
            raise RuntimeError('WebDAV readback integrity mismatch')
    finally:
        status,_ = request('DELETE')
        if status not in (200,204):
            raise RuntimeError('WebDAV cleanup failed for '+name)


def private_key(path: Path) -> None:
    info=path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError('Unsafe SFTP key file')


def sftp_argv(binary: str,address: str,port: int,key: Path,known: Path) -> list[str]:
    ip=ipaddress.IPv4Address(address)
    if not (ip.is_loopback or ip in ipaddress.ip_network('10.0.0.0/8') or ip in ipaddress.ip_network('172.16.0.0/12') or ip in ipaddress.ip_network('192.168.0.0/16') or ip in ipaddress.ip_network('100.64.0.0/10')):
        raise ValueError('SFTP qualification requires loopback or private IPv4')
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError('Invalid SFTP port')
    return [binary,'-F','/dev/null','-b','-','-P',str(port),'-i',str(key),
            '-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(known),
            '-o','GlobalKnownHostsFile=/dev/null','-o','IdentitiesOnly=yes',
            '-o','BatchMode=yes','-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no',
            '-o','PreferredAuthentications=publickey','-o','ConnectTimeout=5',
            '-o','LogLevel=ERROR','omega@'+str(ip)]


def sftp_transfer(hostkey: Path,key: Path,address: str,port: int) -> None:
    private_key(hostkey); private_key(key)
    hostkey=hostkey.resolve(strict=True); key=key.resolve(strict=True)
    binary=shutil.which('sftp')
    if not binary or not shutil.which('ssh-keygen'):
        raise RuntimeError('Install OpenSSH client for SFTP qualification')
    fields=subprocess.check_output(['ssh-keygen','-y','-f',str(hostkey)],stdin=subprocess.DEVNULL,text=True,timeout=5).split()
    if len(fields)<2 or fields[0]!='ssh-ed25519':
        raise RuntimeError('Expected an Ed25519 host key')
    base64.b64decode(fields[1],validate=True)
    with tempfile.TemporaryDirectory(prefix='omega-sftp-qualify-') as directory:
        work=Path(directory); known=work/'known_hosts'
        known.write_text(f'[{address}]:{port} {fields[0]} {fields[1]}\n'); known.chmod(0o600)
        argv=sftp_argv(binary,address,port,key,known)
        name='omega-qualify-'+secrets.token_hex(16)
        data=secrets.token_bytes(1024); (work/'send.bin').write_bytes(data)
        def batch(commands):
            return subprocess.run(argv,input=commands,text=True,cwd=work,timeout=20,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False).returncode
        try:
            if batch(f'put send.bin {name}\nget {name} recv.bin\n')!=0:
                raise RuntimeError('SFTP authenticated transfer failed')
            with (work/'recv.bin').open('rb') as src:
                if src.read(len(data)+1)!=data:
                    raise RuntimeError('SFTP readback integrity mismatch')
        finally:
            if batch(f'rm {name}\n')!=0:
                raise RuntimeError('SFTP cleanup uncertain for '+name)


def qualify(root: Path,bind: str,without_webdav: bool) -> None:
    sftp_transfer(root/'host_ed25519',root/'client_ed25519',bind,2022)
    print('SFTP authenticated transfer PASS',flush=True)
    if not without_webdav:
        password=getpass.getpass('Existing WebDAV password: ')
        webdav_transfer(password)
        print('WebDAV authenticated transfer PASS',flush=True)
