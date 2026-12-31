from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.release_gate import ReleaseGateError, build_release_gate, sha256_file, verify_release_gate


class ReleaseGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.package = Path(temp.name) / "Server.zip"
        self.package.write_bytes(b"package")
        self.report = {"status": "PASS", "tests": 1464, "failures": 0, "errors": 0}
        self.approval = {"approval_id": "ap-1", "actor": "operator", "scope": "release:server",
                         "decision": "APPROVED", "recorded_at": "2026-12-31T17:00:00Z"}

    def gate(self):
        return build_release_gate(commit_sha="a" * 40, test_report=self.report,
                                  source_fingerprint="b" * 64, package_checksum=sha256_file(self.package),
                                  approval_record=self.approval)

    def test_gate_binds_all_release_inputs(self):
        gate = self.gate()
        result = verify_release_gate(gate, commit_sha="a" * 40, test_report=self.report,
                                     source_fingerprint="b" * 64, package_checksum=sha256_file(self.package),
                                     approval_record=self.approval)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(gate["status"], "RELEASE_QUALIFIED")

    def test_commit_sha_mismatch_is_rejected(self):
        with self.assertRaises(ReleaseGateError):
            verify_release_gate(self.gate(), commit_sha="c" * 40, test_report=self.report,
                                source_fingerprint="b" * 64, package_checksum=sha256_file(self.package),
                                approval_record=self.approval)

    def test_package_checksum_mismatch_is_rejected(self):
        with self.assertRaises(ReleaseGateError):
            verify_release_gate(self.gate(), commit_sha="a" * 40, test_report=self.report,
                                source_fingerprint="b" * 64, package_checksum="d" * 64,
                                approval_record=self.approval)

    def test_nonpassing_report_is_rejected(self):
        report = dict(self.report, failures=1)
        with self.assertRaises(ReleaseGateError):
            build_release_gate(commit_sha="a" * 40, test_report=report, source_fingerprint="b" * 64,
                               package_checksum=sha256_file(self.package), approval_record=self.approval)

    def test_unapproved_or_incomplete_record_is_rejected(self):
        approval = dict(self.approval, decision="PENDING")
        with self.assertRaises(ReleaseGateError):
            build_release_gate(commit_sha="a" * 40, test_report=self.report, source_fingerprint="b" * 64,
                               package_checksum=sha256_file(self.package), approval_record=approval)

    def test_dirty_checkout_is_rejected(self):
        with self.assertRaises(ReleaseGateError):
            build_release_gate(commit_sha="a" * 40, test_report=self.report, source_fingerprint="b" * 64,
                               package_checksum=sha256_file(self.package), approval_record=self.approval,
                               clean_checkout=False)

    def test_gate_tampering_is_rejected(self):
        gate = self.gate()
        gate["source_fingerprint"] = "e" * 64
        with self.assertRaises(ReleaseGateError):
            verify_release_gate(gate, commit_sha="a" * 40, test_report=self.report,
                                source_fingerprint="b" * 64, package_checksum=sha256_file(self.package),
                                approval_record=self.approval)

