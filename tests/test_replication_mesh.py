from __future__ import annotations

import hashlib
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import time
import unittest

from atlas.artifacts import ArtifactStore
from atlas.merkle import make_manifest
from atlas.replication import Missing, ReplicationError
from atlas.replication_mesh import (
    FenceBusy,
    FenceLost,
    FenceStore,
    FenceClient,
    MeshServer,
    ReplicationFenceAuthority,
    ReplicationMeshError,
    certificate_fingerprint,
    create_client_context,
    create_server_context,
    fenced_push,
)


class FakeReplica:
    stores: dict[str, dict[str, bytes]] = {}

    def __init__(self, root: str, **_kwargs):
        self.root = root
        self.values = self.stores.setdefault(root, {})

    def read(self, key: str, limit: int) -> bytes:
        if key not in self.values:
            raise Missing("missing")
        data = self.values[key]
        if len(data) > limit:
            raise ReplicationError("oversized")
        return data

    def ensure(self, key: str, data: bytes) -> bool:
        prior = self.values.get(key)
        if prior is not None:
            if prior != data:
                raise ReplicationError("immutable conflict")
            return False
        self.values[key] = bytes(data)
        return True


def openssl(*args: object) -> None:
    subprocess.run(
        ["openssl", *map(str, args)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=15,
    )


class FenceStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.store = FenceStore(self.root / "fences.sqlite")
        self.resource = "artifact:" + "a" * 64

    def test_epoch_increases_and_old_owner_is_fenced_after_release(self) -> None:
        first = self.store.acquire(self.resource, "worker-a", 30)
        with self.assertRaises(FenceBusy):
            self.store.acquire(self.resource, "worker-b", 30)
        self.store.release(first)
        second = self.store.acquire(self.resource, "worker-b", 30)
        self.assertEqual(second["epoch"], first["epoch"] + 1)
        with self.assertRaises(FenceLost):
            self.store.assert_active(self.resource, "worker-a", first["token"], first["epoch"])
        self.store.assert_active(self.resource, "worker-b", second["token"], second["epoch"])

    def test_expired_lease_can_be_reclaimed(self) -> None:
        now = time.time_ns()
        first = self.store.acquire(self.resource, "worker-a", 5)
        with self.store._database() as db:
            db.execute("UPDATE fences SET expires_ns=? WHERE resource=?", (now - 1, self.resource))
        second = self.store.acquire(self.resource, "worker-b", 5)
        self.assertGreater(second["epoch"], first["epoch"])
        with self.assertRaises(FenceLost):
            self.store.release(first)

    def test_bad_resource_and_ttl_fail_closed(self) -> None:
        with self.assertRaises(ReplicationMeshError):
            self.store.acquire("../escape", "worker-a", 30)
        for ttl in (True, 0, 4, 3601, "10"):
            with self.subTest(ttl=ttl), self.assertRaises(ReplicationMeshError):
                self.store.acquire(self.resource, "worker-a", ttl)

    def test_authority_startup_invalidation_fences_previous_tokens(self) -> None:
        first = self.store.acquire(self.resource, "worker-a", 30)
        self.store.invalidate_active_leases()
        with self.assertRaises(FenceLost):
            self.store.assert_active(self.resource, "worker-a", first["token"], first["epoch"])
        second = self.store.acquire(self.resource, "worker-b", 30)
        self.assertEqual(second["epoch"], first["epoch"] + 1)

    def test_concurrent_acquire_has_exactly_one_winner(self) -> None:
        barrier = threading.Barrier(8)
        outcomes: list[object] = []
        guard = threading.Lock()

        def attempt(index: int) -> None:
            barrier.wait()
            try:
                value: object = self.store.acquire(self.resource, f"node-{index}", 30)
            except FenceBusy as exc:
                value = exc
            with guard:
                outcomes.append(value)

        threads = [threading.Thread(target=attempt, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(sum(isinstance(value, dict) for value in outcomes), 1)
        self.assertEqual(sum(isinstance(value, FenceBusy) for value in outcomes), 7)


class SlowReplica(FakeReplica):
    def __init__(self, root: str):
        super().__init__(root)
        self.entered = threading.Event()
        self.finish = threading.Event()

    def ensure(self, key: str, data: bytes) -> bool:
        self.entered.set()
        if not self.finish.wait(5):
            raise ReplicationError("simulated Rclone timeout")
        return super().ensure(key, data)


class ReplicationMeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temporary = tempfile.TemporaryDirectory()
        cls.temp = temporary
        cls.root = Path(temporary.name)
        cls.root.chmod(0o700)
        openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-nodes", "-days", "2", "-subj", "/CN=replication-test-ca",
                "-keyout", cls.root / "ca.key", "-out", cls.root / "ca.pem")
        for name, usage in (("authority", "serverAuth"), ("worker", "clientAuth"), ("unregistered", "clientAuth"), ("foreign", "clientAuth")):
            ca = "ca"
            if name == "foreign":
                openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-days", "2", "-subj", "/CN=foreign-ca",
                        "-keyout", cls.root / "foreign-ca.key", "-out", cls.root / "foreign-ca.pem")
                ca = "foreign-ca"
            key = cls.root / f"{name}.key"
            csr = cls.root / f"{name}.csr"
            cert = cls.root / f"{name}.pem"
            ext = cls.root / f"{name}.ext"
            openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-nodes", "-subj", f"/CN={name}", "-keyout", key, "-out", csr)
            key.chmod(0o600)
            ext.write_text(
                "basicConstraints=CA:FALSE\n"
                f"extendedKeyUsage={usage}\n"
                "subjectAltName=IP:127.0.0.1\n",
                encoding="ascii",
            )
            openssl("x509", "-req", "-in", csr, "-CA", cls.root / f"{ca}.pem",
                    "-CAkey", cls.root / f"{ca}.key", "-CAcreateserial",
                    "-days", "1", "-extfile", ext, "-out", cert)
        cls.server_pin = certificate_fingerprint(cls.root / "authority.pem")
        cls.worker_pin = certificate_fingerprint(cls.root / "worker.pem")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        FakeReplica.stores = {}
        self.authority = ReplicationFenceAuthority(
            {"vault": "test:cas"},
            {self.worker_pin: "worker-1"},
            self.root / "fences.sqlite",
            timeout=5,
        )
        self.server = MeshServer(
            ("127.0.0.1", 0),
            self.authority,
            create_server_context(
                self.__class__.root / "ca.pem",
                self.__class__.root / "authority.pem",
                self.__class__.root / "authority.key",
            ),
            timeout=5,
            max_clients=4,
        )
        self.authority.replicas = {
            "vault": FakeReplica("test:cas")
        }
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.client = FenceClient(
            "127.0.0.1",
            self.server.server_address[1],
            create_client_context(
                self.__class__.root / "ca.pem",
                self.__class__.root / "worker.pem",
                self.__class__.root / "worker.key",
            ),
            self.server_pin,
            timeout=5,
        )

    def stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)

    def test_mtls_fence_and_immutable_put_round_trip(self) -> None:
        self.assertEqual(self.client.namespace_roots(), {"vault": "test:cas"})
        lease = self.client.acquire("artifact:" + "b" * 64, ttl=20)
        block = b"small immutable block"
        key = "blocks/" + hashlib.sha256(block).hexdigest()
        self.assertTrue(self.client.put_if_absent("vault", key, block, lease))
        self.assertFalse(self.client.put_if_absent("vault", key, block, lease))
        self.assertEqual(self.client.read("vault", key, 100), block)
        self.client.release(lease)
        with self.assertRaises(FenceLost):
            self.client.put_if_absent("vault", key, block, lease)

    def test_foreign_certificate_ca_is_rejected(self) -> None:
        foreign = FenceClient(
            "127.0.0.1",
            self.server.server_address[1],
            create_client_context(
                self.__class__.root / "foreign-ca.pem",
                self.__class__.root / "foreign.pem",
                self.__class__.root / "foreign.key",
            ),
            self.server_pin,
            timeout=3,
        )
        with self.assertRaises(ReplicationMeshError):
            foreign.acquire("artifact:" + "c" * 64, ttl=20)

    def test_unenrolled_and_missing_client_certificates_are_refused(self) -> None:
        unregistered = FenceClient(
            "127.0.0.1",
            self.server.server_address[1],
            create_client_context(
                self.__class__.root / "ca.pem",
                self.__class__.root / "unregistered.pem",
                self.__class__.root / "unregistered.key",
            ),
            self.server_pin,
            timeout=3,
        )
        with self.assertRaises(ReplicationMeshError):
            unregistered.acquire("artifact:" + "1" * 64, ttl=20)

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.maximum_version = ssl.TLSVersion.TLSv1_3
        context.verify_mode = ssl.CERT_REQUIRED
        context.check_hostname = True
        context.load_verify_locations(cafile=str(self.__class__.root / "ca.pem"))
        no_certificate = FenceClient(
            "127.0.0.1", self.server.server_address[1], context, self.server_pin, timeout=3
        )
        with self.assertRaises(ReplicationMeshError):
            no_certificate.acquire("artifact:" + "2" * 64, ttl=20)

    def test_tls12_client_context_is_refused(self) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.maximum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED
        context.check_hostname = True
        context.load_verify_locations(cafile=str(self.__class__.root / "ca.pem"))
        context.load_cert_chain(
            str(self.__class__.root / "worker.pem"),
            str(self.__class__.root / "worker.key"),
        )
        with self.assertRaises(ReplicationMeshError):
            FenceClient("127.0.0.1", self.server.server_address[1], context, self.server_pin, timeout=3)

    def test_tls_private_key_symlink_and_insecure_permissions_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            linked_key = root / "linked.key"
            linked_key.symlink_to(self.__class__.root / "worker.key")
            with self.assertRaises(ReplicationMeshError):
                create_client_context(
                    self.__class__.root / "ca.pem",
                    self.__class__.root / "worker.pem",
                    linked_key,
                )

            shared_key = root / "shared.key"
            shared_key.write_bytes((self.__class__.root / "worker.key").read_bytes())
            shared_key.chmod(0o644)
            with self.assertRaises(ReplicationMeshError):
                create_client_context(
                    self.__class__.root / "ca.pem",
                    self.__class__.root / "worker.pem",
                    shared_key,
                )

    def test_wrong_server_pin_is_rejected(self) -> None:
        client = FenceClient(
            "127.0.0.1",
            self.server.server_address[1],
            create_client_context(
                self.__class__.root / "ca.pem",
                self.__class__.root / "worker.pem",
                self.__class__.root / "worker.key",
            ),
            "0" * 64,
            timeout=3,
        )
        with self.assertRaises(ReplicationMeshError):
            client.acquire("artifact:" + "d" * 64, ttl=20)

    def test_unknown_operation_and_invalid_key_are_rejected(self) -> None:
        self.assertEqual(
            self.authority.handle({"op": "shell", "resource": "artifact:" + "e" * 64}, "worker-1")[1]["status"],
            "REJECTED",
        )
        status, _ = self.authority.handle(
            {"op": "read", "namespace": "vault", "key": "../secret"},
            "worker-1",
        )
        self.assertEqual(status, 400)

    def test_write_rejects_hash_mismatch_before_remote_mutation(self) -> None:
        lease = self.client.acquire("artifact:" + "f" * 64, ttl=20)
        payload = b"wrong bytes for the requested content key"
        request = {
            "op": "put-if-absent",
            "resource": lease["resource"],
            "token": lease["token"],
            "epoch": lease["epoch"],
            "namespace": "vault",
            "key": "blocks/" + "0" * 64,
            "data": __import__("base64").b64encode(payload).decode("ascii"),
        }
        status, response = self.authority.handle(request, "worker-1")
        self.assertEqual(status, 400)
        self.assertEqual(response["status"], "REJECTED")
        self.assertEqual(FakeReplica.stores["test:cas"], {})

    def test_single_authority_lock_prevents_two_writers(self) -> None:
        second = ReplicationFenceAuthority(
            {"vault": "test:cas"},
            {self.worker_pin: "worker-1"},
            self.root / "fences.sqlite",
            timeout=5,
        )
        try:
            with self.assertRaises(ReplicationMeshError):
                second.lock_authority()
        finally:
            second.close()

    def test_heartbeat_can_renew_lease_while_remote_put_is_in_flight(self) -> None:
        slow = SlowReplica("test:cas")
        self.authority.replicas["vault"] = slow
        lease = self.client.acquire("artifact:" + "8" * 64, ttl=10)
        payload = b"heartbeat while remote put is busy"
        key = "blocks/" + hashlib.sha256(payload).hexdigest()
        result: list[bool] = []
        writer = threading.Thread(
            target=lambda: result.append(self.client.put_if_absent("vault", key, payload, lease)),
            daemon=True,
        )
        writer.start()
        self.assertTrue(slow.entered.wait(3))
        self.client.renew(lease, ttl=20)
        slow.finish.set()
        writer.join(5)
        self.assertFalse(writer.is_alive())
        self.assertEqual(result, [True])
        self.client.release(lease)

    def test_authority_shutdown_drains_active_put_before_releasing_lock(self) -> None:
        slow = SlowReplica("test:cas")
        self.authority.replicas["vault"] = slow
        lease = self.client.acquire("artifact:" + "9" * 64, ttl=30)
        payload = b"shutdown fencing test"
        key = "blocks/" + hashlib.sha256(payload).hexdigest()
        result: list[bool] = []
        writer = threading.Thread(
            target=lambda: result.append(self.client.put_if_absent("vault", key, payload, lease)),
            daemon=True,
        )
        writer.start()
        self.assertTrue(slow.entered.wait(3))

        self.server.shutdown()
        close_done = threading.Event()
        closer = threading.Thread(
            target=lambda: (self.server.server_close(), close_done.set()),
            daemon=True,
        )
        closer.start()
        time.sleep(0.1)

        contender = ReplicationFenceAuthority(
            {"vault": "test:cas"},
            {self.worker_pin: "worker-1"},
            self.root / "fences.sqlite",
            timeout=5,
        )
        with self.assertRaises(ReplicationMeshError):
            contender.lock_authority()

        slow.finish.set()
        writer.join(5)
        closer.join(5)
        self.assertFalse(writer.is_alive())
        self.assertFalse(closer.is_alive())
        self.assertTrue(close_done.is_set())
        self.assertEqual(result, [True])
        contender.lock_authority()
        contender.close()

    def test_namespace_inventory_rejects_too_short_worker_deadline(self) -> None:
        short_client = FenceClient(
            "127.0.0.1",
            self.server.server_address[1],
            create_client_context(
                self.__class__.root / "ca.pem",
                self.__class__.root / "worker.pem",
                self.__class__.root / "worker.key",
            ),
            self.server_pin,
            timeout=1,
        )
        with self.assertRaises(ReplicationMeshError):
            short_client.namespace_roots()

    def test_fenced_push_refuses_namespace_root_mismatch_before_acquire(self) -> None:
        cas = ArtifactStore(self.root / "cas")
        payload_file = self.root / "mismatched.bin"
        payload_file.write_bytes(b"this must not be sent to a different root")
        artifact_sha = cas.put(payload_file)["sha256"]
        with self.assertRaises(ReplicationMeshError):
            fenced_push(
                cas,
                artifact_sha,
                {"wrong:cas": "vault"},
                self.client,
                ttl=30,
                heartbeat_seconds=2,
            )
        self.assertEqual(FakeReplica.stores["test:cas"], {})

    def test_fenced_push_reuses_existing_cas_protocol(self) -> None:
        cas = ArtifactStore(self.root / "cas")
        payload_file = self.root / "artifact.bin"
        payload_file.write_bytes(b"fenced cas artifact" * 100)
        artifact_sha = cas.put(payload_file)["sha256"]
        result = fenced_push(
            cas,
            artifact_sha,
            {"test:cas": "vault"},
            self.client,
            ttl=30,
            heartbeat_seconds=2,
        )
        self.assertEqual(result["fencing"]["authority"], "mTLS_TLS_1_3")
        remote = FakeReplica.stores["test:cas"]
        self.assertIn("manifests/" + artifact_sha + ".json", remote)
        self.assertTrue(any(key.startswith("blocks/") for key in remote))


if __name__ == "__main__":
    unittest.main()
