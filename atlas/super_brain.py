"""Research-only Super-Brain architecture contract and CPU reference operators.

This is an auditable specification and small deterministic numerical harness. It does
not allocate/train/load the 0.628B..240.236B model, consume neural recordings, or certify
biological equivalence, clinical use, full-model inference, GPU capacity or performance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import random
from typing import Any, Sequence

SCHEMA = "omega.super_brain.architecture.v1"
SIMULATION_SCHEMA = "omega.super_brain.simulation.v1"
SPECIFICATION_SOURCE = "Architektura wag, topologia synaptyczna i weryfikacja numeryczna systemu Super-Brain jako rozszerzenia AETHER-Neuro"
SUPER_BRAIN_DINT_LAMBDA_INIT = 0.8


class SuperBrainContractError(ValueError):
    """Invalid Super-Brain architecture or numerical contract."""


def _finite(value: Any, field: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise SuperBrainContractError(f"{field} must be a finite number")
    return float(value)


def _positive(value: Any, field: str) -> float:
    result = _finite(value, field)
    if result <= 0:
        raise SuperBrainContractError(f"{field} must be positive")
    return result


def _vector(values: Sequence[Any], field: str, length: int | None = None) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise SuperBrainContractError(f"{field} must be a numeric sequence")
    result = [_finite(value, field) for value in values]
    if length is not None and len(result) != length:
        raise SuperBrainContractError(f"{field} must contain exactly {length} values")
    return result


@dataclass(frozen=True)
class Variant:
    key: str
    display_name: str
    width: int
    layers: int
    ssm_layers: int
    dint_layers: int
    rich_club_experts: int
    fpn_experts: int
    dmn_experts: int
    peripheral_experts: int
    top_k: int
    slow_parameters: int
    active_slow_parameters: int
    fast_parameters: int
    parameters_are_rounded: bool

    @property
    def routed_experts(self) -> int:
        return self.fpn_experts + self.dmn_experts + self.peripheral_experts

    @property
    def active_fraction(self) -> float:
        return self.active_slow_parameters / self.slow_parameters


VARIANTS: dict[str, Variant] = {
    "sb-base": Variant("sb-base", "SB-Base", 768, 16, 12, 4, 2, 3, 3, 4, 2, 628_000_000, 279_000_000, 200_000, True),
    "sb-large": Variant("sb-large", "SB-Large", 1024, 24, 18, 6, 2, 4, 4, 6, 2, 2_101_000_000, 726_000_000, 390_000, True),
    "sb-frontier": Variant("sb-frontier", "SB-Frontier", 2048, 32, 24, 8, 4, 8, 8, 12, 4, 20_772_000_000, 6_212_000_000, 1_050_000, True),
    "sb-ultra": Variant("sb-ultra", "SB-Ultra", 4096, 48, 36, 12, 4, 18, 18, 24, 6, 240_235_764_426, 44_274_694_478, 3_145_728, False),
}


@dataclass(frozen=True)
class TensorGroup:
    name: str
    layer: str
    parameters: int
    active_parameters: int
    precision: str
    role: str


# Rounded tensor-group counts from PDF pp. 10-14; exact total is separate.
ULTRA_TENSOR_GROUPS: tuple[TensorGroup, ...] = (
    TensorGroup("L0_Frontend", "L0", 211_990_000, 211_990_000, "FP32/BF16/FP16/INT8", "multimodal input and connectome field"),
    TensorGroup("L1_Neuromod_trunk", "L1", 2_100_000, 2_100_000, "FP32/BF16", "DA, NE, ACh and 5-HT controller"),
    TensorGroup("L1_Neuromod_FiLM", "L1", 6_290_000, 6_290_000, "BF16", "low-rank modulation adapters"),
    TensorGroup("L2_SSM_Mamba3", "L2", 5_287_830_000, 5_287_830_000, "BF16/FP32/FP8/INT8", "36 complex-state SSM layers"),
    TensorGroup("L2_DINT_Attn", "L2", 1_208_210_000, 1_208_210_000, "BF16/FP8/INT8", "12 differential-integral attention layers"),
    TensorGroup("L2_FastMem_Slow", "L2", 811_700_000, 811_700_000, "BF16", "slow projections and gates for fast memory"),
    TensorGroup("L3_KuramotoHopf", "L3", 252_800_000, 252_800_000, "FP32/BF16", "12 delayed oscillator blocks"),
    TensorGroup("L4_SN_Router", "L4", 12_620_000, 12_620_000, "FP32/BF16", "60-expert salience router"),
    TensorGroup("L4_RichClub_Exp", "L4", 14_500_230_000, 14_500_230_000, "BF16/FP8", "four always-active shared experts"),
    TensorGroup("L4_FPN_DMN_Exp", "L4", 130_502_100_000, 13_050_210_000, "BF16/BioMix-4.7/NF4", "18 FPN plus 18 DMN experts"),
    TensorGroup("L4_Periph_Exp", "L4", 86_973_090_000, 8_697_309_000, "BF16/BioMix-4.7/NF4", "24 peripheral experts"),
    TensorGroup("L5_World_Heads", "L5", 466_800_000, 233_400_000, "BF16", "world-model heads and registers"),
)

ULTRA_CONSTANTS = {
    "heads": 64, "state_dimension": 256, "expert_dimension": 6144,
    "standard_hcp_mmp1_cortical_regions": 360,
    "pdf_declared_cortical_regions": 407,
    "custom_cortical_extension_regions": 47,
    "subcortical_structures": 47,
    "total_connectome_nodes": 454,
    "connectome_harmonics": 256, "oscillators": 256, "memory_dimension": 2048,
    "memory_heads": 32, "neuromodulation_rank": 16,
    "dale_excitatory_fraction": 0.80, "dale_inhibitory_fraction": 0.20,
    "lognormal_sigma": 0.9355, "target_spectral_radius": 0.975,
    "mamba_tau_min_seconds": 0.005, "mamba_tau_max_seconds": 300.0,
    "theta_long_range_delay_min_ms": 2.0, "theta_long_range_delay_max_ms": 18.0,
    "gamma_local_delay_ms": 2.0, "axon_velocity_m_per_s": 8.0,
    "sleep_cycles": 5, "shy_weak_fraction": 0.80, "shy_total_decay": 0.18,
}


@dataclass(frozen=True)
class ModalityGroup:
    """One top-level Super-Brain front-end group; members preserve composite streams."""

    key: str
    members: tuple[str, ...]
    description: str
    tensor_shape_status: str = "OPEN_SOURCE_DOES_NOT_DEFINE_CANONICAL_SHAPE"


# Nine top-level groups from the source PDF pp. 1, 5 and 10.
# fNIRS + virtual short-channel SCR and sMRI/DTI are retained as composite groups.
MODALITY_GROUPS: tuple[ModalityGroup, ...] = (
    ModalityGroup("eeg", ("eeg",), "scalp electroencephalography"),
    ModalityGroup("meg", ("meg",), "magnetoencephalography"),
    ModalityGroup("ieeg", ("ieeg",), "intracranial EEG"),
    ModalityGroup("fmri", ("fmri",), "functional MRI/BOLD"),
    ModalityGroup("fnirs_scr", ("fnirs", "virtual_short_channel_scr"),
                  "fNIRS with virtual short-channel regression"),
    ModalityGroup("neuropixels", ("neuropixels_spikes",), "Neuropixels spike events"),
    ModalityGroup("calcium_2p", ("two_photon_calcium",), "two-photon calcium imaging"),
    ModalityGroup("structural_mri_dti", ("smri", "dti"),
                  "structural MRI and diffusion tensor imaging"),
    ModalityGroup("peripheral_biosignals", ("peripheral_biosignals",),
                  "peripheral biosignals; exact channels are source-unspecified"),
)


def validate_modality_registry() -> dict[str, Any]:
    from .modality_contracts import modality_contract_manifest

    stream_contract = modality_contract_manifest()
    keys = [group.key for group in MODALITY_GROUPS]
    members = [member for group in MODALITY_GROUPS for member in group.members]
    if len(MODALITY_GROUPS) != 9 or len(set(keys)) != len(keys):
        raise SuperBrainContractError("Super-Brain front-end must expose nine unique top-level modality groups")
    if len(set(members)) != len(members):
        raise SuperBrainContractError("A modality member cannot belong to multiple top-level groups")
    by_key = {group.key: group for group in MODALITY_GROUPS}
    if set(by_key["fnirs_scr"].members) != {"fnirs", "virtual_short_channel_scr"}:
        raise SuperBrainContractError("fNIRS/SCR composite grouping changed")
    if set(by_key["structural_mri_dti"].members) != {"smri", "dti"}:
        raise SuperBrainContractError("sMRI/DTI composite grouping changed")
    return {
        "top_level_group_count": len(MODALITY_GROUPS),
        "groups": [asdict(group) for group in MODALITY_GROUPS],
        "count_interpretation": "NINE_LOGICAL_FRONTEND_GROUPS; COMPOSITE_MEMBERS_REMAIN_DISTINCT_STREAMS",
        "canonical_tensor_shapes_status": "OPEN_SOURCE_DOES_NOT_DEFINE_ALL_STREAM_SHAPES",
        "stream_contracts_schema": stream_contract["schema"],
        "stream_contracts_status": stream_contract["status"],
        "stream_count": stream_contract["stream_count"],
        "stream_contract_manifest_sha256": stream_contract["manifest_sha256"],
        "sampling_policy": "SOURCE_FIXED_FOR_EEG_MEG_IEEG_FMRI_FNIRS; OPERATOR_DECLARED_FOR_UNSPECIFIED_STREAMS",
    }


def get_variant(name: str) -> Variant:
    if not isinstance(name, str) or name not in VARIANTS:
        raise SuperBrainContractError("Unknown variant; expected sb-base, sb-large, sb-frontier or sb-ultra")
    return VARIANTS[name]


def validate_variant(variant: Variant) -> list[str]:
    errors: list[str] = []
    if variant.width <= 0 or variant.layers <= 0:
        errors.append("width and layers must be positive")
    if variant.ssm_layers + variant.dint_layers != variant.layers:
        errors.append("SSM and DINT layers must cover the stack")
    if variant.ssm_layers != 3 * variant.dint_layers:
        errors.append("SSM:DINT layer ratio must be 3:1")
    if variant.layers % 4 or variant.layers % 2:
        errors.append("layer count must support L/4 and L/2 schedules")
    if not 1 <= variant.top_k <= variant.routed_experts or variant.rich_club_experts <= 0:
        errors.append("invalid shared/routed expert counts")
    if not 0 < variant.active_slow_parameters <= variant.slow_parameters or variant.fast_parameters <= 0:
        errors.append("invalid slow/active/fast parameter counts")
    return errors


def tensor_group_totals() -> dict[str, int]:
    return {
        "slow_parameters_rounded_groups": sum(group.parameters for group in ULTRA_TENSOR_GROUPS),
        "active_parameters_rounded_groups": sum(group.active_parameters for group in ULTRA_TENSOR_GROUPS),
        "slow_parameters_exact_summary": VARIANTS["sb-ultra"].slow_parameters,
        "active_parameters_exact_summary": VARIANTS["sb-ultra"].active_slow_parameters,
    }


def estimate_weight_storage_bytes(variant_name: str, *, mode: str = "bf16",
                                  fast_precision_bits: int = 16) -> dict[str, Any]:
    """Theoretical serialized weight storage only, explicitly not a VRAM estimate."""
    variant = get_variant(variant_name)
    if type(fast_precision_bits) is not int or not 1 <= fast_precision_bits <= 64:
        raise SuperBrainContractError("fast_precision_bits must be an integer in 1..64")
    if mode == "bf16":
        slow_bits, assumptions = variant.slow_parameters * 16, {"slow_precision_bits": 16}
    elif mode == "fp8":
        slow_bits, assumptions = variant.slow_parameters * 8, {"slow_precision_bits": 8}
    elif mode == "int4":
        slow_bits, assumptions = variant.slow_parameters * 4, {"slow_precision_bits": 4}
    elif mode == "biomix-4.7":
        if variant_name != "sb-ultra":
            raise SuperBrainContractError("BioMix-4.7 is specified only for SB-Ultra")
        routed = sum(group.parameters for group in ULTRA_TENSOR_GROUPS
                     if group.name in ("L4_FPN_DMN_Exp", "L4_Periph_Exp"))
        core = variant.slow_parameters - routed
        slow_bits = routed * 4.7 + core * 8
        assumptions = {"routed_expert_parameters": routed, "routed_expert_precision_bits": 4.7,
                       "core_parameters": core, "core_precision_bits": 8}
    else:
        raise SuperBrainContractError("mode must be bf16, fp8, int4 or biomix-4.7")
    slow_bytes = math.ceil(slow_bits / 8)
    fast_bytes = math.ceil(variant.fast_parameters * fast_precision_bits / 8)
    total_bytes = slow_bytes + fast_bytes
    return {
        "variant": variant.key, "mode": mode, "slow_weight_bytes": slow_bytes,
        "fast_weight_bytes": fast_bytes, "total_weight_bytes": total_bytes,
        "total_weight_gib": total_bytes / (1024 ** 3),
        "assumptions": {**assumptions, "fast_precision_bits": fast_precision_bits},
        "excludes": ["optimizer states", "gradients", "activations", "SSM/oscillator state",
                     "memory buffers", "runtime workspaces", "allocator fragmentation"],
        "status": "THEORETICAL_STORAGE_ESTIMATE_NOT_VRAM_REQUIREMENT",
    }


def architecture_manifest(variant_name: str = "sb-ultra") -> dict[str, Any]:
    variant = get_variant(variant_name)
    errors = validate_variant(variant)
    if errors:
        raise SuperBrainContractError("Invalid architecture: " + "; ".join(errors))
    data = asdict(variant)
    data.update({"routed_experts": variant.routed_experts,
                 "kuramoto_blocks": variant.layers // 4,
                 "fast_memory_layers": variant.layers // 2,
                 "active_fraction": variant.active_fraction})
    result: dict[str, Any] = {
        "schema": SCHEMA, "source_document": SPECIFICATION_SOURCE, "variant": data,
        "input_modalities": validate_modality_registry(),
        "stack": {"ssm_to_dint_ratio": "3:1", "kuramoto_hopf_every_layers": 4,
                  "fast_memory_every_layers": 2, "neuromodulators": ["DA", "NE", "ACh", "5-HT"],
                  "expert_groups": {"rich_club_always_active": variant.rich_club_experts,
                                    "fpn": variant.fpn_experts, "dmn": variant.dmn_experts,
                                    "periphery": variant.peripheral_experts, "routed_top_k": variant.top_k}},
        "dint_attention": {
            "operator": "A1 - lambda*A2 + gamma*causal_softmax(prefix_mean(A1))",
            "causal": True,
            "prefix_integral": True,
            "gamma_equals_lambda": True,
            "lambda_parameterization": "exp(q1 dot k1) - exp(q2 dot k2) + lambda_init",
            "lambda_init_default": SUPER_BRAIN_DINT_LAMBDA_INIT,
            "lambda_init_default_source": "Super-Brain PDF p. 18",
            "optional_reference_lambda_init_schedule": "0.8 - 0.6*exp(-0.3*(layer_index-1)) (Cang et al., EMNLP 2025)",
            "query_key_projection": "d_model -> 2*d_model",
            "value_output_projection": "d_model -> d_model",
            "headwise_layer_norm": True,
            "pre_attention_rms_norm": True,
            "heads": ULTRA_CONSTANTS["heads"] if variant_name == "sb-ultra" else None,
            "legendre_lmax": 4,
            "source_declared_bias_shape": [64, 260],
            "server_bias_layout": {
                "schema": "omega.super_brain.dint_bias_layout.v1",
                "feature_count": 260,
                "feature_contract_sha256": "2928a51eec8130cfed30e7694a8ca7d025a277d53bdd5c8d23bb9c8c1dc1d6f9",
                "observation_unit": "QUERY_KEY_PAIR",
                "hcp_harmonics": 256,
                "legendre_degrees": [1, 4],
                "p0_omitted_because": "P0_OMITTED_QUERY_ROW_CONSTANT_CANCELED_BY_SOFTMAX",
                "mapping_status": "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING",
            },
            "bias_generator": "atlas.hcp_connectome.build_dint_spatial_bias",
            "legendre_hcp_bias_generation": (
                "UNSPECIFIED_BY_SOURCE_PDF; SERVER_V1_ADAPTER_USES_P1_TO_P4"
            ),
            "bias_api": "caller supplied per-head [heads, sequence, sequence] matrices",
            "bias_routing_default": "disabled",
            "bias_routing_policy": "atlas.dint_routing; signal_only and differential_only are experimental; both_experimental is never production-admissible",
            "bias_routing_evidence_status": "NOT_PROVIDED; TASK_LEVEL_HELDOUT_ABLATION_REQUIRED",
            "source_packing_status": "UNDERSPECIFIED_BY_SOURCE_PDF; SERVER_V1_ADAPTER_IS_EXPLICIT",
            "source": "Cang et al., EMNLP 2025, DOI 10.18653/v1/2025.emnlp-main.495",
        },
        "hcp_connectome": {
            "schema": "omega.hcp_connectome.v1",
            "atlas_id": "HCP-MMP1.0",
            "standard_hcp_mmp1_cortical_nodes": 360,
            "pdf_declared_cortical_nodes": 407,
            "required_custom_cortical_extension_nodes": 47,
            "subcortical_nodes": 47,
            "total_nodes": 454,
            "count_reconciliation": "360_STANDARD_HCP_MMP1 + 47_CUSTOM_CORTICAL_EXTENSION + 47_SUBCORTICAL",
            "node_source_group_required_for_production": True,
            "source_group_values": [
                "HCP-MMP1.0", "custom_cortical_extension", "subcortical_extension"
            ],
            "internal_node_id_layout": {
                "standard_profile": {
                    "standard_hcp_mmp1": [0, 359],
                    "subcortical_extension": [360, 406],
                },
                "pdf_extended_profile": {
                    "standard_hcp_mmp1": [0, 359],
                    "custom_cortical_extension": [360, 406],
                    "subcortical_extension": [407, 453],
                },
                "indexing": "ZERO_BASED_CONTIGUOUS_NODE_ID_IS_HARMONIC_ROW_INDEX",
            },
            "harmonic_count": 256,
            "normalized_laplacian": "L = I - D^(-1/2) W D^(-1/2)",
            "harmonic_invariants": ["U.T @ U = I", "L @ U = U @ diag(eigenvalues)"],
            "production_solver": "PINNED_SYMMETRIC_EIGENSOLVER_REQUIRED_VIA_SOLVER_PORT",
            "production_solver_requirements": [
                "stable_solver_id",
                "solver_artifact_sha256_claim",
                "256_validated_eigenpairs_for_454_nodes",
                "U.T @ U = I",
                "L @ U = U @ diag(eigenvalues)",
            ],
            "solver_artifact_digest_status": "CALLER_DECLARATION_REQUIRES_HOST_SIDE_ARTIFACT_VERIFICATION",
            "tractography_provenance_fields": [
                "atlas_version", "cortical_extension", "cortical_extension_sha256",
                "subcortical_extension", "subcortical_extension_sha256",
                "tractography_pipeline",
                "coordinate_space", "source_artifact_sha256"
            ],
            "axon_velocity_m_per_s": 8.0,
            "long_range_threshold_mm_exclusive": 90.0,
            "long_range_delay_window_ms": [2.0, 18.0],
            "gamma_local_delay_ms": 2.0,
            "delay_history": "BOUNDED_LOCAL_COMPLEX_STATE_BUFFER_WITH_LINEAR_INTERPOLATION",
            "delay_history_limits": {
                "maximum_nodes": 454,
                "maximum_frames": 4096,
                "maximum_delay_ms": 18.0,
                "state_type": "FINITE_COMPLEX",
                "timestamp_order": "STRICTLY_INCREASING",
                "interpolation": "LINEAR_COMPLEX_STATE",
            },
            "status": "CONNECTOME_CONTRACT_IMPLEMENTED_REAL_TRACTOGRAPHY_NOT_PRESENT",
        },
        "initialization_and_optimization": {
            "completep_residual_scale": "1 / layers",
            "mup_learning_rate_scale": "eta_base / width",
            "dale_excitatory_fraction": 0.80,
            "dale_inhibitory_fraction": 0.20,
            "dale_lognormal_sigma": 0.9355,
            "dale_target_growth_estimate": 0.975,
            "dint_lambda_init_schedule": "0.8 - 0.6 * exp(-0.3 * (layer_index - 1))",
            "hidden_unsigned_2d_optimizer": "Muon with 5 Newton-Schulz iterations; RMS scale 0.2*sqrt(n)",
            "other_parameters_optimizer": "AdamW beta1=0.9 beta2=0.95 gradient_clip=1.0",
            "signed_dale_parameters": "AdamW with sign-preserving projection",
            "oscillator_and_ssm_spectral_parameters": "AdamW",
            "status": "SOURCE_POLICY_METADATA_ONLY_NO_TRAINING_LOOP",
        },
        "execution_boundary": {"weights_present": False, "training_implemented": False,
                               "full_model_inference_implemented": False,
                               "numerical_reference_operators": True, "clinical_use_qualified": False,
                               "gpu_capacity_reserved": False, "status": "ARCHITECTURE_CONTRACT_ONLY"},
    }
    if variant_name == "sb-ultra":
        result.update({"ultra_constants": dict(ULTRA_CONSTANTS),
                       "tensor_groups": [asdict(group) for group in ULTRA_TENSOR_GROUPS],
                       "tensor_group_totals": tensor_group_totals()})
    return result


def softplus(value: float) -> float:
    x = _finite(value, "softplus input")
    return max(x, 0.0) + math.log1p(math.exp(-abs(x)))


def _sigmoid(value: float) -> float:
    x = _finite(value, "sigmoid input")
    if x >= 0:
        z = math.exp(-min(x, 700.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -700.0))
    return z / (1.0 + z)


@dataclass(frozen=True)
class NeuromodulatorState:
    dopamine_prediction_error: float
    norepinephrine_tonic: float
    acetylcholine: float
    serotonin: float


def neuromodulation_gates(state: NeuromodulatorState, *, norepinephrine_gain: float = 0.25) -> dict[str, Any]:
    """Bounded reference mappings; not empirically fitted biological transfer functions."""
    da = _finite(state.dopamine_prediction_error, "dopamine_prediction_error")
    ne = _finite(state.norepinephrine_tonic, "norepinephrine_tonic")
    ach = _finite(state.acetylcholine, "acetylcholine")
    serotonin = _finite(state.serotonin, "serotonin")
    exponent = ne * _finite(norepinephrine_gain, "norepinephrine_gain")
    if abs(exponent) > 40:
        raise SuperBrainContractError("NE modulation exponent exceeds numerical safety bound")
    return {"dopamine_plasticity_gate": _sigmoid(da), "norepinephrine_gain": math.exp(exponent),
            "norepinephrine_exploration_temperature": math.exp(exponent),
            "acetylcholine_learning_gate": _sigmoid(ach),
            "serotonin_horizon_discount": _sigmoid(serotonin),
            "acetylcholine_mode": "encoding_or_rem" if ach >= 0 else "nrem_consolidation",
            "neural_interrupt": ne >= 2.0,
            "mapping_scope": "REFERENCE_CONTROL_MAPPING_NOT_EMPIRICALLY_FITTED"}


def fast_plasticity_gate(base_beta: float, state: NeuromodulatorState) -> float:
    beta = _finite(base_beta, "base_beta")
    if not 0 <= beta <= 1:
        raise SuperBrainContractError("base_beta must be in [0,1]")
    return beta * _sigmoid(state.acetylcholine) * _sigmoid(state.dopamine_prediction_error)


def mup_learning_rate(base_eta: float, width: int) -> float:
    eta = _finite(base_eta, "base_eta")
    if eta < 0 or type(width) is not int or width <= 0:
        raise SuperBrainContractError("base_eta must be non-negative and width positive")
    return eta / width


def dcaap_response(basal: float, apical: float, threshold_raw: float, width_raw: float,
                   *, gain: float = 1.0) -> float:
    """Rheobase-peaked smooth dCaAP reference response (PDF p. 15)."""
    total = _finite(basal, "basal") + _finite(apical, "apical")
    if not math.isfinite(total):
        raise SuperBrainContractError("dCaAP combined basal/apical signal overflowed")
    threshold = softplus(threshold_raw)
    width = softplus(width_raw) + 0.15
    output_gain = _finite(gain, "gain")
    if output_gain < 0:
        raise SuperBrainContractError("gain must be non-negative")
    normalized = (total - threshold) / width
    if abs(normalized) > 20:
        return 0.0
    cosine = math.cosh(normalized)
    return output_gain / (cosine * cosine)


def dendritic_compartment_reference(
    basal_drive: float,
    apical_context: float,
    threshold_raw: float,
    width_raw: float,
    *,
    gamma_amplification: float = 1.0,
    gamma_dcaap: float = 1.0,
) -> dict[str, float]:
    """Scalar post-projection reference for the L2/3 basal/apical compartment.

    This implements the PDF's SiLU basal branch with apical sigmoid modulation and
    the rheobase-peaked dCaAP term. Projection matrices are not learned or allocated.
    """
    basal = _finite(basal_drive, "basal_drive")
    apical = _finite(apical_context, "apical_context")
    gamma_aa = _finite(gamma_amplification, "gamma_amplification")
    gamma_calcium = _finite(gamma_dcaap, "gamma_dcaap")
    if gamma_aa < 0.0 or gamma_calcium < 0.0:
        raise SuperBrainContractError("dendritic gains must be non-negative")
    silu = basal * _sigmoid(basal)
    amplified = silu * (1.0 + gamma_aa * _sigmoid(apical))
    calcium = gamma_calcium * dcaap_response(
        basal, apical, threshold_raw, width_raw
    )
    return {
        "basal_silu": silu,
        "apical_amplified_basal": amplified,
        "dcaap_calcium_gate": calcium,
        "combined_compartment_output": amplified + calcium,
    }


def bac_coincidence_gate(
    basal_input: float,
    apical_prediction: float,
    base_threshold: float,
) -> dict[str, Any]:
    """Boolean BAC coincidence reference with the PDF's 50% threshold reduction.

    An active apical prediction halves the basal threshold. The output is a model
    contract only; it is not a fitted spiking-neuron simulator.
    """
    basal = _finite(basal_input, "basal_input")
    apical = _finite(apical_prediction, "apical_prediction")
    threshold = _positive(base_threshold, "base_threshold")
    apical_active = apical > 0.0
    effective_threshold = threshold * (0.5 if apical_active else 1.0)
    return {
        "apical_prediction_active": apical_active,
        "effective_basal_threshold": effective_threshold,
        "burst": basal >= effective_threshold,
        "threshold_reduction_fraction": 0.5 if apical_active else 0.0,
        "scope": "BAC_COINCIDENCE_REFERENCE_NOT_BIOPHYSICAL_SPIKE_SIMULATOR",
    }




def _broadcast_parameter(value: float | Sequence[float], size: int,
                         field: str, *, non_negative: bool = False) -> list[float]:
    if type(value) in (int, float):
        result = [_finite(value, field)] * size
    else:
        result = _vector(value, field, size)
    if non_negative and any(item < 0.0 for item in result):
        raise SuperBrainContractError(f"{field} values must be non-negative")
    return result


def _batch_sequence_vectors(values: Sequence[Sequence[Sequence[float]]],
                            field: str) -> list[list[list[float]]]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise SuperBrainContractError(f"{field} must be a non-empty [batch, token, channel] tensor")
    result = []
    observed_tokens = None
    observed_channels = None
    for batch_index, sample in enumerate(values):
        checked = _matrix(sample, f"{field}[{batch_index}]")
        if observed_tokens is None:
            observed_tokens = len(checked)
            observed_channels = len(checked[0])
        if len(checked) != observed_tokens or any(len(row) != observed_channels for row in checked):
            raise SuperBrainContractError(f"{field} batch items must have identical token/channel dimensions")
        result.append(checked)
    return result


def _batch_scalar_grid(values: Sequence[Sequence[float]], field: str,
                       batch: int, tokens: int) -> list[list[float]]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or len(values) != batch:
        raise SuperBrainContractError(f"{field} batch dimension mismatch")
    result = [_vector(row, f"{field}[{index}]", tokens)
              for index, row in enumerate(values)]
    return result


def validate_dale_projection(
    matrix: Sequence[Sequence[float]],
    *,
    excitatory_fraction: float = 0.80,
    row_sum_tolerance: float = 1e-8,
) -> dict[str, Any]:
    """Validate signed output columns and Rajan-Abbott row-balance contract."""
    rows = _matrix(matrix, "dale_projection")
    fraction = _finite(excitatory_fraction, "excitatory_fraction")
    tolerance = _positive(row_sum_tolerance, "row_sum_tolerance")
    columns = len(rows[0])
    if not 0.5 < fraction < 1.0 or columns < 5 or abs(fraction - 0.8) > 1e-12:
        raise SuperBrainContractError("current Dale projection contract requires an 80/20 population split")
    excitatory = int(round(columns * fraction))
    inhibitory = columns - excitatory
    actual_fraction = excitatory / columns
    if (excitatory <= 0 or inhibitory <= 0
            or abs(actual_fraction - fraction) > (0.5 / columns) + 1e-12):
        raise SuperBrainContractError("Dale projection cannot represent the requested population split at this width")
    excitatory_valid = all(rows[row][column] > 0.0
                           for row in range(len(rows))
                           for column in range(excitatory))
    inhibitory_valid = all(rows[row][column] < 0.0
                           for row in range(len(rows))
                           for column in range(excitatory, columns))
    row_sums = [sum(row) for row in rows]
    max_row_sum = max(abs(value) for value in row_sums)
    if not excitatory_valid or not inhibitory_valid:
        raise SuperBrainContractError("Dale projection sign invariant failed")
    if max_row_sum > tolerance:
        raise SuperBrainContractError("Dale projection row-balance invariant failed")
    return {
        "valid": True,
        "excitatory_columns": excitatory,
        "inhibitory_columns": columns - excitatory,
        "max_absolute_row_sum": max_row_sum,
        "row_sum_tolerance": tolerance,
    }


def dendritic_bac_block(
    basal_inputs: Sequence[Sequence[Sequence[float]]],
    apical_contexts: Sequence[Sequence[Sequence[float]]],
    w_basal: Sequence[Sequence[float]],
    w_apical: Sequence[Sequence[float]],
    w_soma_dale: Sequence[Sequence[float]],
    *,
    threshold_raw: float | Sequence[float],
    width_raw: float | Sequence[float],
    gamma_amplification: float | Sequence[float] = 1.0,
    gamma_dcaap: float | Sequence[float] = 1.0,
    bac_basal_signal: Sequence[Sequence[float]] | None = None,
    bac_apical_prediction: Sequence[Sequence[float]] | None = None,
    bac_base_threshold: float | None = None,
) -> dict[str, Any]:
    """Vectorized batch/token L2/3 dendritic computation with a separate L5 BAC gate.

    Implements the PDF p. 15 equations:
      h_basal = x W_basal; h_apical = x_ctx W_apical
      z_AA = SiLU(h_basal) * (1 + gamma_AA * sigmoid(h_apical))
      z_dCaAP = gamma_dCaAP * sech²((h_basal+h_apical-theta)/w)
      y = (z_AA + z_dCaAP) W_soma,Dale

    The L5 BAC signal is a separate coincidence path because the PDF describes it
    as a basal/apical prediction event, not as the same L2/3 scalar dCaAP operator.
    All projection matrices are supplied by the caller; this function does not train
    them. Dale output columns are checked for strict 80/20 signs and zero row sums.
    """
    basal = _batch_sequence_vectors(basal_inputs, "basal_inputs")
    apical = _batch_sequence_vectors(apical_contexts, "apical_contexts")
    batch = len(basal)
    tokens = len(basal[0])
    input_dimension = len(basal[0][0])
    if len(apical) != batch or len(apical[0]) != tokens:
        raise SuperBrainContractError("basal and apical batch/token dimensions must match")
    if any(len(row) != input_dimension for sample in basal for row in sample):
        raise SuperBrainContractError("basal input channel dimensions are inconsistent")
    if any(len(row) != input_dimension for sample in apical for row in sample):
        raise SuperBrainContractError("apical input channel dimensions must match basal inputs")

    basal_weight = _matrix(w_basal, "w_basal", rows=input_dimension)
    apical_weight = _matrix(w_apical, "w_apical", rows=input_dimension)
    expert_dimension = len(basal_weight[0])
    if len(apical_weight[0]) != expert_dimension:
        raise SuperBrainContractError("basal and apical projections must share expert dimension")
    soma_weight = _matrix(w_soma_dale, "w_soma_dale", rows=expert_dimension)
    dale_report = validate_dale_projection(soma_weight)
    output_dimension = len(soma_weight[0])

    theta = _broadcast_parameter(threshold_raw, expert_dimension, "threshold_raw")
    widths_raw = _broadcast_parameter(width_raw, expert_dimension, "width_raw")
    gamma_aa = _broadcast_parameter(gamma_amplification, expert_dimension,
                                    "gamma_amplification", non_negative=True)
    gamma_ca = _broadcast_parameter(gamma_dcaap, expert_dimension,
                                    "gamma_dcaap", non_negative=True)
    thresholds = [softplus(value) for value in theta]
    widths = [softplus(value) + 0.15 for value in widths_raw]

    basal_hidden: list[list[list[float]]] = []
    apical_hidden: list[list[list[float]]] = []
    dendritic_hidden: list[list[list[float]]] = []
    calcium_gates: list[list[list[float]]] = []
    output: list[list[list[float]]] = []
    for batch_index in range(batch):
        batch_basal, batch_apical = [], []
        batch_dendritic, batch_calcium, batch_output = [], [], []
        for token_index in range(tokens):
            h_basal = [
                sum(basal[batch_index][token_index][channel] * basal_weight[channel][unit]
                    for channel in range(input_dimension))
                for unit in range(expert_dimension)
            ]
            h_apical = [
                sum(apical[batch_index][token_index][channel] * apical_weight[channel][unit]
                    for channel in range(input_dimension))
                for unit in range(expert_dimension)
            ]
            z_aa = [
                value * _sigmoid(value) * (1.0 + gamma_aa[unit] * _sigmoid(h_apical[unit]))
                for unit, value in enumerate(h_basal)
            ]
            z_calcium = []
            for unit in range(expert_dimension):
                combined = h_basal[unit] + h_apical[unit] - thresholds[unit]
                if not math.isfinite(combined):
                    raise SuperBrainContractError("dendritic basal/apical sum overflowed")
                normalized = combined / widths[unit]
                if not math.isfinite(normalized):
                    raise SuperBrainContractError("dendritic dCaAP normalization overflowed")
                if abs(normalized) > 20.0:
                    response = 0.0
                else:
                    cosine = math.cosh(normalized)
                    response = 1.0 / (cosine * cosine)
                z_calcium.append(gamma_ca[unit] * response)
            z_total = [left + right for left, right in zip(z_aa, z_calcium)]
            y = [
                sum(z_total[unit] * soma_weight[unit][column]
                    for unit in range(expert_dimension))
                for column in range(output_dimension)
            ]
            if any(not math.isfinite(value) for value in y):
                raise SuperBrainContractError("dendritic soma output became nonfinite")
            batch_basal.append(h_basal)
            batch_apical.append(h_apical)
            batch_dendritic.append(z_total)
            batch_calcium.append(z_calcium)
            batch_output.append(y)
        basal_hidden.append(batch_basal)
        apical_hidden.append(batch_apical)
        dendritic_hidden.append(batch_dendritic)
        calcium_gates.append(batch_calcium)
        output.append(batch_output)

    bac_result = None
    provided_bac = (bac_basal_signal is not None, bac_apical_prediction is not None,
                    bac_base_threshold is not None)
    if any(provided_bac) and not all(provided_bac):
        raise SuperBrainContractError("BAC basal signal, apical prediction and threshold must be supplied together")
    if all(provided_bac):
        bac_basal = _batch_scalar_grid(bac_basal_signal, "bac_basal_signal", batch, tokens)
        bac_apical = _batch_scalar_grid(
            bac_apical_prediction, "bac_apical_prediction", batch, tokens
        )
        base_threshold = _positive(bac_base_threshold, "bac_base_threshold")
        effective, active, bursts = [], [], []
        for batch_index in range(batch):
            threshold_row, active_row, burst_row = [], [], []
            for token_index in range(tokens):
                apical_active = bac_apical[batch_index][token_index] > 0.0
                threshold_value = base_threshold * (0.5 if apical_active else 1.0)
                threshold_row.append(threshold_value)
                active_row.append(apical_active)
                burst_row.append(bac_basal[batch_index][token_index] >= threshold_value)
            effective.append(threshold_row)
            active.append(active_row)
            bursts.append(burst_row)
        bac_result = {
            "effective_threshold": effective,
            "apical_active": active,
            "burst": bursts,
            "scope": "L5_BAC_COINCIDENCE_REFERENCE_NOT_SPIKE_TRAIN",
        }

    return {
        "basal_hidden": basal_hidden,
        "apical_hidden": apical_hidden,
        "dendritic_hidden": dendritic_hidden,
        "dcaap_gates": calcium_gates,
        "soma_output": output,
        "dale_validation": dale_report,
        "bac": bac_result,
        "shape": {
            "batch": batch, "tokens": tokens, "input_dimension": input_dimension,
            "expert_dimension": expert_dimension, "output_dimension": output_dimension,
        },
        "scope": "VECTOR_BATCH_TOKEN_DENDRITIC_REFERENCE_WITH_OPTIONAL_L5_BAC",
    }


def _softmax(values: Sequence[float]) -> list[float]:
    if not values:
        raise SuperBrainContractError("softmax input cannot be empty")
    maximum = max(values)
    exponents = [math.exp(value - maximum) for value in values]
    total = sum(exponents)
    if not math.isfinite(total) or total <= 0:
        raise SuperBrainContractError("softmax normalization failed")
    return [value / total for value in exponents]




def _matrix(values: Sequence[Sequence[float]], field: str, *,
            rows: int | None = None, columns: int | None = None) -> list[list[float]]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise SuperBrainContractError(f"{field} must be a non-empty matrix")
    result = [_vector(row, field, columns) for row in values]
    if rows is not None and len(result) != rows:
        raise SuperBrainContractError(f"{field} must have exactly {rows} rows")
    width = len(result[0])
    if width == 0 or any(len(row) != width for row in result):
        raise SuperBrainContractError(f"{field} must be rectangular and non-empty")
    return result


def _tensor3(values: Sequence[Sequence[Sequence[float]]], field: str, *,
             sequence_length: int | None = None,
             heads: int | None = None,
             dimension: int | None = None) -> list[list[list[float]]]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise SuperBrainContractError(f"{field} must be a non-empty rank-3 tensor")
    if sequence_length is not None and len(values) != sequence_length:
        raise SuperBrainContractError(f"{field} sequence length mismatch")
    result: list[list[list[float]]] = []
    observed_heads = heads
    observed_dimension = dimension
    for token in values:
        if isinstance(token, (str, bytes)) or not isinstance(token, Sequence) or not token:
            raise SuperBrainContractError(f"{field} token must contain at least one head")
        if observed_heads is None:
            observed_heads = len(token)
        if len(token) != observed_heads:
            raise SuperBrainContractError(f"{field} has inconsistent head count")
        checked_heads = []
        for head in token:
            vector = _vector(head, field, observed_dimension)
            if observed_dimension is None:
                observed_dimension = len(vector)
            if not vector:
                raise SuperBrainContractError(f"{field} head dimension cannot be empty")
            checked_heads.append(vector)
        result.append(checked_heads)
    return result


def dint_lambda_init_for_layer(layer_index: int) -> float:
    """Layer-wise lambda initialization schedule reported in the DINT paper."""
    if type(layer_index) is not int or not 1 <= layer_index <= 4096:
        raise SuperBrainContractError("DINT layer_index must be an integer in 1..4096")
    return 0.8 - 0.6 * math.exp(-0.3 * (layer_index - 1))


def dint_reparameterized_lambda(
    lambda_q1: Sequence[float],
    lambda_k1: Sequence[float],
    lambda_q2: Sequence[float],
    lambda_k2: Sequence[float],
    *,
    lambda_init: float,
) -> float:
    """DINT/DIFF scalar parameterization from Cang et al., EMNLP 2025, Eq. 3."""
    q1 = _vector(lambda_q1, "lambda_q1")
    k1 = _vector(lambda_k1, "lambda_k1", len(q1))
    q2 = _vector(lambda_q2, "lambda_q2", len(q1))
    k2 = _vector(lambda_k2, "lambda_k2", len(q1))
    initial = _finite(lambda_init, "lambda_init")
    if not 0.0 < initial < 1.0:
        raise SuperBrainContractError("lambda_init must be in (0,1)")
    dot1 = sum(a * b for a, b in zip(q1, k1))
    dot2 = sum(a * b for a, b in zip(q2, k2))
    if abs(dot1) > 6.0 or abs(dot2) > 6.0:
        raise SuperBrainContractError("DINT lambda exponent exceeds numerical safety bound")
    value = math.exp(dot1) - math.exp(dot2) + initial
    if not math.isfinite(value):
        raise SuperBrainContractError("DINT lambda became nonfinite")
    return value


def _causal_softmax(logits: Sequence[float], query_index: int) -> list[float]:
    if query_index < 0 or query_index >= len(logits):
        raise SuperBrainContractError("causal query index is outside the sequence")
    visible = _softmax(logits[:query_index + 1])
    return visible + [0.0] * (len(logits) - query_index - 1)


def _attention_logits(query: Sequence[float], keys: Sequence[Sequence[float]],
                      head_bias: Sequence[Sequence[float]] | None,
                      query_index: int, scale: float) -> list[float]:
    logits = []
    for key_index, key in enumerate(keys):
        if key_index > query_index:
            logits.append(0.0)
            continue
        score = sum(q * k for q, k in zip(query, key)) * scale
        if head_bias is not None:
            score += head_bias[query_index][key_index]
        if not math.isfinite(score):
            raise SuperBrainContractError("DINT attention logit became nonfinite")
        logits.append(score)
    return logits


def dint_attention_core(
    q1: Sequence[Sequence[Sequence[float]]],
    q2: Sequence[Sequence[Sequence[float]]],
    k1: Sequence[Sequence[Sequence[float]]],
    k2: Sequence[Sequence[Sequence[float]]],
    values: Sequence[Sequence[Sequence[float]]],
    *,
    lambda_value: float,
    signal_bias: Sequence[Sequence[Sequence[float]]] | None = None,
    differential_bias: Sequence[Sequence[Sequence[float]]] | None = None,
) -> dict[str, Any]:
    """Causal multi-head DINT core with prefix-integral importance.

    Inputs are already projected rank-3 tensors [sequence, heads, head_dim].
    For each query i, G[i,j] is the mean of signal-attention A1[m,j] for
    m <= i. Both differential and integral paths are causally masked. The unified
    parameter choice gamma=lambda makes each final attention row sum to one.
    """
    query1 = _tensor3(q1, "q1")
    sequence = len(query1)
    head_count = len(query1[0])
    head_dimension = len(query1[0][0])
    query2 = _tensor3(q2, "q2", sequence_length=sequence,
                      heads=head_count, dimension=head_dimension)
    key1 = _tensor3(k1, "k1", sequence_length=sequence,
                    heads=head_count, dimension=head_dimension)
    key2 = _tensor3(k2, "k2", sequence_length=sequence,
                    heads=head_count, dimension=head_dimension)
    projected_values = _tensor3(values, "values", sequence_length=sequence,
                                heads=head_count)
    value_dimension = len(projected_values[0][0])
    for name, tensor in (("q2", query2), ("k1", key1), ("k2", key2)):
        if len(tensor[0][0]) != head_dimension:
            raise SuperBrainContractError(f"{name} head dimension mismatch")
    lam = _finite(lambda_value, "lambda_value")
    if abs(lam) > 1_000.0:
        raise SuperBrainContractError("DINT lambda magnitude exceeds numerical safety bound")

    def validate_bias(bias: Sequence[Sequence[Sequence[float]]] | None,
                      field: str) -> list[list[list[float]]] | None:
        if bias is None:
            return None
        if isinstance(bias, (str, bytes)) or not isinstance(bias, Sequence) or len(bias) != head_count:
            raise SuperBrainContractError(f"{field} must have one matrix per head")
        output = []
        for head_index, matrix in enumerate(bias):
            output.append(_matrix(
                matrix, f"{field}[{head_index}]",
                rows=sequence, columns=sequence,
            ))
        return output

    signal_biases = validate_bias(signal_bias, "signal_bias")
    differential_biases = validate_bias(differential_bias, "differential_bias")
    scale = 1.0 / math.sqrt(head_dimension)
    outputs = [[[0.0] * value_dimension for _ in range(head_count)]
               for _ in range(sequence)]
    signal_maps = [[[0.0] * sequence for _ in range(sequence)]
                   for _ in range(head_count)]
    differential_maps = [[[0.0] * sequence for _ in range(sequence)]
                         for _ in range(head_count)]
    integral_maps = [[[0.0] * sequence for _ in range(sequence)]
                     for _ in range(head_count)]
    final_maps = [[[0.0] * sequence for _ in range(sequence)]
                  for _ in range(head_count)]

    for head_index in range(head_count):
        head_q1 = [query1[t][head_index] for t in range(sequence)]
        head_q2 = [query2[t][head_index] for t in range(sequence)]
        head_k1 = [key1[t][head_index] for t in range(sequence)]
        head_k2 = [key2[t][head_index] for t in range(sequence)]
        head_v = [projected_values[t][head_index] for t in range(sequence)]
        signal_bias = signal_biases[head_index] if signal_biases is not None else None
        differential_bias = (
            differential_biases[head_index] if differential_biases is not None else None
        )

        for query_index in range(sequence):
            logits1 = _attention_logits(
                head_q1[query_index], head_k1,
                signal_bias, query_index, scale,
            )
            logits2 = _attention_logits(
                head_q2[query_index], head_k2,
                differential_bias, query_index, scale,
            )
            a1 = _causal_softmax(logits1, query_index)
            a2 = _causal_softmax(logits2, query_index)
            for key_index in range(sequence):
                signal_maps[head_index][query_index][key_index] = a1[key_index]
                differential_maps[head_index][query_index][key_index] = a2[key_index]

        for query_index in range(sequence):
            prefix_count = query_index + 1
            global_importance = [
                sum(signal_maps[head_index][row][key_index]
                    for row in range(prefix_count)) / prefix_count
                for key_index in range(sequence)
            ]
            integral = _causal_softmax(global_importance, query_index)
            differential = differential_maps[head_index][query_index]
            final_attention = [
                differential_value * -lam + signal_value + lam * integral_value
                for signal_value, differential_value, integral_value
                in zip(
                    signal_maps[head_index][query_index],
                    differential,
                    integral,
                )
            ]
            row_sum = sum(final_attention)
            if not math.isfinite(row_sum) or abs(row_sum - 1.0) > 1e-9:
                raise SuperBrainContractError("DINT unified attention row failed normalization")
            integral_maps[head_index][query_index] = integral
            final_maps[head_index][query_index] = final_attention
            for channel in range(value_dimension):
                result_value = sum(
                    weight * head_v[key_index][channel]
                    for key_index, weight in enumerate(final_attention)
                )
                if not math.isfinite(result_value):
                    raise SuperBrainContractError("DINT weighted value output became nonfinite")
                outputs[query_index][head_index][channel] = result_value

    return {
        "output": outputs,
        "signal_attention": signal_maps,
        "differential_attention": differential_maps,
        "integral_attention": integral_maps,
        "final_attention": final_maps,
        "lambda": lam,
        "gamma": lam,
        "causal": True,
        "row_normalized": True,
        "scope": "DINT_CAUSAL_REFERENCE_CORE_NO_TRAINED_PROJECTIONS",
    }


def _linear_project(tokens: Sequence[Sequence[float]],
                    weight: Sequence[Sequence[float]],
                    field: str) -> list[list[float]]:
    inputs = _matrix(tokens, field + "_input")
    matrix = _matrix(weight, field + "_weight", rows=len(inputs[0]))
    output_dimension = len(matrix[0])
    if any(len(row) != len(inputs[0]) for row in inputs):
        raise SuperBrainContractError(f"{field} input dimensions are inconsistent")
    return [[sum(row[index] * matrix[index][column]
                 for index in range(len(row)))
             for column in range(output_dimension)] for row in inputs]


def _split_heads(projected: Sequence[Sequence[float]], heads: int) -> list[list[list[float]]]:
    rows = _matrix(projected, "projected")
    width = len(rows[0])
    if type(heads) is not int or heads <= 0 or width % heads:
        raise SuperBrainContractError("projected width must be divisible by head count")
    dimension = width // heads
    return [[row[index * dimension:(index + 1) * dimension] for index in range(heads)]
            for row in rows]


def _head_layer_norm(values: Sequence[float], *, epsilon: float = 1e-5,
                     scale: Sequence[float] | None = None,
                     bias: Sequence[float] | None = None) -> list[float]:
    vector = _vector(values, "head_norm_values")
    eps = _positive(epsilon, "head_norm_epsilon")
    gamma = [1.0] * len(vector) if scale is None else _vector(scale, "head_norm_scale", len(vector))
    beta = [0.0] * len(vector) if bias is None else _vector(bias, "head_norm_bias", len(vector))
    mean = sum(vector) / len(vector)
    variance = sum((value - mean) ** 2 for value in vector) / len(vector)
    inverse = 1.0 / math.sqrt(variance + eps)
    return [(value - mean) * inverse * gamma[index] + beta[index]
            for index, value in enumerate(vector)]


def _rms_norm(values: Sequence[float], *, epsilon: float = 1e-6,
              scale: Sequence[float] | None = None) -> list[float]:
    vector = _vector(values, "rms_norm_values")
    eps = _positive(epsilon, "rms_norm_epsilon")
    gamma = [1.0] * len(vector) if scale is None else _vector(scale, "rms_norm_scale", len(vector))
    rms = math.sqrt(sum(value * value for value in vector) / len(vector) + eps)
    return [value / rms * gamma[index] for index, value in enumerate(vector)]


def dint_attention_layer(
    tokens: Sequence[Sequence[float]],
    w_q: Sequence[Sequence[float]],
    w_k: Sequence[Sequence[float]],
    w_v: Sequence[Sequence[float]],
    w_o: Sequence[Sequence[float]],
    *,
    heads: int,
    lambda_value: float,
    signal_bias: Sequence[Sequence[Sequence[float]]] | None = None,
    differential_bias: Sequence[Sequence[Sequence[float]]] | None = None,
    head_norm_scale: Sequence[float] | None = None,
    head_norm_bias: Sequence[float] | None = None,
    norm_epsilon: float = 1e-5,
    input_norm_scale: Sequence[float] | None = None,
    input_norm_epsilon: float = 1e-6,
) -> dict[str, Any]:
    """Complete projected multi-head DINT attention sub-layer with residual output.

    W_Q/W_K map d_model -> 2*d_model and are split into differential pairs.
    W_V/W_O map d_model -> d_model. Pre-attention RMSNorm, headwise LayerNorm and
    residual addition are included; the feed-forward block remains a separate sub-layer.
    """
    inputs = _matrix(tokens, "tokens")
    model_dimension = len(inputs[0])
    if any(len(row) != model_dimension for row in inputs):
        raise SuperBrainContractError("token embedding dimensions are inconsistent")
    if type(heads) is not int or heads <= 0 or model_dimension % heads:
        raise SuperBrainContractError("model dimension must be divisible by heads")
    normalized_inputs = [
        _rms_norm(row, epsilon=input_norm_epsilon, scale=input_norm_scale)
        for row in inputs
    ]
    q_projection = _linear_project(normalized_inputs, w_q, "w_q")
    k_projection = _linear_project(normalized_inputs, w_k, "w_k")
    v_projection = _linear_project(normalized_inputs, w_v, "w_v")
    o_weight = _matrix(w_o, "w_o", rows=model_dimension, columns=model_dimension)
    if len(q_projection[0]) != 2 * model_dimension:
        raise SuperBrainContractError("W_Q must project d_model to 2*d_model")
    if len(k_projection[0]) != 2 * model_dimension:
        raise SuperBrainContractError("W_K must project d_model to 2*d_model")
    if len(v_projection[0]) != model_dimension:
        raise SuperBrainContractError("W_V must project d_model to d_model")
    q1_flat = [row[:model_dimension] for row in q_projection]
    q2_flat = [row[model_dimension:] for row in q_projection]
    k1_flat = [row[:model_dimension] for row in k_projection]
    k2_flat = [row[model_dimension:] for row in k_projection]
    q1_heads, q2_heads = _split_heads(q1_flat, heads), _split_heads(q2_flat, heads)
    k1_heads, k2_heads = _split_heads(k1_flat, heads), _split_heads(k2_flat, heads)
    v_heads = _split_heads(v_projection, heads)
    core = dint_attention_core(
        q1_heads, q2_heads, k1_heads, k2_heads, v_heads,
        lambda_value=lambda_value,
        signal_bias=signal_bias,
        differential_bias=differential_bias,
    )
    sequence = len(inputs)
    head_dimension = model_dimension // heads
    merged: list[list[float]] = []
    for token_index in range(sequence):
        row = []
        for head_index in range(heads):
            row.extend(_head_layer_norm(
                core["output"][token_index][head_index],
                epsilon=norm_epsilon,
                scale=head_norm_scale,
                bias=head_norm_bias,
            ))
        merged.append(row)
    projected_output = _linear_project(merged, o_weight, "w_o")
    residual = [[inputs[row][column] + projected_output[row][column]
                 for column in range(model_dimension)]
                for row in range(sequence)]
    return {
        "output": residual,
        "attention_output": projected_output,
        "head_outputs": core["output"],
        "final_attention": core["final_attention"],
        "signal_attention": core["signal_attention"],
        "integral_attention": core["integral_attention"],
        "lambda": core["lambda"],
        "gamma": core["gamma"],
        "causal": True,
        "row_normalized": True,
        "scope": "DINT_MULTIHEAD_ATTENTION_RESIDUAL_NO_FFN",
    }

def route_topk(logits: Sequence[float], variant_name: str = "sb-ultra", *,
               tonic_ne: float = 0.0, base_temperature: float = 1.0,
               ne_gain: float = 0.25) -> list[dict[str, Any]]:
    """Top-k over precomputed modality/anatomy/triad logits with NE temperature."""
    variant = get_variant(variant_name)
    values = _vector(logits, "router logits", variant.routed_experts)
    exponent = _finite(tonic_ne, "tonic_ne") * _finite(ne_gain, "ne_gain")
    if abs(exponent) > 40:
        raise SuperBrainContractError("NE temperature exponent exceeds numerical safety bound")
    temperature = _positive(base_temperature, "base_temperature") * math.exp(exponent)
    probabilities = _softmax([value / temperature for value in values])
    groups = (["FPN"] * variant.fpn_experts + ["DMN"] * variant.dmn_experts
              + ["PERIPH"] * variant.peripheral_experts)
    chosen = sorted(range(len(values)), key=lambda index: (-probabilities[index], index))[:variant.top_k]
    normalizer = sum(probabilities[index] for index in chosen)
    if not math.isfinite(normalizer) or normalizer <= 0:
        raise SuperBrainContractError("top-k router normalization failed")
    return [{"expert_index": index, "group": groups[index], "probability": probabilities[index],
             "weight": probabilities[index] / normalizer, "temperature": temperature} for index in chosen]


def _matvec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [sum(weight * value for weight, value in zip(row, vector)) for row in matrix]


def _l2_norm(vector: Sequence[float]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def power_iteration_growth_estimate(matrix: Sequence[Sequence[float]], *,
                                    iterations: int = 160, seed: int = 20261217) -> float:
    """Deterministic real-vector growth estimate, not an exact eigensolver."""
    if not isinstance(matrix, Sequence) or isinstance(matrix, (str, bytes)) or not matrix:
        raise SuperBrainContractError("matrix must be a non-empty square matrix")
    size = len(matrix)
    rows = [_vector(row, "matrix row", size) for row in matrix]
    if type(iterations) is not int or not 8 <= iterations <= 4096:
        raise SuperBrainContractError("iterations must be in 8..4096")
    rng = random.Random(seed)
    vector = [rng.uniform(-1, 1) for _ in range(size)]
    norm = _l2_norm(vector)
    vector = [value / norm for value in vector]
    estimate = 0.0
    for _ in range(iterations):
        product = _matvec(rows, vector)
        estimate = _l2_norm(product)
        if estimate <= 1e-30:
            return 0.0
        vector = [value / estimate for value in product]
    return estimate


def initialize_dale_matrix(size: int = 60, *, excitatory_fraction: float = 0.80,
                            sigma_ln: float = 0.9355, inhibitory_population_scale: float = 4.0,
                            spectral_target: float = 0.975, seed: int = 20261217) -> dict[str, Any]:
    """Small seeded 80/20 signed log-normal, zero-row-sum matrix with approximate guard."""
    if type(size) is not int or not 10 <= size <= 500 or size % 5:
        raise SuperBrainContractError("Dale matrix size must be a multiple of 5 in 10..500")
    fraction = _finite(excitatory_fraction, "excitatory_fraction")
    sigma = _positive(sigma_ln, "sigma_ln")
    inhibition_scale = _positive(inhibitory_population_scale, "inhibitory_population_scale")
    target = _positive(spectral_target, "spectral_target")
    if not 0.5 < fraction < 1:
        raise SuperBrainContractError("excitatory_fraction must be between 0.5 and 1")
    excitatory_count = int(round(size * fraction))
    inhibitory_count = size - excitatory_count
    if excitatory_count < 1 or inhibitory_count < 1:
        raise SuperBrainContractError("Dale matrix must contain E and I columns")
    rng = random.Random(seed)
    matrix: list[list[float]] = []
    for _ in range(size):
        excitatory = [rng.lognormvariate(0, sigma) for _ in range(excitatory_count)]
        inhibitory = [rng.lognormvariate(0, sigma) * inhibition_scale for _ in range(inhibitory_count)]
        balance = sum(excitatory) / sum(inhibitory)
        matrix.append(excitatory + [-value * balance for value in inhibitory])
    initial = power_iteration_growth_estimate(matrix, seed=seed + 1)
    if initial <= 1e-20 or not math.isfinite(initial):
        raise SuperBrainContractError("Dale growth estimate is degenerate")
    scale = target / initial
    matrix = [[value * scale for value in row] for row in matrix]
    final = power_iteration_growth_estimate(matrix, seed=seed + 1)
    row_error = max(abs(sum(row)) for row in matrix)
    signs = all(value > 0 for row in matrix for value in row[:excitatory_count])
    signs = signs and all(value < 0 for row in matrix for value in row[excitatory_count:])
    if not signs or row_error > 1e-9:
        raise SuperBrainContractError("Dale sign or row-balance invariant failed")
    return {"matrix": matrix, "size": size, "excitatory_columns": excitatory_count,
            "inhibitory_columns": inhibitory_count, "sigma_ln": sigma,
            "target_spectral_radius": target, "estimated_spectral_radius": final,
            "spectral_estimator": "deterministic_real_power_iteration_growth_estimate_NOT_EXACT_EIGENVALUE",
            "initial_estimated_radius": initial, "global_scale": scale,
            "max_absolute_row_sum": row_error, "dale_signs_valid": signs}


def spectral_guard_matrix(matrix: Sequence[Sequence[float]], *, target: float = 0.985,
                          iterations: int = 160, seed: int = 20261217) -> dict[str, Any]:
    """Scale using the approximate growth estimator; not an exact spectral proof."""
    goal = _positive(target, "target")
    if not isinstance(matrix, Sequence) or isinstance(matrix, (str, bytes)) or not matrix:
        raise SuperBrainContractError("matrix must be a non-empty square matrix")
    size = len(matrix)
    original = [_vector(row, "matrix row", size) for row in matrix]
    before = power_iteration_growth_estimate(original, iterations=iterations, seed=seed)
    scale = 1.0 if before <= goal or before == 0 else goal / before
    guarded = [[value * scale for value in row] for row in original]
    after = power_iteration_growth_estimate(guarded, iterations=iterations, seed=seed)
    return {"matrix": guarded, "estimated_radius_before": before, "estimated_radius_after": after,
            "target": goal, "scale": scale, "changed": scale != 1.0,
            "estimator": "deterministic_real_power_iteration_growth_estimate_NOT_EXACT_EIGENVALUE"}


def mamba3_step(state: Sequence[complex | float], inputs: Sequence[float] | float,
                taus_seconds: Sequence[float], omegas_rad_s: Sequence[float],
                dt_seconds: float, *, b_values: Sequence[float] | None = None,
                c_values: Sequence[complex | float] | None = None,
                d_values: Sequence[float] | None = None) -> dict[str, Any]:
    """One trapezoidal complex-state Mamba-3 reference update (PDF p. 16)."""
    previous = list(state)
    count = len(previous)
    if count == 0:
        raise SuperBrainContractError("Mamba state cannot be empty")
    previous = [complex(_finite(complex(v).real, "state real"),
                        _finite(complex(v).imag, "state imaginary")) for v in previous]
    taus = _vector(taus_seconds, "taus_seconds", count)
    omegas = _vector(omegas_rad_s, "omegas_rad_s", count)
    dt = _positive(dt_seconds, "dt_seconds")
    if any(tau <= 0 for tau in taus) or dt > 2 * min(taus):
        raise SuperBrainContractError("invalid Mamba tau or timestep exceeds configured stability guard")
    if isinstance(inputs, (int, float)) and not isinstance(inputs, bool):
        input_values = [_finite(inputs, "input")] * count
    else:
        input_values = _vector(inputs, "inputs", count)
    b = [1.0] * count if b_values is None else _vector(b_values, "b_values", count)
    c = [1 + 0j] * count if c_values is None else [complex(value) for value in c_values]
    d = [0.0] * count if d_values is None else _vector(d_values, "d_values", count)
    if any(not math.isfinite(v.real) or not math.isfinite(v.imag) for v in c):
        raise SuperBrainContractError("c_values must be finite")
    next_state: list[complex] = []
    readout: list[float] = []
    for index in range(count):
        lam = complex(-1 / taus[index], omegas[index])
        denominator = 1 - 0.5 * dt * lam
        if abs(denominator) < 1e-15:
            raise SuperBrainContractError("Mamba trapezoidal denominator is singular")
        a_bar = (1 + 0.5 * dt * lam) / denominator
        b_bar = dt * b[index] / denominator
        current = a_bar * previous[index] + b_bar * input_values[index]
        if not math.isfinite(current.real) or not math.isfinite(current.imag):
            raise SuperBrainContractError("Mamba state became nonfinite")
        next_state.append(current)
        readout.append((c[index] * current).real + d[index] * input_values[index])
    return {"state": next_state, "readout": readout, "output": sum(readout)}


def kuramoto_hopf_step(oscillator: complex | Sequence[float], omega_rad_s: float, mu: float,
                       lambda_: float, coupling: float,
                       delayed_neighbors: Sequence[complex | Sequence[float]],
                       neighbor_weights: Sequence[float], dt_seconds: float, *,
                       input_current: complex | Sequence[float] = 0j) -> complex:
    """One Euler step; delayed neighbor states are caller-supplied, no 256-node history."""
    def to_complex(value: complex | Sequence[float], name: str) -> complex:
        if isinstance(value, complex):
            if not math.isfinite(value.real) or not math.isfinite(value.imag):
                raise SuperBrainContractError(f"{name} must be finite")
            return value
        pair = _vector(value, name, 2)
        return complex(pair[0], pair[1])
    z = to_complex(oscillator, "oscillator")
    input_z = to_complex(input_current, "input_current")
    omega = _finite(omega_rad_s, "omega_rad_s")
    bifurcation = _finite(mu, "mu")
    rate = _positive(lambda_, "lambda_")
    gain = _finite(coupling, "coupling")
    dt = _positive(dt_seconds, "dt_seconds")
    neighbors = [to_complex(value, "delayed_neighbor") for value in delayed_neighbors]
    weights = _vector(neighbor_weights, "neighbor_weights", len(neighbors))
    if any(weight < 0 for weight in weights):
        raise SuperBrainContractError("neighbor weights must be non-negative")
    diffusion = sum(weight * (neighbor - z) for neighbor, weight in zip(neighbors, weights))
    derivative = (rate * (bifurcation - abs(z) ** 2) + 1j * omega) * z + gain * diffusion + input_z
    result = z + dt * derivative
    if not math.isfinite(result.real) or not math.isfinite(result.imag):
        raise SuperBrainContractError("Kuramoto-Hopf state became nonfinite")
    return result


def validate_delay_partition(theta_delays_ms: Sequence[float],
                              gamma_delays_ms: Sequence[float]) -> dict[str, Any]:
    theta = _vector(theta_delays_ms, "theta_delays_ms")
    gamma = _vector(gamma_delays_ms, "gamma_delays_ms")
    if not theta or not gamma:
        raise SuperBrainContractError("theta and gamma delays cannot be empty")
    theta_ok = all(2 <= value <= 18 for value in theta)
    gamma_ok = all(abs(value - 2) <= 1e-9 for value in gamma)
    return {"theta_long_range_valid": theta_ok, "gamma_local_valid": gamma_ok,
            "theta_range_ms": [min(theta), max(theta)],
            "gamma_unique_delays_ms": sorted(set(gamma)), "valid": theta_ok and gamma_ok}


def delta_memory_update(memory: Sequence[Sequence[float]], key: Sequence[float],
                        value: Sequence[float], *, alpha: float, beta: float) -> list[list[float]]:
    """Rank-one Gated DeltaNet/Titans update (PDF p. 20), with bounded key norm."""
    if not isinstance(memory, Sequence) or isinstance(memory, (str, bytes)) or not memory:
        raise SuperBrainContractError("memory must be a non-empty square matrix")
    size = len(memory)
    rows = [_vector(row, "memory row", size) for row in memory]
    k = _vector(key, "key", size)
    v = _vector(value, "value", size)
    alpha_value, beta_value = _finite(alpha, "alpha"), _finite(beta, "beta")
    if not 0 <= alpha_value <= 1 or not 0 <= beta_value <= 1:
        raise SuperBrainContractError("alpha and beta must be in [0,1]")
    if _l2_norm(k) > 1 + 1e-9:
        raise SuperBrainContractError("key L2 norm must be <= 1 for the stated contraction bound")
    memory_times_key = _matvec(rows, k)
    return [[alpha_value * (rows[i][j] - beta_value * memory_times_key[i] * k[j])
             + beta_value * v[i] * k[j] for j in range(size)] for i in range(size)]


def fisher_weighted_update(weights: Sequence[float], gradients: Sequence[float],
                           fisher_diagonal: Sequence[float], *, learning_rate: float,
                           fisher_lambda: float, fisher_reference: float) -> list[float]:
    current = _vector(weights, "weights")
    gradient = _vector(gradients, "gradients", len(current))
    fisher = _vector(fisher_diagonal, "fisher_diagonal", len(current))
    lr, strength = _finite(learning_rate, "learning_rate"), _finite(fisher_lambda, "fisher_lambda")
    reference = _positive(fisher_reference, "fisher_reference")
    if lr < 0 or strength < 0 or any(value < 0 for value in fisher):
        raise SuperBrainContractError("learning rate, Fisher strength and values must be non-negative")
    return [w + lr * g / (1 + strength * f / reference) for w, g, f in zip(current, gradient, fisher)]


def selective_shy(weights: Sequence[float], *, weak_fraction: float = 0.80,
                  total_decay: float = 0.18, cycles: int = 5) -> dict[str, Any]:
    """Attenuate the weakest magnitudes over NREM cycles and protect the strong skeleton."""
    current = _vector(weights, "weights")
    if not current:
        raise SuperBrainContractError("weights cannot be empty")
    fraction, decay = _finite(weak_fraction, "weak_fraction"), _finite(total_decay, "total_decay")
    if not 0 < fraction < 1 or not 0 <= decay < 1:
        raise SuperBrainContractError("invalid SHY fraction or decay")
    if type(cycles) is not int or not 1 <= cycles <= 32:
        raise SuperBrainContractError("cycles must be an integer in 1..32")
    weak_count = max(1, min(len(current) - 1, int(math.ceil(len(current) * fraction)))) if len(current) > 1 else 1
    ordered = sorted(range(len(current)), key=lambda index: (abs(current[index]), index))
    weak_indices, protected_indices = ordered[:weak_count], ordered[weak_count:]
    factor = (1 - decay) ** (1 / cycles)
    before = list(current)
    for _ in range(cycles):
        for index in weak_indices:
            current[index] *= factor
    protected = sum(abs(current[i]) for i in protected_indices) / max(
        sum(abs(before[i]) for i in protected_indices), 1e-30)
    return {"weights": current, "weak_indices": weak_indices, "protected_indices": protected_indices,
            "per_cycle_factor": factor, "weak_total_factor": factor ** cycles,
            "protected_l1_retention": protected, "cycles": cycles,
            "weak_fraction": weak_count / len(current)}


def rem_recombine(pattern_a: Sequence[float], pattern_b: Sequence[float], *,
                  mixing: float, noise_std: float = 0.0, seed: int = 20261217) -> list[float]:
    a = _vector(pattern_a, "pattern_a")
    b = _vector(pattern_b, "pattern_b", len(a))
    mix, noise = _finite(mixing, "mixing"), _finite(noise_std, "noise_std")
    if not 0.25 <= mix <= 0.75 or noise < 0:
        raise SuperBrainContractError("mixing must be in [0.25,0.75] and noise non-negative")
    rng = random.Random(seed)
    return [mix * left + (1 - mix) * right + (rng.gauss(0, noise) if noise else 0)
            for left, right in zip(a, b)]


def run_sleep_consolidation(slow_weights: Sequence[float], fast_weights: Sequence[float], *,
                            cycles: int = 5) -> dict[str, Any]:
    """Simulated SHY policy and morning W_fast reset; no training or replay is executed."""
    shy = selective_shy(slow_weights, cycles=cycles)
    fast = _vector(fast_weights, "fast_weights")
    if not fast:
        raise SuperBrainContractError("fast_weights cannot be empty")
    return {"slow_weights": shy["weights"], "fast_weights_after_wake": [0.0] * len(fast),
            "nrem_cycles": cycles, "nrem_replay_events_modeled": cycles,
            "shy_weak_fraction": shy["weak_fraction"], "shy_total_factor": shy["weak_total_factor"],
            "protected_l1_retention": shy["protected_l1_retention"], "fast_memory_reset": True,
            "status": "SIMULATED_POLICY_ONLY_NO_WEIGHT_TRAINING"}


def completep_residual(hidden: Sequence[float], branch_output: Sequence[float],
                       layers: int) -> list[float]:
    h, branch = _vector(hidden, "hidden"), _vector(branch_output, "branch_output", len(hidden))
    if not h or type(layers) is not int or layers <= 0:
        raise SuperBrainContractError("hidden must be non-empty and layers positive")
    return [left + right / layers for left, right in zip(h, branch)]


def run_reference_simulations() -> dict[str, Any]:
    """Small deterministic CPU checks, not the PDF's full-scale experiments."""
    results: dict[str, str] = {}
    evidence: dict[str, Any] = {}
    try:
        for name, variant in VARIANTS.items():
            errors = validate_variant(variant)
            if errors:
                raise SuperBrainContractError(name + ": " + "; ".join(errors))
        results["four_variant_topology_contract"] = "PASS"
        ultra = architecture_manifest("sb-ultra")
        totals = ultra["tensor_group_totals"]
        if abs(totals["slow_parameters_rounded_groups"] - VARIANTS["sb-ultra"].slow_parameters) > 2_000_000:
            raise SuperBrainContractError("rounded tensor-group sum does not reconcile to exact summary")
        if len(ultra["tensor_groups"]) != 12:
            raise SuperBrainContractError("SB-Ultra must have 12 tensor groups")
        results["ultra_tensor_inventory_reconciliation"] = "PASS"
        evidence["tensor_group_totals"] = totals
        modality_contract = ultra["input_modalities"]
        if modality_contract["top_level_group_count"] != 9:
            raise SuperBrainContractError("nine-group Super-Brain input contract failed")
        if modality_contract["canonical_tensor_shapes_status"] != "OPEN_SOURCE_DOES_NOT_DEFINE_ALL_STREAM_SHAPES":
            raise SuperBrainContractError("Super-Brain tensor-shape uncertainty was hidden")
        results["nine_modality_frontend_registry"] = "PASS"
        dint_contract = ultra["dint_attention"]
        if not (
            dint_contract["causal"]
            and dint_contract["prefix_integral"]
            and dint_contract["gamma_equals_lambda"]
            and dint_contract["heads"] == 64
            and "UNSPECIFIED" in dint_contract["legendre_hcp_bias_generation"]
        ):
            raise SuperBrainContractError("DINT architecture manifest invariant failed")
        if dint_contract["lambda_init_default"] != SUPER_BRAIN_DINT_LAMBDA_INIT:
            raise SuperBrainContractError("Super-Brain fixed DINT lambda initialization failed")
        if abs(dint_lambda_init_for_layer(1) - 0.2) > 1e-12:
            raise SuperBrainContractError("optional DINT reference layer schedule failed")
        results["dint_architecture_manifest"] = "PASS"

        threshold_raw = math.log(math.expm1(1.0))
        width_raw = math.log(math.expm1(0.24))
        cases = [(0.0, 0.0, 0), (1.0, 0.0, 1), (0.0, 1.0, 1), (1.0, 1.0, 0)]
        outputs = [int(dcaap_response(a, b, threshold_raw, width_raw) >= 0.5)
                   for a, b, _expected in cases]
        expected = [entry[2] for entry in cases]
        if outputs != expected:
            raise SuperBrainContractError("dCaAP reference XOR did not match truth table")
        results["dcaap_xor_reference"] = "PASS"
        evidence["xor_outputs"] = outputs

        dendritic = dendritic_compartment_reference(1.0, 0.0, threshold_raw, width_raw)
        if dendritic["dcaap_calcium_gate"] < 0.99 or not math.isfinite(
            dendritic["combined_compartment_output"]
        ):
            raise SuperBrainContractError("basal-apical dendritic compartment reference failed")
        results["l23_basal_apical_compartment"] = "PASS"

        bac_without_context = bac_coincidence_gate(0.6, 0.0, 1.0)
        bac_with_context = bac_coincidence_gate(0.6, 0.1, 1.0)
        if bac_without_context["burst"] or not bac_with_context["burst"]:
            raise SuperBrainContractError("L5 BAC coincidence threshold reference failed")
        results["l5_bac_coincidence_gate"] = "PASS"

        q = [[[0.0, 0.0]], [[0.0, 0.0]], [[0.0, 0.0]]]
        v = [[[1.0, 0.0]], [[0.0, 1.0]], [[2.0, 2.0]]]
        dint = dint_attention_core(q, q, q, q, v, lambda_value=0.8)
        if any(abs(sum(row) - 1.0) > 1e-9
               for head in dint["final_attention"] for row in head):
            raise SuperBrainContractError("DINT final attention row normalization failed")
        if any(value != 0.0 for head in dint["final_attention"]
               for query_index, row in enumerate(head)
               for value in row[query_index + 1:]):
            raise SuperBrainContractError("DINT causal mask leaked future tokens")
        altered_values = [[[1.0, 0.0]], [[0.0, 1.0]], [[1000.0, -1000.0]]]
        altered = dint_attention_core(q, q, q, q, altered_values, lambda_value=0.8)
        if dint["output"][0] != altered["output"][0] or dint["output"][1] != altered["output"][1]:
            raise SuperBrainContractError("DINT future-token perturbation changed past outputs")
        results["dint_causal_integral_attention"] = "PASS"

        vector_dendrite = dendritic_bac_block(
            [[[1.0, 0.0], [0.2, 0.8]]],
            [[[0.0, 1.0], [0.4, 0.6]]],
            [[1.0, 0.0, 1.0, 0.0], [0.0, 1.0, 0.0, 1.0]],
            [[1.0, 0.0, 1.0, 0.0], [0.0, 1.0, 0.0, 1.0]],
            [[1.0, 1.0, 1.0, 1.0, -4.0] for _ in range(4)],
            threshold_raw=0.0, width_raw=0.0,
            bac_basal_signal=[[0.6, 0.6]],
            bac_apical_prediction=[[0.0, 0.1]],
            bac_base_threshold=1.0,
        )
        if vector_dendrite["shape"] != {
            "batch": 1, "tokens": 2, "input_dimension": 2,
            "expert_dimension": 4, "output_dimension": 5,
        }:
            raise SuperBrainContractError("vectorized dendritic shape contract failed")
        if vector_dendrite["bac"]["burst"] != [[False, True]]:
            raise SuperBrainContractError("vectorized BAC coincidence contract failed")
        results["l23_vectorized_dendritic_block"] = "PASS"
        results["l5_bac_batch_coincidence_gate"] = "PASS"
        evidence["dint"] = {
            "heads": 1, "sequence_length": 3, "lambda_gamma": 0.8,
            "all_rows_sum_to_one": True, "causal_future_perturbation": "NO_CHANGE_TO_PAST",
        }
        evidence["vectorized_dendrite_shape"] = vector_dendrite["shape"]

        from . import hcp_connectome as hcp
        hcp_document = {
            "schema": hcp.CONNECTOME_SCHEMA,
            "provenance": {
                "atlas_id": "HCP-MMP1.0", "atlas_version": "1.0",
                "subcortical_extension": "HCP-subcortical-reference-fixture",
                "tractography_pipeline": "deterministic-cpu-reference",
                "coordinate_space": "MNI152",
                "source_artifact_sha256": "a" * 64,
            },
            "nodes": [
                {"id": 0, "label": "C0", "kind": "cortical", "mni_mm": [10.0, 0.0, 0.0]},
                {"id": 1, "label": "C1", "kind": "cortical", "mni_mm": [10.0, 10.0, 0.0]},
                {"id": 2, "label": "S0", "kind": "subcortical", "mni_mm": [0.0, 0.0, 10.0]},
                {"id": 3, "label": "S1", "kind": "subcortical", "mni_mm": [-10.0, 0.0, 0.0]},
            ],
            "edges": [
                {"source": 0, "target": 1, "weight": 1.0, "distance_mm": 100.0},
                {"source": 1, "target": 2, "weight": 2.0, "distance_mm": 50.0},
                {"source": 2, "target": 3, "weight": 1.5, "distance_mm": 120.0},
            ],
        }
        hcp_graph = hcp.load_hcp_connectome_document(
            hcp_document, expected_cortical_nodes=2, expected_subcortical_nodes=2
        )
        hcp_report = hcp.connectome_report(hcp_graph)
        if hcp_report["topology"]["connected_components"] != 1:
            raise SuperBrainContractError("HCP reference graph is not connected")
        results["hcp_connectome_provenance_and_normalization"] = "PASS"

        hcp_basis = hcp.build_hcp_harmonics(hcp_graph, harmonic_count=4)
        hcp_validation = hcp.validate_harmonic_basis(
            hcp.normalized_laplacian(hcp_graph), hcp_basis.eigenvalues,
            hcp_basis.eigenvectors, expected_harmonics=4,
        )
        if not hcp_validation["valid"]:
            raise SuperBrainContractError("HCP reference graph harmonic basis failed")
        results["hcp_graph_harmonic_basis"] = "PASS"

        spatial_coefficients = hcp.zero_dint_spatial_coefficients(heads=2, harmonics=4)
        spatial_coefficients[0][4] = 1.0
        spatial_bias = hcp.build_dint_spatial_bias(
            hcp_graph, hcp_basis, [0, 1], spatial_coefficients,
            heads=2, harmonics=4,
        )
        if (len(spatial_bias["bias"]) != 2
                or len(spatial_bias["bias"][0]) != 2
                or "SERVER_V1_CONVENTION" not in spatial_bias["coefficient_layout"]["source_mapping_status"]
                or abs(spatial_bias["bias"][0][0][1] - (1.0 / math.sqrt(2.0))) > 1e-12):
            raise SuperBrainContractError("DINT HCP/Legendre spatial bias adapter failed")
        results["dint_hcp_legendre_spatial_bias_v1"] = "PASS"

        delay_history = hcp.DelayHistoryBuffer(4, maximum_delay_ms=18.0)
        delay_history.append(0.0, [0j, 1 + 0j, 2 + 0j, 3 + 0j])
        delay_history.append(10.0, [10 + 0j, 11 + 0j, 12 + 0j, 13 + 0j])
        delay_history.append(20.0, [20 + 0j, 21 + 0j, 22 + 0j, 23 + 0j])
        delayed_state = delay_history.read_edge(
            0, 1, at_timestamp_ms=20.0, delay_ms=12.5
        )
        if abs(delayed_state - 7.5) > 1e-12:
            raise SuperBrainContractError("HCP physical delay-history interpolation failed")
        results["hcp_physical_axon_delay_history"] = "PASS"
        evidence["hcp"] = {
            "nodes": hcp_graph.node_count,
            "edges": len(hcp_graph.edges),
            "reference_harmonics": hcp_basis.harmonic_count,
            "long_range_delay_window_ms": [2.0, 18.0],
            "delay_history_snapshot": delay_history.snapshot(),
            "spatial_bias_layout": spatial_bias["coefficient_layout"],
        }

        dale = initialize_dale_matrix(size=60)
        if not dale["dale_signs_valid"] or dale["max_absolute_row_sum"] > 1e-9:
            raise SuperBrainContractError("Dale matrix sign or row-balance failed")
        results["dale_sign_and_row_balance"] = "PASS"
        results["dale_spectral_growth_target"] = (
            "PASS" if abs(dale["estimated_spectral_radius"] - 0.975) <= 1e-9 else "FAIL")
        evidence["dale"] = {key: value for key, value in dale.items() if key != "matrix"}

        excitatory_columns = round(4096 * 0.80)
        inhibitory_columns = 4096 - excitatory_columns
        sb_ultra_row = [1.0] * excitatory_columns + [
            -excitatory_columns / inhibitory_columns
        ] * inhibitory_columns
        sb_ultra_dale = validate_dale_projection([sb_ultra_row])
        if (sb_ultra_dale["excitatory_columns"] != 3277
                or sb_ultra_dale["inhibitory_columns"] != 819):
            raise SuperBrainContractError("SB-Ultra 4096-wide Dale split failed")
        results["dale_sb_ultra_4096_population_rounding"] = "PASS"

        mamba = mamba3_step([0j, 0j], [1.0, -0.5], [0.005, 300.0], [2.0, 6.0], 0.001)
        if not all(math.isfinite(value.real) and math.isfinite(value.imag) for value in mamba["state"]):
            raise SuperBrainContractError("Mamba reference state became nonfinite")
        results["mamba3_trapezoidal_state_step"] = "PASS"

        delays = validate_delay_partition([2.0, 7.0, 18.0], [2.0, 2.0, 2.0])
        if not delays["valid"]:
            raise SuperBrainContractError("Kuramoto-Hopf delay partition invalid")
        oscillator = kuramoto_hopf_step(0.2 + 0j, 2 * math.pi * 8, 1, 1, 0.1,
                                        [0.25 + 0j], [1.0], 0.001)
        if not math.isfinite(oscillator.real) or not math.isfinite(oscillator.imag):
            raise SuperBrainContractError("Kuramoto-Hopf state became nonfinite")
        results["kuramoto_hopf_delayed_coupling_step"] = "PASS"

        updated = delta_memory_update([[0.5, 0.0], [0.0, 0.5]], [1.0, 0.0],
                                      [0.2, 0.1], alpha=0.99, beta=0.1)
        if len(updated) != 2 or any(not math.isfinite(x) for row in updated for x in row):
            raise SuperBrainContractError("fast-memory update failed")
        results["gated_delta_memory_update"] = "PASS"

        sleep = run_sleep_consolidation([1.0, -1.0, 0.01, -0.02, 0.03], [0.2, -0.3, 0.1])
        if any(value != 0 for value in sleep["fast_weights_after_wake"]):
            raise SuperBrainContractError("fast memory was not reset")
        if abs(sleep["shy_total_factor"] - 0.82) > 1e-12 or sleep["protected_l1_retention"] != 1:
            raise SuperBrainContractError("selective SHY retention policy failed")
        results["five_cycle_nrem_shy_rem_reset_policy"] = "PASS"

        if completep_residual([1.0, -1.0], [2.0, 4.0], 4) != [1.5, 0.0]:
            raise SuperBrainContractError("CompleteP scaling failed")
        results["completep_depth_scaled_residual"] = "PASS"

        route = route_topk([index / 10 for index in range(60)], tonic_ne=0.5)
        if len(route) != 6 or abs(sum(item["weight"] for item in route) - 1) > 1e-12:
            raise SuperBrainContractError("SN top-k router failed")
        results["sn_ne_topk_routing"] = "PASS"
        evidence["router"] = {"selected_indices": [item["expert_index"] for item in route],
                              "selected_groups": [item["group"] for item in route]}
    except (ValueError, ArithmeticError, OverflowError) as exc:
        results["simulation_error"] = "FAIL"
        evidence["error"] = str(exc)

    failed = [name for name, status in results.items() if status != "PASS"]
    return {"schema": SIMULATION_SCHEMA, "status": "SIM_PASS" if not failed else "SIM_FAIL",
            "executed_scenarios": len(results),
            "passed_scenarios": sum(status == "PASS" for status in results.values()),
            "failed_scenarios": failed, "results": results, "evidence": evidence,
            "limitations": [
                "Small CPU reference operators only; not the complete Super-Brain model.",
                "No 0.628B..240.236B weights are present, allocated, trained or loaded.",
                "Dale spectral value is a real-vector growth estimate, not an exact eigendecomposition.",
                "No real HCP tractography artifact or pinned 454-node production eigensolver result; the graph, small-fixture harmonics, spatial-prior adapter and bounded delay-history primitives are reference contracts only.",
                "No full 256-oscillator network, 48-layer execution, 60 expert FFNs or 2048-D memory bank.",
                "No biological equivalence, clinical qualification, GPU throughput, VRAM, latency or production performance.",
            ]}
