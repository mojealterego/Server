import tempfile
import unittest
from pathlib import Path

from atlas.smbv import (
    SMBvError, atomic_publish_bytes, benchmark_simulation, chunk_route,
    integrity_scan, recovery_fault_matrix, validate_volume_manifest,
    verify_chunks, volume_manifest,
)


class SMBvTests(unittest.TestCase):
    def test_volume_manifest_is_measured_and_pinned(self):
        with tempfile.TemporaryDirectory() as root:
            manifest = volume_manifest(Path(root), backend_id="local-a",
                                       failure_domain="host-a", now_ns=100)
        self.assertEqual(validate_volume_manifest(manifest)["dialect"], "SMB3.1.1")
        self.assertEqual(manifest["mount_state"], "MOUNTED")

    def test_chunk_route_and_merkle_readback(self):
        payload = b"abc" * 10000
        route = chunk_route(payload, chunk_size=1024)
        self.assertTrue(verify_chunks(payload, route))
        with self.assertRaises(SMBvError): verify_chunks(payload + b"x", route)

    def test_atomic_publish_is_checksum_bound_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "chunk"
            data = b"verified"
            result = atomic_publish_bytes(target, data,
                                          expected_sha256=__import__("hashlib").sha256(data).hexdigest())
            self.assertEqual(result["status"], "PUBLISHED")
            self.assertEqual(target.read_bytes(), data)
            with self.assertRaises(SMBvError):
                atomic_publish_bytes(target, data, expected_sha256=result["sha256"])

    def test_integrity_scan_and_fault_matrix(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "share"
            directory.mkdir()
            (directory / "a").write_bytes(b"a")
            self.assertEqual(integrity_scan(directory)["files"], 1)
        self.assertEqual(len(recovery_fault_matrix()), 9)

    def test_benchmark_is_explicitly_simulated(self):
        result = benchmark_simulation([1, 2, 3, 4, 5])
        self.assertEqual(result["p95_ms"], 4.0)
        self.assertEqual(result["read_amplification"], 1.0)


if __name__ == "__main__": unittest.main()
