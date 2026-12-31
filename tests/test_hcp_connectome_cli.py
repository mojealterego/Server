import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from atlas.cli import main


def make_connectome_document(
    cortical_nodes=2,
    subcortical_nodes=2,
    *,
    include_cortical_extension=True,
):
    total_nodes = cortical_nodes + subcortical_nodes
    nodes = []
    for node_id in range(total_nodes):
        coordinate = [
            10.0 + float(node_id % 31),
            5.0 + float((node_id * 7) % 29),
            3.0 + float((node_id * 11) % 23),
        ]
        if node_id < cortical_nodes:
            kind = "cortical"
            if node_id < 360:
                source_group = "HCP-MMP1.0"
                label_prefix = "HCP"
            else:
                source_group = "custom_cortical_extension"
                label_prefix = "CUSTOM"
        else:
            kind = "subcortical"
            source_group = "subcortical_extension"
            label_prefix = "SUBCORTEX"
        nodes.append({
            "id": node_id,
            "label": f"{label_prefix}-{node_id:03d}",
            "kind": kind,
            "source_group": source_group,
            "mni_mm": coordinate,
        })

    provenance = {
        "atlas_id": "HCP-MMP1.0",
        "atlas_version": "1.0",
        "atlas_core_sha256": hashlib.sha256(b"HCP-MMP1.0-core-fixture").hexdigest(),
        "subcortical_extension": "HCP-subcortical-fixture",
        "subcortical_extension_sha256": hashlib.sha256(
            b"subcortical-fixture"
        ).hexdigest(),
        "tractography_pipeline": "local-fixture",
        "coordinate_space": "MNI152",
        "source_artifact_sha256": hashlib.sha256(b"test-artifact").hexdigest(),
    }
    if include_cortical_extension:
        provenance["cortical_extension"] = "Super-Brain-custom-cortical-extension-fixture"
        provenance["cortical_extension_sha256"] = hashlib.sha256(
            b"cortical-extension-fixture"
        ).hexdigest()

    edges = [
        {"source": node_id, "target": node_id + 1,
         "weight": 1.0, "distance_mm": 100.0}
        for node_id in range(total_nodes - 1)
    ]
    return {
        "schema": "omega.hcp_connectome.v1",
        "provenance": provenance,
        "nodes": nodes,
        "edges": edges,
    }


class HCPConnectomeCliTests(unittest.TestCase):
    def test_hcp_preflight_writes_machine_readable_report(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "connectome.json"
            output_path = Path(directory) / "report.json"
            standard_document = make_connectome_document(
                cortical_nodes=360,
                subcortical_nodes=47,
                include_cortical_extension=False,
            )
            input_path.write_text(json.dumps(standard_document), encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main([
                    "hcp-preflight", "--connectome", str(input_path),
                    "--cortical-nodes", "360", "--subcortical-nodes", "47",
                    "--output", str(output_path),
                ])
            self.assertEqual(code, 0)
            printed = json.loads(stdout.getvalue())
            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(printed["status"], "CONNECTOME_PREFLIGHT_PASS")
            self.assertEqual(written["atlas"]["nodes"], 407)
            self.assertEqual(written["atlas"]["standard_hcp_mmp1_cortical_nodes"], 360)
            self.assertEqual(written["atlas"]["profile"], "HCP-MMP1.0-360")
            self.assertEqual(written["topology"]["connected_components"], 1)

    def test_hcp_preflight_fails_closed_for_wrong_atlas_node_count(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "connectome.json"
            input_path.write_text(
                json.dumps(make_connectome_document()), encoding="utf-8"
            )
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = main(["hcp-preflight", "--connectome", str(input_path)])
            self.assertEqual(code, 1)
            self.assertIn("Expected 407 atlas nodes", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
