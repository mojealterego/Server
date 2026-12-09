"""Pinned, bounded HTTPS bridge from the Android client to operator-owned Rclone CAS remotes.

Only immutable CAS block/manifest keys are accepted. This service does not expose
arbitrary Rclone commands, paths, shell execution, or filesystem browsing.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import ssl
import stat
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MAX_BLOCK_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 512 * 1024
MAX_REQUEST_BYTES = 6 * 1024 * 1024
MAX_CONFIG_BYTES = 64 * 1024
MAX_TOKEN_FILE_BYTES = 513
MAX_LOCK_STRIPES = 64
MAX_TIMEOUT_SECONDS = 120
NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
REMOTE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z")
BLOCK_KEY = re.compile(r"blocks/[0-9a-f]{64}\Z")
MANIFEST_KEY = re.compile(r"manifests/[0-9a-f]{64}\.json\Z")


class ReplicaGatewayError(ValueError):
    pass


class RemoteMissing(ReplicaGatewayError):
    pass


def _read_owner_private_file(path: Path, limit: int) -> bytes:
    if type(limit) is not int or not 1 <= limit <= MAX_CONFIG_BYTES:
        raise ReplicaGatewayError("Invalid private file size limit.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as failure:
        raise ReplicaGatewayError("Private configuration file could not be opened safely.") from failure
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_size > limit
        ):
            raise ReplicaGatewayError("Private configuration file must be owner-only, regular and bounded.")
        content = bytearray()
        while len(content) <= limit:
            part = os.read(descriptor, min(65536, limit + 1 - len(content)))
            if not part:
                break
            content.extend(part)
        if len(content) > limit:
            raise ReplicaGatewayError("Private configuration file exceeds its byte limit.")
        return bytes(content)
    finally:
        os.close(descriptor)


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReplicaGatewayError("Duplicate JSON field.")
        result[key] = value
    return result


def _invalid_constant(_: str) -> None:
    raise ReplicaGatewayError("Non-finite JSON number refused.")


def _read_json(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_invalid_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as failure:
        raise ReplicaGatewayError("Invalid JSON request.") from failure
    if not isinstance(value, dict):
        raise ReplicaGatewayError("JSON request must be an object.")
    return value


def _canonical_remote(value: str) -> str:
    if not isinstance(value, str) or len(value) > 512 or not REMOTE.fullmatch(value):
        raise ReplicaGatewayError("Invalid configured Rclone remote.")
    return value


def _object_key(value: str) -> tuple[str, int]:
    if not isinstance(value, str):
        raise ReplicaGatewayError("Object key must be text.")
    if BLOCK_KEY.fullmatch(value):
        return value, MAX_BLOCK_BYTES
    if MANIFEST_KEY.fullmatch(value):
        return value, MAX_MANIFEST_BYTES
    raise ReplicaGatewayError("Object key is outside the CAS namespace.")


class RcloneReplica:
    def __init__(
        self,
        remote_root: str,
        *,
        rclone: str = "rclone",
        timeout: int = 30,
        environment: dict[str, str] | None = None,
    ) -> None:
        self.remote_root = _canonical_remote(remote_root)
        if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT_SECONDS:
            raise ReplicaGatewayError("Invalid Rclone operation timeout.")
        if not isinstance(rclone, str) or not rclone or len(rclone) > 1024:
            raise ReplicaGatewayError("Invalid Rclone executable.")
        self.rclone = rclone
        self.timeout = timeout
        self.environment = dict(environment) if environment is not None else os.environ.copy()

    def _path(self, key: str) -> str:
        checked, _ = _object_key(key)
        return self.remote_root + "/" + checked

    def read(self, key: str, limit: int) -> bytes:
        _, key_limit = _object_key(key)
        if type(limit) is not int or not 0 <= limit <= key_limit:
            raise ReplicaGatewayError("Invalid Rclone read bound.")
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                [self.rclone, "cat", self._path(key)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=self.environment,
                shell=False,
            )
            if process.stdout is None:
                raise ReplicaGatewayError("Rclone output pipe is unavailable.")
            deadline = time.monotonic() + self.timeout
            output = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("Rclone read timed out.")
                    part = os.read(process.stdout.fileno(), min(65536, limit + 1 - len(output)))
                    if not part:
                        break
                    output.extend(part)
                    if len(output) > limit:
                        raise ReplicaGatewayError("Rclone response exceeds its byte limit.")
            remaining = deadline - time.monotonic()
            return_code = process.wait(timeout=max(0.01, remaining))
            if return_code in (3, 4) and not output:
                raise RemoteMissing("CAS object does not exist.")
            if return_code != 0:
                raise ReplicaGatewayError("Rclone read failed.")
            return bytes(output)
        except RemoteMissing:
            raise
        except (OSError, subprocess.SubprocessError, TimeoutError) as failure:
            raise ReplicaGatewayError("Rclone read failed.") from failure
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                if process.stdout is not None:
                    process.stdout.close()

    def put_if_absent(self, key: str, payload: bytes) -> str:
        _, key_limit = _object_key(key)
        if not isinstance(payload, bytes) or len(payload) > key_limit:
            raise ReplicaGatewayError("CAS payload exceeds its byte limit.")
        try:
            existing = self.read(key, key_limit)
        except RemoteMissing:
            existing = None
        if existing is not None:
            if hmac.compare_digest(hashlib.sha256(existing).digest(), hashlib.sha256(payload).digest()) and existing == payload:
                return "ALREADY_EXISTS"
            raise FileExistsError("Remote CAS object already contains different bytes.")

        with tempfile.TemporaryDirectory(prefix="newgpt-replica-") as directory:
            source = Path(directory) / "payload"
            descriptor = os.open(source, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                result = subprocess.run(
                    [self.rclone, "copyto", str(source), self._path(key), "--immutable"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=self.environment,
                    shell=False,
                    timeout=self.timeout,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as failure:
                raise ReplicaGatewayError("Rclone upload failed.") from failure
            if result.returncode != 0:
                # The remote may have committed the immutable object before a lost reply.
                # Only identical read-back converts this ambiguous outcome to success.
                try:
                    after_error = self.read(key, key_limit)
                except ReplicaGatewayError as failure:
                    raise ReplicaGatewayError("Rclone upload outcome is unknown.") from failure
                if after_error != payload:
                    raise ReplicaGatewayError("Rclone upload failed or conflicted.")
                return "ALREADY_EXISTS"

        read_back = self.read(key, key_limit)
        if not hmac.compare_digest(hashlib.sha256(read_back).digest(), hashlib.sha256(payload).digest()) or read_back != payload:
            raise ReplicaGatewayError("Rclone upload read-back mismatch.")
        return "CREATED"


class ReplicaGateway:
    def __init__(
        self,
        remotes: dict[str, str],
        token: str,
        *,
        rclone: str = "rclone",
        timeout: int = 30,
        environment: dict[str, str] | None = None,
    ) -> None:
        if not isinstance(remotes, dict) or not 1 <= len(remotes) <= 8:
            raise ReplicaGatewayError("Configure between one and eight replica namespaces.")
        if not isinstance(token, str) or not 32 <= len(token) <= 512:
            raise ReplicaGatewayError("Bearer token must contain 32..512 characters.")
        if not re.fullmatch(r"[A-Za-z0-9._~-]{32,512}", token):
            raise ReplicaGatewayError("Bearer token contains unsupported characters.")
        if len(set(remotes)) != len(remotes):
            raise ReplicaGatewayError("Replica namespaces must be unique.")
        self.token = token.encode("ascii")
        self.remotes = {
            namespace: RcloneReplica(
                root,
                rclone=rclone,
                timeout=timeout,
                environment=environment,
            )
            for namespace, root in remotes.items()
            if isinstance(namespace, str) and NAMESPACE.fullmatch(namespace)
        }
        if len(self.remotes) != len(remotes):
            raise ReplicaGatewayError("Replica namespace is invalid.")
        # A fixed number of lock stripes bounds memory independently of the
        # number of unique object keys. Hash collisions only serialize unrelated
        # writes; they never weaken same-key no-overwrite protection.
        self._put_locks = tuple(threading.Lock() for _ in range(MAX_LOCK_STRIPES))

    def _lock_for(self, namespace: str, key: str) -> threading.Lock:
        identity = (namespace + "\\0" + key).encode("utf-8")
        stripe = int.from_bytes(hashlib.sha256(identity).digest()[:4], "big") % MAX_LOCK_STRIPES
        return self._put_locks[stripe]

    def authorize(self, supplied: str | None) -> bool:
        if not isinstance(supplied, str) or not supplied.startswith("Bearer "):
            return False
        candidate = supplied[7:].encode("utf-8")
        return hmac.compare_digest(self.token, candidate)

    def handle(self, request: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if not isinstance(request, dict):
            return 400, {"status": "REJECTED"}
        operation = request.get("op")
        namespace = request.get("namespace")
        key = request.get("key")
        if not isinstance(namespace, str) or namespace not in self.remotes:
            return 400, {"status": "REJECTED"}
        try:
            checked_key, limit = _object_key(key)
        except ReplicaGatewayError:
            return 400, {"status": "REJECTED"}
        remote = self.remotes[namespace]
        if operation == "read":
            if set(request) != {"op", "namespace", "key"}:
                return 400, {"status": "REJECTED"}
            try:
                data = remote.read(checked_key, limit)
            except RemoteMissing:
                return 200, {"status": "NOT_FOUND"}
            except ReplicaGatewayError:
                return 502, {"status": "UNAVAILABLE"}
            return 200, {"status": "FOUND", "data": base64.b64encode(data).decode("ascii")}

        if operation == "put-if-absent":
            if set(request) != {"op", "namespace", "key", "data"}:
                return 400, {"status": "REJECTED"}
            encoded = request.get("data")
            if not isinstance(encoded, str) or len(encoded) > ((limit + 2) // 3) * 4 + 8:
                return 413, {"status": "REJECTED"}
            try:
                payload = base64.b64decode(encoded, validate=True)
            except (ValueError, TypeError):
                return 400, {"status": "REJECTED"}
            if len(payload) > limit:
                return 413, {"status": "REJECTED"}
            with self._lock_for(namespace, checked_key):
                try:
                    result = remote.put_if_absent(checked_key, payload)
                except FileExistsError:
                    return 409, {"status": "CONFLICT"}
                except ReplicaGatewayError:
                    return 502, {"status": "UNAVAILABLE"}
            return 200, {"status": result}

        return 400, {"status": "REJECTED"}


def create_server_context(cert_file: Path, key_file: Path) -> ssl.SSLContext:
    cert_file, key_file = Path(cert_file), Path(key_file)
    if cert_file.is_symlink() or not cert_file.is_file():
        raise ReplicaGatewayError("TLS certificate must be a regular file.")
    if key_file.is_symlink() or not key_file.is_file():
        raise ReplicaGatewayError("TLS private key must be a regular file.")
    key_stat = key_file.stat()
    if key_stat.st_uid != os.getuid() or key_stat.st_mode & 0o077:
        raise ReplicaGatewayError("TLS private key must be owner-only.")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(str(cert_file), str(key_file))
    context.num_tickets = 0
    return context


class ReplicaGatewayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 16

    def __init__(
        self,
        address: tuple[str, int],
        gateway: ReplicaGateway,
        *,
        allow_network: bool = False,
    ):
        bind, port = address
        try:
            ip = ipaddress.ip_address(bind)
        except ValueError as failure:
            raise ReplicaGatewayError("Bind must be an explicit IPv4 address.") from failure
        if ip.version != 4 or ip.is_unspecified or ip.is_multicast:
            raise ReplicaGatewayError("Wildcard, multicast and IPv6 binds are not supported.")
        if not ip.is_loopback and not allow_network:
            raise ReplicaGatewayError("Non-loopback bind requires explicit network opt-in.")
        # Port zero is reserved for ephemeral localhost test fixtures. The CLI
        # validates operator-facing ports as 1..65535 before constructing the server.
        if type(port) is not int or not 0 <= port <= 65535:
            raise ReplicaGatewayError("Invalid TCP port.")
        self.gateway = gateway
        super().__init__(address, ReplicaGatewayHandler)


class ReplicaGatewayHandler(BaseHTTPRequestHandler):
    server: ReplicaGatewayServer
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, _format: str, *args: Any) -> None:
        # Never log Authorization, namespace paths, object digests or payload metadata.
        return

    def _reply(self, status: int, value: dict[str, Any]) -> None:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._reply(200, {"status": "OK"})
        else:
            self._reply(404, {"status": "NOT_FOUND"})

    def do_POST(self) -> None:
        if self.path not in ("/v1/replica/read", "/v1/replica/put-if-absent"):
            self._reply(404, {"status": "NOT_FOUND"})
            return
        authorization = self.headers.get_all("Authorization", [])
        if len(authorization) != 1 or not self.server.gateway.authorize(authorization[0]):
            self._reply(401, {"status": "UNAUTHORIZED"})
            return
        content_types = self.headers.get_all("Content-Type", [])
        lengths = self.headers.get_all("Content-Length", [])
        transfer_encodings = self.headers.get_all("Transfer-Encoding", [])
        content_encodings = self.headers.get_all("Content-Encoding", [])
        if (
            len(content_types) != 1
            or content_types[0].split(";", 1)[0].strip().lower() != "application/json"
            or len(lengths) != 1
            or transfer_encodings
            or (content_encodings and content_encodings != ["identity"])
        ):
            self._reply(400, {"status": "REJECTED"})
            return
        try:
            length = int(lengths[0])
        except ValueError:
            self._reply(400, {"status": "REJECTED"})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._reply(413, {"status": "REJECTED"})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                self._reply(400, {"status": "REJECTED"})
                return
            request = _read_json(raw)
            status, result = self.server.gateway.handle(request)
            self._reply(status, result)
        except (ReplicaGatewayError, BrokenPipeError, ConnectionError):
            self._reply(400, {"status": "REJECTED"})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remotes", type=Path, required=True, help="Private JSON namespace-to-Rclone-root map.")
    parser.add_argument("--token-file", type=Path, required=True, help="Owner-only bearer token file.")
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8446)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--rclone", default="rclone")
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args(argv)
    try:
        bind = ipaddress.ip_address(args.bind)
        if bind.version != 4 or bind.is_unspecified or bind.is_multicast:
            raise ReplicaGatewayError("Bind must be an explicit, assigned IPv4 address.")
        if not bind.is_loopback and not args.allow_network:
            raise ReplicaGatewayError("Non-loopback bind requires explicit --allow-network.")
        if type(args.port) is not int or not 1 <= args.port <= 65535:
            raise ReplicaGatewayError("Invalid TCP port.")
        token_raw = _read_owner_private_file(args.token_file, MAX_TOKEN_FILE_BYTES)
        try:
            token = token_raw.decode("ascii").strip()
        except UnicodeDecodeError as failure:
            raise ReplicaGatewayError("Token file must contain ASCII bearer token text.") from failure
        remotes_raw = _read_owner_private_file(args.remotes, MAX_CONFIG_BYTES)
        raw_config = _read_json(remotes_raw)
        if set(raw_config) != {"replicas"} or not isinstance(raw_config["replicas"], dict):
            raise ReplicaGatewayError("Remote configuration must contain only a replicas object.")
        gateway = ReplicaGateway(
            raw_config["replicas"],
            token,
            rclone=args.rclone,
            timeout=args.timeout,
        )
        server = ReplicaGatewayServer(
            (str(bind), args.port),
            gateway,
            allow_network=args.allow_network,
        )
        server.socket = create_server_context(args.cert, args.key).wrap_socket(
            server.socket, server_side=True
        )
        print("Replica gateway listening on " + str(server.server_address), flush=True)
        try:
            server.serve_forever(poll_interval=0.25)
        finally:
            server.server_close()
        return 0
    except (OSError, ValueError, ReplicaGatewayError, RecursionError) as failure:
        print("REPLICA GATEWAY ERROR: " + str(failure), file=__import__("sys").stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
