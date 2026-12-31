from __future__ import annotations

import unittest

from atlas.repository_registry import SCHEMA, UNVERIFIED, build_registry, validate_registry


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

