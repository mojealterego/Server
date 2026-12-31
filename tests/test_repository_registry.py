from __future__ import annotations

import unittest

from atlas.repository_registry import (
    LIFECYCLE,
    LifecycleError,
    SCHEMA,
    UNVERIFIED,
    advance_lifecycle,
    build_registry,
    validate_registry,
)


class RepositoryRegistryTests(unittest.TestCase):
    def test_builds_and_validates_complete_metadata_shape(self):
        registry = build_registry()
        validate_registry(registry)
        self.assertEqual(registry["schema"], SCHEMA)
        self.assertEqual(len(registry["repositories"]), 17)
        self.assertTrue(all(entry["canonical_url"] for entry in registry["repositories"]))

    def test_current_github_head_and_default_branch_are_pinned(self):
        entries = {entry["path"]: entry for entry in build_registry()["repositories"]}
        self.assertEqual(entries["mojealterego/ToolNeuron"]["default_branch"], "re-write")
        self.assertEqual(entries["mojealterego/Digital-Life"]["head_sha"], "d15adb82d90b9527b24eb17f9637fc268f099c58")

    def test_unresolved_sources_are_not_silently_substituted(self):
        entries = {entry["path"]: entry for entry in build_registry()["repositories"]}
        self.assertEqual(entries["mojealterego/Omega-X-Evolution"]["head_sha"], UNVERIFIED)
        self.assertEqual(entries["mojealterego/NewGPT"]["host"], "gitlab.com")

    def test_validator_rejects_duplicate_paths(self):
        registry = build_registry()
        registry["repositories"].append(dict(registry["repositories"][0]))
        with self.assertRaises(ValueError):
            validate_registry(registry)

    def test_validator_rejects_guessed_license_shape(self):
        registry = build_registry()
        registry["repositories"][0]["license"] = "MIT"
        with self.assertRaises(ValueError):
            validate_registry(registry)

    def test_lifecycle_starts_at_metadata_or_discovered(self):
        entries = build_registry()["repositories"]
        self.assertIn(entries[0]["lifecycle_status"], {"REPOSITORY_DISCOVERED", "METADATA_VERIFIED"})
        self.assertEqual(LIFECYCLE[0], "REPOSITORY_DISCOVERED")

    def test_lifecycle_allows_only_the_next_gate(self):
        entry = next(item for item in build_registry()["repositories"] if item["lifecycle_status"] == "METADATA_VERIFIED")
        advanced = advance_lifecycle(entry, "SOURCE_VERIFIED", {"source_sha256": "a" * 64})
        self.assertEqual(advanced["lifecycle_status"], "SOURCE_VERIFIED")
        self.assertEqual(advanced["lifecycle_history"][0]["from"], "METADATA_VERIFIED")

    def test_lifecycle_rejects_skipping_gates(self):
        entry = next(item for item in build_registry()["repositories"] if item["lifecycle_status"] == "METADATA_VERIFIED")
        with self.assertRaises(LifecycleError):
            advance_lifecycle(entry, "CONTRACT_TESTED", {"report": "report.json"})

    def test_lifecycle_rejects_empty_evidence(self):
        entry = next(item for item in build_registry()["repositories"] if item["lifecycle_status"] == "METADATA_VERIFIED")
        with self.assertRaises(LifecycleError):
            advance_lifecycle(entry, "SOURCE_VERIFIED", {})

    def test_lifecycle_does_not_mutate_input(self):
        entry = next(item for item in build_registry()["repositories"] if item["lifecycle_status"] == "METADATA_VERIFIED")
        advance_lifecycle(entry, "SOURCE_VERIFIED", {"source_sha256": "b" * 64})
        self.assertEqual(entry["lifecycle_status"], "METADATA_VERIFIED")
        self.assertEqual(entry["lifecycle_history"], [])

