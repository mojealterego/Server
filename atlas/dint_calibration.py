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
DINT_CALIBRATION_RESULT_SCHEMA = "omega.dint_calibration_result.v1"
DINT_FEATURE_COUNT = 260
DINT_OUTPUT_HEADS = 64
DINT_FEATURE_LAYOUT = "server-v1-hcp256-legendre-p1-p4"
MAX_CALIBRATION_SAMPLES = 10000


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
            squared_error[head] += error * error
            absolute_error[head] += abs(error)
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
    regularization: float = 1e-4,
) -> dict[str, Any]:
    """Fit 64 x 260 ridge coefficients and evaluate only on a separate held-out set."""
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
    strength = _finite(regularization, "regularization")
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
