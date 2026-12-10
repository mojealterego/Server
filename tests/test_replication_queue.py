import concurrent.futures
import copy
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from atlas.replication_queue import (
    ReplicationQueue,
    ReplicationQueueError,
    SCHEMA,
)


NS = 1_000_000_000


class ReplicationQueueTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.db = self.root / "queue.sqlite"
        self.payload = {
            "schema": SCHEMA,
            "artifact_sha256": "a" * 64,
            "vault_path": "/private/cas",
            "remote_roots": ["crypt1:omega-cas", "crypt2:omega-cas"],
            "plan_sha256": "b" * 64,
            "privacy": "any",
            "task_ids": ["task-a", "task-b"],
            "workflow_paths": {
                "tasks": "/private/workflow/tasks.json",
                "nodes": "/private/workflow/nodes.json",
                "catalog": "/private/workflow/catalog.json",
                "plan": "/private/workflow/plan.json",
                "db": "/private/state/leases.sqlite",
            },
            "remote_policy_path": None,
            "receipt_path": None,
            "signing_key_path": None,
            "timeout_seconds": 120,
            "workers": 4,
            "allow_export": True,
        }
        self.queue = ReplicationQueue(self.db)
        self.addCleanup(self.queue.close)

    def test_enqueue_is_idempotent_for_identical_payload(self):
        first = self.queue.enqueue(self.payload, now_ns=100)
        second = self.queue.enqueue(copy.deepcopy(self.payload), now_ns=200)
        self.assertEqual(first["job_id"], second["job_id"])
        self.assertFalse(first["idempotent"])
        self.assertTrue(second["idempotent"])
        self.assertEqual(second["status"], "QUEUED")
        self.assertEqual(len(self.queue.list_jobs()), 1)

    def test_idempotent_enqueue_rejects_a_changed_retry_budget(self):
        self.queue.enqueue(self.payload, max_attempts=3, now_ns=100)
        with self.assertRaisesRegex(ReplicationQueueError, "different retry budget"):
            self.queue.enqueue(copy.deepcopy(self.payload), max_attempts=5, now_ns=101)
    def test_payload_change_produces_a_distinct_idempotency_key(self):
        first = self.queue.enqueue(self.payload, now_ns=100)
        altered = copy.deepcopy(self.payload)
        altered["workers"] = 2
        second = self.queue.enqueue(altered, now_ns=100)
        self.assertNotEqual(first["job_id"], second["job_id"])
        self.assertEqual(len(self.queue.list_jobs()), 2)

    def test_queue_database_is_owner_private(self):
        self.queue.close()
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)

    def test_local_only_and_unknown_privacy_are_never_queued(self):
        for privacy in ("local_only", "unknown", None):
            with self.subTest(privacy=privacy):
                invalid = copy.deepcopy(self.payload)
                invalid["privacy"] = privacy
                with self.assertRaises(ReplicationQueueError):
                    self.queue.enqueue(invalid)

    def test_invalid_export_consent_remote_roots_and_pairing_are_rejected(self):
        invalid_payloads = []
        bad = copy.deepcopy(self.payload)
        bad["allow_export"] = False
        invalid_payloads.append(bad)
        bad = copy.deepcopy(self.payload)
        bad["remote_roots"] = ["crypt1:omega-cas", "crypt1:omega-cas"]
        invalid_payloads.append(bad)
        bad = copy.deepcopy(self.payload)
        bad["remote_policy_path"] = "/private/policy.json"
        bad["privacy"] = "any"
        invalid_payloads.append(bad)
        bad = copy.deepcopy(self.payload)
        bad["receipt_path"] = "/private/receipt.json"
        invalid_payloads.append(bad)
        for payload in invalid_payloads:
            with self.subTest(payload=payload), self.assertRaises(ReplicationQueueError):
                self.queue.enqueue(payload)
        self.assertEqual(self.queue.list_jobs(), [])

    def test_trusted_only_requires_remote_policy(self):
        invalid = copy.deepcopy(self.payload)
        invalid["privacy"] = "trusted_only"
        invalid["remote_policy_path"] = None
        with self.assertRaisesRegex(ReplicationQueueError, "remote trust policy"):
            self.queue.enqueue(invalid)
        valid = copy.deepcopy(invalid)
        valid["remote_policy_path"] = "/private/policy/replicas.json"
        result = self.queue.enqueue(valid)
        self.assertEqual(result["status"], "QUEUED")

    def test_claim_and_complete_persist_result(self):
        queued = self.queue.enqueue(self.payload, now_ns=100)
        claim = self.queue.claim("worker-a", now_ns=101, lease_seconds=30)
        self.assertEqual(claim["job_id"], queued["job_id"])
        self.assertEqual(claim["attempt"], 1)
        self.assertEqual(claim["payload"]["artifact_sha256"], self.payload["artifact_sha256"])
        result = {"sha256": self.payload["artifact_sha256"], "status": "VERIFIED_READBACK"}
        completed = self.queue.complete(
            claim["job_id"], claim["token"], claim["epoch"], result, now_ns=102
        )
        self.assertEqual(completed["status"], "COMPLETED")
        status = self.queue.status(claim["job_id"])
        self.assertEqual(status["status"], "COMPLETED")
        self.assertEqual(status["result"], result)

    def test_completion_is_idempotent_only_for_same_result_and_fencing_token(self):
        self.queue.enqueue(self.payload, now_ns=100)
        claim = self.queue.claim("worker-a", now_ns=101)
        result = {"status": "VERIFIED_READBACK"}
        self.queue.complete(claim["job_id"], claim["token"], claim["epoch"], result, now_ns=102)
        again = self.queue.complete(claim["job_id"], claim["token"], claim["epoch"], result, now_ns=103)
        self.assertTrue(again["idempotent"])
        with self.assertRaisesRegex(ReplicationQueueError, "Idempotent completion result mismatch"):
            self.queue.complete(
                claim["job_id"], claim["token"], claim["epoch"],
                {"status": "DIFFERENT"}, now_ns=104,
            )
        with self.assertRaises(ReplicationQueueError):
            self.queue.complete(claim["job_id"], "wrong-token-" * 8, claim["epoch"], result, now_ns=105)

    def test_stale_epoch_cannot_complete_after_lease_reclaim(self):
        self.queue.enqueue(self.payload, now_ns=100 * NS)
        first = self.queue.claim("worker-a", now_ns=101 * NS, lease_seconds=5)
        second = self.queue.claim("worker-b", now_ns=107 * NS, lease_seconds=10)
        self.assertGreater(second["epoch"], first["epoch"])
        with self.assertRaises(ReplicationQueueError):
            self.queue.complete(first["job_id"], first["token"], first["epoch"], {"ok": True}, now_ns=108 * NS)
        self.queue.complete(second["job_id"], second["token"], second["epoch"], {"ok": True}, now_ns=109 * NS)
        self.assertEqual(self.queue.status(second["job_id"])["status"], "COMPLETED")

    def test_renew_extends_lease_and_stale_owner_is_fenced(self):
        self.queue.enqueue(self.payload, now_ns=100 * NS)
        first = self.queue.claim("worker-a", now_ns=101 * NS, lease_seconds=5)
        renewed = self.queue.renew(
            first["job_id"], first["token"], first["epoch"],
            lease_seconds=10, now_ns=104 * NS,
        )
        self.assertEqual(renewed["lease_expires_ns"], 104 + 10_000_000_000)
        self.assertIsNone(self.queue.claim("worker-b", now_ns=106 * NS))
        second = self.queue.claim("worker-b", now_ns=115 * NS, lease_seconds=10)
        self.assertGreater(second["epoch"], first["epoch"])
        with self.assertRaises(ReplicationQueueError):
            self.queue.renew(first["job_id"], first["token"], first["epoch"], now_ns=116 * NS)

    def test_failure_retries_then_blocks_after_attempt_budget(self):
        self.queue.enqueue(self.payload, max_attempts=2, now_ns=100)
        first = self.queue.claim("worker-a", now_ns=101)
        failed = self.queue.fail(first["job_id"], first["token"], first["epoch"], "REPLICA_UNAVAILABLE",
                                 retry_delay_seconds=0, now_ns=102)
        self.assertEqual(failed["status"], "RETRY")
        second = self.queue.claim("worker-a", now_ns=103)
        blocked = self.queue.fail(second["job_id"], second["token"], second["epoch"], "REPLICA_UNAVAILABLE",
                                  retry_delay_seconds=0, now_ns=104)
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertIsNone(self.queue.claim("worker-a", now_ns=105))

    def test_retry_backoff_prevents_early_reclaim(self):
        self.queue.enqueue(self.payload, max_attempts=2, now_ns=100 * NS)
        claim = self.queue.claim("worker-a", now_ns=101 * NS)
        failed = self.queue.fail(claim["job_id"], claim["token"], claim["epoch"], "SOURCE_MISSING",
                                 retry_delay_seconds=10, now_ns=102 * NS)
        self.assertEqual(failed["status"], "RETRY")
        self.assertIsNone(self.queue.claim("worker-a", now_ns=111 * NS))
        self.assertIsNotNone(self.queue.claim("worker-a", now_ns=112 * NS))

    def test_worker_singleton_lock_prevents_two_active_workers(self):
        other = ReplicationQueue(self.db)
        self.addCleanup(other.close)
        lock = self.queue.acquire_worker_lock()
        try:
            with self.assertRaisesRegex(ReplicationQueueError, "already owns"):
                other.acquire_worker_lock()
        finally:
            os.close(lock)
        second_lock = other.acquire_worker_lock()
        os.close(second_lock)

    def test_concurrent_claims_grant_exactly_one_job_owner(self):
        self.queue.enqueue(self.payload, now_ns=100 * NS)
        second = ReplicationQueue(self.db)
        self.addCleanup(second.close)
        queues = [self.queue, second]
        barrier = threading.Barrier(8)

        def contend(index):
            barrier.wait()
            return queues[index % 2].claim(f"worker-{index}", now_ns=101 * NS)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            claims = [claim for claim in pool.map(contend, range(8)) if claim is not None]
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["attempt"], 1)

    def test_payload_tampering_is_detected_before_claim(self):
        queued = self.queue.enqueue(self.payload, now_ns=100)
        self.queue.conn.execute(
            "UPDATE jobs SET payload=? WHERE job_id=?",
            (b'{"schema":"tampered"}', queued["job_id"]),
        )
        with self.assertRaisesRegex(ReplicationQueueError, "integrity mismatch"):
            self.queue.claim("worker-a", now_ns=101)

    def test_invalid_clock_lease_retry_and_failure_inputs_are_rejected(self):
        with self.assertRaises(ReplicationQueueError):
            self.queue.enqueue(self.payload, now_ns=True)
        self.queue.enqueue(self.payload, now_ns=100)
        with self.assertRaises(ReplicationQueueError):
            self.queue.claim("bad worker id", now_ns=101)
        with self.assertRaises(ReplicationQueueError):
            self.queue.claim("worker-a", lease_seconds=4, now_ns=101)
        claim = self.queue.claim("worker-a", now_ns=101)
        with self.assertRaises(ReplicationQueueError):
            self.queue.fail(claim["job_id"], claim["token"], claim["epoch"], "arbitrary error", now_ns=102)
        with self.assertRaises(ReplicationQueueError):
            self.queue.fail(claim["job_id"], claim["token"], claim["epoch"], "SOURCE_MISSING",
                            retry_delay_seconds=-1, now_ns=102)

    def test_symlink_hardlink_and_shared_database_permissions_are_rejected(self):
        self.queue.close()
        link = self.root / "queue-link.sqlite"
        link.symlink_to(self.db)
        with self.assertRaises(ReplicationQueueError):
            ReplicationQueue(link)
        hardlink = self.root / "queue-hardlink.sqlite"
        os.link(self.db, hardlink)
        with self.assertRaises(ReplicationQueueError):
            ReplicationQueue(hardlink)
        hardlink.unlink()
        self.db.chmod(0o644)
        with self.assertRaises(ReplicationQueueError):
            ReplicationQueue(self.db)

    def test_worker_lock_symlink_is_rejected(self):
        lock = self.db.with_name(self.db.name + ".worker.lock")
        target = self.root / "target.lock"
        target.write_bytes(b"")
        target.chmod(0o600)
        lock.symlink_to(target)
        with self.assertRaises(ReplicationQueueError):
            self.queue.acquire_worker_lock()


if __name__ == "__main__":
    unittest.main()
