import hashlib
import unittest

from atlas.dint_calibration import (
    DINT_CALIBRATION_SCHEMA,
    DINT_FEATURE_COUNT,
    DINT_FEATURE_LAYOUT,
    DINT_OUTPUT_HEADS,
    DINTCalibrationError,
    calibrate_dint_coefficients,
)


def make_dataset():
    train = []
    for index in range(DINT_FEATURE_COUNT):
        features = [0.0] * DINT_FEATURE_COUNT
        features[index] = 1.0
        targets = [float(index + head + 1) / 100.0 for head in range(DINT_OUTPUT_HEADS)]
        train.append({
            "sample_id": f"train-{index:03d}",
            "features": features,
            "targets": targets,
        })
    heldout = [{
        "sample_id": "heldout-000",
        "features": [1.0] + [0.0] * (DINT_FEATURE_COUNT - 1),
        "targets": [0.01] * DINT_OUTPUT_HEADS,
    }]
    return {
        "schema": DINT_CALIBRATION_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "feature_count": DINT_FEATURE_COUNT,
        "output_heads": DINT_OUTPUT_HEADS,
        "target_definition": "fixture-only explicit calibration target",
        "target_source_sha256": hashlib.sha256(b"fixture-target-source").hexdigest(),
        "evaluation_code_sha256": hashlib.sha256(b"fixture-evaluation-code").hexdigest(),
        "train": train,
        "heldout": heldout,
    }


class DINTCalibrationTests(unittest.TestCase):
    def test_fits_64_by_260_coefficients_and_evaluates_heldout_data(self):
        result = calibrate_dint_coefficients(make_dataset(), regularization=1e-4)
        self.assertEqual(len(result["coefficients"]), DINT_OUTPUT_HEADS)
        self.assertTrue(all(len(head) == DINT_FEATURE_COUNT for head in result["coefficients"]))
        self.assertEqual(result["status"], "COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED")
        self.assertEqual(result["metrics"]["heldout"]["sample_count"], 1)
        self.assertEqual(result["source_mapping_status"].split(";")[0],
                         "SERVER_V1_ENGINEERING_CONVENTION")
        self.assertEqual(len(result["model_sha256"]), 64)

    def test_fit_is_idempotent_for_identical_data_and_seedless_ridge(self):
        dataset = make_dataset()
        first = calibrate_dint_coefficients(dataset, regularization=1e-3)
        second = calibrate_dint_coefficients(dataset, regularization=1e-3)
        self.assertEqual(first["model_sha256"], second["model_sha256"])
        self.assertEqual(first["coefficients"], second["coefficients"])

    def test_rejects_train_heldout_sample_overlap(self):
        dataset = make_dataset()
        dataset["heldout"][0]["sample_id"] = dataset["train"][0]["sample_id"]
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)

    def test_rejects_insufficient_training_rows(self):
        dataset = make_dataset()
        dataset["train"] = dataset["train"][:-1]
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)

    def test_rejects_unknown_feature_layout_and_missing_provenance(self):
        dataset = make_dataset()
        dataset["feature_layout"] = "unknown"
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)
        dataset = make_dataset()
        dataset["target_source_sha256"] = "not-a-hash"
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)

    def test_rejects_wrong_feature_target_width_and_nonfinite_values(self):
        dataset = make_dataset()
        dataset["train"][0]["features"].pop()
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)
        dataset = make_dataset()
        dataset["heldout"][0]["targets"][0] = float("nan")
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)

    def test_regularization_must_be_positive_and_finite(self):
        dataset = make_dataset()
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset, regularization=0)
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset, regularization=float("inf"))


if __name__ == "__main__":
    unittest.main()
