"""Deterministic ridge calibration for the Server-v1 DINT spatial coefficients.

This is a coefficient calibrator, not Transformer training. It accepts explicit
260-dimensional Server-v1 feature rows and 64 externally defined calibration
targets. It never manufactures labels or treats synthetic fixtures as trained weights.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping, Sequence


DINT_CALIBRATION_SCHEMA = "omega.dint_calibration_dataset.v1"
DINT_CALIBRATION_V2_SCHEMA = "omega.dint_calibration_dataset.v2"
DINT_CALIBRATION_RESULT_SCHEMA = "omega.dint_calibration_result.v1"
DINT_CALIBRATION_V2_RESULT_SCHEMA = "omega.dint_calibration_result.v2"
DINT_FEATURE_COUNT = 260
DINT_OUTPUT_HEADS = 64
DINT_FEATURE_LAYOUT = "server-v1-hcp256-legendre-p1-p4"
DINT_FEATURE_CONTRACT_SCHEMA = "omega.dint_feature_contract.v1"
DINT_FEATURE_CONTRACT = {
    "schema": DINT_FEATURE_CONTRACT_SCHEMA,
    "feature_layout": DINT_FEATURE_LAYOUT,
    "observation_unit": "QUERY_KEY_PAIR",
    "columns": [
        {"start": 0, "end_exclusive": 256, "name": "HCP_GRAPH_HARMONIC_PAIR_PRODUCTS"},
        {"start": 256, "end_exclusive": 260, "name": "SPHERICAL_LEGENDRE_P1_TO_P4"},
    ],
    "source_mapping_status": "SERVER_V1_ENGINEERING_CONVENTION_SOURCE_PDF_DOES_NOT_DEFINE_PACKING",
    "production_compatibility": False,
}
DINT_FEATURE_CONTRACT_SHA256 = hashlib.sha256(
    json.dumps(DINT_FEATURE_CONTRACT, sort_keys=True, separators=(",", ":")).encode("ascii")
).hexdigest()
MAX_CALIBRATION_SAMPLES = 10000
MAX_CALIBRATION_TOTAL_SAMPLES = 10000
ALLOWED_AUTHORIZATION_BASES = {
    "public_research_dataset", "consented_research", "institutional_approval"
}


class DINTCalibrationError(ValueError):
    """Raised when calibration data or a ridge fit is invalid."""


def _finite(value: Any, field: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise DINTCalibrationError(f"{field} must be a finite number")
    return float(value)


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise DINTCalibrationError(f"{field} must be a 64-character SHA-256 digest")
    normalized = value.lower()
    if any(char not in "0123456789abcdef" for char in normalized):
        raise DINTCalibrationError(f"{field} must be a hexadecimal SHA-256 digest")
    return normalized


def _canonical_digest(document: Mapping[str, Any]) -> str:
    try:
        payload = json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            allow_nan=False,
        ).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise DINTCalibrationError("Calibration dataset is not canonical JSON data") from exc
    return hashlib.sha256(payload).hexdigest()


def _parse_samples(
    samples: Any,
    *,
    field: str,
    expected_features: int,
    expected_heads: int,
) -> tuple[list[str], list[list[float]], list[list[float]]]:
    if not isinstance(samples, list) or not samples:
        raise DINTCalibrationError(f"{field} must be a non-empty array")
    if len(samples) > MAX_CALIBRATION_SAMPLES:
        raise DINTCalibrationError(f"{field} exceeds the {MAX_CALIBRATION_SAMPLES}-sample safety limit")
    identifiers: list[str] = []
    features: list[list[float]] = []
    targets: list[list[float]] = []
    seen: set[str] = set()
    for index, sample in enumerate(samples):
        if not isinstance(sample, Mapping):
            raise DINTCalibrationError(f"{field}[{index}] must be an object")
        sample_id = sample.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id.strip() or len(sample_id) > 160:
            raise DINTCalibrationError(f"{field}[{index}].sample_id is invalid")
        sample_id = sample_id.strip()
        if sample_id in seen:
            raise DINTCalibrationError(f"{field} contains duplicate sample IDs")
        seen.add(sample_id)
        row = sample.get("features")
        target = sample.get("targets")
        if not isinstance(row, list) or len(row) != expected_features:
            raise DINTCalibrationError(
                f"{field}[{index}].features must contain exactly {expected_features} values"
            )
        if not isinstance(target, list) or len(target) != expected_heads:
            raise DINTCalibrationError(
                f"{field}[{index}].targets must contain exactly {expected_heads} values"
            )
        identifiers.append(sample_id)
        features.append([_finite(value, f"{field}[{index}].features") for value in row])
        targets.append([_finite(value, f"{field}[{index}].targets") for value in target])
    return identifiers, features, targets


def _cholesky(matrix: list[list[float]]) -> list[list[float]]:
    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for row in range(size):
        for column in range(row + 1):
            value = matrix[row][column]
            for inner in range(column):
                value -= lower[row][inner] * lower[column][inner]
            if row == column:
                if not math.isfinite(value) or value <= 0.0:
                    raise DINTCalibrationError("Ridge normal matrix is not positive definite")
                lower[row][column] = math.sqrt(value)
            else:
                lower[row][column] = value / lower[column][column]
    return lower


def _solve_cholesky(
    lower: list[list[float]],
    right_hand_side: list[list[float]],
) -> list[list[float]]:
    size = len(lower)
    outputs = len(right_hand_side[0])
    forward = [[0.0] * outputs for _ in range(size)]
    for row in range(size):
        for output in range(outputs):
            value = right_hand_side[row][output]
            for inner in range(row):
                value -= lower[row][inner] * forward[inner][output]
            forward[row][output] = value / lower[row][row]

    solution = [[0.0] * outputs for _ in range(size)]
    for row in range(size - 1, -1, -1):
        for output in range(outputs):
            value = forward[row][output]
            for inner in range(row + 1, size):
                value -= lower[inner][row] * solution[inner][output]
            solution[row][output] = value / lower[row][row]
    return solution


def _fit_ridge(
    features: list[list[float]],
    targets: list[list[float]],
    *,
    regularization: float,
) -> list[list[float]]:
    sample_count = len(features)
    feature_count = len(features[0])
    head_count = len(targets[0])
    gram = [[0.0] * feature_count for _ in range(feature_count)]
    right = [[0.0] * head_count for _ in range(feature_count)]

    for sample_index in range(sample_count):
        row = features[sample_index]
        target = targets[sample_index]
        for left in range(feature_count):
            left_value = row[left]
            for right_index in range(left, feature_count):
                gram[left][right_index] += left_value * row[right_index]
            for head in range(head_count):
                right[left][head] += left_value * target[head]

    for left in range(feature_count):
        for right_index in range(left):
            gram[left][right_index] = gram[right_index][left]
        gram[left][left] += regularization

    if any(not math.isfinite(value) for row in gram for value in row):
        raise DINTCalibrationError("Ridge Gram matrix overflowed")
    if any(not math.isfinite(value) for row in right for value in row):
        raise DINTCalibrationError("Ridge right-hand side overflowed")
    lower = _cholesky(gram)
    by_feature = _solve_cholesky(lower, right)
    return [
        [by_feature[feature][head] for feature in range(feature_count)]
        for head in range(head_count)
    ]


def _metrics(
    features: list[list[float]],
    targets: list[list[float]],
    coefficients: list[list[float]],
) -> dict[str, Any]:
    heads = len(coefficients)
    count = len(features)
    squared_error = [0.0] * heads
    absolute_error = [0.0] * heads
    for row, expected in zip(features, targets):
        for head in range(heads):
            predicted = sum(value * weight for value, weight in zip(row, coefficients[head]))
            error = predicted - expected[head]
            squared = error * error
            if not math.isfinite(predicted) or not math.isfinite(error) or not math.isfinite(squared):
                raise DINTCalibrationError("DINT evaluation metric overflowed")
            squared_error[head] += squared
            absolute_error[head] += abs(error)
            if not math.isfinite(squared_error[head]) or not math.isfinite(absolute_error[head]):
                raise DINTCalibrationError("DINT aggregate evaluation metric overflowed")
    head_rmse = [math.sqrt(value / count) for value in squared_error]
    head_mae = [value / count for value in absolute_error]
    return {
        "sample_count": count,
        "rmse_by_head": head_rmse,
        "mae_by_head": head_mae,
        "mean_rmse": sum(head_rmse) / heads,
        "max_rmse": max(head_rmse),
        "mean_mae": sum(head_mae) / heads,
    }


def calibrate_dint_coefficients(
    document: Mapping[str, Any],
    *,
    regularization: float | None = None,
) -> dict[str, Any]:
    """Fit legacy v1 or validation-selected v2 64 x 260 spatial coefficients."""
    if isinstance(document, Mapping) and document.get("schema") == DINT_CALIBRATION_V2_SCHEMA:
        if regularization is not None:
            raise DINTCalibrationError(
                "v2 regularization is selected from regularization_candidates in the dataset"
            )
        return calibrate_dint_coefficients_v2(document)
    if not isinstance(document, Mapping) or document.get("schema") != DINT_CALIBRATION_SCHEMA:
        raise DINTCalibrationError("Unsupported DINT calibration dataset schema")
    if document.get("feature_layout") != DINT_FEATURE_LAYOUT:
        raise DINTCalibrationError("Dataset feature layout must be the explicit Server-v1 convention")
    if document.get("feature_count") != DINT_FEATURE_COUNT:
        raise DINTCalibrationError("Dataset feature_count must be 260")
    if document.get("output_heads") != DINT_OUTPUT_HEADS:
        raise DINTCalibrationError("Dataset output_heads must be 64")
    target_definition = document.get("target_definition")
    if not isinstance(target_definition, str) or not target_definition.strip():
        raise DINTCalibrationError("An explicit target_definition is required")
    target_source_sha256 = _sha256(document.get("target_source_sha256"), "target_source_sha256")
    evaluation_code_sha256 = _sha256(
        document.get("evaluation_code_sha256"), "evaluation_code_sha256"
    )
    strength = _finite(
        1e-4 if regularization is None else regularization, "regularization"
    )
    if strength <= 0:
        raise DINTCalibrationError("Ridge regularization must be strictly positive")

    train_ids, train_x, train_y = _parse_samples(
        document.get("train"), field="train",
        expected_features=DINT_FEATURE_COUNT, expected_heads=DINT_OUTPUT_HEADS,
    )
    heldout_ids, heldout_x, heldout_y = _parse_samples(
        document.get("heldout"), field="heldout",
        expected_features=DINT_FEATURE_COUNT, expected_heads=DINT_OUTPUT_HEADS,
    )
    if len(train_x) < DINT_FEATURE_COUNT:
        raise DINTCalibrationError(
            f"At least {DINT_FEATURE_COUNT} training samples are required for the 260-feature fit"
        )
    overlap = set(train_ids).intersection(heldout_ids)
    if overlap:
        raise DINTCalibrationError("Training and held-out sample IDs must be disjoint")

    coefficients = _fit_ridge(train_x, train_y, regularization=strength)
    if any(not math.isfinite(value) for head in coefficients for value in head):
        raise DINTCalibrationError("Ridge fit produced non-finite coefficients")
    train_metrics = _metrics(train_x, train_y, coefficients)
    heldout_metrics = _metrics(heldout_x, heldout_y, coefficients)
    dataset_identity = {
        "schema": DINT_CALIBRATION_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "target_definition": target_definition.strip(),
        "target_source_sha256": target_source_sha256,
        "evaluation_code_sha256": evaluation_code_sha256,
        "train": [
            {"sample_id": sample_id, "features": row, "targets": target}
            for sample_id, row, target in zip(train_ids, train_x, train_y)
        ],
        "heldout": [
            {"sample_id": sample_id, "features": row, "targets": target}
            for sample_id, row, target in zip(heldout_ids, heldout_x, heldout_y)
        ],
    }
    dataset_sha256 = _canonical_digest(dataset_identity)
    model_identity = {
        "schema": DINT_CALIBRATION_RESULT_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "regularization": strength,
        "target_source_sha256": target_source_sha256,
        "evaluation_code_sha256": evaluation_code_sha256,
        "dataset_sha256": dataset_sha256,
        "coefficients": coefficients,
    }
    model_sha256 = _canonical_digest(model_identity)
    return {
        **model_identity,
        "model_sha256": model_sha256,
        "status": "COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED",
        "coefficients": coefficients,
        "metrics": {"train": train_metrics, "heldout": heldout_metrics},
        "training_sample_count": len(train_x),
        "heldout_sample_count": len(heldout_x),
        "training_sample_ids_sha256": hashlib.sha256(
            "\n".join(sorted(train_ids)).encode("utf-8")
        ).hexdigest(),
        "heldout_sample_ids_sha256": hashlib.sha256(
            "\n".join(sorted(heldout_ids)).encode("utf-8")
        ).hexdigest(),
        "source_mapping_status": (
            "SERVER_V1_ENGINEERING_CONVENTION; SOURCE_PDF_DOES_NOT_DEFINE_260_COLUMN_PACKING"
        ),
        "limitations": [
            "This fits only the externally supervised 64 x 260 spatial coefficient interface.",
            "It does not train DINT/Transformer weights or choose which attention branch consumes the bias.",
            "No model is production-accepted without a predeclared held-out acceptance threshold and an independently reviewed target definition.",
            "The 260-column feature layout remains a Server-v1 engineering convention, not a recovered source mapping.",
            "Use only appropriately consented, provenance-tracked calibration data.",
        ],
    }



def _parse_samples_v2(
    samples: Any,
    *,
    field: str,
) -> tuple[list[str], list[str], list[list[float]], list[list[float]]]:
    if not isinstance(samples, list) or not samples:
        raise DINTCalibrationError(f"{field} must be a non-empty array")
    if len(samples) > MAX_CALIBRATION_SAMPLES:
        raise DINTCalibrationError(
            f"{field} exceeds the {MAX_CALIBRATION_SAMPLES}-sample safety limit"
        )
    sample_ids: list[str] = []
    group_ids: list[str] = []
    features: list[list[float]] = []
    targets: list[list[float]] = []
    seen: set[str] = set()
    for index, sample in enumerate(samples):
        if not isinstance(sample, Mapping) or set(sample) != {
            "sample_id_sha256", "group_id_sha256", "features", "targets"
        }:
            raise DINTCalibrationError(
                f"{field}[{index}] must contain exactly hashed sample/group IDs, features and targets"
            )
        sample_id = _sha256(sample.get("sample_id_sha256"), f"{field}[{index}].sample_id_sha256")
        group_id = _sha256(sample.get("group_id_sha256"), f"{field}[{index}].group_id_sha256")
        if sample_id in seen:
            raise DINTCalibrationError(f"{field} contains duplicate sample hashes")
        seen.add(sample_id)
        row = sample.get("features")
        target = sample.get("targets")
        if not isinstance(row, list) or len(row) != DINT_FEATURE_COUNT:
            raise DINTCalibrationError(
                f"{field}[{index}].features must contain exactly {DINT_FEATURE_COUNT} values"
            )
        if not isinstance(target, list) or len(target) != DINT_OUTPUT_HEADS:
            raise DINTCalibrationError(
                f"{field}[{index}].targets must contain exactly {DINT_OUTPUT_HEADS} values"
            )
        sample_ids.append(sample_id)
        group_ids.append(group_id)
        features.append([
            _finite(value, f"{field}[{index}].features") for value in row
        ])
        targets.append([
            _finite(value, f"{field}[{index}].targets") for value in target
        ])
    return sample_ids, group_ids, features, targets


def _validate_hash_field(document: Mapping[str, Any], field: str) -> str:
    return _sha256(document.get(field), field)


def _merge_rows(
    left_x: list[list[float]],
    right_x: list[list[float]],
    left_y: list[list[float]],
    right_y: list[list[float]],
) -> tuple[list[list[float]], list[list[float]]]:
    return left_x + right_x, left_y + right_y


def calibrate_dint_coefficients_v2(document: Mapping[str, Any]) -> dict[str, Any]:
    """Cross-group ridge selection with predeclared thresholds and a sealed holdout.

    Training fits candidates. Validation selects regularization. The selected candidate
    is refit on train+validation exactly once, then the held-out split is evaluated once.
    Group hashes must be disjoint across all three splits to prevent participant/session
    leakage. This remains a coefficient calibration result, never Transformer training.
    """
    if not isinstance(document, Mapping) or document.get("schema") != DINT_CALIBRATION_V2_SCHEMA:
        raise DINTCalibrationError("Unsupported DINT v2 calibration dataset schema")
    required = {
        "schema", "feature_layout", "observation_unit", "split_unit",
        "feature_count", "output_heads", "feature_contract_sha256",
        "preprocessing_code_sha256", "authorization_basis", "target_definition",
        "target_source_sha256", "evaluation_code_sha256",
        "split_manifest_sha256", "regularization_candidates",
        "acceptance_thresholds", "train", "validation", "heldout",
    }
    if set(document) != required:
        raise DINTCalibrationError("DINT v2 dataset has unknown or missing top-level fields")
    if document["feature_layout"] != DINT_FEATURE_LAYOUT:
        raise DINTCalibrationError("Dataset feature layout must be the explicit Server-v1 convention")
    if document["observation_unit"] != "QUERY_KEY_PAIR":
        raise DINTCalibrationError("observation_unit must be QUERY_KEY_PAIR")
    if not isinstance(document["split_unit"], str) or document["split_unit"] not in {
        "participant", "animal", "recording", "session", "independent_source_unit"
    }:
        raise DINTCalibrationError("split_unit must identify the independent acquisition unit")
    if document["feature_count"] != DINT_FEATURE_COUNT:
        raise DINTCalibrationError("Dataset feature_count must be 260")
    if document["output_heads"] != DINT_OUTPUT_HEADS:
        raise DINTCalibrationError("Dataset output_heads must be 64")
    feature_contract_sha256 = _validate_hash_field(document, "feature_contract_sha256")
    if feature_contract_sha256 != DINT_FEATURE_CONTRACT_SHA256:
        raise DINTCalibrationError("Feature contract digest does not match the frozen Server-v1 contract")
    preprocessing_sha256 = _validate_hash_field(document, "preprocessing_code_sha256")
    authorization_basis = document["authorization_basis"]
    if not isinstance(authorization_basis, str) or authorization_basis not in ALLOWED_AUTHORIZATION_BASES:
        raise DINTCalibrationError("authorization_basis must identify an approved research basis")
    target_source_sha256 = _validate_hash_field(document, "target_source_sha256")
    evaluation_code_sha256 = _validate_hash_field(document, "evaluation_code_sha256")
    split_manifest_sha256 = _validate_hash_field(document, "split_manifest_sha256")
    target_definition = document["target_definition"]
    if (not isinstance(target_definition, str) or not target_definition.strip()
            or len(target_definition) > 2048):
        raise DINTCalibrationError("An explicit bounded target_definition is required")

    candidates = document["regularization_candidates"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 8:
        raise DINTCalibrationError("regularization_candidates must contain 1..8 values")
    strengths = [_finite(value, "regularization_candidates") for value in candidates]
    if any(value <= 0.0 for value in strengths) or len(set(strengths)) != len(strengths):
        raise DINTCalibrationError("Regularization candidates must be unique and strictly positive")

    thresholds = document["acceptance_thresholds"]
    if not isinstance(thresholds, Mapping) or set(thresholds) != {
        "max_mean_rmse", "max_head_rmse", "max_mean_mae"
    }:
        raise DINTCalibrationError("acceptance_thresholds must predeclare all three error ceilings")
    threshold_values = {
        key: _finite(value, f"acceptance_thresholds.{key}")
        for key, value in thresholds.items()
    }
    if any(value <= 0.0 for value in threshold_values.values()):
        raise DINTCalibrationError("All held-out acceptance thresholds must be strictly positive")

    raw_splits = {
        split_name: document[split_name]
        for split_name in ("train", "validation", "heldout")
    }
    for split_name, raw_samples in raw_splits.items():
        if not isinstance(raw_samples, list) or not raw_samples:
            raise DINTCalibrationError(f"{split_name} must be a non-empty array")
    declared_total = sum(len(raw_samples) for raw_samples in raw_splits.values())
    if declared_total > MAX_CALIBRATION_TOTAL_SAMPLES:
        raise DINTCalibrationError(
            f"Total calibration observations exceed {MAX_CALIBRATION_TOTAL_SAMPLES}"
        )

    splits: dict[str, tuple[list[str], list[str], list[list[float]], list[list[float]]]] = {}
    for split_name in ("train", "validation", "heldout"):
        splits[split_name] = _parse_samples_v2(
            raw_splits[split_name], field=split_name
        )
    train_ids, train_groups, train_x, train_y = splits["train"]
    validation_ids, validation_groups, validation_x, validation_y = splits["validation"]
    heldout_ids, heldout_groups, heldout_x, heldout_y = splits["heldout"]
    total_samples = len(train_x) + len(validation_x) + len(heldout_x)
    if total_samples > MAX_CALIBRATION_TOTAL_SAMPLES:
        raise DINTCalibrationError(
            f"Total calibration observations exceed {MAX_CALIBRATION_TOTAL_SAMPLES}"
        )
    if len(train_x) < DINT_FEATURE_COUNT:
        raise DINTCalibrationError(
            f"At least {DINT_FEATURE_COUNT} training observations are required"
        )
    all_sample_ids = train_ids + validation_ids + heldout_ids
    if len(set(all_sample_ids)) != len(all_sample_ids):
        raise DINTCalibrationError("Sample hashes must be globally unique across all splits")

    group_sets = {
        "train": set(train_groups),
        "validation": set(validation_groups),
        "heldout": set(heldout_groups),
    }
    if group_sets["train"] & group_sets["validation"]:
        raise DINTCalibrationError("Training and validation source groups overlap")
    if group_sets["train"] & group_sets["heldout"]:
        raise DINTCalibrationError("Training and held-out source groups overlap")
    if group_sets["validation"] & group_sets["heldout"]:
        raise DINTCalibrationError("Validation and held-out source groups overlap")

    candidate_reports = []
    selected_strength: float | None = None
    selected_validation_rmse = math.inf
    for strength in sorted(strengths):
        coefficients = _fit_ridge(train_x, train_y, regularization=strength)
        validation_metrics = _metrics(validation_x, validation_y, coefficients)
        candidate_reports.append({
            "regularization": strength,
            "validation_metrics": validation_metrics,
        })
        score = validation_metrics["mean_rmse"]
        if (score < selected_validation_rmse
                or (score == selected_validation_rmse
                    and (selected_strength is None or strength > selected_strength))):
            selected_validation_rmse = score
            selected_strength = strength
    if selected_strength is None:
        raise DINTCalibrationError("No valid regularization candidate was evaluated")

    fit_x, fit_y = _merge_rows(train_x, validation_x, train_y, validation_y)
    coefficients = _fit_ridge(fit_x, fit_y, regularization=selected_strength)
    if any(
        not math.isfinite(value)
        for head in coefficients for value in head
    ):
        raise DINTCalibrationError("Final ridge fit produced non-finite coefficients")
    fit_metrics = _metrics(fit_x, fit_y, coefficients)
    heldout_metrics = _metrics(heldout_x, heldout_y, coefficients)

    gate_checks = {
        "mean_rmse": heldout_metrics["mean_rmse"] <= threshold_values["max_mean_rmse"],
        "max_head_rmse": heldout_metrics["max_rmse"] <= threshold_values["max_head_rmse"],
        "mean_mae": heldout_metrics["mean_mae"] <= threshold_values["max_mean_mae"],
    }
    heldout_gate_passed = all(gate_checks.values())

    dataset_identity = {
        "schema": DINT_CALIBRATION_V2_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "observation_unit": "QUERY_KEY_PAIR",
        "split_unit": document["split_unit"],
        "feature_contract_sha256": feature_contract_sha256,
        "preprocessing_code_sha256": preprocessing_sha256,
        "authorization_basis": authorization_basis,
        "target_definition": target_definition.strip(),
        "target_source_sha256": target_source_sha256,
        "evaluation_code_sha256": evaluation_code_sha256,
        "split_manifest_sha256": split_manifest_sha256,
        "regularization_candidates": sorted(strengths),
        "acceptance_thresholds": threshold_values,
        "splits": {
            name: [
                {
                    "sample_id_sha256": sample_id,
                    "group_id_sha256": group_id,
                    "features": row,
                    "targets": target,
                }
                for sample_id, group_id, row, target in zip(*values)
            ]
            for name, values in splits.items()
        },
    }
    dataset_sha256 = _canonical_digest(dataset_identity)
    model_identity = {
        "schema": DINT_CALIBRATION_V2_RESULT_SCHEMA,
        "feature_layout": DINT_FEATURE_LAYOUT,
        "feature_contract_sha256": feature_contract_sha256,
        "preprocessing_code_sha256": preprocessing_sha256,
        "authorization_basis": authorization_basis,
        "target_source_sha256": target_source_sha256,
        "evaluation_code_sha256": evaluation_code_sha256,
        "split_manifest_sha256": split_manifest_sha256,
        "dataset_sha256": dataset_sha256,
        "selected_regularization": selected_strength,
        "coefficients": coefficients,
    }
    model_sha256 = _canonical_digest(model_identity)
    return {
        **model_identity,
        "model_sha256": model_sha256,
        "status": (
            "HELDOUT_THRESHOLDS_MET_REQUIRES_INDEPENDENT_REVIEW"
            if heldout_gate_passed else "HELDOUT_THRESHOLDS_NOT_MET"
        ),
        "production_accepted": False,
        "branch_routing_status": "NOT_SELECTED_REQUIRES_SEPARATE_DINT_ROUTE_ABLATION",
        "regularization_search": {
            "selection_split": "validation",
            "selection_metric": "mean_rmse",
            "tie_break": "higher_regularization",
            "candidates": candidate_reports,
        },
        "metrics": {
            "fit_train_plus_validation_in_sample": fit_metrics,
            "heldout_once": heldout_metrics,
        },
        "acceptance": {
            "thresholds_predeclared_in_dataset": threshold_values,
            "checks": gate_checks,
            "passed": heldout_gate_passed,
            "status": "PASS_REQUIRES_INDEPENDENT_REVIEW" if heldout_gate_passed else "FAIL",
        },
        "sample_counts": {
            "train": len(train_x),
            "validation": len(validation_x),
            "heldout": len(heldout_x),
            "fit_after_selection": len(fit_x),
        },
        "source_group_counts": {
            "train": len(group_sets["train"]),
            "validation": len(group_sets["validation"]),
            "heldout": len(group_sets["heldout"]),
        },
        "split_group_hashes_sha256": {
            name: hashlib.sha256("\n".join(sorted(group_sets[name])).encode("ascii")).hexdigest()
            for name in ("train", "validation", "heldout")
        },
        "feature_mapping_status": (
            "SERVER_V1_ENGINEERING_CONVENTION; SOURCE_PDF_DOES_NOT_DEFINE_260_COLUMN_PACKING"
        ),
        "limitations": [
            "Ridge coefficients are fitted from external, operator-supplied query/key-pair targets; no neural recordings or labels are synthesized.",
            "Regularization is selected using validation only; the disjoint held-out split is evaluated after final refit and is not used for selection.",
            "Split-group hashes prevent declared source-unit overlap but do not independently establish participant identity or dataset provenance.",
            "Feature, preprocessing, target, evaluator and split hashes are operator-supplied declarations; they are not remote attestations.",
            "Held-out threshold passage is a review gate, not independent scientific validation or production acceptance.",
            "The 260-column mapping is a Server-v1 engineering convention, not a recovered mapping from the Super-Brain source PDF.",
            "The spatial bias routing branch remains intentionally unselected until end-to-end route ablation on authorized held-out data.",
            "This calibrator does not train DINT/Transformer projections, SSM weights, experts or model checkpoints.",
        ],
    }
