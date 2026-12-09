import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from atlas.replication_receipt import (
    ReceiptError,
    generate_key,
    sign_result,
    verify_receipt,
    write_receipt,
    public_key_for_private,
    write_or_verify_receipt,
)


class ReplicationReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.private = self.root / "signer.pem"
        self.key_info = generate_key(self.private)
        self.public = self.key_info["public_key"]
        self.receipt = self.root / "receipt.json"
        self.result = {
            "sha256": hashlib.sha256(b"artifact").hexdigest(),
            "manifest_sha256": hashlib.sha256(b"manifest").hexdigest(),
            "size_bytes": 8,
            "replicas": [
                {"root": "crypt1:omega-cas", "uploaded_blocks": 1, "status": "VERIFIED_READBACK"},
                {"root": "crypt2:omega-cas", "uploaded_blocks": 0, "status": "VERIFIED_READBACK"},
            ],
        }
        write_receipt(self.receipt, self.result, self.private, issued_ns=1_800_000_000_000_000_000)

    def verify(self, path=None, pin=None, expected=None):
        return verify_receipt(
            self.receipt if path is None else path,
            self.public if pin is None else pin,
            expected_artifact_sha256=self.result["sha256"] if expected is None else expected,
        )

    def test_keygen_creates_private_ed25519_key_and_never_overwrites(self):
        self.assertEqual(self.key_info["algorithm"], "Ed25519")
        self.assertEqual(self.private.stat().st_mode & 0o777, 0o600)
        before = self.private.read_bytes()
        with self.assertRaises(ReceiptError):
            generate_key(self.private)
        self.assertEqual(self.private.read_bytes(), before)

    def test_receipt_roundtrip_is_verified_with_external_public_pin(self):
        verified = self.verify()
        self.assertEqual(verified["artifact_sha256"], self.result["sha256"])
        self.assertEqual(verified["manifest_sha256"], self.result["manifest_sha256"])
        self.assertEqual(len(verified["replicas"]), 2)
        self.assertEqual(self.receipt.stat().st_mode & 0o777, 0o600)

    def test_wrong_public_key_pin_is_rejected(self):
        other = self.root / "other.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(other)], check=True)
        other.chmod(0o600)
        with tempfile.TemporaryDirectory() as directory:
            tmp_key = Path(directory) / "other.pem"
            tmp_key.write_bytes(other.read_bytes())
            tmp_key.chmod(0o600)
            result = subprocess.run(
                ["openssl", "pkey", "-in", str(tmp_key), "-passin", "pass:", "-pubout", "-outform", "DER"],
                check=True, capture_output=True,
            ).stdout
        other_pin = base64.b64encode(result).decode("ascii")
        with self.assertRaises(ReceiptError):
            self.verify(pin=other_pin)

    def test_expected_artifact_pin_is_enforced(self):
        with self.assertRaises(ReceiptError):
            self.verify(expected="0" * 64)

    def test_payload_tampering_invalidates_signature(self):
        record = json.loads(self.receipt.read_text())
        record["size_bytes"] += 1
        self.receipt.write_text(json.dumps(record))
        self.receipt.chmod(0o600)
        with self.assertRaises(ReceiptError):
            self.verify()

    def test_signature_tampering_invalidates_signature(self):
        record = json.loads(self.receipt.read_text())
        raw = bytearray(base64.b64decode(record["signature"]))
        raw[0] ^= 0x01
        record["signature"] = base64.b64encode(raw).decode("ascii")
        self.receipt.write_text(json.dumps(record))
        self.receipt.chmod(0o600)
        with self.assertRaises(ReceiptError):
            self.verify()

    def test_duplicate_json_fields_are_rejected(self):
        original = self.receipt.read_text().strip()
        self.receipt.write_text(original[:-1] + ',"schema":"shadow"}')
        self.receipt.chmod(0o600)
        with self.assertRaises(ReceiptError):
            self.verify()

    def test_symlink_receipt_is_rejected(self):
        link = self.root / "linked.json"
        link.symlink_to(self.receipt)
        with self.assertRaises(ReceiptError):
            self.verify(path=link)

    def test_hardlinked_receipt_is_rejected(self):
        linked = self.root / "hardlink.json"
        os.link(self.receipt, linked)
        with self.assertRaises(ReceiptError):
            self.verify(path=linked)

    def test_group_readable_receipt_is_rejected(self):
        self.receipt.chmod(0o640)
        with self.assertRaises(ReceiptError):
            self.verify()

    def test_oversized_receipt_is_rejected(self):
        self.receipt.write_bytes(b"x" * (64 * 1024 + 1))
        self.receipt.chmod(0o600)
        with self.assertRaises(ReceiptError):
            self.verify()

    def test_signing_key_symlink_hardlink_and_unsafe_mode_are_rejected(self):
        linked = self.root / "key-link.pem"
        linked.symlink_to(self.private)
        with self.assertRaises(ReceiptError):
            sign_result(self.result, linked, issued_ns=1)
        hardlink = self.root / "key-hardlink.pem"
        os.link(self.private, hardlink)
        with self.assertRaises(ReceiptError):
            sign_result(self.result, hardlink, issued_ns=1)
        self.private.chmod(0o644)
        with self.assertRaises(ReceiptError):
            sign_result(self.result, self.private, issued_ns=1)

    def test_invalid_result_never_gets_a_signature(self):
        invalid = copy.deepcopy(self.result)
        invalid["replicas"][0]["status"] = "UPLOAD_ATTEMPTED"
        with self.assertRaises(ReceiptError):
            sign_result(invalid, self.private, issued_ns=1)
        invalid = copy.deepcopy(self.result)
        invalid["replicas"].append(copy.deepcopy(invalid["replicas"][0]))
        with self.assertRaises(ReceiptError):
            sign_result(invalid, self.private, issued_ns=1)
        invalid = copy.deepcopy(self.result)
        invalid["size_bytes"] = True
        with self.assertRaises(ReceiptError):
            sign_result(invalid, self.private, issued_ns=1)

    def test_invalid_timestamp_and_key_material_are_rejected(self):
        with self.assertRaises(ReceiptError):
            sign_result(self.result, self.private, issued_ns=True)
        weak = self.root / "weak.pem"
        weak.write_bytes(b"short")
        weak.chmod(0o600)
        with self.assertRaises(ReceiptError):
            sign_result(self.result, weak, issued_ns=1)

    def test_public_key_derivation_and_receipt_retry_are_idempotent(self):
        self.assertEqual(public_key_for_private(self.private), self.public)
        before = self.receipt.read_bytes()
        first = write_or_verify_receipt(self.receipt, self.result, self.private)
        second = write_or_verify_receipt(self.receipt, self.result, self.private)
        self.assertEqual(first["artifact_sha256"], self.result["sha256"])
        self.assertEqual(second["manifest_sha256"], self.result["manifest_sha256"])
        self.assertEqual(self.receipt.read_bytes(), before)

    def test_receipt_retry_refuses_different_manifest_or_size(self):
        altered = dict(self.result)
        altered["manifest_sha256"] = "0" * 64
        with self.assertRaises(ReceiptError):
            write_or_verify_receipt(self.receipt, altered, self.private)
        altered = dict(self.result)
        altered["size_bytes"] += 1
        with self.assertRaises(ReceiptError):
            write_or_verify_receipt(self.receipt, altered, self.private)
        self.assertTrue(self.verify())
    def test_existing_receipt_is_never_overwritten(self):
        original = self.receipt.read_bytes()
        with self.assertRaises(ReceiptError):
            write_receipt(self.receipt, self.result, self.private, issued_ns=2)
        self.assertEqual(self.receipt.read_bytes(), original)

    def test_private_parent_directory_is_required(self):
        shared = self.root / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        unsafe_key = shared / "key.pem"
        with self.assertRaises(ReceiptError):
            generate_key(unsafe_key)


if __name__ == "__main__":
    unittest.main()
