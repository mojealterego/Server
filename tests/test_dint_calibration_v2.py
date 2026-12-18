import hashlib
import unittest

from atlas.dint_calibration import (
    DINT_CALIBRATION_V2_SCHEMA,
    DINT_FEATURE_CONTRACT_SHA256,
    DINT_FEATURE_COUNT,
    DINT_FEATURE_LAYOUT,
    DINT_OUTPUT_HEADS,
    MAX_CALIBRATION_TOTAL_SAMPLES,
    DINTCalibrationError,
    calibrate_dint_coefficients,
)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def row(sample_id, group_id, feature_index, *, target_offset=0.0):
    features = [0.0] * DINT_FEATURE_COUNT
    features[feature_index] = 1.0
    targets = [
        float(feature_index + head + 1) / 100.0 + target_offset
        for head in range(DINT_OUTPUT_HEADS)
    ]
    return {
        "sample_id_sha256": digest(sample_id),
        "group_id_sha256": digest(group_id),
        "features": features,
        "targets": targets,
    }


def make_v2_dataset():
    train = [
        row(f"train-{index}", f"subject-train-{index}", index)
        for index in range(DINT_FEATURE_COUNT)
    ]
    validation = [
        row("validation-0", "subject-validation-0", 0),
        row("validation-1", "subject-validation-1", 1),
    ]
    heldout = [
        row("heldout-0", "subject-heldout-0", 0),
        row("heldout-1", "subject-heldout-1", 1),
    ]
    return {
        "schema": DINT_CALIBRATION_V2_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "observation_unit": "QUERY_KEY_PAIR",
        "split_unit": "participant",
        "feature_count": DINT_FEATURE_COUNT,
        "output_heads": DINT_OUTPUT_HEADS,
        "feature_contract_sha256": DINT_FEATURE_CONTRACT_SHA256,
        "preprocessing_code_sha256": digest("preprocessing-code"),
        "authorization_basis": "public_research_dataset",
        "target_definition": "fixture-only externally supplied spatial target",
        "target_source_sha256": digest("target-source"),
        "evaluation_code_sha256": digest("evaluation-code"),
        "split_manifest_sha256": digest("split-manifest"),
        "regularization_candidates": [1e-4, 1e-3],
        "acceptance_thresholds": {
            "max_mean_rmse": 1.0,
            "max_head_rmse": 1.0,
            "max_mean_mae": 1.0,
        },
        "train": train,
        "validation": validation,
        "heldout": heldout,
    }


class DINTCalibrationV2Tests(unittest.TestCase):
    def test_selects_regularization_on_validation_and_evaluates_holdout_once(self):
        result = calibrate_dint_coefficients(make_v2_dataset())
        self.assertEqual(len(result["coefficients"]), DINT_OUTPUT_HEADS)
        self.assertTrue(all(len(head) == DINT_FEATURE_COUNT for head in result["coefficients"]))
        self.assertEqual(len(result["regularization_search"]["candidates"]), 2)
        self.assertEqual(result["regularization_search"]["selection_split"], "validation")
        self.assertEqual(result["metrics"]["heldout_once"]["sample_count"], 2)
        self.assertIn("HELDOUT_THRESHOLDS_MET", result["status"])
        self.assertFalse(result["production_accepted"])
        self.assertEqual(
            result["branch_routing_status"],
            "NOT_SELECTED_REQUIRES_SEPARATE_DINT_ROUTE_ABLATION",
        )

    def test_repeated_calibration_is_byte_deterministic(self):
        first = calibrate_dint_coefficients(make_v2_dataset())
        second = calibrate_dint_coefficients(make_v2_dataset())
        self.assertEqual(first["model_sha256"], second["model_sha256"])
        self.assertEqual(first["coefficients"], second["coefficients"])

    def test_rejects_participant_group_leakage_across_train_and_validation(self):
        dataset = make_v2_dataset()
        dataset["validation"][0]["group_id_sha256"] = dataset["train"][0]["group_id_sha256"]
        with self.assertRaisesRegex(DINTCalibrationError, "source groups overlap"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_group_leakage_between_validation_and_heldout(self):
        dataset = make_v2_dataset()
        dataset["heldout"][0]["group_id_sha256"] = dataset["validation"][0]["group_id_sha256"]
        with self.assertRaisesRegex(DINTCalibrationError, "source groups overlap"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_sample_hash_reuse_even_when_group_is_different(self):
        dataset = make_v2_dataset()
        dataset["heldout"][0]["sample_id_sha256"] = dataset["train"][0]["sample_id_sha256"]
        with self.assertRaisesRegex(DINTCalibrationError, "globally unique"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_unpinned_feature_contract(self):
        dataset = make_v2_dataset()
        dataset["feature_contract_sha256"] = digest("a different feature order")
        with self.assertRaisesRegex(DINTCalibrationError, "Feature contract digest"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_invalid_candidate_regularization_set(self):
        dataset = make_v2_dataset()
        dataset["regularization_candidates"] = [0.0, 0.1]
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)
        dataset = make_v2_dataset()
        dataset["regularization_candidates"] = [0.1, 0.1]
        with self.assertRaises(DINTCalibrationError):
            calibrate_dint_coefficients(dataset)

    def test_rejects_total_sample_limit_before_parsing_rows(self):
        dataset = make_v2_dataset()
        dataset["train"].extend(
            [dataset["train"][0]] * MAX_CALIBRATION_TOTAL_SAMPLES
        )
        with self.assertRaisesRegex(DINTCalibrationError, "Total calibration observations"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_missing_validation_or_heldout_split(self):
        dataset = make_v2_dataset()
        dataset["heldout"] = []
        with self.assertRaisesRegex(DINTCalibrationError, "heldout must be a non-empty"):
            calibrate_dint_coefficients(dataset)
        dataset = make_v2_dataset()
        dataset["validation"] = []
        with self.assertRaisesRegex(DINTCalibrationError, "validation must be a non-empty"):
            calibrate_dint_coefficients(dataset)

    def test_failed_heldout_threshold_does_not_get_accepted(self):
        dataset = make_v2_dataset()
        dataset["acceptance_thresholds"] = {
            "max_mean_rmse": 1e-12,
            "max_head_rmse": 1e-12,
            "max_mean_mae": 1e-12,
        }
        result = calibrate_dint_coefficients(dataset)
        self.assertEqual(result["status"], "HELDOUT_THRESHOLDS_NOT_MET")
        self.assertFalse(result["acceptance"]["passed"])
        self.assertFalse(result["production_accepted"])

    def test_v2_rejects_legacy_regularization_override(self):
        with self.assertRaisesRegex(DINTCalibrationError, "selected from regularization_candidates"):
            calibrate_dint_coefficients(make_v2_dataset(), regularization=1e-3)

    def test_rejects_unapproved_authorization_basis(self):
        dataset = make_v2_dataset()
        dataset["authorization_basis"] = "unknown"
        with self.assertRaisesRegex(DINTCalibrationError, "authorization_basis"):
            calibrate_dint_coefficients(dataset)

    def test_rejects_unknown_top_level_fields(self):
        dataset = make_v2_dataset()
        dataset["automatic_branch_selection"] = True
        with self.assertRaisesRegex(DINTCalibrationError, "unknown or missing"):
            calibrate_dint_coefficients(dataset)

    def test_legacy_v1_remains_supported_but_is_not_production_accepted(self):
        from atlas.dint_calibration import DINT_CALIBRATION_SCHEMA

        train = []
        for index in range(DINT_FEATURE_COUNT):
            features = [0.0] * DINT_FEATURE_COUNT
            features[index] = 1.0
            train.append({
                "sample_id": f"legacy-train-{index}",
                "features": features,
                "targets": [float(index + head + 1) / 100.0
                            for head in range(DINT_OUTPUT_HEADS)],
            })
        heldout = [{
            "sample_id": "legacy-heldout",
            "features": [1.0] + [0.0] * (DINT_FEATURE_COUNT - 1),
            "targets": [0.01] * DINT_OUTPUT_HEADS,
        }]
        legacy = {
            "schema": DINT_CALIBRATION_SCHEMA,
            "feature_layout": DINT_FEATURE_LAYOUT,
            "feature_count": DINT_FEATURE_COUNT,
            "output_heads": DINT_OUTPUT_HEADS,
            "target_definition": "legacy compatibility fixture",
            "target_source_sha256": digest("legacy-target"),
            "evaluation_code_sha256": digest("legacy-evaluator"),
            "train": train,
            "heldout": heldout,
        }
        result = calibrate_dint_coefficients(legacy)
        self.assertEqual(
            result["status"],
            "COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED",
        )


if __name__ == "__main__":
    unittest.main()
