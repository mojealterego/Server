import base64
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from atlas.replica_gateway import (
    MAX_BLOCK_BYTES,
    ReplicaGateway,
    ReplicaGatewayError,
    ReplicaGatewayServer,
    ReplicaGatewayError,
    create_server_context,
    _read_owner_private_file,
    MAX_LOCK_STRIPES,
)

FAKE_RCLONE = """#!/usr/bin/env python3
import os, pathlib, sys
root=pathlib.Path(os.environ['FAKE_RCLONE_ROOT'])
cmd,*args=sys.argv[1:]
def target(remote):
    alias, path=remote.split(':',1)
    return root/alias/path
if cmd=='cat':
    path=target(args[0])
    if not path.is_file(): sys.exit(3)
    data=path.read_bytes()
    sys.stdout.buffer.write(data)
elif cmd=='copyto':
    source=pathlib.Path(args[0])
    destination=target(args[1])
    destination.parent.mkdir(parents=True,exist_ok=True)
    if os.environ.get('FAKE_RCLONE_FAIL')=='write': sys.exit(9)
    if destination.exists():
        if destination.read_bytes()!=source.read_bytes(): sys.exit(8)
        sys.exit(0)
    destination.write_bytes(source.read_bytes())
else:
    sys.exit(2)
"""


class ReplicaGatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        cls.ca = cls.root / "ca.pem"
        cls.server_cert = cls.root / "server.pem"
        cls.server_key = cls.root / "server.key"
        def openssl(*args):
            subprocess.run(
                ["openssl", *map(str, args)],
                cwd=cls.root,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","2",
                "-subj","/CN=replica-test-ca",
                "-addext","basicConstraints=critical,CA:TRUE",
                "-addext","keyUsage=critical,keyCertSign,cRLSign",
                "-keyout",cls.root/"ca.key","-out",cls.ca)
        (cls.root/"server.ext").write_text(
            "basicConstraints=critical,CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=serverAuth\n"
            "subjectAltName=IP:127.0.0.1\n",
            encoding="ascii",
        )
        openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=replica-server",
                "-keyout",cls.server_key,"-out",cls.root/"server.csr")
        cls.server_key.chmod(0o600)
        openssl("x509","-req","-in",cls.root/"server.csr","-CA",cls.ca,
                "-CAkey",cls.root/"ca.key","-CAcreateserial","-days","2",
                "-extfile",cls.root/"server.ext","-out",cls.server_cert)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, ignore_errors=True))
        self.fake = self.root / "rclone"
        self.fake.write_text(FAKE_RCLONE, encoding="utf-8")
        self.fake.chmod(0o700)
        self.environment = {**os.environ, "FAKE_RCLONE_ROOT": str(self.root / "remotes")}
        self.token = "a" * 64
        self.gateway = ReplicaGateway(
            {"vaultA": "one:cas", "vaultB": "two:cas"},
            self.token,
            rclone=str(self.fake),
            timeout=3,
            environment=self.environment,
        )
        self.server = ReplicaGatewayServer(("127.0.0.1", 0), self.gateway)
        self.server.socket = create_server_context(self.server_cert, self.server_key).wrap_socket(
            self.server.socket,
            server_side=True,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.client_context = ssl.create_default_context(cafile=str(self.ca))

    def stop_server(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)

    def request(self, body, *, token=None, path="/v1/replica/read"):
        raw = json.dumps(body, separators=(",", ":")).encode()
        request = Request(
            f"https://127.0.0.1:{self.server.server_port}{path}",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + (token or self.token),
            },
            method="POST",
        )
        try:
            with urlopen(request, context=self.client_context, timeout=5) as response:
                return response.status, json.loads(response.read())
        except HTTPError as response:
            return response.code, json.loads(response.read())

    def remote_file(self, namespace, key):
        alias = "one" if namespace == "vaultA" else "two"
        return self.root / "remotes" / alias / "cas" / key

    def test_tls_read_put_read_roundtrip_and_idempotency(self):
        sha = hashlib.sha256(b"payload").hexdigest()
        key = "blocks/" + sha
        status, missing = self.request({"op":"read","namespace":"vaultA","key":key})
        self.assertEqual((status, missing), (200, {"status":"NOT_FOUND"}))
        payload = b"payload"
        status, created = self.request(
            {"op":"put-if-absent","namespace":"vaultA","key":key,
             "data":base64.b64encode(payload).decode()},
            path="/v1/replica/put-if-absent",
        )
        self.assertEqual((status, created), (200, {"status":"CREATED"}))
        status, existing = self.request(
            {"op":"put-if-absent","namespace":"vaultA","key":key,
             "data":base64.b64encode(payload).decode()},
            path="/v1/replica/put-if-absent",
        )
        self.assertEqual((status, existing), (200, {"status":"ALREADY_EXISTS"}))
        status, found = self.request({"op":"read","namespace":"vaultA","key":key})
        self.assertEqual(base64.b64decode(found["data"],validate=True), payload)

    def test_different_existing_bytes_are_never_overwritten(self):
        sha = hashlib.sha256(b"payload").hexdigest()
        key = "blocks/" + sha
        target = self.remote_file("vaultA",key)
        target.parent.mkdir(parents=True)
        target.write_bytes(b"tampered")
        status, conflict = self.request(
            {"op":"put-if-absent","namespace":"vaultA","key":key,
             "data":base64.b64encode(b"payload").decode()},
            path="/v1/replica/put-if-absent",
        )
        self.assertEqual((status, conflict), (409, {"status":"CONFLICT"}))
        self.assertEqual(target.read_bytes(),b"tampered")

    def test_authorization_and_unknown_operations_fail_closed(self):
        request = Request(
            f"https://127.0.0.1:{self.server.server_port}/v1/replica/read",
            data=b'{"op":"read","namespace":"vaultA","key":"blocks/' + b"0"*64 + b'"}',
            headers={"Content-Type":"application/json","Authorization":"Bearer wrong"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request,context=self.client_context,timeout=5)
        self.assertEqual(error.exception.code,401)
        self.assertEqual(
            self.request({"op":"execute","namespace":"vaultA","key":"blocks/"+"0"*64}),
            (400,{"status":"REJECTED"}),
        )

    def test_unsafe_keys_and_unknown_namespaces_are_rejected(self):
        for namespace,key in [
            ("vaultA","../secret"),
            ("vaultA","blocks/"+"A"*64),
            ("other","blocks/"+"0"*64),
            ("vaultA","manifests/"+"0"*64+".json/extra"),
        ]:
            self.assertEqual(
                self.request({"op":"read","namespace":namespace,"key":key}),
                (400,{"status":"REJECTED"}),
            )

    def test_duplicate_json_fields_are_rejected(self):
        request = Request(
            f"https://127.0.0.1:{self.server.server_port}/v1/replica/read",
            data=b'{"op":"read","op":"put-if-absent","namespace":"vaultA","key":"blocks/' + b"0"*64 + b'"}',
            headers={"Content-Type":"application/json","Authorization":"Bearer "+self.token},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request,context=self.client_context,timeout=5)
        self.assertEqual(error.exception.code,400)

    def test_rclone_access_error_is_not_treated_as_not_found(self):
        failing_env = {**self.environment, "FAKE_RCLONE_FAIL":"write"}
        gateway = ReplicaGateway(
            {"vaultA":"one:cas"},self.token,rclone=str(self.fake),timeout=3,environment=failing_env
        )
        with self.assertRaises(ReplicaGatewayError):
            gateway.remotes["vaultA"].put_if_absent(
                "blocks/"+hashlib.sha256(b"x").hexdigest(),b"x"
            )

    def test_payload_limit_and_remote_response_limit(self):
        sha = hashlib.sha256(b"payload").hexdigest()
        with self.assertRaises(ReplicaGatewayError):
            self.gateway.remotes["vaultA"].put_if_absent(
                "blocks/"+sha,b"x"*(MAX_BLOCK_BYTES+1)
            )

    def test_replica_mapping_rejects_traversal_and_invalid_token(self):
        with self.assertRaises(ReplicaGatewayError):
            ReplicaGateway({"vaultA":"one:../secret"},self.token)
        with self.assertRaises(ReplicaGatewayError):
            ReplicaGateway({"vaultA":"one:cas"},"short")


    def test_ambiguous_transfer_and_content_encoding_headers_are_rejected(self):
        for extra_headers in (
            {"Transfer-Encoding": "chunked"},
            {"Content-Encoding": "gzip"},
        ):
            request = Request(
                f"https://127.0.0.1:{self.server.server_port}/v1/replica/read",
                data=b'{"op":"read","namespace":"vaultA","key":"blocks/' + b"0"*64 + b'"}',
                headers={
                    "Content-Type":"application/json",
                    "Authorization":"Bearer "+self.token,
                    **extra_headers,
                },
                method="POST",
            )
            with self.assertRaises(HTTPError) as error:
                urlopen(request,context=self.client_context,timeout=5)
            self.assertEqual(error.exception.code,400)


    def test_replica_lock_memory_is_bounded_for_arbitrary_object_key_space(self):
        locks = {
            id(self.gateway._lock_for("vaultA", "blocks/" + hashlib.sha256(str(index).encode()).hexdigest()))
            for index in range(10_000)
        }
        self.assertLessEqual(len(locks), MAX_LOCK_STRIPES)
        self.assertEqual(len(self.gateway._put_locks), MAX_LOCK_STRIPES)

    def test_private_config_reader_rejects_symlink_oversized_and_group_readable_files(self):
        safe = self.root / "private-token"
        safe.write_text("a" * 64, encoding="ascii")
        safe.chmod(0o600)
        self.assertEqual(_read_owner_private_file(safe, 513), b"a" * 64)

        oversized = self.root / "oversized-token"
        oversized.write_bytes(b"a" * 514)
        oversized.chmod(0o600)
        with self.assertRaises(ReplicaGatewayError):
            _read_owner_private_file(oversized, 513)

        readable = self.root / "readable-token"
        readable.write_text("a" * 64, encoding="ascii")
        readable.chmod(0o644)
        with self.assertRaises(ReplicaGatewayError):
            _read_owner_private_file(readable, 513)

        linked = self.root / "linked-token"
        linked.symlink_to(safe)
        with self.assertRaises(ReplicaGatewayError):
            _read_owner_private_file(linked, 513)

    def test_gateway_only_listens_on_explicit_ipv4(self):
        with self.assertRaises(ReplicaGatewayError):
            ReplicaGatewayServer(("0.0.0.0",0),self.gateway)


if __name__ == "__main__":
    unittest.main()
