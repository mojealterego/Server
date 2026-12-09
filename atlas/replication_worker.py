"""Application service for bounded background CAS replication jobs.

Queue messages contain paths and policy references, never cloud credentials.
Workflow provenance and privacy are revalidated immediately before every push.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import threading
import time
from typing import Any

from .artifacts import ArtifactError, ArtifactStore
from .export_policy import ExportPolicyError, authorize_export
from .phaselease import LeaseError, LeaseStore
from .replication import Replica, ReplicationError, push
from .replication_queue import ReplicationQueue, ReplicationQueueError, validate_payload
from .replication_receipt import ReceiptError, write_or_verify_receipt


class ReplicationWorkerError(RuntimeError):
    def __init__(self, error_code: str):
        super().__init__(error_code)
        self.error_code = error_code


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReplicationWorkerError("PRIVACY_DENIED")
        result[key] = value
    return result


def _read_workflow_json(path: Path) -> Any:
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 8 * 1024 * 1024:
            raise ReplicationWorkerError("PRIVACY_DENIED")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except ReplicationWorkerError:
        raise
    except OSError as exc:
        raise ReplicationWorkerError("PRIVACY_DENIED") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 8 * 1024 * 1024:
            raise ReplicationWorkerError("PRIVACY_DENIED")
        raw = bytearray()
        while len(raw) <= 8 * 1024 * 1024:
            chunk = os.read(descriptor, min(65536, 8 * 1024 * 1024 + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(descriptor)
        if len(raw) > 8 * 1024 * 1024:
            raise ReplicationWorkerError("PRIVACY_DENIED")
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            raise ReplicationWorkerError("PRIVACY_DENIED")
    finally:
        os.close(descriptor)
    try:
        return json.loads(bytes(raw).decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ReplicationWorkerError("PRIVACY_DENIED") from exc


def _revalidate_export(payload: dict[str, Any], replicas: list[Replica]) -> dict[str, Any]:
    paths = payload["workflow_paths"]
    try:
        tasks = _read_workflow_json(Path(paths["tasks"]))
        nodes = _read_workflow_json(Path(paths["nodes"]))
        catalog = _read_workflow_json(Path(paths["catalog"]))
        plan = _read_workflow_json(Path(paths["plan"]))
        database = Path(paths["db"])
        if not database.exists() or database.is_symlink():
            raise ReplicationWorkerError("PRIVACY_DENIED")
        with LeaseStore(database, plan, tasks, nodes, catalog) as leases:
            authorization = authorize_export(
                leases,
                payload["artifact_sha256"],
                replicas,
                remote_policy=Path(payload["remote_policy_path"]) if payload["remote_policy_path"] else None,
            )
    except ReplicationWorkerError:
        raise
    except (LeaseError, ExportPolicyError, OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        raise ReplicationWorkerError("PRIVACY_DENIED") from exc

    if (
        authorization["plan_sha256"] != payload["plan_sha256"]
        or authorization["privacy"] != payload["privacy"]
        or set(authorization["task_ids"]) != set(payload["task_ids"])
        or set(authorization["authorized_remotes"]) != {replica.root for replica in replicas}
    ):
        raise ReplicationWorkerError("PRIVACY_DENIED")
    return authorization


def process_claim(
    queue_path: Path,
    claim: dict[str, Any],
    *,
    lease_seconds: int = 300,
    heartbeat_seconds: int = 30,
    mesh_client: Any | None = None,
    mesh_namespaces: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Revalidate privacy, push one job and renew its fenced queue lease."""
    if type(lease_seconds) is not int or not 5 <= lease_seconds <= 3600:
        raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR")
    if type(heartbeat_seconds) is not int or not 1 <= heartbeat_seconds < lease_seconds:
        raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR")
    try:
        payload = validate_payload(claim["payload"])
        job_id = claim["job_id"]
        token = claim["token"]
        epoch = claim["epoch"]
        roots = payload["remote_roots"]
        replicas = [
            Replica(root, timeout=payload["timeout_seconds"])
            for root in roots
        ]
        if (mesh_client is None) != (mesh_namespaces is None):
            raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR")
        if mesh_namespaces is not None and set(mesh_namespaces) != set(roots):
            raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR")
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR") from exc

    stop = threading.Event()
    heartbeat_error: list[str] = []

    def heartbeat() -> None:
        while not stop.wait(heartbeat_seconds):
            try:
                with ReplicationQueue(Path(queue_path)) as queue:
                    queue.renew(
                        job_id,
                        token,
                        epoch,
                        lease_seconds=lease_seconds,
                    )
            except (ReplicationQueueError, OSError, ValueError, RuntimeError) as exc:
                heartbeat_error.append(type(exc).__name__)
                stop.set()
                return

    thread = threading.Thread(target=heartbeat, name="omega-replication-heartbeat", daemon=True)
    thread.start()
    try:
        authorization = _revalidate_export(payload, replicas)
        store = ArtifactStore(Path(payload["vault_path"]))
        try:
            store.verify(payload["artifact_sha256"])
        except (ArtifactError, OSError, ValueError) as exc:
            raise ReplicationWorkerError("SOURCE_MISSING") from exc
        try:
            if mesh_client is None:
                result = push(
                    store,
                    payload["artifact_sha256"],
                    replicas,
                    workers=payload["workers"],
                )
            else:
                from .replication_mesh import fenced_push
                result = fenced_push(
                    store,
                    payload["artifact_sha256"],
                    mesh_namespaces,
                    mesh_client,
                    ttl=lease_seconds,
                    heartbeat_seconds=heartbeat_seconds,
                )
        except ReplicationError as exc:
            raise ReplicationWorkerError("REPLICA_UNAVAILABLE") from exc
        except (ArtifactError, OSError) as exc:
            raise ReplicationWorkerError("SOURCE_MISSING") from exc
        except ValueError as exc:
            from .replication_mesh import ReplicationMeshError
            if isinstance(exc, ReplicationMeshError):
                raise ReplicationWorkerError("REPLICA_UNAVAILABLE") from exc
            raise ReplicationWorkerError("SOURCE_MISSING") from exc

        receipt_path = payload["receipt_path"]
        if receipt_path is not None:
            try:
                # The fencing envelope is worker/transport metadata, not part
                # of the signed v1 CAS receipt schema.
                receipt_result = {
                    "sha256": result["sha256"],
                    "manifest_sha256": result["manifest_sha256"],
                    "size_bytes": result["size_bytes"],
                    "replicas": result["replicas"],
                }
                write_or_verify_receipt(
                    Path(receipt_path),
                    receipt_result,
                    Path(payload["signing_key_path"]),
                )
            except (ReceiptError, OSError, ValueError, KeyError, TypeError) as exc:
                raise ReplicationWorkerError("RECEIPT_ERROR") from exc
            result = {**result, "receipt": receipt_path}

        result = {**result, "export_authorization": authorization}
    finally:
        stop.set()
        thread.join(timeout=heartbeat_seconds + 2)

    if thread.is_alive() or heartbeat_error:
        raise ReplicationWorkerError("QUEUE_EXECUTION_ERROR")
    return result
