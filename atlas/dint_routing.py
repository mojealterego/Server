"""Explicit DINT spatial-bias routing; no branch is selected by default.

The Super-Brain source PDF does not identify whether the 64x260 spatial prior is
added to signal attention or differential attention. This module keeps routing
opt-in and marks every non-disabled route as experimental until task-level,
held-out ablation evidence is reviewed.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from .hcp_connectome import SPATIAL_BIAS_LAYOUT, SPATIAL_BIAS_SCHEMA


ROUTING_SCHEMA = "omega.dint_bias_routing.v1"
ROUTES = ("disabled", "signal_only", "differential_only", "both_experimental")


class DINTRoutingError(ValueError):
    """Raised when a DINT spatial-bias route is invalid or unsupported."""


def dint_routing_contract_manifest() -> dict[str, Any]:
    return {
        "schema": ROUTING_SCHEMA,
        "default_route": "disabled",
        "routes": {
            "disabled": {
                "signal_bias": False,
                "differential_bias": False,
                "status": "SAFE_DEFAULT_NO_SPATIAL_PRIOR",
            },
            "signal_only": {
                "signal_bias": True,
                "differential_bias": False,
                "status": "EXPERIMENTAL_ONLY_REQUIRES_HELDOUT_ABLATION",
            },
            "differential_only": {
                "signal_bias": False,
                "differential_bias": True,
                "status": "EXPERIMENTAL_ONLY_REQUIRES_HELDOUT_ABLATION",
            },
            "both_experimental": {
                "signal_bias": True,
                "differential_bias": True,
                "status": "EXPERIMENTAL_ONLY_NOT_A_PRODUCTION_CANDIDATE",
            },
        },
        "source_boundary": (
            "The DINT paper defines signal, differential and integral attention. "
            "The Super-Brain PDF specifies a 64x260 spatial prior but does not state "
            "which DINT branch consumes it."
        ),
        "production_route_status": "BLOCKED_UNTIL_AUTHORIZED_TASK_LEVEL_HELDOUT_ABLATION",
        "branch_selection_evidence": "NOT_PROVIDED",
    }


def _finite_matrix(value: Any, *, heads: int, sequence: int) -> list[list[list[float]]]:
    """Validate in place and preserve the original matrix to avoid a second large allocation."""
    if not isinstance(value, list) or len(value) != heads:
        raise DINTRoutingError("Spatial bias must contain exactly one matrix per head")
    for head_index, raw_matrix in enumerate(value):
        if not isinstance(raw_matrix, list) or len(raw_matrix) != sequence:
            raise DINTRoutingError(f"Spatial bias head {head_index} has an invalid row count")
        for row_index, raw_row in enumerate(raw_matrix):
            if not isinstance(raw_row, list) or len(raw_row) != sequence:
                raise DINTRoutingError(
                    f"Spatial bias head {head_index} row {row_index} has an invalid column count"
                )
            for item in raw_row:
                if type(item) not in (int, float) or not math.isfinite(float(item)):
                    raise DINTRoutingError("Spatial bias contains a non-finite numeric value")
    return value


def prepare_dint_bias_arguments(
    spatial_bias: Mapping[str, Any] | None,
    *,
    route: str = "disabled",
) -> dict[str, Any]:
    """Return explicit keyword arguments for dint_attention_core/layer.

    This helper never chooses a route from the data. The caller must pass one
    explicitly. Non-disabled routes always return an experimental-only status.
    """
    if route not in ROUTES:
        raise DINTRoutingError(f"route must be one of {', '.join(ROUTES)}")
    if route == "disabled":
        return {
            "route": route,
            "signal_bias": None,
            "differential_bias": None,
            "status": "ROUTE_DISABLED_NO_SPATIAL_PRIOR",
            "production_accepted": False,
        }
    if not isinstance(spatial_bias, Mapping):
        raise DINTRoutingError("An explicit validated spatial-bias object is required for this route")
    if spatial_bias.get("schema") != SPATIAL_BIAS_SCHEMA:
        raise DINTRoutingError("Unsupported HCP spatial-bias schema")
    if spatial_bias.get("layout") != SPATIAL_BIAS_LAYOUT:
        raise DINTRoutingError("Spatial-bias layout does not match the Server-v1 DINT adapter")
    if spatial_bias.get("scope") != "SPATIAL_PRIOR_ADAPTER_ONLY_NOT_TRAINED_OR_BIOLOGICALLY_CALIBRATED":
        raise DINTRoutingError("Spatial-bias scope declaration is missing or unexpected")
    layout = spatial_bias.get("coefficient_layout")
    if not isinstance(layout, Mapping):
        raise DINTRoutingError("Spatial-bias coefficient layout is missing")
    if layout.get("feature_count") != 260 or layout.get("hcp_harmonics") != [0, 256]:
        raise DINTRoutingError("Spatial-bias feature layout is not the expected Server-v1 256+4 shape")
    if layout.get("legendre_degrees") != [1, 4]:
        raise DINTRoutingError("Spatial-bias Legendre feature order is not P1..P4")
    if layout.get("source_mapping_status") != (
        "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING"
    ):
        raise DINTRoutingError("Spatial-bias source-mapping status is not explicit")
    for field in ("connectome_payload_sha256", "harmonic_basis_sha256"):
        value = spatial_bias.get(field)
        if not isinstance(value, str) or len(value) != 64 or any(
            char not in "0123456789abcdef" for char in value
        ):
            raise DINTRoutingError(f"{field} must be a lowercase SHA-256 digest")
    solver_id = spatial_bias.get("harmonic_solver_id")
    if not isinstance(solver_id, str) or not solver_id.strip() or len(solver_id) > 256:
        raise DINTRoutingError("harmonic_solver_id must be a non-empty bounded identifier")
    if type(spatial_bias.get("solver_artifact_hash_verified")) is not bool:
        raise DINTRoutingError("solver_artifact_hash_verified must be an explicit boolean")
    solver_sha = spatial_bias.get("solver_artifact_sha256")
    if solver_sha is not None and (
        not isinstance(solver_sha, str) or len(solver_sha) != 64
        or any(char not in "0123456789abcdef" for char in solver_sha)
    ):
        raise DINTRoutingError("solver_artifact_sha256 must be null or a lowercase SHA-256 digest")
    heads = spatial_bias.get("heads")
    sequence = spatial_bias.get("sequence_length")
    if type(heads) is not int or not 1 <= heads <= 64:
        raise DINTRoutingError("Spatial-bias head count is outside 1..64")
    if type(sequence) is not int or not 1 <= sequence <= 4096:
        raise DINTRoutingError("Spatial-bias sequence length is outside 1..4096")
    if heads * sequence * sequence > 14_000_000:
        raise DINTRoutingError("Spatial-bias matrix exceeds the 14,000,000-element CPU reference safety limit")
    bias = _finite_matrix(spatial_bias.get("bias"), heads=heads, sequence=sequence)
    return {
        "route": route,
        "signal_bias": bias if route in {"signal_only", "both_experimental"} else None,
        "differential_bias": bias if route in {"differential_only", "both_experimental"} else None,
        "status": "EXPERIMENTAL_ONLY_REQUIRES_TASK_LEVEL_HELDOUT_ABLATION",
        "production_accepted": False,
        "source_branch_mapping": "UNSPECIFIED_BY_SUPER_BRAIN_SOURCE_PDF",
        "selection_evidence": "NOT_PROVIDED",
    }
