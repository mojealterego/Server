#!/usr/bin/env python3
"""Explicit CAS export, PHASESHIFT privacy admission, Ed25519 receipts and restore."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import sys
import time
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.artifacts import ArtifactStore
from atlas.export_policy import authorize_export
from atlas.phaselease import LeaseStore
from atlas.replication import Replica, push, pull, repair_missing, plan_gc
from atlas.replication_receipt import generate_key, verify_receipt, write_receipt
from atlas.replication_queue import ReplicationQueue, ReplicationQueueError, SCHEMA as QUEUE_SCHEMA
from atlas.replication_worker import ReplicationWorkerError, process_claim
from atlas.replication_mesh import load_client_config


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _read_workflow_json(path: Path) -> Any:
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 8 * 1024 * 1024:
            raise ValueError("Workflow JSON must be a regular file no larger than 8 MiB.")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise ValueError("Workflow JSON could not be opened safely.") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 8 * 1024 * 1024:
            raise ValueError("Workflow JSON must be a bounded regular file.")
        raw = bytearray()
        while len(raw) <= 8 * 1024 * 1024:
            chunk = os.read(descriptor, min(65536, 8 * 1024 * 1024 + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(descriptor)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("Workflow JSON exceeds 8 MiB.")
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            raise ValueError("Workflow JSON changed while being read.")
    finally:
        os.close(descriptor)
    try:
        return json.loads(bytes(raw).decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Invalid workflow JSON.") from exc


def _workflow_privacy_context(args, artifact_sha256: str, replicas: list[Replica]) -> dict[str, Any]:
    required = (
        args.workflow_tasks,
        args.workflow_nodes,
        args.workflow_catalog,
        args.workflow_plan,
        args.workflow_db,
    )
    if any(path is None for path in required):
        raise ValueError(
            "push/repair/enqueue-push requires --workflow-tasks, --workflow-nodes, --workflow-catalog, "
            "--workflow-plan and --workflow-db for privacy admission."
        )
    tasks = _read_workflow_json(args.workflow_tasks)
    nodes = _read_workflow_json(args.workflow_nodes)
    catalog = _read_workflow_json(args.workflow_catalog)
    plan = _read_workflow_json(args.workflow_plan)
    if not args.workflow_db.exists() or args.workflow_db.is_symlink():
        raise ValueError("Workflow lease database must already exist and must not be a symlink.")
    with LeaseStore(args.workflow_db, plan, tasks, nodes, catalog) as leases:
        return authorize_export(
            leases,
            artifact_sha256,
            replicas,
            remote_policy=args.remote_policy,
        )



def _run_worker(args) -> int:
    if args.queue is None:
        raise ValueError("worker requires --queue.")
    if type(args.max_jobs) is not int or not 1 <= args.max_jobs <= 100_000:
        raise ValueError("--max-jobs must be 1..100000.")
    if type(args.poll_seconds) is not int or not 1 <= args.poll_seconds <= 300:
        raise ValueError("--poll-seconds must be 1..300.")
    if type(args.max_idle_seconds) is not int or not 0 <= args.max_idle_seconds <= 86_400:
        raise ValueError("--max-idle-seconds must be 0..86400.")
    if type(args.lease_seconds) is not int or not 30 <= args.lease_seconds <= 3600:
        raise ValueError("--lease-seconds must be 30..3600.")
    if type(args.heartbeat_seconds) is not int or not 1 <= args.heartbeat_seconds < args.lease_seconds:
        raise ValueError("--heartbeat-seconds must be positive and shorter than the lease.")
    mesh_client = None
    mesh_namespaces = None
    if args.mesh_config is not None:
        mesh_client, mesh_namespaces = load_client_config(args.mesh_config)
    with ReplicationQueue(args.queue) as queue:
        lock_fd = queue.acquire_worker_lock()
        processed = 0
        idle_deadline = time.monotonic() + args.max_idle_seconds if args.max_idle_seconds else None
        try:
            while processed < args.max_jobs:
                claim = queue.claim(args.worker_id, lease_seconds=args.lease_seconds)
                if claim is None:
                    if idle_deadline is None:
                        break
                    remaining = idle_deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(args.poll_seconds, remaining))
                    continue
                processed += 1
                try:
                    result = process_claim(
                        args.queue,
                        claim,
                        lease_seconds=args.lease_seconds,
                        heartbeat_seconds=args.heartbeat_seconds,
                        mesh_client=mesh_client,
                        mesh_namespaces=mesh_namespaces,
                    )
                    queue.complete(claim["job_id"], claim["token"], claim["epoch"], result)
                    state = "COMPLETED"
                    error_code = None
                except ReplicationWorkerError as failure:
                    retry_delay = min(3600, 5 * (2 ** min(claim["attempt"] - 1, 9)))
                    try:
                        failed = queue.fail(
                            claim["job_id"], claim["token"], claim["epoch"],
                            failure.error_code, retry_delay_seconds=retry_delay,
                        )
                        state = failed["status"]
                    except ReplicationQueueError:
                        state = "LEASE_LOST"
                    error_code = failure.error_code
                except Exception:
                    try:
                        failed = queue.fail(
                            claim["job_id"], claim["token"], claim["epoch"],
                            "QUEUE_EXECUTION_ERROR", retry_delay_seconds=30,
                        )
                        state = failed["status"]
                    except ReplicationQueueError:
                        state = "LEASE_LOST"
                    error_code = "QUEUE_EXECUTION_ERROR"
                print(json.dumps({
                    "job_id": claim["job_id"],
                    "status": state,
                    "error_code": error_code,
                    "attempt": claim["attempt"],
                }, sort_keys=True))
            if processed == 0:
                print(json.dumps({"worker_id": args.worker_id, "status": "IDLE"}, sort_keys=True))
            return 0
        finally:
            os.close(lock_fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, help="Private local CAS vault.")
    parser.add_argument("--queue", type=Path, help="Owner-private SQLite replication queue.")
    parser.add_argument(
        "--remote", action="append", default=[],
        help="Configured Rclone remote:relative-vault; repeat for replicas.",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--workflow-tasks", type=Path, help="Verified PHASESHIFT task input for export privacy admission.")
    parser.add_argument("--workflow-nodes", type=Path, help="Verified PHASESHIFT node input for export privacy admission.")
    parser.add_argument("--workflow-catalog", type=Path, help="Verified PHASESHIFT model catalog for export privacy admission.")
    parser.add_argument("--workflow-plan", type=Path, help="Admitted PHASESHIFT certificate for export privacy admission.")
    parser.add_argument("--workflow-db", type=Path, help="Existing lease database recording the completed artifact.")
    parser.add_argument("--remote-policy", type=Path, help="Owner-private exact remote trust map required for trusted_only exports.")
    sub = parser.add_subparsers(dest="action", required=True)

    keygen = sub.add_parser("keygen", help="Create a new Ed25519 receipt signing key.")
    keygen.add_argument("--key", type=Path, required=True)

    upload = sub.add_parser("push")
    upload.add_argument("sha256")
    upload.add_argument("--allow-export", action="store_true", required=True)
    upload.add_argument("--receipt", type=Path, help="New owner-private receipt path (no overwrite).")
    upload.add_argument("--signing-key", type=Path, help="Owner-private Ed25519 private key.")

    restore = sub.add_parser("pull")
    restore.add_argument("sha256")
    restore.add_argument("--manifest-sha256")
    restore.add_argument("--receipt", type=Path, help="Ed25519-signed receipt to verify before restore.")
    restore.add_argument("--public-key", help="Base64 Ed25519 SPKI pin delivered out of band.")

    repair = sub.add_parser("repair", help="Repair missing CAS blocks without overwriting corrupt objects.")
    repair.add_argument("sha256")
    repair.add_argument("--manifest-sha256")
    repair.add_argument("--receipt", type=Path)
    repair.add_argument("--public-key")
    repair.add_argument("--allow-export", action="store_true", required=True)

    gc = sub.add_parser("gc-plan", help="Create a read-only mark/sweep inventory from signed retention receipts.")
    gc.add_argument("--receipt", type=Path, action="append", required=True)
    gc.add_argument("--public-key", required=True)
    gc.add_argument("--complete-retention-set", action="store_true", required=True)

    enqueue = sub.add_parser("enqueue-push", help="Queue a privacy-admitted CAS push for a background worker.")
    enqueue.add_argument("sha256")
    enqueue.add_argument("--allow-export", action="store_true", required=True)
    enqueue.add_argument("--max-attempts", type=int, default=5)
    enqueue.add_argument("--receipt", type=Path)
    enqueue.add_argument("--signing-key", type=Path)

    worker = sub.add_parser("worker", help="Run the bounded, single-instance CAS replication worker.")
    worker.add_argument("--worker-id", required=True)
    worker.add_argument("--max-jobs", type=int, default=1)
    worker.add_argument("--poll-seconds", type=int, default=5)
    worker.add_argument("--max-idle-seconds", type=int, default=0)
    worker.add_argument("--lease-seconds", type=int, default=300)
    worker.add_argument("--heartbeat-seconds", type=int, default=30)
    worker.add_argument(
        "--mesh-config", type=Path,
        help="Owner-private mTLS replication gateway profile; enables cross-host fenced writes.",
    )

    status = sub.add_parser("queue-status", help="Show redacted queue job status.")
    status.add_argument("--job-id")
    status.add_argument("--limit", type=int, default=100)

    args = parser.parse_args(argv)
    try:
        if args.action == "keygen":
            print(json.dumps(generate_key(args.key), sort_keys=True))
            return 0

        if args.action == "queue-status":
            if args.queue is None:
                raise ValueError("queue-status requires --queue.")
            with ReplicationQueue(args.queue) as queue:
                result = queue.status(args.job_id) if args.job_id else queue.list_jobs(limit=args.limit)
            print(json.dumps(result, sort_keys=True))
            return 0

        if args.action == "worker":
            return _run_worker(args)

        if args.action == "enqueue-push":
            if args.queue is None or args.vault is None:
                raise ValueError("enqueue-push requires --queue and --vault.")
            if not args.remote:
                raise ValueError("enqueue-push requires at least one --remote.")
            if (args.receipt is None) != (args.signing_key is None):
                raise ValueError("--receipt and --signing-key must be supplied together.")
            replicas = [Replica(remote, timeout=args.timeout) for remote in args.remote]
            authorization = _workflow_privacy_context(args, args.sha256, replicas)
            store = ArtifactStore(args.vault)
            store.verify(args.sha256)
            required_paths = {
                "tasks": args.workflow_tasks,
                "nodes": args.workflow_nodes,
                "catalog": args.workflow_catalog,
                "plan": args.workflow_plan,
                "db": args.workflow_db,
            }
            if any(path is None for path in required_paths.values()):
                raise ValueError("All workflow path arguments are required for enqueue-push.")
            payload = {
                "schema": QUEUE_SCHEMA,
                "artifact_sha256": args.sha256,
                "vault_path": str(args.vault.absolute()),
                "remote_roots": [replica.root for replica in replicas],
                "plan_sha256": authorization["plan_sha256"],
                "privacy": authorization["privacy"],
                "task_ids": authorization["task_ids"],
                "workflow_paths": {name: str(path.absolute()) for name, path in required_paths.items()},
                "remote_policy_path": str(args.remote_policy.absolute()) if args.remote_policy else None,
                "receipt_path": str(args.receipt.absolute()) if args.receipt else None,
                "signing_key_path": str(args.signing_key.absolute()) if args.signing_key else None,
                "timeout_seconds": args.timeout,
                "workers": args.workers,
                "allow_export": True,
            }
            with ReplicationQueue(args.queue) as queue:
                queued = queue.enqueue(payload, max_attempts=args.max_attempts)
            print(json.dumps({**queued, "export_authorization": authorization}, sort_keys=True))
            return 0

        if args.action in ("push", "pull", "repair", "gc-plan") and not args.remote:
            raise ValueError("An explicit --remote is required.")
        if args.action in ("push", "pull") and args.vault is None:
            raise ValueError("push/pull require --vault.")

        replicas = [Replica(remote, timeout=args.timeout) for remote in args.remote]
        store = ArtifactStore(args.vault) if args.vault is not None else None

        if args.action == "push":
            if (args.receipt is None) != (args.signing_key is None):
                raise ValueError("--receipt and --signing-key must be supplied together.")
            authorization = _workflow_privacy_context(args, args.sha256, replicas)
            result = push(store, args.sha256, replicas, workers=args.workers)
            if args.receipt is not None:
                write_receipt(args.receipt, result, args.signing_key)
                result = {**result, "receipt": str(args.receipt)}
            result = {**result, "export_authorization": authorization}
        elif args.action == "pull":
            receipt_mode = args.receipt is not None or args.public_key is not None
            expected_size = None
            if receipt_mode:
                if args.receipt is None or args.public_key is None or args.manifest_sha256 is not None:
                    raise ValueError("Receipt restore requires --receipt and --public-key only; do not combine --manifest-sha256.")
                verified = verify_receipt(
                    args.receipt,
                    args.public_key,
                    expected_artifact_sha256=args.sha256,
                )
                manifest_sha256 = verified["manifest_sha256"]
                expected_size = verified["size_bytes"]
            else:
                if args.manifest_sha256 is None:
                    raise ValueError("pull requires --manifest-sha256 or a verified --receipt with --public-key.")
                manifest_sha256 = args.manifest_sha256
            result = pull(
                store,
                args.sha256,
                manifest_sha256,
                replicas,
                workers=args.workers,
                expected_size=expected_size,
            )
        elif args.action == "repair":
            receipt_mode = args.receipt is not None or args.public_key is not None
            expected_size = None
            if receipt_mode:
                if args.receipt is None or args.public_key is None or args.manifest_sha256 is not None:
                    raise ValueError("Receipt repair requires --receipt and --public-key only; do not combine --manifest-sha256.")
                verified = verify_receipt(
                    args.receipt,
                    args.public_key,
                    expected_artifact_sha256=args.sha256,
                )
                manifest_sha256 = verified["manifest_sha256"]
                expected_size = verified["size_bytes"]
                receipt_roots = {item["root"] for item in verified["replicas"]}
                if receipt_roots != {replica.root for replica in replicas}:
                    raise ValueError("Repair remote roots must exactly match the signed receipt.")
            else:
                if args.manifest_sha256 is None:
                    raise ValueError("repair requires --manifest-sha256 or a verified --receipt with --public-key.")
                manifest_sha256 = args.manifest_sha256
            authorization = _workflow_privacy_context(args, args.sha256, replicas)
            result = repair_missing(
                args.sha256,
                manifest_sha256,
                replicas,
                expected_size=expected_size,
            )
            result = {**result, "export_authorization": authorization}
        else:
            receipts = [
                verify_receipt(receipt_path, args.public_key)
                for receipt_path in args.receipt
            ]
            result = plan_gc(
                replicas,
                receipts,
                retention_set_complete=args.complete_retention_set,
            )

        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError) as exc:
        print("REPLICATION ERROR: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
