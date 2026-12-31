import hashlib
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas"))
from native_cas_gateway import NativeCasGateway, NativeCasStore
from replication_receipt import generate_key, verify_receipt, write_or_verify_receipt


class NativeCasGatewayTest(unittest.TestCase):
    def test_atomic_idempotent_conflict_and_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            storage = root / "storage"; storage.mkdir(mode=0o700)
            keys = root / "keys"; keys.mkdir(mode=0o700)
            receipts = root / "receipts"; receipts.mkdir(mode=0o700)
            private = keys / "signer.pem"
            public = generate_key(private)["public_key"]
            gateway = NativeCasGateway(NativeCasStore({"vault": str(storage)}), "x" * 32, receipts, private)
            payload = b"native-cas-e2e"
            digest = hashlib.sha256(payload).hexdigest()
            key = "blocks/" + digest
            encoded = "bmF0aXZlLWNhcy1lMmU="
            self.assertEqual(gateway.handle({"op": "put-if-absent", "namespace": "vault", "key": key, "data": encoded})[1]["status"], "CREATED")
            self.assertEqual(gateway.handle({"op": "put-if-absent", "namespace": "vault", "key": key, "data": encoded})[1]["status"], "ALREADY_EXISTS")
            self.assertEqual(gateway.handle({"op": "put-if-absent", "namespace": "vault", "key": key, "data": "YmFk"})[0], 409)
            result = {"sha256": digest, "manifest_sha256": hashlib.sha256(b"manifest").hexdigest(), "size_bytes": len(payload), "replicas": [{"root": "native:vault", "uploaded_blocks": 1, "status": "VERIFIED_READBACK"}]}
            receipt = receipts / (digest + ".json")
            write_or_verify_receipt(receipt, result, private)
            verified = verify_receipt(receipt, public, expected_artifact_sha256=digest)
            self.assertEqual(verified["artifact_sha256"], digest)


if __name__ == "__main__":
    unittest.main()

