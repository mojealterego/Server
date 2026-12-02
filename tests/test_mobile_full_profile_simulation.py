"""Engineering fault simulation of the real mobile supervisor, not native protocols."""
import contextlib
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch
from termux import mobile_backup as backup, node_guard as guard, omega_node as node

# Real TCP fixture processes. SSH identification and HTTP auth challenge only;
# these are deliberately not SSH, WebDAV, Samba or FTPS server implementations.
LISTENER = r'''
import socket, sys
port, mode = int(sys.argv[1]), sys.argv[2]
with socket.socket() as server:
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('127.0.0.1', port)); server.listen(8)
    while True:
        with server.accept()[0] as peer:
            peer.settimeout(1)
            if mode == 'sftp':
                peer.sendall(b'SSH-2.0-OMEGA-fixture\r\n')
            elif mode in ('webdav', 'bad-webdav'):
                peer.recv(4096)
                if mode == 'webdav':
                    peer.sendall(b'HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Basic realm="fixture"\r\nContent-Length: 0\r\n\r\n')
                else:
                    peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
'''


class FullProfileSimulationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root/'data'; self.data.mkdir(mode=0o700)
        (self.data/'existing').write_bytes(b'untouched')
        (self.root/'authorized_keys').write_text('ssh-ed25519 fixture\n')
        (self.root/'host_ed25519').write_text('fixture')
        (self.root/'webdav.htpasswd').write_text('omega:fixture\n')
        self.marker = self.root/guard.MARKER
        self.backup_script = self.root/'backup.sh'
        self.backup_script.write_text('test -f "$1/existing" && test "$#" = 3\n')
        self.stack = contextlib.ExitStack(); self.addCleanup(self.stack.close)
        self.children = {}; self.events = []
        self.addCleanup(self.reap)
        with contextlib.ExitStack() as reservations:
            ports = []
            for _ in range(5):
                sock = reservations.enter_context(socket.socket())
                sock.bind(('127.0.0.1',0)); ports.append(sock.getsockname()[1])
        self.ports = dict(zip(('sftp','webdav','llm','smb','ftps'),ports))
        self.stack.enter_context(patch.object(node,'PORTS',self.ports))
        arbiter = types.SimpleNamespace(OmegaResourceArbiter=lambda _:object(), AndroidProbe=object, Job=object)
        smb = types.SimpleNamespace(binding=lambda addr, port, allow:addr, managed=self.smb)
        ftps = types.SimpleNamespace(managed=self.ftps, PORT=self.ports['ftps'], PASSIVE=())
        qualify = types.SimpleNamespace(qualify=self.qualify)
        self.stack.enter_context(patch.dict(sys.modules, {'resource_arbiter':arbiter, 'mobile_smb':smb, 'mobile_ftps':ftps, 'mobile_qualify':qualify}))
        self.stack.enter_context(patch.object(node.shutil,'which',return_value='/usr/bin/rclone'))
        self.stack.enter_context(patch.object(node,'sftp_command',side_effect=lambda *a:self.command('sftp')))
        self.stack.enter_context(patch.object(node,'webdav_command',side_effect=lambda *a:self.command('webdav')))
        popen = subprocess.Popen
        def spawn(argv,*args,**kwargs):
            proc = popen(argv,*args,**kwargs)
            self.children[argv[-1]] = proc
            return proc
        self.stack.enter_context(patch.object(node.subprocess,'Popen',side_effect=spawn))
        self.action = 'stop'
        self.bad_webdav = False

    def command(self,name):
        mode = 'bad-webdav' if name == 'webdav' and self.bad_webdav else name
        return [sys.executable,'-c',LISTENER,str(self.ports[name]),mode]

    def reap(self):
        for proc in self.children.values():
            self.stop(proc)

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=3)

    @contextlib.contextmanager
    def smb(self,addr,port,allow,*,node_root):
        self.assertEqual((addr,port,allow,node_root),('127.0.0.1',self.ports['smb'],False,self.root))
        with self.managed('smb') as proc: yield proc

    @contextlib.contextmanager
    def ftps(self,root):
        self.assertEqual(root,self.root)
        with self.managed('ftps') as proc: yield proc

    @contextlib.contextmanager
    def managed(self,name):
        self.assertTrue(self.marker.exists())
        self.events.append('start-'+name)
        proc = subprocess.Popen(self.command(name),start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 10
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f"{name} fixture exited during startup")
                try:
                    with socket.create_connection(("127.0.0.1", self.ports[name]),timeout=0.25):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"{name} fixture readiness timeout")
                    time.sleep(0.05)
            yield proc
        finally:
            self.assertTrue(self.marker.exists())
            self.stop(proc)
            self.events.append('stop-'+name)

    def qualify(self,root,bind,without_webdav):
        self.assertEqual((root,bind,without_webdav),(self.root,'127.0.0.1',False))
        self.assertEqual(set(self.children),{'smb','ftps','sftp','webdav'})
        self.assertTrue(all(p.poll() is None for p in self.children.values()))
        self.assertTrue(self.marker.exists())
        # The real mobile backup must fail before invoking its child process.
        with self.assertRaises(BlockingIOError):
            backup.run(root,('crypt1:data','crypt2:data'),self.backup_script)
        self.events.append('qualify')
        if self.action == 'ftps-exit':
            self.stop(self.children['ftps'])
        elif self.action == 'smb-exit':
            self.stop(self.children['smb'])
        elif self.action == 'auth-fail':
            raise RuntimeError('simulated authenticated transfer failure')
        else:
            os.kill(os.getpid(),signal.SIGTERM)

    def run_node(self):
        return node.supervise(self.root,bind='127.0.0.1',model=None,threads=4,context=2048,
                              without_webdav=False,with_smb=True,smb_port=self.ports['smb'],
                              with_ftps=True,with_qualification=True,share_data=True)

    def assert_clean(self):
        self.assertTrue(all(p.poll() is not None for p in self.children.values()))
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.events[-2:],['stop-ftps','stop-smb'])
        self.assertEqual((self.data/'existing').read_bytes(),b'untouched')
        # Actual shell subprocess and kernel lock, but no real cloud backend.
        self.assertEqual(backup.run(self.root,('crypt1:data','crypt2:data'),self.backup_script),0)

    def test_full_profile_stop_and_offline_backup(self):
        self.assertEqual(self.run_node(),0)
        self.assertEqual(self.events,['start-smb','start-ftps','qualify','stop-ftps','stop-smb'])
        self.assert_clean()

    def test_ftps_exit_terminates_other_three_services(self):
        self.action = 'ftps-exit'
        with self.assertRaisesRegex(RuntimeError,'FTPS exited'): self.run_node()
        self.assert_clean()

    def test_smb_exit_terminates_other_three_services(self):
        self.action = 'smb-exit'
        with self.assertRaisesRegex(RuntimeError,'SMB exited'): self.run_node()
        self.assert_clean()

    def test_failed_authentication_terminates_all_services(self):
        self.action = 'auth-fail'
        with self.assertRaisesRegex(RuntimeError,'authenticated transfer failure'): self.run_node()
        self.assert_clean()

    def test_open_webdav_rejected_by_real_readiness_probe(self):
        self.bad_webdav = True
        with self.assertRaisesRegex(RuntimeError,'Basic authentication'): self.run_node()
        self.assertNotIn('qualify',self.events)
        self.assert_clean()
