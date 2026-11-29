#!/usr/bin/env python3
"""Start existing OMEGA Samba shares and require a live acceptance probe."""
import argparse
import ipaddress
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = tuple(ipaddress.IPv4Network(x) for x in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10'))


def preflight(address: str, port: int, allow_network: bool) -> None:
    if os.geteuid() != 0:
        raise RuntimeError('Run as root on the Linux VPS, not Android')
    ip = ipaddress.IPv4Address(address)
    if not ip.is_loopback and not (allow_network and any(ip in n for n in PRIVATE)):
        raise ValueError('Only loopback or explicitly allowed private IPv4')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Invalid TCP port')
    for binary in ('docker', 'smbclient'):
        if not shutil.which(binary):
            raise RuntimeError(f'Missing prerequisite: {binary}')
    if not (ROOT / 'tools/smbctl.py').is_file():
        raise RuntimeError('Run from a complete Server checkout')
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((str(ip), 0))
    for argv in (['docker', 'compose', 'version'], ['docker', 'info', '--format', '{{.ServerVersion}}']):
        subprocess.run(argv, check=True, timeout=20, stdin=subprocess.DEVNULL)


def invoke(*args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / 'tools/smbctl.py'), *args],
                   cwd=ROOT, check=True, timeout=900, stdin=subprocess.DEVNULL)


def wait_tcp(address: str, port: int) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((address, port), timeout=1):
                return
        except OSError:
            time.sleep(1)
    raise RuntimeError('SMB TCP readiness timed out; inspect service logs')


def start(address: str, port: int, allow_network: bool) -> None:
    preflight(address, port, allow_network)
    options = ['--bind', address, '--port', str(port)]
    if allow_network:
        options.append('--allow-network')
    invoke('prepare')
    invoke('up', *options)
    wait_tcp(address, port)
    invoke('probe', *options)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=445)
    parser.add_argument('--allow-network', action='store_true')
    args = parser.parse_args()
    try:
        start(args.bind, args.port, args.allow_network)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'SMB START FAILED: {exc}; service may still be running, inspect before retry', file=sys.stderr)
        return 1
    print(f'SMB LIVE PROBE PASSED: {args.bind}:{args.port}; client interoperability still requires verification')
    return 0


if __name__ == '__main__':
    sys.exit(main())
