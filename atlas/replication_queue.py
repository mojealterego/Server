"""Durable, idempotent local queue for receipt-gated CAS replication workers."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import threading
import time
from functools import wraps
from typing import Any

SCHEMA = "omega.atlas.replication-job.v1"
DOMAIN = b"OMEGA-X replication queue job v1\x00"
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_JOBS = 2_048
MAX_ATTEMPTS = 10
ROOT = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
PATH_LIMIT = 4096
ERROR_CODES = frozenset({
    "LEASE_EXPIRED",
    "PRIVACY_DENIED",
    "SOURCE_MISSING",
    "REPLICA_UNAVAILABLE",
    "RECEIPT_ERROR",
    "QUEUE_EXECUTION_ERROR",
})


class ReplicationQueueError(ValueError):
    """Invalid or unsafe replication queue operation."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReplicationQueueError(message)


def _clock(value: int | None = None) -> int:
    stamp = time.time_ns() if value is None else value
    _require(type(stamp) is int and 1 <= stamp <= 2**63 - 1, "Invalid queue clock.")
    return stamp


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReplicationQueueError("Duplicate JSON field in queue payload.")
        result[key] = value
    return result


def _json_bytes(value: Any) -> bytes:
    try:
        raw = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise ReplicationQueueError("Queue payload is not canonical JSON.") from exc
    _require(len(raw) <= MAX_PAYLOAD_BYTES, "Queue payload exceeds 64 KiB.")
    return raw


def _synchronized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


def validate_payload(payload: Any) -> dict[str, Any]:
    expected = {
        "schema",
        "artifact_sha256",
        "vault_path",
        "remote_roots",
        "plan_sha256",
        "privacy",
        "task_ids",
        "workflow_paths",
        "remote_policy_path",
        "receipt_path",
        "signing_key_path",
        "timeout_seconds",
        "workers",
        "allow_export",
    }
    _require(isinstance(payload, dict) and set(payload) == expected, "Invalid replication job fields.")
    _require(payload["schema"] == SCHEMA, "Unsupported replication job schema.")
    for name in ("artifact_sha256", "plan_sha256"):
        value = payload[name]
        _require(isinstance(value, str) and HEX64.fullmatch(value) is not None, f"Invalid {name}.")
    _require(
        isinstance(payload["vault_path"], str)
        and 0 < len(payload["vault_path"]) <= PATH_LIMIT,
        "Invalid local CAS vault path.",
    )
    roots = payload["remote_roots"]
    _require(isinstance(roots, list) and 1 <= len(roots) <= 8, "Expected 1..8 remote roots.")
    _require(
        all(isinstance(root, str) and len(root) <= 512 and ROOT.fullmatch(root) for root in roots),
        "Invalid Rclone remote root.",
    )
    _require(len(set(roots)) == len(roots), "Duplicate Rclone remote root.")
    _require(payload["privacy"] in ("any", "trusted_only"), "local_only or unknown privacy cannot enter replication queue.")
    task_ids = payload["task_ids"]
    _require(
        isinstance(task_ids, list)
        and 1 <= len(task_ids) <= 256
        and all(isinstance(task, str) and SAFE_TASK.fullmatch(task) for task in task_ids)
        and len(set(task_ids)) == len(task_ids),
        "Invalid workflow task identifiers.",
    )
    workflow = payload["workflow_paths"]
    _require(isinstance(workflow, dict) and set(workflow) == {"tasks", "nodes", "catalog", "plan", "db"}, "Invalid workflow path set.")
    for name, value in workflow.items():
        _require(isinstance(value, str) and 0 < len(value) <= PATH_LIMIT, f"Invalid workflow {name} path.")
    policy = payload["remote_policy_path"]
    if payload["privacy"] == "trusted_only":
        _require(isinstance(policy, str) and 0 < len(policy) <= PATH_LIMIT, "trusted_only jobs require a remote trust policy.")
    else:
        _require(policy is None, "Privacy-any jobs must not carry a trusted-only remote policy.")
    receipt = payload["receipt_path"]
    signing_key = payload["signing_key_path"]
    _require(
        (receipt is None and signing_key is None)
        or (
            isinstance(receipt, str) and 0 < len(receipt) <= PATH_LIMIT
            and isinstance(signing_key, str) and 0 < len(signing_key) <= PATH_LIMIT
        ),
        "Receipt and signing-key paths must be supplied together.",
    )
    _require(type(payload["timeout_seconds"]) is int and 1 <= payload["timeout_seconds"] <= 3600, "Invalid Rclone timeout.")
    _require(type(payload["workers"]) is int and 1 <= payload["workers"] <= 8, "Invalid replication worker count.")
    _require(payload["allow_export"] is True, "Explicit export consent is required before queueing.")
    return payload


class ReplicationQueue:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        parent = self.path.parent
        try:
            parent_stat = parent.lstat()
        except OSError as exc:
            raise ReplicationQueueError("Queue parent directory is unavailable.") from exc
        _require(
            stat.S_ISDIR(parent_stat.st_mode)
            and parent_stat.st_uid == os.getuid()
            and not parent_stat.st_mode & 0o077,
            "Queue parent directory must be owner-private (0700).",
        )
        if not self.path.exists():
            try:
                descriptor = os.open(
                    self.path,
                    os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                os.close(descriptor)
            except FileExistsError:
                pass
            except OSError as exc:
                raise ReplicationQueueError("Queue database could not be created safely.") from exc
        self._verify_database_file()
        try:
            self.conn = sqlite3.connect(
                str(self.path), timeout=10, isolation_level=None, check_same_thread=False
            )
            self.conn.execute("PRAGMA busy_timeout=10000")
            journal = self.conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            _require(isinstance(journal, str) and journal.lower() == "wal", "Queue requires SQLite WAL mode.")
            self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    payload BLOB NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('QUEUED','LEASED','RETRY','COMPLETED','BLOCKED')),
                    created_ns INTEGER NOT NULL,
                    updated_ns INTEGER NOT NULL,
                    attempt INTEGER NOT NULL,
                    max_attempts INTEGER NOT NULL,
                    next_attempt_ns INTEGER NOT NULL,
                    lease_epoch INTEGER NOT NULL,
                    lease_token_hash TEXT,
                    lease_expires_ns INTEGER,
                    worker_id TEXT,
                    last_error_code TEXT,
                    result_json TEXT
                )"""
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS jobs_ready ON jobs(status,next_attempt_ns,created_ns)"
            )
        except BaseException:
            connection = getattr(self, "conn", None)
            if connection is not None:
                connection.close()
            raise

    def _verify_database_file(self) -> None:
        try:
            descriptor = os.open(
                self.path,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
            )
        except OSError as exc:
            raise ReplicationQueueError("Queue database could not be opened safely.") from exc
        try:
            info = os.fstat(descriptor)
            _require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.getuid()
                and info.st_nlink == 1
                and not info.st_mode & 0o077,
                "Queue database must be an owner-private regular file (0600).",
            )
        finally:
            os.close(descriptor)

    @_synchronized
    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "ReplicationQueue":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def acquire_worker_lock(self) -> int:
        """Acquire the singleton worker lock; caller keeps the fd open while working."""
        lock_path = self.path.with_name(self.path.name + ".worker.lock")
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            descriptor = os.open(lock_path, flags, 0o600)
        except OSError as exc:
            raise ReplicationQueueError("Worker lock could not be opened safely.") from exc
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
        ):
            os.close(descriptor)
            raise ReplicationQueueError("Worker lock must be an owner-private regular file.")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(descriptor)
            raise ReplicationQueueError("Another replication worker already owns this queue.") from exc
        return descriptor

    @_synchronized
    def enqueue(self, payload: dict[str, Any], *, max_attempts: int = 5, now_ns: int | None = None) -> dict[str, Any]:
        checked = validate_payload(payload)
        _require(type(max_attempts) is int and 1 <= max_attempts <= MAX_ATTEMPTS, "max_attempts must be 1..10.")
        now = _clock(now_ns)
        raw = _json_bytes(checked)
        job_id = hashlib.sha256(DOMAIN + raw).hexdigest()
        payload_hash = hashlib.sha256(raw).hexdigest()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute("SELECT status,attempt,max_attempts FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is not None:
                _require(row[2] == max_attempts, "Idempotent queue job already exists with a different retry budget.")
                self.conn.execute("COMMIT")
                return {"job_id": job_id, "status": row[0], "attempt": row[1], "max_attempts": row[2], "idempotent": True}
            count = self.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            _require(count < MAX_JOBS, "Replication queue is full.")
            self.conn.execute(
                """INSERT INTO jobs
                   (job_id,payload,payload_sha256,status,created_ns,updated_ns,attempt,max_attempts,
                    next_attempt_ns,lease_epoch,lease_token_hash,lease_expires_ns,worker_id,last_error_code,result_json)
                   VALUES (?,?,?,'QUEUED',?,?,0,?,?,0,NULL,NULL,NULL,NULL,NULL)""",
                (job_id, raw, payload_hash, now, now, max_attempts, now),
            )
            self.conn.execute("COMMIT")
            return {"job_id": job_id, "status": "QUEUED", "attempt": 0, "max_attempts": max_attempts, "idempotent": False}
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    @_synchronized
    def claim(self, worker_id: str, *, lease_seconds: int = 300, now_ns: int | None = None) -> dict[str, Any] | None:
        _require(isinstance(worker_id, str) and SAFE_TASK.fullmatch(worker_id), "Invalid worker identifier.")
        _require(type(lease_seconds) is int and 5 <= lease_seconds <= 3600, "Worker lease must be 5..3600 seconds.")
        now = _clock(now_ns)
        expiry = now + lease_seconds * 1_000_000_000
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute(
                """UPDATE jobs
                   SET status=CASE WHEN attempt>=max_attempts THEN 'BLOCKED' ELSE 'RETRY' END,
                       next_attempt_ns=?,lease_token_hash=NULL,lease_expires_ns=NULL,
                       worker_id=NULL,last_error_code='LEASE_EXPIRED',updated_ns=?
                   WHERE status='LEASED' AND lease_expires_ns<=?""",
                (now, now, now),
            )
            row = self.conn.execute(
                """SELECT job_id,payload,payload_sha256,attempt,max_attempts,lease_epoch
                   FROM jobs
                   WHERE status IN ('QUEUED','RETRY') AND next_attempt_ns<=? AND attempt<max_attempts
                   ORDER BY created_ns,job_id LIMIT 1""",
                (now,),
            ).fetchone()
            if row is None:
                self.conn.execute("COMMIT")
                return None
            job_id, raw, payload_hash, attempt, max_attempts, old_epoch = row
            _require(hashlib.sha256(raw).hexdigest() == payload_hash, "Queue payload integrity mismatch.")
            try:
                payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
                raise ReplicationQueueError("Queued payload is invalid.") from exc
            validate_payload(payload)
            epoch = old_epoch + 1
            self.conn.execute(
                """UPDATE jobs SET status='LEASED',attempt=?,lease_epoch=?,lease_token_hash=?,
                   lease_expires_ns=?,worker_id=?,updated_ns=? WHERE job_id=?""",
                (attempt + 1, epoch, token_hash, expiry, worker_id, now, job_id),
            )
            self.conn.execute("COMMIT")
            return {
                "job_id": job_id,
                "payload": payload,
                "token": token,
                "epoch": epoch,
                "attempt": attempt + 1,
                "max_attempts": max_attempts,
                "lease_expires_ns": expiry,
            }
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    def _owned_row(self, job_id: str, token: str, epoch: int, now: int):
        _require(isinstance(job_id, str) and HEX64.fullmatch(job_id) is not None, "Invalid job ID.")
        _require(isinstance(token, str) and 32 <= len(token) <= 512, "Invalid worker token.")
        _require(type(epoch) is int and epoch >= 1, "Invalid worker epoch.")
        row = self.conn.execute(
            """SELECT status,lease_epoch,lease_token_hash,lease_expires_ns,attempt,max_attempts
               FROM jobs WHERE job_id=?""",
            (job_id,),
        ).fetchone()
        if row is None:
            raise ReplicationQueueError("Unknown replication job.")
        supplied = hashlib.sha256(token.encode("utf-8")).hexdigest()
        _require(row[1] == epoch and isinstance(row[2], str) and secrets.compare_digest(row[2], supplied), "Stale or invalid queue fencing token.")
        if row[0] == "LEASED":
            _require(type(row[3]) is int and row[3] > now, "Queue lease expired.")
        return row

    @_synchronized
    def renew(self, job_id: str, token: str, epoch: int, *, lease_seconds: int = 300,
              now_ns: int | None = None) -> dict[str, Any]:
        _require(type(lease_seconds) is int and 5 <= lease_seconds <= 3600, "Worker lease must be 5..3600 seconds.")
        now = _clock(now_ns)
        expiry = now + lease_seconds * 1_000_000_000
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._owned_row(job_id, token, epoch, now)
            _require(row[0] == "LEASED", "Only a leased job can renew.")
            self.conn.execute(
                "UPDATE jobs SET lease_expires_ns=?,updated_ns=? WHERE job_id=?",
                (expiry, now, job_id),
            )
            self.conn.execute("COMMIT")
            return {"job_id": job_id, "status": "LEASED", "lease_expires_ns": expiry}
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    @_synchronized
    def complete(self, job_id: str, token: str, epoch: int, result: dict[str, Any], *, now_ns: int | None = None) -> dict[str, Any]:
        now = _clock(now_ns)
        raw = _json_bytes(result)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._owned_row(job_id, token, epoch, now)
            if row[0] == "COMPLETED":
                prior = self.conn.execute("SELECT result_json FROM jobs WHERE job_id=?", (job_id,)).fetchone()[0]
                _require(prior == raw.decode("utf-8"), "Idempotent completion result mismatch.")
                self.conn.execute("COMMIT")
                return {"job_id": job_id, "status": "COMPLETED", "idempotent": True}
            _require(row[0] == "LEASED", "Only a leased job can complete.")
            self.conn.execute(
                """UPDATE jobs SET status='COMPLETED',updated_ns=?,lease_expires_ns=NULL,
                   worker_id=NULL,result_json=?,last_error_code=NULL WHERE job_id=?""",
                (now, raw.decode("utf-8"), job_id),
            )
            self.conn.execute("COMMIT")
            return {"job_id": job_id, "status": "COMPLETED", "idempotent": False}
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    @_synchronized
    def fail(self, job_id: str, token: str, epoch: int, error_code: str, *,
             retry_delay_seconds: int = 5, now_ns: int | None = None) -> dict[str, Any]:
        _require(isinstance(error_code, str) and error_code in ERROR_CODES, "Unsupported queue failure code.")
        _require(type(retry_delay_seconds) is int and 0 <= retry_delay_seconds <= 86_400, "Invalid retry delay.")
        now = _clock(now_ns)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._owned_row(job_id, token, epoch, now)
            if row[0] == "BLOCKED":
                self.conn.execute("COMMIT")
                return {"job_id": job_id, "status": "BLOCKED", "idempotent": True}
            _require(row[0] == "LEASED", "Only a leased job can fail.")
            exhausted = row[4] >= row[5]
            status = "BLOCKED" if exhausted else "RETRY"
            next_attempt = now + retry_delay_seconds * 1_000_000_000
            self.conn.execute(
                """UPDATE jobs SET status=?,updated_ns=?,next_attempt_ns=?,lease_expires_ns=NULL,
                   worker_id=NULL,last_error_code=? WHERE job_id=?""",
                (status, now, next_attempt, error_code, job_id),
            )
            self.conn.execute("COMMIT")
            return {"job_id": job_id, "status": status, "attempt": row[4], "idempotent": False}
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise

    @_synchronized
    def status(self, job_id: str) -> dict[str, Any]:
        _require(isinstance(job_id, str) and HEX64.fullmatch(job_id) is not None, "Invalid job ID.")
        row = self.conn.execute(
            """SELECT status,attempt,max_attempts,next_attempt_ns,lease_epoch,
                      lease_expires_ns,worker_id,last_error_code,result_json
               FROM jobs WHERE job_id=?""",
            (job_id,),
        ).fetchone()
        if row is None:
            raise ReplicationQueueError("Unknown replication job.")
        return {
            "job_id": job_id,
            "status": row[0],
            "attempt": row[1],
            "max_attempts": row[2],
            "next_attempt_ns": row[3],
            "lease_epoch": row[4],
            "lease_expires_ns": row[5],
            "worker_id": row[6],
            "last_error_code": row[7],
            "result": json.loads(row[8]) if row[8] is not None else None,
        }

    @_synchronized
    def list_jobs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        _require(type(limit) is int and 1 <= limit <= 1000, "Queue list limit must be 1..1000.")
        rows = self.conn.execute(
            """SELECT job_id,status,attempt,max_attempts,created_ns,updated_ns,
                      next_attempt_ns,last_error_code
               FROM jobs ORDER BY created_ns,job_id LIMIT ?""",
            (limit,),
        ).fetchall()
        return [
            {
                "job_id": row[0], "status": row[1], "attempt": row[2],
                "max_attempts": row[3], "created_ns": row[4], "updated_ns": row[5],
                "next_attempt_ns": row[6], "last_error_code": row[7],
            }
            for row in rows
        ]
