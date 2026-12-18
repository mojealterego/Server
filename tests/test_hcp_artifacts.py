import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from atlas.hcp_artifacts import (
    ARTIFACT_REQUIREMENTS,
    HCPArtifactError,
    VerifiedArtifact,
    artifact_requirements_manifest,
    verify_artifact_bundle,
    verify_artifact_set,
)


def write_bundle(directory: Path, requirement, *, count=None, wrong_source=False, bad_partition=False):
    artifact = directory / (requirement.artifact_id + ".bin")
    artifact.write_bytes(("source:" + requirement.artifact_id).encode("utf-8"))
    source_digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    region_count = requirement.expected_region_count if count is None else count
    regions = []
    for index in range(region_count):
        if requirement.role == "tractography_source":
            kind = "cortical" if index < 407 else "subcortical"
            source_group = (
                "HCP-MMP1.0" if index < 360
                else "custom_cortical_extension" if index < 407
                else "subcortical_extension"
            )
            if bad_partition and index == 360:
                source_group = "HCP-MMP1.0"
            region = {
                "id": index,
                "label": f"tractography-region-{index:03d}",
                "kind": kind,
                "source_group": source_group,
            }
        else:
            is_cortical = requirement.role in ("cortical_core", "custom_cortical_extension")
            region = {
                "id": index,
                "label": f"{requirement.artifact_id}-region-{index:03d}",
                "kind": "cortical" if is_cortical else "subcortical",
            }
            if requirement.role == "cortical_core":
                region["hemisphere"] = "L" if index % 2 == 0 else "R"
        regions.append(region)
    catalog = {
        "schema": "omega.hcp_region_catalog.v1",
        "artifact_id": requirement.artifact_id,
        "source_artifact_sha256": "0" * 64 if wrong_source else source_digest,
        "regions": regions,
    }
    catalog_path = directory / (requirement.artifact_id + ".regions.json")
    catalog_path.write_text(json.dumps(catalog, sort_keys=True), encoding="utf-8")
    return artifact, catalog_path, source_digest, hashlib.sha256(catalog_path.read_bytes()).hexdigest()


class ArtifactRequirementsTests(unittest.TestCase):
    def test_requirements_separate_standard_core_from_custom_extensions(self):
        manifest = artifact_requirements_manifest()
        self.assertEqual(manifest["status"], "BLOCKED_ARTIFACTS_NOT_STAGED")
        self.assertEqual(len(manifest["artifacts"]), 4)
        core, custom, subcortical, tractography = manifest["artifacts"]
        self.assertEqual(core["expected_region_count"], 360)
        self.assertTrue(core["standard_atlas"])
        self.assertEqual(custom["expected_region_count"], 47)
        self.assertFalse(custom["standard_atlas"])
        self.assertFalse(custom["required"])
        self.assertEqual(subcortical["expected_region_count"], 47)
        self.assertFalse(subcortical["standard_atlas"])
        self.assertEqual(tractography["expected_region_count"], 454)
        self.assertEqual(tractography["role"], "tractography_source")
        self.assertIsNone(core["expected_sha256"])


class ArtifactVerificationTests(unittest.TestCase):
    def test_verifies_hash_pinned_standard_hcp_core_and_hemispheres(self):
        with tempfile.TemporaryDirectory() as directory:
            requirement = ARTIFACT_REQUIREMENTS[0]
            artifact, catalog, source_sha, catalog_sha = write_bundle(Path(directory), requirement)
            verified = verify_artifact_bundle(
                requirement, artifact, catalog,
                expected_artifact_sha256=source_sha,
                expected_catalog_sha256=catalog_sha,
            )
            self.assertEqual(verified.region_count, 360)
            self.assertEqual(verified.sha256, source_sha)
            self.assertEqual(verified.catalog_sha256, catalog_sha)

    def test_verifies_all_four_independent_sources_for_454_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            verified = {}
            for requirement in ARTIFACT_REQUIREMENTS:
                artifact, catalog, source_sha, catalog_sha = write_bundle(root, requirement)
                verified[requirement.artifact_id] = verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )
            profile = verify_artifact_set(verified, include_custom_cortical_extension=True)
            self.assertEqual(profile["total_regions"], 454)
            self.assertEqual(profile["cortical_regions"], 407)
            self.assertEqual(verified["hcp-tractography-454-connectome"].region_labels[360],
                             "tractography-region-360")
            self.assertEqual(profile["tractography_sha256"],
                             verified["hcp-tractography-454-connectome"].sha256)
            self.assertEqual(profile["source_label_attestation"],
                             "STRUCTURAL_ONLY_NOT_INDEPENDENTLY_ATTESTED")

    def test_verifies_407_node_standard_core_plus_subcortical_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            verified = {}
            for requirement in (ARTIFACT_REQUIREMENTS[0], ARTIFACT_REQUIREMENTS[2]):
                artifact, catalog, source_sha, catalog_sha = write_bundle(root, requirement)
                verified[requirement.artifact_id] = verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )
            profile = verify_artifact_set(verified, include_custom_cortical_extension=False)
            self.assertEqual(profile["profile"], "HCP-MMP1.0-360+SUBCORTICAL-47")
            self.assertEqual(profile["total_regions"], 407)
            self.assertIsNone(profile["tractography_sha256"])

    def test_rejects_source_digest_mismatch_and_unbound_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            requirement = ARTIFACT_REQUIREMENTS[0]
            artifact, catalog, source_sha, catalog_sha = write_bundle(
                Path(directory), requirement, wrong_source=True
            )
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256="0" * 64,
                    expected_catalog_sha256=catalog_sha,
                )
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )

    def test_rejects_catalog_digest_mismatch_and_wrong_region_count(self):
        with tempfile.TemporaryDirectory() as directory:
            requirement = ARTIFACT_REQUIREMENTS[0]
            artifact, catalog, source_sha, catalog_sha = write_bundle(
                Path(directory), requirement, count=359
            )
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )
            artifact, catalog, source_sha, catalog_sha = write_bundle(
                Path(directory), requirement
            )
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256="f" * 64,
                )

    def test_rejects_wrong_tractography_source_partition(self):
        with tempfile.TemporaryDirectory() as directory:
            requirement = ARTIFACT_REQUIREMENTS[3]
            artifact, catalog, source_sha, catalog_sha = write_bundle(
                Path(directory), requirement, bad_partition=True
            )
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, artifact, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )

    def test_rejects_symlinked_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            requirement = ARTIFACT_REQUIREMENTS[0]
            artifact, catalog, source_sha, catalog_sha = write_bundle(root, requirement)
            link = root / "source-link.bin"
            link.symlink_to(artifact)
            with self.assertRaises(HCPArtifactError):
                verify_artifact_bundle(
                    requirement, link, catalog,
                    expected_artifact_sha256=source_sha,
                    expected_catalog_sha256=catalog_sha,
                )

    def test_rejects_profile_with_missing_or_invalid_artifacts(self):
        fake = VerifiedArtifact("hcp-mmp1.0-cortical-core", "cortical_core", 360,
                                "a" * 64, 10, "b" * 64)
        with self.assertRaises(HCPArtifactError):
            verify_artifact_set(
                {"hcp-mmp1.0-cortical-core": fake},
                include_custom_cortical_extension=False,
            )


    def test_connectome_binding_checks_hashes_labels_order_and_source_groups(self):
        from types import SimpleNamespace
        from atlas.hcp_artifacts import verify_connectome_artifact_binding

        core = [f"CORE-{index:03d}" for index in range(360)]
        custom = [f"CUSTOM-{index:03d}" for index in range(47)]
        subcortical = [f"SUB-{index:03d}" for index in range(47)]
        tractography = core + custom + subcortical
        specs = [
            ("hcp-mmp1.0-cortical-core", "cortical_core", core),
            ("super-brain-custom-cortical-extension", "custom_cortical_extension", custom),
            ("super-brain-subcortical-extension", "subcortical_extension", subcortical),
            ("hcp-tractography-454-connectome", "tractography_source", tractography),
        ]
        verified = {
            artifact_id: VerifiedArtifact(
                artifact_id, role, len(labels), hashlib.sha256(artifact_id.encode()).hexdigest(),
                100, hashlib.sha256((artifact_id + "-catalog").encode()).hexdigest(),
                tuple(labels),
            )
            for artifact_id, role, labels in specs
        }
        profile = verify_artifact_set(verified, include_custom_cortical_extension=True)
        profile["verified_artifacts"] = {
            artifact_id: {
                "region_count": item.region_count,
                "region_labels": list(item.region_labels),
            }
            for artifact_id, item in verified.items()
        }
        profile["region_catalog_sha256"] = {
            artifact_id: item.catalog_sha256 for artifact_id, item in verified.items()
        }
        source_groups = (
            ["HCP-MMP1.0"] * 360
            + ["custom_cortical_extension"] * 47
            + ["subcortical_extension"] * 47
        )
        nodes = [
            SimpleNamespace(label=label, source_group=source_groups[index])
            for index, label in enumerate(tractography)
        ]
        provenance = SimpleNamespace(
            atlas_core_sha256=verified[specs[0][0]].sha256,
            cortical_extension_sha256=verified[specs[1][0]].sha256,
            subcortical_extension_sha256=verified[specs[2][0]].sha256,
            source_artifact_sha256=verified[specs[3][0]].sha256,
        )
        connectome = SimpleNamespace(nodes=nodes, provenance=provenance)
        report = verify_connectome_artifact_binding(connectome, profile)
        self.assertEqual(report["status"], "CONNECTOME_SOURCE_BINDING_PASS")
        self.assertTrue(report["region_catalog_labels_matched"])

        nodes[360] = SimpleNamespace(label="wrong-label", source_group="custom_cortical_extension")
        with self.assertRaises(HCPArtifactError):
            verify_connectome_artifact_binding(connectome, profile)

    def test_connectome_binding_rejects_source_group_or_hash_mismatch(self):
        from types import SimpleNamespace
        from atlas.hcp_artifacts import verify_connectome_artifact_binding

        core = [f"CORE-{index:03d}" for index in range(360)]
        custom = [f"CUSTOM-{index:03d}" for index in range(47)]
        subcortical = [f"SUB-{index:03d}" for index in range(47)]
        tractography = core + custom + subcortical
        specs = [
            ("hcp-mmp1.0-cortical-core", "cortical_core", core),
            ("super-brain-custom-cortical-extension", "custom_cortical_extension", custom),
            ("super-brain-subcortical-extension", "subcortical_extension", subcortical),
            ("hcp-tractography-454-connectome", "tractography_source", tractography),
        ]
        verified = {
            artifact_id: VerifiedArtifact(
                artifact_id, role, len(labels), hashlib.sha256(artifact_id.encode()).hexdigest(),
                100, hashlib.sha256((artifact_id + "-catalog").encode()).hexdigest(),
                tuple(labels),
            )
            for artifact_id, role, labels in specs
        }
        profile = verify_artifact_set(verified, include_custom_cortical_extension=True)
        profile["verified_artifacts"] = {
            artifact_id: {
                "region_count": item.region_count,
                "region_labels": list(item.region_labels),
            }
            for artifact_id, item in verified.items()
        }
        source_groups = (
            ["HCP-MMP1.0"] * 360
            + ["custom_cortical_extension"] * 47
            + ["subcortical_extension"] * 47
        )
        nodes = [
            SimpleNamespace(label=label, source_group=source_groups[index])
            for index, label in enumerate(tractography)
        ]
        provenance = SimpleNamespace(
            atlas_core_sha256=verified[specs[0][0]].sha256,
            cortical_extension_sha256=verified[specs[1][0]].sha256,
            subcortical_extension_sha256=verified[specs[2][0]].sha256,
            source_artifact_sha256="0" * 64,
        )
        connectome = SimpleNamespace(nodes=nodes, provenance=provenance)
        with self.assertRaises(HCPArtifactError):
            verify_connectome_artifact_binding(connectome, profile)
        provenance.source_artifact_sha256 = verified[specs[3][0]].sha256
        nodes[360] = SimpleNamespace(label=custom[0], source_group="HCP-MMP1.0")
        with self.assertRaises(HCPArtifactError):
            verify_connectome_artifact_binding(connectome, profile)


if __name__ == "__main__":
    unittest.main()
