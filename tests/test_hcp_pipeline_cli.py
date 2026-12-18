import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from atlas.cli import _verify_hcp_artifact_manifest
from atlas.hcp_artifacts import ARTIFACT_REQUIREMENTS


def write_bundle(directory: Path, requirement):
    artifact = directory / (requirement.artifact_id + ".bin")
    artifact.write_bytes(("source:" + requirement.artifact_id).encode("utf-8"))
    source_sha = hashlib.sha256(artifact.read_bytes()).hexdigest()
    count = requirement.expected_region_count
    regions = []
    for index in range(count):
        is_core = requirement.role == "cortical_core"
        is_custom = requirement.role == "custom_cortical_extension"
        regions.append({
            "id": index,
            "label": f"{requirement.artifact_id}-{index:03d}",
            "kind": "cortical" if is_core or is_custom else "subcortical",
            **({"hemisphere": "L" if index % 2 == 0 else "R"} if is_core else {}),
        })
    catalog = {
        "schema": "omega.hcp_region_catalog.v1",
        "artifact_id": requirement.artifact_id,
        "source_artifact_sha256": source_sha,
        "regions": regions,
    }
    catalog_path = directory / (requirement.artifact_id + ".regions.json")
    catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
    return {
        "artifact_path": artifact.name,
        "region_catalog_path": catalog_path.name,
        "artifact_sha256": source_sha,
        "catalog_sha256": hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
    }


class HCPArtifactSetCliTests(unittest.TestCase):
    def test_verifies_a_standard_407_region_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {
                "schema": "omega.hcp_artifact_set_request.v1",
                "include_custom_cortical_extension": False,
                "artifacts": {
                    requirement.artifact_id: write_bundle(root, requirement)
                    for requirement in (ARTIFACT_REQUIREMENTS[0], ARTIFACT_REQUIREMENTS[2])
                },
            }
            path = root / "artifacts.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            result = _verify_hcp_artifact_manifest(path)
            self.assertEqual(result["status"], "ARTIFACT_SET_VERIFIED")
            self.assertEqual(result["total_regions"], 407)

    def test_rejects_unexpected_or_missing_manifest_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "artifacts.json"
            path.write_text(json.dumps({
                "schema": "omega.hcp_artifact_set_request.v1",
                "include_custom_cortical_extension": False,
                "artifacts": {},
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                _verify_hcp_artifact_manifest(path)


if __name__ == "__main__":
    unittest.main()
