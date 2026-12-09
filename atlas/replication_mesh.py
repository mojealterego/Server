"""Mutually authenticated CAS replication gateway with monotonic resource fencing.

One authority process owns Rclone credentials and serializes every immutable write
against lease transitions. This is cross-host worker coordination through one
authority, not a quorum or multi-authority consensus protocol.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import socketserver
import sqlite3
import ssl
import stat
import struct
import sys
import tempfile
import threading
import time
from typing import Any

from .replication import KEY, Replica, ReplicationError, Missing, push, encode, validate_manifest

MAX_BLOCK = 4 * 1024 * 1024
MAX_MANIFEST = 512 * 1024
MAX_FRAME = 6 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{64}\Z")
RESOURCE = re.compile(r"artifact:([0-9a-f]{64})\Z")
REMOTE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z")
NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
NODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")


class ReplicationMeshError(ValueError):
    pass


class FenceBusy(ReplicationMeshError):
    pass


class FenceLost(ReplicationMeshError):
    pass


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReplicationMeshError("Duplicate JSON field.")
        result[key] = value
    return result


def _loads(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ReplicationMeshError("Invalid JSON frame.") from exc
    if not isinstance(value, dict):
        raise ReplicationMeshError("JSON frame must be an object.")
    return value


def _send(sock: socket.socket, value: dict[str, Any], deadline: float) -> None:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if not 1 <= len(raw) <= MAX_FRAME:
        raise ReplicationMeshError("Frame exceeds its byte limit.")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ReplicationMeshError("Frame deadline expired.")
    sock.settimeout(remaining)
    sock.sendall(struct.pack("!I", len(raw)) + raw)


def _read(sock: socket.socket, size: int, deadline: float) -> bytes:
    output = bytearray()
    while len(output) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ReplicationMeshError("Frame deadline expired.")
        sock.settimeout(remaining)
        part = sock.recv(min(65536, size - len(output)))
        if not part:
            raise ReplicationMeshError("Incomplete frame.")
        output.extend(part)
    return bytes(output)


def _recv(sock: socket.socket, deadline: float) -> dict[str, Any]:
    length, = struct.unpack("!I", _read(sock, 4, deadline))
    if not 1 <= length <= MAX_FRAME:
        raise ReplicationMeshError("Invalid frame length.")
    return _loads(_read(sock, length, deadline))


def _private_file(path: Path, limit: int = 65536) -> bytes:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise ReplicationMeshError("Private file could not be opened safely.") from exc
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > limit):
            raise ReplicationMeshError("Private file must be owner-only, regular and bounded.")
        initial = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        raw = bytearray()
        while len(raw) <= limit:
            part = os.read(fd, min(65536, limit + 1 - len(raw)))
            if not part:
                break
            raw.extend(part)
        after = os.fstat(fd)
        if len(raw) > limit or initial != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ReplicationMeshError("Private file changed or exceeded its limit.")
        return bytes(raw)
    finally:
        os.close(fd)


def _private_parent(path: Path) -> None:
    parent = Path(path).parent
    try:
        info = parent.lstat()
    except OSError as exc:
        raise ReplicationMeshError("Fence database parent is unavailable.") from exc
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ReplicationMeshError("Fence database parent must be owner-private (0700).")


def certificate_fingerprint(path: Path) -> str:
    try:
        pem = Path(path).read_text(encoding="ascii")
        der = ssl.PEM_cert_to_DER_cert(pem)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ReplicationMeshError("Cannot read TLS certificate for fingerprinting.") from exc
    return hashlib.sha256(der).hexdigest()


class FenceStore:
    """SQLite-backed increasing epoch and unguessable owner token per artifact."""

    def __init__(self, path: Path):
        self.path = Path(path)
        _private_parent(self.path)
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        self._check_file()
        db = self._connect()
        try:
            mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise ReplicationMeshError("SQLite WAL mode is required.")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("""CREATE TABLE IF NOT EXISTS fences(
                resource TEXT PRIMARY KEY, epoch INTEGER NOT NULL,
                owner TEXT NOT NULL, token_hash TEXT NOT NULL,
                expires_ns INTEGER NOT NULL, updated_ns INTEGER NOT NULL
            )""")
        finally:
            db.close()

    def _check_file(self) -> None:
        try:
            fd = os.open(self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        except OSError as exc:
            raise ReplicationMeshError("Fence DB could not be opened safely.") from exc
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o077):
                raise ReplicationMeshError("Fence DB must be owner-only regular file (0600).")
        finally:
            os.close(fd)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @contextmanager
    def _database(self):
        db = self._connect()
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def _resource(value: str) -> str:
        if not isinstance(value, str) or not RESOURCE.fullmatch(value):
            raise ReplicationMeshError("Invalid fenced resource.")
        return value

    @staticmethod
    def _ttl(value: int) -> int:
        if type(value) is not int or not 5 <= value <= 3600:
            raise ReplicationMeshError("Lease TTL must be 5..3600 seconds.")
        return value

    @staticmethod
    def _owner(value: str) -> str:
        if not isinstance(value, str) or not NODE.fullmatch(value):
            raise ReplicationMeshError("Invalid enrolled node identity.")
        return value

    @staticmethod
    def _token_hash(value: str) -> str:
        if not isinstance(value, str) or not 40 <= len(value) <= 128:
            raise FenceLost("Invalid fencing token.")
        return hashlib.sha256(value.encode("ascii", "strict")).hexdigest()

    def acquire(self, resource: str, owner: str, ttl: int) -> dict[str, Any]:
        resource, owner, ttl = self._resource(resource), self._owner(owner), self._ttl(ttl)
        now = time.time_ns()
        token = secrets.token_urlsafe(48)
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        expires = now + ttl * 1_000_000_000
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT epoch,expires_ns FROM fences WHERE resource=?", (resource,)).fetchone()
                if row is not None and row[1] > now:
                    raise FenceBusy("Artifact already has an active lease.")
                epoch = 1 if row is None else row[0] + 1
                db.execute("""INSERT INTO fences VALUES(?,?,?,?,?,?)
                    ON CONFLICT(resource) DO UPDATE SET epoch=excluded.epoch,
                    owner=excluded.owner,token_hash=excluded.token_hash,
                    expires_ns=excluded.expires_ns,updated_ns=excluded.updated_ns""",
                    (resource, epoch, owner, digest, expires, now))
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        return {"resource": resource, "owner": owner, "token": token, "epoch": epoch, "expires_ns": expires}

    def _owned(self, db: sqlite3.Connection, resource: str, owner: str,
               token: str, epoch: int) -> int:
        resource, owner = self._resource(resource), self._owner(owner)
        if type(epoch) is not int or epoch < 1:
            raise FenceLost("Invalid fencing epoch.")
        digest = self._token_hash(token)
        row = db.execute("SELECT epoch,owner,token_hash,expires_ns FROM fences WHERE resource=?", (resource,)).fetchone()
        if (row is None or row[0] != epoch or row[1] != owner
                or not hmac.compare_digest(row[2], digest) or row[3] <= time.time_ns()):
            raise FenceLost("Lease expired or fenced by a newer owner.")
        return row[3]

    def renew(self, lease: dict[str, Any], ttl: int) -> None:
        ttl = self._ttl(ttl)
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._owned(db, lease["resource"], lease["owner"], lease["token"], lease["epoch"])
                now = time.time_ns()
                db.execute("UPDATE fences SET expires_ns=?,updated_ns=? WHERE resource=? AND epoch=?",
                           (now + ttl * 1_000_000_000, now, lease["resource"], lease["epoch"]))
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction: db.execute("ROLLBACK")
                raise

    def release(self, lease: dict[str, Any]) -> None:
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._owned(db, lease["resource"], lease["owner"], lease["token"], lease["epoch"])
                now = time.time_ns()
                db.execute("UPDATE fences SET token_hash=?,expires_ns=0,updated_ns=? WHERE resource=? AND epoch=?",
                           (hashlib.sha256(b"released").hexdigest(), now, lease["resource"], lease["epoch"]))
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction: db.execute("ROLLBACK")
                raise

    def invalidate_active_leases(self) -> None:
        """Fence every token from a prior authority process before accepting clients."""
        now = time.time_ns()
        invalid_token_hash = hashlib.sha256(
            b"OMEGA replication authority startup invalidation v1" + secrets.token_bytes(32)
        ).hexdigest()
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    "UPDATE fences SET token_hash=?,expires_ns=0,updated_ns=?",
                    (invalid_token_hash, now),
                )
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def assert_active(self, resource: str, owner: str, token: str, epoch: int) -> None:
        with self._database() as db:
            self._owned(db, resource, owner, token, epoch)


class ReplicationFenceAuthority:
    """The sole Rclone writer; owns the monotonic fencing state and file locks."""

    def __init__(self, remotes: dict[str, str], pins: dict[str, str], db: Path,
                 *, rclone: str = "rclone", timeout: int = 30):
        if not isinstance(remotes, dict) or not 1 <= len(remotes) <= 8:
            raise ReplicationMeshError("Configure 1..8 replica namespaces.")
        self.remotes: dict[str, Replica] = {}
        roots: set[str] = set()
        for namespace, root in remotes.items():
            if (not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace)
                    or not isinstance(root, str) or len(root) > 512 or not REMOTE.fullmatch(root)
                    or root in roots):
                raise ReplicationMeshError("Invalid or duplicate Rclone namespace.")
            roots.add(root)
            self.remotes[namespace] = Replica(root, rclone=rclone, timeout=timeout)
        if not isinstance(pins, dict) or not 1 <= len(pins) <= 256:
            raise ReplicationMeshError("Configure 1..256 enrolled client certificate pins.")
        self.pins: dict[str, str] = {}
        for pin, owner in pins.items():
            if not isinstance(pin, str) or not HEX.fullmatch(pin) or not isinstance(owner, str) or not NODE.fullmatch(owner):
                raise ReplicationMeshError("Invalid client certificate enrollment.")
            self.pins[pin] = owner
        if len(set(self.pins.values())) != len(self.pins):
            raise ReplicationMeshError("Each node must have one enrolled certificate.")
        if type(timeout) is not int or not 1 <= timeout <= 60:
            raise ReplicationMeshError("Rclone timeout must be 1..60 seconds.")
        self.store = FenceStore(db)
        self.request_timeout = 15
        self._locks = tuple(threading.RLock() for _ in range(64))
        self._put_locks = tuple(threading.Lock() for _ in range(64))
        self.lock_fd: int | None = None

    @staticmethod
    def _stripe(locks: tuple[Any, ...], identity: str) -> Any:
        index = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:4], "big") % len(locks)
        return locks[index]

    def lock_authority(self) -> None:
        path = self.store.path.with_name(self.store.path.name + ".authority.lock")
        try:
            fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), 0o600)
        except OSError as exc:
            raise ReplicationMeshError("Authority lock could not be opened safely.") from exc
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            os.close(fd)
            raise ReplicationMeshError("Authority lock must be owner-private regular file.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise ReplicationMeshError("Another authority already owns this fence DB.") from exc
        self.lock_fd = fd
        try:
            # The DB may have been restored after a crash. Never accept leases
            # minted by the previous authority process after a new boot.
            self.store.invalidate_active_leases()
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None

    def _owner(self, cert: bytes) -> str | None:
        return self.pins.get(hashlib.sha256(cert).hexdigest()) if cert else None

    def handle(self, request: dict[str, Any], owner: str) -> tuple[int, dict[str, Any]]:
        if not isinstance(request, dict) or not isinstance(owner, str):
            return 400, {"status": "REJECTED"}
        op = request.get("op")
        if op == "namespaces":
            if set(request) != {"op"}:
                return 400, {"status": "REJECTED"}
            return 200, {
                "status": "NAMESPACES",
                "namespaces": {name: replica.root for name, replica in self.remotes.items()},
                "request_timeout": self.request_timeout,
            }
        if op == "read":
            if set(request) != {"op", "namespace", "key"}:
                return 400, {"status": "REJECTED"}
            ns, key = request["namespace"], request["key"]
            if not isinstance(ns, str) or ns not in self.remotes or not isinstance(key, str) or not KEY.fullmatch(key):
                return 400, {"status": "REJECTED"}
            limit = MAX_BLOCK if key.startswith("blocks/") else MAX_MANIFEST
            try:
                data = self.remotes[ns].read(key, limit)
            except Missing:
                return 200, {"status": "NOT_FOUND"}
            except ReplicationError:
                return 502, {"status": "UNAVAILABLE"}
            if len(data) > limit:
                return 502, {"status": "UNAVAILABLE"}
            return 200, {"status": "FOUND", "data": base64.b64encode(data).decode("ascii")}
        resource = request.get("resource")
        if not isinstance(resource, str) or not RESOURCE.fullmatch(resource):
            return 400, {"status": "REJECTED"}
        if op == "renew":
            # Heartbeats must remain available while a long immutable Rclone
            # put holds the resource lock. SQLite serializes renew vs expiry/
            # reclaim atomically; the token+epoch still fences stale owners.
            try:
                if set(request) != {"op", "resource", "token", "epoch", "ttl"}:
                    raise ReplicationMeshError("Invalid renew fields.")
                self.store.renew(
                    {"resource": resource, "owner": owner, "token": request["token"], "epoch": request["epoch"]},
                    request["ttl"],
                )
                return 200, {"status": "RENEWED"}
            except FenceLost:
                return 409, {"status": "FENCE_LOST"}
            except sqlite3.Error:
                return 503, {"status": "UNAVAILABLE"}
            except (ReplicationMeshError, ValueError, TypeError, KeyError, OverflowError):
                return 400, {"status": "REJECTED"}
        with self._stripe(self._locks, resource):
            try:
                if op == "acquire":
                    if set(request) != {"op", "resource", "ttl"}:
                        raise ReplicationMeshError("Invalid acquire fields.")
                    return 200, {"status": "GRANTED", **self.store.acquire(resource, owner, request["ttl"])}
                if op == "release":
                    if set(request) != {"op", "resource", "token", "epoch"}:
                        raise ReplicationMeshError("Invalid release fields.")
                    self.store.release({"resource": resource, "owner": owner, "token": request["token"], "epoch": request["epoch"]})
                    return 200, {"status": "RELEASED"}
                if op != "put-if-absent":
                    return 400, {"status": "REJECTED"}
                if set(request) != {"op", "resource", "token", "epoch", "namespace", "key", "data"}:
                    raise ReplicationMeshError("Invalid fenced write fields.")
                ns, key, encoded = request["namespace"], request["key"], request["data"]
                if not isinstance(ns, str) or ns not in self.remotes or not isinstance(key, str) or not KEY.fullmatch(key):
                    raise ReplicationMeshError("Invalid namespace or CAS key.")
                artifact_sha = resource.split(":", 1)[1]
                if key.startswith("manifests/") and key != "manifests/" + artifact_sha + ".json":
                    raise ReplicationMeshError("Manifest is outside the fenced artifact.")
                limit = MAX_BLOCK if key.startswith("blocks/") else MAX_MANIFEST
                if not isinstance(encoded, str) or len(encoded) > ((limit + 2) // 3) * 4 + 8:
                    raise ReplicationMeshError("CAS payload exceeds its bound.")
                data = base64.b64decode(encoded, validate=True)
                if not data or len(data) > limit:
                    raise ReplicationMeshError("CAS payload exceeds its bound.")
                if key.startswith("blocks/"):
                    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), key[7:]):
                        raise ReplicationMeshError("Block digest mismatch.")
                else:
                    manifest = _loads(data)
                    validate_manifest(manifest)
                    if manifest.get("sha256") != artifact_sha or encode(manifest) != data:
                        raise ReplicationMeshError("Manifest identity or canonical encoding mismatch.")
                token, epoch = request["token"], request["epoch"]
                self.store.assert_active(resource, owner, token, epoch)
                with self._stripe(self._put_locks, ns + "\0" + key):
                    # Acquire/release use the resource lock. Renewal is deliberately
                    # allowed during this long I/O section, but remains token+epoch
                    # checked and atomic in SQLite.
                    self.store.assert_active(resource, owner, token, epoch)
                    created = self.remotes[ns].ensure(key, data)
                return 200, {"status": "CREATED" if created else "ALREADY_EXISTS"}
            except FenceBusy:
                return 409, {"status": "BUSY"}
            except FenceLost:
                return 409, {"status": "FENCE_LOST"}
            except ReplicationError:
                return 502, {"status": "UNAVAILABLE"}
            except sqlite3.Error:
                return 503, {"status": "UNAVAILABLE"}
            except (ReplicationMeshError, ValueError, TypeError, KeyError, OverflowError):
                return 400, {"status": "REJECTED"}


def _context(ca: Path, cert: Path, key: Path, *, server: bool) -> ssl.SSLContext:
    if Path(cert).is_symlink() or not Path(cert).is_file():
        raise ReplicationMeshError("TLS certificate must be a regular file.")
    key_data = _private_file(Path(key), 1024 * 1024)
    if not key_data:
        raise ReplicationMeshError("TLS private key is empty.")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cafile=str(ca))
    # Load the exact bytes that passed O_NOFOLLOW/mode/link checks. Reopening
    # the operator path here would reintroduce a key-file TOCTOU window.
    with tempfile.TemporaryDirectory(prefix="omega-replication-tls-key-") as directory:
        staged_key = Path(directory) / "key.pem"
        descriptor = os.open(staged_key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(key_data)
            stream.flush()
            os.fsync(stream.fileno())
        ctx.load_cert_chain(str(cert), str(staged_key), password="")
    if not server:
        ctx.check_hostname = True
        ctx.hostname_checks_common_name = False
    else:
        ctx.num_tickets = 0
    return ctx


def create_server_context(ca: Path, cert: Path, key: Path) -> ssl.SSLContext:
    return _context(ca, cert, key, server=True)


def create_client_context(ca: Path, cert: Path, key: Path) -> ssl.SSLContext:
    return _context(ca, cert, key, server=False)


class MeshServer(socketserver.ThreadingTCPServer):
    # Do not release the cross-process authority flock while a handler is
    # inside an Rclone immutable write. server_close waits for live handlers.
    daemon_threads = False
    block_on_close = True
    allow_reuse_address = True
    request_queue_size = 16

    def __init__(self, address: tuple[str, int], authority: ReplicationFenceAuthority,
                 context: ssl.SSLContext, *, timeout: int = 15, max_clients: int = 8,
                 allow_network: bool = False):
        bind, port = address
        ip = ipaddress.IPv4Address(bind)
        if ip.is_unspecified or ip.is_multicast or (not ip.is_loopback and not allow_network):
            raise ReplicationMeshError("Network bind requires an explicit IPv4 and opt-in; wildcard refused.")
        if type(port) is not int or not 0 <= port <= 65535:
            raise ReplicationMeshError("Invalid TCP port.")
        if type(timeout) is not int or not 1 <= timeout <= 240 or type(max_clients) is not int or not 1 <= max_clients <= 32:
            raise ReplicationMeshError("Invalid server limits.")
        if context.verify_mode != ssl.CERT_REQUIRED or context.minimum_version != ssl.TLSVersion.TLSv1_3 or context.maximum_version != ssl.TLSVersion.TLSv1_3:
            raise ReplicationMeshError("TLS 1.3 and client certificates are mandatory.")
        self.authority, self.context, self.timeout = authority, context, timeout
        self.authority.request_timeout = timeout
        self.slots = threading.BoundedSemaphore(max_clients)
        super().__init__(address, MeshHandler)
        try:
            authority.lock_authority()
        except BaseException:
            super().server_close()
            raise

    def process_request(self, request: socket.socket, address: Any) -> None:
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request: socket.socket, address: Any) -> None:
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            self.authority.close()


class MeshHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: MeshServer = self.server
        deadline = time.monotonic() + server.timeout
        try:
            self.request.settimeout(server.timeout)
            with server.context.wrap_socket(self.request, server_side=True) as peer:
                if peer.version() != "TLSv1.3":
                    return
                cert = peer.getpeercert(binary_form=True)
                owner = server.authority._owner(cert)
                if owner is None:
                    return
                request = _recv(peer, deadline)
                status, result = server.authority.handle(request, owner)
                _send(peer, {"http_status": status, **result}, deadline)
        except (OSError, ValueError, ssl.SSLError, sqlite3.Error, RecursionError):
            return


class FenceClient:
    def __init__(self, host: str, port: int, context: ssl.SSLContext, server_pin: str, *, timeout: int = 15):
        if not isinstance(host, str) or not host or len(host) > 253:
            raise ReplicationMeshError("Invalid authority host.")
        if type(port) is not int or not 1 <= port <= 65535 or type(timeout) is not int or not 1 <= timeout <= 240:
            raise ReplicationMeshError("Invalid authority port or timeout.")
        if not isinstance(server_pin, str) or not HEX.fullmatch(server_pin):
            raise ReplicationMeshError("Invalid authority certificate pin.")
        if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname or context.minimum_version != ssl.TLSVersion.TLSv1_3 or context.maximum_version != ssl.TLSVersion.TLSv1_3:
            raise ReplicationMeshError("Unsafe mTLS client context.")
        self.host, self.port, self.context, self.pin, self.timeout = host, port, context, server_pin, timeout

    def request(self, value: dict[str, Any]) -> dict[str, Any]:
        deadline = time.monotonic() + self.timeout
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as raw:
                with self.context.wrap_socket(raw, server_hostname=self.host) as peer:
                    if peer.version() != "TLSv1.3":
                        raise ReplicationMeshError("TLS 1.3 negotiation failed.")
                    cert = peer.getpeercert(binary_form=True)
                    if not cert or not hmac.compare_digest(hashlib.sha256(cert).hexdigest(), self.pin):
                        raise ReplicationMeshError("Authority certificate pin mismatch.")
                    _send(peer, value, deadline)
                    response = _recv(peer, deadline)
            if not isinstance(response, dict) or type(response.get("http_status")) is not int:
                raise ReplicationMeshError("Invalid authority response.")
            status = response.pop("http_status")
            if status < 200 or status >= 300:
                if response.get("status") not in {"BUSY", "FENCE_LOST"}:
                    raise ReplicationMeshError(str(response.get("status", "Authority request failed.")))
            return response
        except ReplicationMeshError:
            raise
        except (OSError, ssl.SSLError, ValueError, KeyError, TypeError, RecursionError) as exc:
            raise ReplicationMeshError("mTLS authority request failed.") from exc

    def namespace_roots(self) -> dict[str, str]:
        response = self.request({"op": "namespaces"})
        values = response.get("namespaces")
        required_timeout = response.get("request_timeout")
        if response.get("status") != "NAMESPACES" or not isinstance(values, dict) or not 1 <= len(values) <= 8:
            raise ReplicationMeshError("Authority namespace inventory is invalid.")
        if type(required_timeout) is not int or not 1 <= required_timeout <= 240 or self.timeout < required_timeout:
            raise ReplicationMeshError("Worker timeout is shorter than the authority request deadline.")
        checked: dict[str, str] = {}
        for namespace, root in values.items():
            if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace) or not isinstance(root, str) or not REMOTE.fullmatch(root):
                raise ReplicationMeshError("Authority returned an invalid namespace root.")
            checked[namespace] = root
        if len(set(checked.values())) != len(checked):
            raise ReplicationMeshError("Authority namespace roots are not unique.")
        return checked

    def acquire(self, resource: str, *, ttl: int = 120) -> dict[str, Any]:
        response = self.request({"op": "acquire", "resource": resource, "ttl": ttl})
        if response.get("status") == "BUSY":
            raise FenceBusy("Artifact is already leased.")
        if response.get("status") != "GRANTED":
            raise ReplicationMeshError("Lease acquisition rejected.")
        return response

    def renew(self, lease: dict[str, Any], *, ttl: int = 120) -> None:
        response = self.request({"op": "renew", "resource": lease["resource"], "token": lease["token"], "epoch": lease["epoch"], "ttl": ttl})
        if response.get("status") == "FENCE_LOST":
            raise FenceLost("Lease was superseded.")
        if response.get("status") != "RENEWED":
            raise ReplicationMeshError("Lease renewal rejected.")

    def release(self, lease: dict[str, Any]) -> None:
        response = self.request({"op": "release", "resource": lease["resource"], "token": lease["token"], "epoch": lease["epoch"]})
        if response.get("status") == "FENCE_LOST":
            raise FenceLost("Lease was superseded.")
        if response.get("status") != "RELEASED":
            raise ReplicationMeshError("Lease release rejected.")

    def read(self, namespace: str, key: str, limit: int) -> bytes:
        if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace) or not isinstance(key, str) or not KEY.fullmatch(key):
            raise ReplicationMeshError("Invalid remote namespace or key.")
        key_limit = MAX_BLOCK if key.startswith("blocks/") else MAX_MANIFEST
        if type(limit) is not int or not 0 <= limit <= key_limit:
            raise ReplicationMeshError("Invalid remote read bound.")
        response = self.request({"op": "read", "namespace": namespace, "key": key})
        if response.get("status") == "NOT_FOUND":
            raise Missing("CAS object is missing.")
        if response.get("status") != "FOUND" or not isinstance(response.get("data"), str):
            raise ReplicationMeshError("Remote read rejected.")
        try:
            data = base64.b64decode(response["data"], validate=True)
        except (ValueError, TypeError) as exc:
            raise ReplicationMeshError("Invalid remote read payload.") from exc
        if len(data) > limit:
            raise ReplicationMeshError("Remote read exceeds caller bound.")
        return data

    def put_if_absent(self, namespace: str, key: str, data: bytes, lease: dict[str, Any]) -> bool:
        if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace) or not isinstance(key, str) or not KEY.fullmatch(key):
            raise ReplicationMeshError("Invalid remote namespace or key.")
        if not isinstance(data, bytes):
            raise ReplicationMeshError("Remote CAS payload must be bytes.")
        key_limit = MAX_BLOCK if key.startswith("blocks/") else MAX_MANIFEST
        if not data or len(data) > key_limit:
            raise ReplicationMeshError("Remote CAS payload exceeds its key bound.")
        if key.startswith("blocks/"):
            if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), key[7:]):
                raise ReplicationMeshError("Block digest does not match the requested key.")
        response = self.request({
            "op": "put-if-absent", "namespace": namespace, "key": key,
            "data": base64.b64encode(data).decode("ascii"),
            "resource": lease["resource"], "token": lease["token"], "epoch": lease["epoch"],
        })
        if response.get("status") == "FENCE_LOST":
            raise FenceLost("Lease was superseded.")
        if response.get("status") == "CREATED":
            return True
        if response.get("status") == "ALREADY_EXISTS":
            return False
        raise ReplicationMeshError("Fenced write rejected.")


def load_client_config(path: Path) -> tuple[FenceClient, dict[str, str]]:
    cfg = _loads(_private_file(Path(path), 65536))
    expected = {"host", "port", "ca_file", "cert_file", "key_file", "server_pin", "namespaces", "timeout"}
    if set(cfg) != expected:
        raise ReplicationMeshError("mTLS worker config has unexpected fields.")
    if not isinstance(cfg["namespaces"], dict) or not 1 <= len(cfg["namespaces"]) <= 8:
        raise ReplicationMeshError("mTLS config needs 1..8 namespaces.")
    checked: dict[str, str] = {}
    for root, namespace in cfg["namespaces"].items():
        if not isinstance(root, str) or not REMOTE.fullmatch(root) or not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace):
            raise ReplicationMeshError("Invalid mTLS replica mapping.")
        checked[root] = namespace
    if len(set(checked.values())) != len(checked):
        raise ReplicationMeshError("mTLS namespaces must be unique.")
    for name in ("ca_file", "cert_file", "key_file"):
        if not isinstance(cfg[name], str) or not cfg[name] or len(cfg[name]) > 4096:
            raise ReplicationMeshError("Invalid certificate file path.")
    context = create_client_context(Path(cfg["ca_file"]), Path(cfg["cert_file"]), Path(cfg["key_file"]))
    return FenceClient(cfg["host"], cfg["port"], context, cfg["server_pin"], timeout=cfg["timeout"]), checked


class LeaseHeartbeat:
    def __init__(self, client: FenceClient, lease: dict[str, Any], ttl: int, interval: int):
        if type(ttl) is not int or not 5 <= ttl <= 3600 or type(interval) is not int or not 1 <= interval < ttl:
            raise ReplicationMeshError("Invalid lease heartbeat limits.")
        self.client, self.lease, self.ttl, self.interval = client, lease, ttl, interval
        self.stop = threading.Event()
        self.failure: list[str] = []
        self.thread = threading.Thread(target=self._run, name="omega-mtls-fence-heartbeat", daemon=True)

    def _run(self) -> None:
        while not self.stop.wait(self.interval):
            try:
                self.client.renew(self.lease, ttl=self.ttl)
            except Exception as exc:
                self.failure.append(type(exc).__name__)
                self.stop.set()
                return

    def __enter__(self) -> "LeaseHeartbeat":
        self.thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self.stop.set()
        self.thread.join(timeout=max(self.interval, self.client.timeout) + 2)
        if self.thread.is_alive() or self.failure:
            raise FenceLost("Distributed lease heartbeat failed.")


class _FencedReplica(Replica):
    def __init__(self, root: str, namespace: str, client: FenceClient, lease: dict[str, Any]):
        super().__init__(root, rclone="unused-fenced-replica", timeout=60)
        self.namespace, self.client, self.lease = namespace, client, lease

    def read(self, key: str, limit: int) -> bytes:
        return self.client.read(self.namespace, key, limit)

    def ensure(self, key: str, data: bytes) -> bool:
        return self.client.put_if_absent(self.namespace, key, data, self.lease)


def fenced_push(store: Any, artifact_sha: str, namespaces: dict[str, str], client: FenceClient,
                *, ttl: int = 120, heartbeat_seconds: int = 30) -> dict[str, Any]:
    if not isinstance(namespaces, dict) or not 1 <= len(namespaces) <= 8 or not isinstance(artifact_sha, str) or not HEX.fullmatch(artifact_sha):
        raise ReplicationMeshError("Invalid artifact or replica mapping.")
    replicas = []
    for root, namespace in namespaces.items():
        if not isinstance(root, str) or not REMOTE.fullmatch(root) or not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace):
            raise ReplicationMeshError("Invalid replica root or namespace.")
        replicas.append((root, namespace))
    if len({ns for _, ns in replicas}) != len(replicas):
        raise ReplicationMeshError("Replica namespaces must be unique.")
    # Do not sign a receipt for a caller-supplied root unless the authority
    # confirms that the namespace actually points to that exact Rclone root.
    configured_roots = client.namespace_roots()
    for root, namespace in replicas:
        if configured_roots.get(namespace) != root:
            raise ReplicationMeshError("Authority namespace does not match the receipt remote root.")
    lease = client.acquire("artifact:" + artifact_sha, ttl=ttl)
    adapters = [_FencedReplica(root, ns, client, lease) for root, ns in replicas]
    try:
        with LeaseHeartbeat(client, lease, ttl, heartbeat_seconds):
            result = push(store, artifact_sha, adapters, workers=1)
        return {**result, "fencing": {"resource": lease["resource"], "epoch": lease["epoch"], "authority": "mTLS_TLS_1_3"}}
    finally:
        try:
            client.release(lease)
        except FenceLost:
            pass


def _read_config(path: Path, field: str) -> dict[str, Any]:
    cfg = _loads(_private_file(path, 65536))
    if set(cfg) != {field} or not isinstance(cfg[field], dict):
        raise ReplicationMeshError("Invalid private " + field + " configuration.")
    return cfg[field]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve")
    for option in ("remotes", "pins", "db", "ca", "cert", "key"):
        serve.add_argument("--" + option, type=Path, required=True)
    serve.add_argument("--bind", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8447)
    serve.add_argument("--timeout", type=int, default=30)
    serve.add_argument("--max-clients", type=int, default=8)
    serve.add_argument("--allow-network", action="store_true")
    args = parser.parse_args(argv)
    try:
        bind = ipaddress.IPv4Address(args.bind)
        if bind.is_unspecified or bind.is_multicast or (not bind.is_loopback and not args.allow_network):
            raise ReplicationMeshError("Non-loopback bind requires network opt-in; wildcard refused.")
        if type(args.port) is not int or not 1 <= args.port <= 65535:
            raise ReplicationMeshError("Invalid TCP port.")
        authority = ReplicationFenceAuthority(
            _read_config(args.remotes, "replicas"), _read_config(args.pins, "pins"),
            args.db, timeout=args.timeout,
        )
        # One put-if-absent may require Rclone read + copyto + read-back,
        # each independently bounded by --timeout. The frame/handler deadline
        # must cover the whole operation, not just one child process.
        request_timeout = min(240, max(15, args.timeout * 3 + 5))
        previous_sigterm = signal.getsignal(signal.SIGTERM)
        shutdown_requested = threading.Event()
        try:
            with MeshServer((str(bind), args.port), authority,
                            create_server_context(args.ca, args.cert, args.key),
                            timeout=request_timeout, max_clients=args.max_clients,
                            allow_network=args.allow_network) as server:
                print("Replication fencing authority listening on " + str(server.server_address), file=sys.stderr, flush=True)

                def request_shutdown(_signum: int, _frame: Any) -> None:
                    if not shutdown_requested.is_set():
                        shutdown_requested.set()
                        threading.Thread(
                            target=server.shutdown,
                            name="omega-replication-authority-shutdown",
                            daemon=True,
                        ).start()

                signal.signal(signal.SIGTERM, request_shutdown)
                server.serve_forever(poll_interval=0.25)
        finally:
            # Keep the graceful handler installed while server_close drains
            # active writes and releases the singleton authority flock.
            signal.signal(signal.SIGTERM, previous_sigterm)
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, sqlite3.Error, ReplicationMeshError) as exc:
        print("REPLICATION MESH ERROR: " + type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    import sys
    raise SystemExit(main())
