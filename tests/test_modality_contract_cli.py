import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from atlas.cli import main


class ModalityContractCliTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout = StringIO()
        stderr = StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def eeg_descriptor(self):
        return {
            "schema": "omega.super_brain.modality_stream.v1",
            "stream_id": "cli-eeg-1",
            "modality": "eeg",
            "timebase_id": "session-1",
            "payload": {
                "dtype": "float32",
                "shape": [1600, 1],
                "axes": ["time", "channel"],
            },
            "acquisition": {"sample_rate_hz": 200, "window_duration_s": 8},
            "channels": [{
                "id": "Cz", "kind": "eeg", "unit": "uV",
                "position_status": "unknown", "position_m": None,
            }],
            "details": {"position_frame": "MNI305", "position_unit": "m"},
            "provenance": {
                "recording_sha256": "a" * 64,
                "conversion_code_sha256": "b" * 64,
                "dataset_ref": "dataset:cli-test",
                "authorization": "public_research_dataset",
            },
        }

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)

    def test_modality_contract_command_prints_versioned_manifest(self):
        code, stdout, stderr = self.run_cli(["modality-contract"])
        self.assertEqual(code, 0, stderr)
        result = json.loads(stdout)
        self.assertEqual(result["schema"], "omega.super_brain.modality_contracts.v1")
        self.assertEqual(result["top_level_group_count"], 9)
        self.assertEqual(result["stream_count"], 11)

    def test_modality_contract_can_write_new_owner_only_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "contract.json"
            code, stdout, stderr = self.run_cli([
                "modality-contract", "--output", str(output)
            ])
            self.assertEqual(code, 0, stderr)
            self.assertTrue(output.is_file())
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(output.read_text())["stream_count"], 11)
            self.assertEqual(json.loads(stdout)["schema"],
                             "omega.super_brain.modality_contracts.v1")

    def test_modality_validate_checks_local_descriptor(self):
        with tempfile.TemporaryDirectory() as directory:
            descriptor = Path(directory) / "eeg.json"
            output = Path(directory) / "report.json"
            self.write_json(descriptor, self.eeg_descriptor())
            code, stdout, stderr = self.run_cli([
                "modality-validate", "--descriptor", str(descriptor),
                "--output", str(output),
            ])
            self.assertEqual(code, 0, stderr)
            report = json.loads(stdout)
            self.assertEqual(report["status"],
                             "METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED")
            self.assertEqual(json.loads(output.read_text())["payload_shape"], [1600, 1])

    def test_modality_validate_fails_closed_for_invalid_sampling(self):
        with tempfile.TemporaryDirectory() as directory:
            descriptor = Path(directory) / "invalid.json"
            value = self.eeg_descriptor()
            value["acquisition"]["sample_rate_hz"] = 256
            self.write_json(descriptor, value)
            code, _stdout, stderr = self.run_cli([
                "modality-validate", "--descriptor", str(descriptor)
            ])
            self.assertEqual(code, 1)
            self.assertIn("sample rate", stderr.lower())

    def test_modality_validate_requires_parent_argument_for_virtual_scr(self):
        with tempfile.TemporaryDirectory() as directory:
            descriptor = Path(directory) / "virtual.json"
            value = self.eeg_descriptor()
            value["modality"] = "virtual_short_channel_scr"
            value["payload"] = {
                "dtype": "float32", "shape": [80, 1], "axes": ["time", "regressor"]
            }
            value["acquisition"] = {"sample_rate_hz": 5, "window_duration_s": 16}
            value["channels"] = [{"id": "reg-1", "kind": "regressor", "unit": "a.u."}]
            value["details"] = {
                "parent_fnirs_stream_id": "fnirs-1",
                "parent_recording_sha256": "a" * 64,
                "regression_method": "least_squares",
            }
            self.write_json(descriptor, value)
            code, _stdout, stderr = self.run_cli([
                "modality-validate", "--descriptor", str(descriptor)
            ])
            self.assertEqual(code, 1)
            self.assertIn("parent-fnirs", stderr.lower())


if __name__ == "__main__":
    unittest.main()
