from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.release_assurance import (
    AssuranceError,
    RollbackRehearsal,
    build_sbom,
    make_attestation,
    provenance,
    scan_secrets,
    sign_attestation,
    verify_attestation,
    write_immutable_release_note,
)


class ReleaseAssuranceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "atlas").mkdir()
        (self.root / "requirements.txt").write_text("example==1.0\n")
        (self.root / "atlas" / "core.py").write_text("VALUE = 1\n")

    def test_sbom_is_deterministic_and_marks_unknown_dependency_license(self):
        first = build_sbom(self.root, source_commit="abc123")
        second = build_sbom(self.root, source_commit="abc123")
        self.assertEqual(first, second)
        self.assertEqual(first["dependencies"][0]["license_status"], "UNVERIFIED")
        self.assertEqual(first["sbom_schema"], "omega.server.sbom.v1")

    def test_secret_scan_detects_high_confidence_material(self):
        (self.root / "atlas" / "bad.txt").write_text("token=ghp_abcdefghijklmnopqrstuvwxyz123456\n")
        report = scan_secrets(self.root)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["findings"][0]["path"], "atlas/bad.txt")

    def test_secret_scan_passes_clean_tree(self):
        self.assertEqual(scan_secrets(self.root)["status"], "PASS")

    def test_attestation_sign_and_tamper_detection(self):
        artifact = self.root / "artifact.bin"
        artifact.write_bytes(b"artifact")
        attestation = make_attestation(artifact=artifact, source_commit="abc123",
                                       provenance=provenance(source_commit="abc123",
                                                             source_fingerprint="f" * 64,
                                                             clean_checkout=True))
        signed = sign_attestation(attestation, b"operator-key-012345")
        self.assertTrue(verify_attestation(signed, b"operator-key-012345"))
        signed["sha256"] = "0" * 64
        self.assertFalse(verify_attestation(signed, b"operator-key-012345"))

    def test_short_signing_key_is_rejected(self):
        artifact = self.root / "artifact.bin"
        artifact.write_bytes(b"artifact")
        attestation = make_attestation(artifact=artifact, source_commit="abc",
                                       provenance={"source": "test"})
        with self.assertRaises(AssuranceError):
            sign_attestation(attestation, b"short")

    def test_provenance_requires_source_identity(self):
        with self.assertRaises(AssuranceError):
            provenance(source_commit="", source_fingerprint="f" * 64, clean_checkout=True)

    def test_release_note_is_immutable(self):
        note = self.root / "release" / "NOTES.md"
        write_immutable_release_note(note, "release evidence\n")
        with self.assertRaises(AssuranceError):
            write_immutable_release_note(note, "changed\n")

    def test_rollback_rehearsal_restores_previous_state(self):
        rehearsal = RollbackRehearsal({"version": "old"})
        result = rehearsal.rehearse({"version": "new"})
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["rollback"], "APPLIED")
        self.assertEqual(rehearsal.current["version"], "old")

