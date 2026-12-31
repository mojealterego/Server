#!/usr/bin/env python3
"""Sovereign local CAS gateway: a production-safe Rclone replacement.

The service owns its storage roots and never invokes a shell, Rclone, or an
arbitrary filesystem path. It exposes the same bounded read/put-if-absent
contract as atlas.replica_gateway and adds an operator-only Ed25519 receipt
endpoint. It is intentionally stdlib-only so it can run on a VPS or Termux.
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
import ssl
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

try:
    from replication_receipt import public_key_for_private, write_or_verify_receipt
except ImportError:  # package execution
    from atlas.replication_receipt import public_key_for_private, write_or_verify_receipt

MAX_BLOCK_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 512 * 1024
MAX_REQUEST_BYTES = 6 * 1024 * 1024
MAX_CONFIG_BYTES = 64 * 1024
NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
BLOCK_KEY = re.compile(r"blocks/[0-9a-f]{64}\Z")
MANIFEST_KEY = re.compile(r"manifests/[0-9a-f]{64}\.json\Z")


class NativeCasError(ValueError):
    pass


def _read_private(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise NativeCasError("private file must be a regular file")
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > limit:
        raise NativeCasError("private file must be owner-only and bounded")
    return path.read_bytes()


def _json(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"), parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise NativeCasError("invalid JSON") from exc
    if not isinstance(value, dict):
        raise NativeCasError("JSON object required")
    return value


def _key_limit(key: str) -> int:
    if BLOCK_KEY.fullmatch(key):
        return MAX_BLOCK_BYTES
    if MANIFEST_KEY.fullmatch(key):
        return MAX_MANIFEST_BYTES
    raise NativeCasError("CAS key outside immutable namespace")


class NativeCasStore:
    def __init__(self, roots: dict[str, str]) -> None:
        if not 1 <= len(roots) <= 8:
            raise NativeCasError("one to eight namespaces required")
        self.roots: dict[str, Path] = {}
        for namespace, root in roots.items():
            if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace):
                raise NativeCasError("invalid namespace")
            path = Path(root).resolve()
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
                raise NativeCasError("CAS root must be owner-only")
            self.roots[namespace] = path
        self._locks = tuple(threading.Lock() for _ in range(64))

    def _target(self, namespace: str, key: str) -> tuple[Path, int]:
        if namespace not in self.roots:
            raise NativeCasError("unknown namespace")
        limit = _key_limit(key)
        root = self.roots[namespace]
        target = (root / key).resolve()
        if target.parent != (root / key).parent.resolve() or not str(target).startswith(str(root) + os.sep):
            raise NativeCasError("path escape")
        return target, limit

    def _lock(self, namespace: str, key: str) -> threading.Lock:
        return self._locks[int.from_bytes(hashlib.sha256((namespace + "\\0" + key).encode()).digest()[:4], "big") % len(self._locks)]

    def read(self, namespace: str, key: str) -> bytes | None:
        target, limit = self._target(namespace, key)
        try:
            data = target.read_bytes()
        except FileNotFoundError:
            return None
        if len(data) > limit:
            raise NativeCasError("stored object exceeds bound")
        return data

    def put_if_absent(self, namespace: str, key: str, data: bytes) -> str:
        target, limit = self._target(namespace, key)
        if not isinstance(data, bytes) or len(data) > limit:
            raise NativeCasError("payload exceeds bound")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._lock(namespace, key):
            existing = self.read(namespace, key)
            if existing is not None:
                if hmac.compare_digest(existing, data):
                    return "ALREADY_EXISTS"
                raise FileExistsError("immutable CAS conflict")
            temporary = target.parent / ("." + target.name + "." + str(os.getpid()) + ".tmp")
            descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, target)
                directory = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                temporary.unlink(missing_ok=True)
            if self.read(namespace, key) != data:
                raise NativeCasError("read-back mismatch")
            return "CREATED"


class NativeCasGateway:
    def __init__(self, store: NativeCasStore, token: str, receipt_dir: Path | None = None, receipt_key: Path | None = None) -> None:
        if not re.fullmatch(r"[A-Za-z0-9._~-]{32,512}", token):
            raise NativeCasError("invalid bearer token")
        self.store = store
        self.token = token.encode("ascii")
        self.receipt_dir = receipt_dir
        self.receipt_key = receipt_key
        if receipt_dir is not None:
            receipt_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    def authorized(self, value: str | None) -> bool:
        return isinstance(value, str) and value.startswith("Bearer ") and hmac.compare_digest(self.token, value[7:].encode("utf-8"))

    def handle(self, request: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if set(request) < {"op", "namespace", "key"}:
            return 400, {"status": "REJECTED"}
        op, namespace, key = request.get("op"), request.get("namespace"), request.get("key")
        try:
            if op == "read":
                if set(request) != {"op", "namespace", "key"}:
                    return 400, {"status": "REJECTED"}
                data = self.store.read(namespace, key)
                if data is None:
                    return 200, {"status": "NOT_FOUND"}
                return 200, {"status": "FOUND", "data": base64.b64encode(data).decode("ascii")}
            if op == "put-if-absent":
                if set(request) != {"op", "namespace", "key", "data"}:
                    return 400, {"status": "REJECTED"}
                data = base64.b64decode(request["data"], validate=True)
                result = self.store.put_if_absent(namespace, key, data)
                return 200, {"status": result}
            return 400, {"status": "REJECTED"}
        except FileExistsError:
            return 409, {"status": "CONFLICT"}
        except (NativeCasError, ValueError, TypeError):
            return 400, {"status": "REJECTED"}


class Handler(BaseHTTPRequestHandler):
    server: "Server"
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *args: Any) -> None:
        return

    def _reply(self, status: int, value: dict[str, Any]) -> None:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health": self._reply(200, {"status": "OK", "backend": "native-cas"})
        else: self._reply(404, {"status": "NOT_FOUND"})

    def do_POST(self) -> None:
        if self.path not in ("/v1/replica/read", "/v1/replica/put-if-absent", "/v1/replica/receipt"):
            self._reply(404, {"status": "NOT_FOUND"}); return
        if not self.server.gateway.authorized(self.headers.get("Authorization")):
            self._reply(401, {"status": "UNAUTHORIZED"}); return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if length <= 0 or length > MAX_REQUEST_BYTES or self.headers.get("Transfer-Encoding"):
                raise NativeCasError("invalid request framing")
            request = _json(self.rfile.read(length))
            if self.path == "/v1/replica/receipt":
                gateway = self.server.gateway
                if gateway.receipt_dir is None or gateway.receipt_key is None or set(request) != {"artifact_sha256", "manifest_sha256", "size_bytes", "replicas"}:
                    raise NativeCasError("receipt signing is not configured")
                if not re.fullmatch(r"[0-9a-f]{64}", request["artifact_sha256"]):
                    raise NativeCasError("invalid artifact digest")
                target = gateway.receipt_dir / (request["artifact_sha256"] + ".json")
                envelope = write_or_verify_receipt(target, {"sha256": request["artifact_sha256"], "manifest_sha256": request["manifest_sha256"], "size_bytes": request["size_bytes"], "replicas": request["replicas"]}, gateway.receipt_key)
                self._reply(200, {"status": "SIGNED", "receipt": target.name, "public_key": envelope["public_key"]})
                return
            status, value = self.server.gateway.handle(request)
            self._reply(status, value)
        except (NativeCasError, ValueError, ConnectionError):
            self._reply(400, {"status": "REJECTED"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    def __init__(self, address: tuple[str, int], gateway: NativeCasGateway) -> None:
        ip = ipaddress.ip_address(address[0])
        if ip.version != 4 or ip.is_unspecified or ip.is_multicast:
            raise NativeCasError("explicit IPv4 bind required")
        self.gateway = gateway
        super().__init__(address, Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--roots", type=Path, required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--receipt-dir", type=Path)
    parser.add_argument("--receipt-key", type=Path)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8446)
    args = parser.parse_args(argv)
    config = _json(_read_private(args.roots, MAX_CONFIG_BYTES))
    token = _read_private(args.token_file, 513).decode("ascii").strip()
    if bool(args.receipt_dir) != bool(args.receipt_key):
        raise NativeCasError("--receipt-dir and --receipt-key must be supplied together")
    gateway = NativeCasGateway(NativeCasStore(config["roots"]), token, args.receipt_dir, args.receipt_key)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.minimum_version = ssl.TLSVersion.TLSv1_3; context.maximum_version = ssl.TLSVersion.TLSv1_3; context.load_cert_chain(args.cert, args.key)
    server = Server((args.bind, args.port), gateway); server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"native-cas listening on {server.server_address}", flush=True); server.serve_forever(); return 0


if __name__ == "__main__":
    raise SystemExit(main())

