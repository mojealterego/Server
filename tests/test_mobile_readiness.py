"""Local socket checks; fixture servers are not actual Rclone or Samba."""
import contextlib
import socket
import threading
import unittest
from unittest.mock import Mock, patch
from termux import omega_node as node


@contextlib.contextmanager
def listener(response):
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        server.settimeout(2)
        port = server.getsockname()[1]
        def serve():
            try:
                with server.accept()[0] as peer:
                    peer.settimeout(1)
                    if response.startswith(b'HTTP'):
                        peer.recv(4096)
                    peer.sendall(response)
            except OSError:
                pass
        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        try:
            yield port
        finally:
            worker.join(3)


class ReadinessTests(unittest.TestCase):
    def test_sftp_banner(self):
        with listener(b'SSH-2.0-OMEGA-test\r\n') as port:
            node.check_transport('sftp', '127.0.0.1', port)

    def test_wrong_protocol_rejected(self):
        with listener(b'not SSH\r\n') as port:
            with self.assertRaises(RuntimeError):
                node.check_transport('sftp', '127.0.0.1', port)

    def test_webdav_requires_auth_challenge(self):
        with listener(b'HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Basic realm="test"\r\nContent-Length: 0\r\n\r\n') as port:
            node.check_transport('webdav', '127.0.0.1', port)

    def test_unauthenticated_webdav_rejected(self):
        with listener(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n') as port:
            with self.assertRaisesRegex(RuntimeError, 'authentication'):
                node.check_transport('webdav', '127.0.0.1', port)

    def test_occupied_port_rejected_before_launch(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); sock.listen()
            with self.assertRaisesRegex(RuntimeError, 'occupied'):
                node.ensure_ports_free({'sftp': ('127.0.0.1',sock.getsockname()[1])})

    def test_free_port_preflight(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        node.ensure_ports_free({'sftp': ('127.0.0.1', port)})

    def test_dead_process_never_qualified(self):
        proc = Mock(); proc.poll.return_value = 1
        with patch.object(node, 'check_transport') as probe:
            with self.assertRaisesRegex(RuntimeError, 'exited'):
                node.wait_transport('sftp', proc, ('127.0.0.1',2022), lambda: False)
        probe.assert_not_called()

    def test_cancelled_start_never_qualified(self):
        proc = Mock(); proc.poll.return_value = None
        with patch.object(node, 'check_transport') as probe:
            self.assertFalse(node.wait_transport('sftp', proc, ('127.0.0.1',2022), lambda: True))
        probe.assert_not_called()

    def test_protocol_rejection_fails_closed(self):
        proc = Mock(); proc.poll.return_value = None
        with patch.object(node, 'check_transport', side_effect=RuntimeError('unexpected protocol')):
            with self.assertRaisesRegex(RuntimeError, 'unexpected protocol'):
                node.wait_transport('sftp', proc, ('127.0.0.1',2022), lambda: False)

    def test_transient_connect_failure_retries(self):
        proc = Mock(); proc.poll.return_value = None
        with patch.object(node, 'check_transport', side_effect=[ConnectionRefusedError(), None]) as probe, patch.object(node.time, 'sleep'):
            self.assertTrue(node.wait_transport('sftp', proc, ('127.0.0.1',2022), lambda: False))
        self.assertEqual(probe.call_count, 2)
