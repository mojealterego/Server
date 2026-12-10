import json
import tempfile
import time
from pathlib import Path
import unittest
from unittest import mock

from atlas.artifacts import ArtifactStore
from atlas.phaseshift import compile_workflow
from atlas.phaselease import LeaseStore
from atlas.replication_queue import ReplicationQueue
from atlas.replication_worker import ReplicationWorkerError, process_claim


class FakeReplica:
    def __init__(self, root, timeout=120):
        self.root = root
        self.timeout = timeout


class ReplicationWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)

        self.workflow_dir = self.root / "workflow"
        self.workflow_dir.mkdir(mode=0o700)
        self.queue_dir = self.root / "queue"
        self.queue_dir.mkdir(mode=0o700)
        self.policy_dir = self.root / "policy"
        self.policy_dir.mkdir(mode=0o700)

        self.cas = ArtifactStore(self.root / "cas")
        self.output = self.root / "output.bin"
        self.output.write_bytes(b"background-replication-payload")
        self.artifact = self.cas.put(self.output)["sha256"]

        self.tasks = [{
            "id": "task",
            "engine": "llama",
            "models": ["model"],
            "ram_mb": 100,
            "duration_slots": 1,
            "privacy": "any",
            "output_bytes": 4096,
        }]
        self.nodes = [{
            "id": "phone",
            "trust": "local",
            "capabilities": ["llama"],
            "models": ["model"],
            "ram_available_mb": 8192,
            "ram_headroom_mb": 512,
            "disk_free_bytes": 1024 * 1024,
            "thermal_c": 35.0,
            "priority": 0,
        }]
        self.catalog = {
            "model": {
                "bytes": 128,
                "format": "gguf",
                "role": "llm",
                "lineage_verified": True,
            }
        }
        self.plan = compile_workflow(self.tasks, self.nodes, self.catalog, horizon=4)
        self.assertTrue(self.plan["admitted"])

        self.tasks_path = self.workflow_dir / "tasks.json"
        self.nodes_path = self.workflow_dir / "nodes.json"
        self.catalog_path = self.workflow_dir / "catalog.json"
        self.plan_path = self.workflow_dir / "plan.json"
        self.workflow_db = self.workflow_dir / "leases.sqlite"
        for path, value in (
            (self.tasks_path, self.tasks),
            (self.nodes_path, self.nodes),
            (self.catalog_path, self.catalog),
            (self.plan_path, self.plan),
        ):
            path.write_text(json.dumps(value), encoding="utf-8")

        with LeaseStore(
            self.workflow_db, self.plan, self.tasks, self.nodes, self.catalog,
            artifacts=self.cas,
        ) as leases:
            claim = leases.claim("task", "phone", ttl=60)
            leases.complete("task", "phone", claim["token"], claim["epoch"], self.output)

        self.queue_path = self.queue_dir / "replication.sqlite"
        self.remote = "test:cas"
        self.policy_path = self.policy_dir / "remotes.json"
        self._write_policy("trusted")

    def _write_policy(self, trust):
        self.policy_path.write_text(json.dumps({
            "schema": "omega.atlas.replication-remote-policy.v1",
            "remotes": {self.remote: trust},
        }), encoding="utf-8")
        self.policy_path.chmod(0o600)

    def payload(self, privacy="any", include_policy=False, receipt_path=None, signing_key=None):
        return {
            "schema": "omega.atlas.replication-job.v1",
            "artifact_sha256": self.artifact,
            "vault_path": str(self.cas.root),
            "remote_roots": [self.remote],
            "plan_sha256": self.plan["certificate_sha256"],
            "privacy": privacy,
            "task_ids": ["task"],
            "workflow_paths": {
                "tasks": str(self.tasks_path),
                "nodes": str(self.nodes_path),
                "catalog": str(self.catalog_path),
                "plan": str(self.plan_path),
                "db": str(self.workflow_db),
            },
            "remote_policy_path": str(self.policy_path) if include_policy else None,
            "receipt_path": str(receipt_path) if receipt_path else None,
            "signing_key_path": str(signing_key) if signing_key else None,
            "timeout_seconds": 30,
            "workers": 2,
            "allow_export": True,
        }

    def enqueue_and_claim(self, payload, lease_seconds=10):
        with ReplicationQueue(self.queue_path) as queue:
            queued = queue.enqueue(payload)
            claim = queue.claim("worker-test", lease_seconds=lease_seconds)
        return queued, claim

    def test_worker_revalidates_provenance_and_pushes_from_local_cas(self):
        payload = self.payload()
        queued, claim = self.enqueue_and_claim(payload)
        result = {
            "sha256": self.artifact,
            "manifest_sha256": "c" * 64,
            "size_bytes": self.output.stat().st_size,
            "replicas": [{"root": self.remote, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}],
        }
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push", return_value=result) as push:
            completed = process_claim(self.queue_path, claim, lease_seconds=10, heartbeat_seconds=2)
        push.assert_called_once()
        self.assertEqual(completed["sha256"], self.artifact)
        with ReplicationQueue(self.queue_path) as queue:
            state = queue.complete(claim["job_id"], claim["token"], claim["epoch"], completed)
            self.assertEqual(state["status"], "COMPLETED")
            self.assertEqual(queue.status(queued["job_id"])["status"], "COMPLETED")

    def test_worker_renews_lease_during_long_push(self):
        payload = self.payload()
        queued, claim = self.enqueue_and_claim(payload, lease_seconds=6)
        result = {
            "sha256": self.artifact,
            "manifest_sha256": "d" * 64,
            "size_bytes": self.output.stat().st_size,
            "replicas": [{"root": self.remote, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}],
        }
        def slow_push(*args, **kwargs):
            time.sleep(2.2)
            return result
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push", side_effect=slow_push):
            completed = process_claim(self.queue_path, claim, lease_seconds=6, heartbeat_seconds=1)
        with ReplicationQueue(self.queue_path) as queue:
            state = queue.status(queued["job_id"])
            self.assertEqual(state["status"], "LEASED")
            self.assertGreater(state["lease_expires_ns"], claim["lease_expires_ns"])
            queue.complete(claim["job_id"], claim["token"], claim["epoch"], completed)

    def test_worker_rechecks_remote_trust_policy_before_upload(self):
        payload = self.payload("trusted_only", include_policy=True)
        _, claim = self.enqueue_and_claim(payload)
        self._write_policy("untrusted")
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push") as push:
            with self.assertRaises(ReplicationWorkerError) as error:
                process_claim(self.queue_path, claim, lease_seconds=10, heartbeat_seconds=2)
        self.assertEqual(error.exception.error_code, "PRIVACY_DENIED")
        push.assert_not_called()

    def test_worker_rejects_changed_plan_after_enqueue(self):
        payload = self.payload()
        _, claim = self.enqueue_and_claim(payload)
        changed = dict(self.plan)
        changed["admitted"] = False
        self.plan_path.write_text(json.dumps(changed), encoding="utf-8")
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push") as push:
            with self.assertRaises(ReplicationWorkerError) as error:
                process_claim(self.queue_path, claim, lease_seconds=10, heartbeat_seconds=2)
        self.assertEqual(error.exception.error_code, "PRIVACY_DENIED")
        push.assert_not_called()

    def test_worker_blocks_missing_local_artifact_before_push(self):
        payload = self.payload()
        _, claim = self.enqueue_and_claim(payload)
        (self.cas.objects / self.artifact).unlink()
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push") as push:
            with self.assertRaises(ReplicationWorkerError) as error:
                process_claim(self.queue_path, claim, lease_seconds=10, heartbeat_seconds=2)
        self.assertEqual(error.exception.error_code, "SOURCE_MISSING")
        push.assert_not_called()

    def test_worker_routes_remote_writes_through_mtls_and_signs_only_cas_fields(self):
        key = self.root / "mtls-signer.pem"
        receipt = self.root / "mtls-receipt.json"
        key.write_text("owner-private-key-fixture", encoding="ascii")
        key.chmod(0o600)
        payload = self.payload(receipt_path=receipt, signing_key=key)
        _, claim = self.enqueue_and_claim(payload)
        receipt_result = {
            "sha256": self.artifact,
            "manifest_sha256": "f" * 64,
            "size_bytes": self.output.stat().st_size,
            "replicas": [{"root": self.remote, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}],
        }
        result = {
            **receipt_result,
            "fencing": {"resource": "artifact:" + self.artifact, "epoch": 3, "authority": "mTLS_TLS_1_3"},
        }
        namespaces = {self.remote: "vault"}
        client = object()
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push") as direct_push, \
             mock.patch("atlas.replication_mesh.fenced_push", return_value=result) as fenced_push, \
             mock.patch("atlas.replication_worker.write_or_verify_receipt", return_value={"schema": "signed"}) as writer:
            completed = process_claim(
                self.queue_path,
                claim,
                lease_seconds=10,
                heartbeat_seconds=2,
                mesh_client=client,
                mesh_namespaces=namespaces,
            )
        direct_push.assert_not_called()
        fenced_push.assert_called_once_with(
            mock.ANY,
            self.artifact,
            namespaces,
            client,
            ttl=10,
            heartbeat_seconds=2,
        )
        writer.assert_called_once_with(receipt, receipt_result, key)
        self.assertEqual(completed["sha256"], self.artifact)
        self.assertIn("fencing", completed)
        self.assertEqual(completed["receipt"], str(receipt))

    def test_worker_receipt_path_uses_retry_idempotent_writer(self):
        payload = self.payload()
        _, claim = self.enqueue_and_claim(payload)
        result = {
            "sha256": self.artifact,
            "manifest_sha256": "e" * 64,
            "size_bytes": self.output.stat().st_size,
            "replicas": [{"root": self.remote, "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}],
        }
        key = self.root / "signer.pem"
        receipt = self.root / "receipt.json"
        key.write_text("owner-private-key-fixture", encoding="ascii")
        key.chmod(0o600)
        receipt.write_text("preexisting", encoding="utf-8")
        with mock.patch("atlas.replication_worker.Replica", side_effect=FakeReplica), \
             mock.patch("atlas.replication_worker.push", return_value=result), \
             mock.patch("atlas.replication_worker.write_or_verify_receipt", return_value={"schema": "signed"}) as writer:
            payload = self.payload(receipt_path=receipt, signing_key=key)
            claim["payload"] = payload
            completed = process_claim(self.queue_path, claim, lease_seconds=10, heartbeat_seconds=2)
        writer.assert_called_once()
        self.assertEqual(completed["receipt"], str(receipt))


if __name__ == "__main__":
    unittest.main()
