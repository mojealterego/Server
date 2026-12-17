import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from atlas.cli import main


def make_connectome_document():
    return {
        "schema": "omega.hcp_connectome.v1",
        "provenance": {
            "atlas_id": "HCP-MMP1.0",
            "atlas_version": "1.0",
            "cortical_extension": "Super-Brain-custom-cortical-extension-fixture",
            "cortical_extension_sha256": hashlib.sha256(b"cortical-extension-fixture").hexdigest(),
            "subcortical_extension": "HCP-subcortical-fixture",
            "subcortical_extension_sha256": hashlib.sha256(b"subcortical-fixture").hexdigest(),
            "tractography_pipeline": "local-fixture",
            "coordinate_space": "MNI152",
            "source_artifact_sha256": hashlib.sha256(b"test-artifact").hexdigest(),
        },
        "nodes": [
            {"id": 0, "label": "C0", "kind": "cortical", "source_group": "HCP-MMP1.0", "mni_mm": [10.0, 0.0, 0.0]},
            {"id": 1, "label": "C1", "kind": "cortical", "source_group": "HCP-MMP1.0", "mni_mm": [0.0, 10.0, 0.0]},
            {"id": 2, "label": "S0", "kind": "subcortical", "source_group": "subcortical_extension", "mni_mm": [0.0, 0.0, 10.0]},
            {"id": 3, "label": "S1", "kind": "subcortical", "source_group": "subcortical_extension", "mni_mm": [-10.0, 0.0, 0.0]},
        ],
        "edges": [
            {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 100.0},
            {"source": 1, "target": 2, "weight": 2.0, "distance_mm": 50.0},
            {"source": 2, "target": 3, "weight": 1.5, "distance_mm": 120.0},
        ],
    }


class HCPConnectomeCliTests(unittest.TestCase):
    def test_hcp_preflight_writes_machine_readable_report(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "connectome.json"
            output_path = Path(directory) / "report.json"
            input_path.write_text(json.dumps(make_connectome_document()), encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main([
                    "hcp-preflight", "--connectome", str(input_path),
                    "--cortical-nodes", "2", "--subcortical-nodes", "2",
                    "--output", str(output_path),
                ])
            self.assertEqual(code, 0)
            printed = json.loads(stdout.getvalue())
            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(printed["status"], "CONNECTOME_PREFLIGHT_PASS")
            self.assertEqual(written["atlas"]["nodes"], 4)
            self.assertEqual(written["topology"]["connected_components"], 1)

    def test_hcp_preflight_fails_closed_for_wrong_atlas_node_count(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "connectome.json"
            input_path.write_text(json.dumps(make_connectome_document()), encoding="utf-8")
            stderr = io.StringIO()
            from contextlib import redirect_stderr
            with redirect_stderr(stderr):
                code = main(["hcp-preflight", "--connectome", str(input_path)])
            self.assertEqual(code, 1)
            self.assertIn("Expected 454 atlas nodes", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
