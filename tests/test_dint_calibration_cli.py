import hashlib
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from atlas.cli import main
from atlas.dint_calibration import (
    DINT_CALIBRATION_V2_SCHEMA,
    DINT_FEATURE_CONTRACT_SHA256,
    DINT_FEATURE_COUNT,
    DINT_FEATURE_LAYOUT,
    DINT_OUTPUT_HEADS,
)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def calibration_dataset():
    train = []
    for index in range(DINT_FEATURE_COUNT):
        feature = [0.0] * DINT_FEATURE_COUNT
        feature[index] = 1.0
        train.append({
            "sample_id_sha256": digest(f"train-{index}"),
            "group_id_sha256": digest(f"train-group-{index}"),
            "features": feature,
            "targets": [float(index + head + 1) / 100.0
                        for head in range(DINT_OUTPUT_HEADS)],
        })

    def observation(name, group, index):
        feature = [0.0] * DINT_FEATURE_COUNT
        feature[index] = 1.0
        return {
            "sample_id_sha256": digest(name),
            "group_id_sha256": digest(group),
            "features": feature,
            "targets": [float(index + head + 1) / 100.0
                        for head in range(DINT_OUTPUT_HEADS)],
        }

    return {
        "schema": DINT_CALIBRATION_V2_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "observation_unit": "QUERY_KEY_PAIR",
        "split_unit": "participant",
        "feature_count": DINT_FEATURE_COUNT,
        "output_heads": DINT_OUTPUT_HEADS,
        "feature_contract_sha256": DINT_FEATURE_CONTRACT_SHA256,
        "preprocessing_code_sha256": digest("preprocessor"),
        "authorization_basis": "public_research_dataset",
        "target_definition": "CLI integration fixture only",
        "target_source_sha256": digest("target-source"),
        "evaluation_code_sha256": digest("evaluator"),
        "split_manifest_sha256": digest("split-manifest"),
        "regularization_candidates": [1e-4],
        "acceptance_thresholds": {
            "max_mean_rmse": 1.0,
            "max_head_rmse": 1.0,
            "max_mean_mae": 1.0,
        },
        "train": train,
        "validation": [observation("validation", "validation-group", 0)],
        "heldout": [observation("heldout", "heldout-group", 0)],
    }


class DINTCalibrationCliTests(unittest.TestCase):
    def run_cli(self, argv):
        output = StringIO()
        error = StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = main(argv)
        return code, output.getvalue(), error.getvalue()

    def write_private_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)

    def test_dint_calibrate_accepts_v2_and_writes_owner_private_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dataset = root / "calibration.json"
            output = root / "result.json"
            self.write_private_json(dataset, calibration_dataset())
            code, stdout, stderr = self.run_cli([
                "dint-calibrate", "--dataset", str(dataset), "--output", str(output)
            ])
            self.assertEqual(code, 0, stderr)
            report = json.loads(stdout)
            self.assertEqual(report["schema"], "omega.dint_calibration_result.v2")
            self.assertFalse(report["production_accepted"])
            self.assertTrue(output.is_file())
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(output.read_text())["branch_routing_status"],
                             "NOT_SELECTED_REQUIRES_SEPARATE_DINT_ROUTE_ABLATION")

    def test_dint_calibrate_refuses_group_or_world_readable_input(self):
        with tempfile.TemporaryDirectory() as directory:
            dataset = Path(directory) / "public.json"
            dataset.write_text(json.dumps(calibration_dataset()), encoding="utf-8")
            dataset.chmod(0o644)
            code, _stdout, stderr = self.run_cli([
                "dint-calibrate", "--dataset", str(dataset),
                "--output", str(Path(directory) / "result.json"),
            ])
            self.assertEqual(code, 1)
            self.assertIn("mode 0600", stderr)

    def test_dint_routing_policy_defaults_to_disabled(self):
        code, stdout, stderr = self.run_cli(["dint-routing-policy"])
        self.assertEqual(code, 0, stderr)
        result = json.loads(stdout)
        self.assertEqual(result["default_route"], "disabled")
        self.assertEqual(result["branch_selection_evidence"], "NOT_PROVIDED")

    def test_route_plan_requires_bias_when_route_is_enabled(self):
        code, _stdout, stderr = self.run_cli([
            "dint-route-plan", "--route", "signal_only"
        ])
        self.assertEqual(code, 1)
        self.assertIn("--bias", stderr)

    def test_route_plan_requires_output_for_experimental_route(self):
        bias = {
            "schema": "omega.dint_spatial_bias.v1",
            "layout": "omega.super_brain.dint_bias_layout.v1",
            "coefficient_layout": {
                "hcp_harmonics": [0, 256],
                "legendre_degrees": [1, 4],
                "feature_count": 260,
                "source_mapping_status": "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING",
            },
            "heads": 1,
            "sequence_length": 1,
            "connectome_payload_sha256": "c" * 64,
            "harmonic_basis_sha256": "d" * 64,
            "harmonic_solver_id": "fixture-jacobi/1",
            "solver_artifact_sha256": None,
            "solver_artifact_hash_verified": False,
            "bias": [[[0.0]]],
            "scope": "SPATIAL_PRIOR_ADAPTER_ONLY_NOT_TRAINED_OR_BIOLOGICALLY_CALIBRATED",
        }
        with tempfile.TemporaryDirectory() as directory:
            bias_path = Path(directory) / "bias.json"
            self.write_private_json(bias_path, bias)
            code, _stdout, stderr = self.run_cli([
                "dint-route-plan", "--route", "signal_only", "--bias", str(bias_path)
            ])
            self.assertEqual(code, 1)
            self.assertIn("--output", stderr)

    def test_route_plan_accepts_private_bias_and_keeps_route_experimental(self):
        bias = {
            "schema": "omega.dint_spatial_bias.v1",
            "layout": "omega.super_brain.dint_bias_layout.v1",
            "coefficient_layout": {
                "hcp_harmonics": [0, 256],
                "legendre_degrees": [1, 4],
                "feature_count": 260,
                "source_mapping_status": "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING",
            },
            "heads": 1,
            "sequence_length": 2,
            "connectome_payload_sha256": "c" * 64,
            "harmonic_basis_sha256": "d" * 64,
            "harmonic_solver_id": "fixture-jacobi/1",
            "solver_artifact_sha256": None,
            "solver_artifact_hash_verified": False,
            "bias": [[[0.0, 1.0], [1.0, 0.0]]],
            "scope": "SPATIAL_PRIOR_ADAPTER_ONLY_NOT_TRAINED_OR_BIOLOGICALLY_CALIBRATED",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bias_path = root / "bias.json"
            self.write_private_json(bias_path, bias)
            output_path = root / "route-arguments.json"
            code, stdout, stderr = self.run_cli([
                "dint-route-plan", "--route", "signal_only",
                "--bias", str(bias_path), "--output", str(output_path)
            ])
            self.assertEqual(code, 0, stderr)
            result = json.loads(stdout)
            self.assertEqual(result["signal_bias_shape"], [1, 2, 2])
            self.assertIsNone(result["differential_bias_shape"])
            self.assertFalse(result["production_accepted"])
            full_arguments = json.loads(output_path.read_text())
            self.assertIsNotNone(full_arguments["signal_bias"])
            self.assertIsNone(full_arguments["differential_bias"])


if __name__ == "__main__":
    unittest.main()
