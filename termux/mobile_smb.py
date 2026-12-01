#!/usr/bin/env python3
"""Native Termux Samba, foreground lifetime and mandatory local wire probe."""
import argparse
from contextlib import contextmanager
import fcntl
import getpass
import ipaddress
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

PRIVATE = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10'))


def binding(address, port, allow):
    ip = ipaddress.IPv4Address(address)
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Unprivileged TCP port 1024..65535 required')
    if not ip.is_loopback and not (allow and any(ip in n for n in PRIVATE)):
        raise ValueError('Only loopback or explicit private LAN/VPN bind allowed')
    return str(ip)


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o700:
        raise ValueError('Unsafe private directory: ' + str(path))


def shared_data_root(node_root, smb_root, models):
    """Use only the existing private node data directory; never expose node state."""
    node_root = Path(node_root)
    data = node_root/'data'
    for path in (node_root, data):
        st = path.lstat()
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid()
                or stat.S_IMODE(st.st_mode) != 0o700):
            raise ValueError('Unsafe shared node directory: ' + str(path))
    data = data.resolve(strict=True)
    for other in (smb_root, models):
        other = Path(other).resolve()
        if data == other or data in other.parents or other in data.parents:
            raise ValueError('Shared node data overlaps Samba state or model storage')
    return data


def verify_shared_bytes(path, expected):
    """Bounded local readback independently verifies the configured share path."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if (not stat.S_ISREG(os.fstat(stream.fileno()).st_mode)
                or stream.read(len(expected)+1) != expected):
            raise RuntimeError('Shared SMB local read-back mismatch')


def config(root, models, user, address, port, *, shared_data=None):
    binding(address, port, True)
    for p in (root, models) if shared_data is None else (root, models, shared_data):
        if not p.is_absolute() or not re.fullmatch(r'/[A-Za-z0-9/_.-]+', str(p)):
            raise ValueError('Unsafe Samba configuration path')
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]*', user):
        raise ValueError('Unsafe account name')
    result = f'''[global]
    server role = standalone server
    security = user
    workgroup = WORKGROUP
    passdb backend = tdbsam
    private dir = {root}/private
    state directory = {root}/state
    cache directory = {root}/cache
    lock directory = {root}/lock
    pid directory = {root}/pid
    log file = {root}/log/smbd.log
    max log size = 256
    interfaces = {address}/32
    bind interfaces only = yes
    smb ports = {port}
    server min protocol = SMB2_02
    server max protocol = SMB3_11
    server signing = mandatory
    server smb encrypt = if_required
    ntlm auth = ntlmv2-only
    map to guest = Never
    restrict anonymous = 2
    disable netbios = yes
    multicast dns register = no
    load printers = no
    printing = bsd
    printcap name = /dev/null
    disable spoolss = yes
    wide links = no
    follow symlinks = no
    max smbd processes = 8
    unix password sync = no
    pam password change = no
    nt acl support = no
    ea support = no
    store dos attributes = no
    kernel oplocks = no
    aio write size = 0

[omega-compat]
    path = {root}/compat
    valid users = {user}
    guest ok = no
    read only = no
    server smb encrypt = if_required

[omega-secure]
    path = {root}/secure
    valid users = {user}
    guest ok = no
    read only = no
    server smb encrypt = required

[omega-models]
    path = {models}
    valid users = {user}
    guest ok = no
    read only = yes
    server smb encrypt = required
'''
    if shared_data is not None:
        result += f'''
[omega-data]
    path = {shared_data}
    valid users = {user}
    guest ok = no
    read only = no
    server smb encrypt = required
    oplocks = no
    level2 oplocks = no
'''
    return result


def client(conf, auth, work, address, port, share, dialect, protection, command, deny=False):
    argv = ['smbclient', f'//{address}/{share}', '-s', str(conf), '-p', str(port), '-A', str(auth), '-m', dialect,
            '--option=client min protocol=' + dialect, '--client-protection=' + protection,
            '--use-kerberos=off', '-c', command]
    result = subprocess.run(argv, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=30)
    status = result.stdout
    if deny:
        if b'NT_STATUS_ACCESS_DENIED' not in status and b'NT_STATUS_MEDIA_WRITE_PROTECTED' not in status:
            raise RuntimeError('Denied operation not proven: ' + share)
    elif result.returncode != 0 or b'NT_STATUS_' in status:
        raise RuntimeError('SMB command failed: ' + share + ' ' + command.split()[0])


def probe(conf, user, password, address, port, *, shared_data=None):
    with tempfile.TemporaryDirectory(prefix='omega-smb-', dir=conf.parent) as tmp:
        work = Path(tmp); auth = work/'auth'
        fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as out:
            out.write(f'username = {user}\npassword = {password}\n')
        payload = secrets.token_bytes(1024)
        (work/'send.bin').write_bytes(payload)
        shares = [('omega-compat','SMB2_10','sign'), ('omega-secure','SMB3_11','encrypt')]
        if shared_data is not None:
            shares.append(('omega-data','SMB3_11','encrypt'))
        for share, dialect, protection in shares:
            name = 'omega-probe-' + secrets.token_hex(16) + '.bin'
            def run(cmd, deny=False):
                client(conf, auth, work, address, port, share, dialect, protection, cmd, deny)
            (work/'recv.bin').unlink(missing_ok=True)
            try:
                run('put send.bin ' + name)
                if share == 'omega-data':
                    verify_shared_bytes(shared_data/name, payload)
                run('get ' + name + ' recv.bin')
                if (work/'recv.bin').read_bytes() != payload:
                    raise RuntimeError('SMB read-back mismatch')
            finally:
                run('del ' + name)
                if share == 'omega-data' and os.path.lexists(shared_data/name):
                    raise RuntimeError('Shared SMB cleanup failed: ' + name)
        if shared_data is not None:
            client(conf, auth, work, address, port, 'omega-data', 'SMB2_10', 'sign', 'ls', True)
        client(conf, auth, work, address, port, 'omega-models', 'SMB3_11', 'encrypt', 'ls')
        name = 'omega-probe-' + secrets.token_hex(16)
        try:
            client(conf, auth, work, address, port, 'omega-models', 'SMB3_11', 'encrypt', 'mkdir ' + name, deny=True)
        except RuntimeError:
            raise RuntimeError('Model write denial unproven; inspect and remove any test directory: ' + name)
        client(conf, auth, work, address, port, 'omega-secure', 'SMB2_10', 'sign', 'ls', True)



def model_path(shared):
    shared = shared.resolve(strict=True)
    models = (shared/'1.GGUF-UNCENSORED').resolve(strict=True)
    if models.parent != shared or not models.is_dir():
        raise ValueError('Model directory must be inside shared storage')
    return models


@contextmanager
def managed(address, port, allow, *, node_root=None):
    address = binding(address, port, allow)
    if os.geteuid() == 0 or not os.environ.get('TERMUX_VERSION'):
        raise RuntimeError('Run inside non-root Termux')
    for tool in ('smbd', 'smbclient', 'smbpasswd', 'testparm'):
        if not shutil.which(tool):
            raise RuntimeError('Install Samba using pkg install samba')
    with socket.socket() as sock:
        sock.bind((address, port))
    home = Path.home().resolve()
    models = model_path(home/'storage/shared')
    root = home/'.omega-mobile-smb'; private_dir(root)
    shared_data = shared_data_root(node_root, root, models) if node_root is not None else None
    fd = os.open(root/'instance.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'rb+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for name in ('private','state','cache','lock','pid','log','compat','secure'):
            private_dir(root/name)
        user = subprocess.check_output(['whoami'], text=True, timeout=5).strip()
        conf = root/'smb.conf'
        with tempfile.NamedTemporaryFile(mode='w', dir=root, delete=False) as out:
            out.write(config(root, models, user, address, port, shared_data=shared_data)); temporary = out.name
        os.replace(temporary, conf)
        subprocess.run(['testparm', '-s', str(conf)], check=True, timeout=15, stdout=subprocess.DEVNULL)
        if not sys.stdin.isatty():
            raise RuntimeError('Interactive terminal required for password')
        password = getpass.getpass('SMB password (16-128 ASCII letters/digits): ')
        if not re.fullmatch(r'[A-Za-z0-9]{16,128}', password) or password != getpass.getpass('Repeat password: '):
            raise ValueError('Invalid or mismatching password')
        subprocess.run(['smbpasswd','-L','-s','-c',str(conf),'-a',user], input=password+'\n'+password+'\n', text=True, check=True, timeout=20)
        process = subprocess.Popen(['smbd','-F','--no-process-group','-s',str(conf)], start_new_session=True, stdin=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 30
            while True:
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('Samba startup failed or timed out')
                try:
                    with socket.create_connection((address,port), timeout=1): break
                except OSError: time.sleep(0.5)
            probe(conf, user, password, address, port, shared_data=shared_data)
            del password
            if process.poll() is not None:
                raise RuntimeError('Samba exited during live probe')
            print(f'SMB local wire probe PASS: {address}:{port}; user={user}', flush=True)
            shares = 'omega-compat, omega-secure, omega-models'
            if shared_data is not None:
                shares += ', omega-data'
            print(f'Shares: {shares}. Ctrl-C to stop.', flush=True)
            yield process
        finally:
            try: os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL); process.wait()


def run(address, port, allow):
    with managed(address, port, allow) as process:
        if process.wait() != 0:
            raise RuntimeError('Samba exited unsuccessfully')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=1445)
    parser.add_argument('--allow-network', action='store_true')
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        run(args.bind, args.port, args.allow_network)
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print('SMB MOBILE FAILED: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
