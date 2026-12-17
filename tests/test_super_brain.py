import math
import unittest

from atlas.super_brain import (
    NeuromodulatorState,
    SuperBrainContractError,
    VARIANTS,
    ULTRA_TENSOR_GROUPS,
    architecture_manifest,
    bac_coincidence_gate,
    completep_residual,
    dcaap_response,
    dendritic_bac_block,
    dendritic_compartment_reference,
    delta_memory_update,
    dint_attention_core,
    dint_attention_layer,
    dint_lambda_init_for_layer,
    dint_reparameterized_lambda,
    estimate_weight_storage_bytes,
    fast_plasticity_gate,
    fisher_weighted_update,
    get_variant,
    initialize_dale_matrix,
    kuramoto_hopf_step,
    mamba3_step,
    mup_learning_rate,
    neuromodulation_gates,
    power_iteration_growth_estimate,
    rem_recombine,
    route_topk,
    run_reference_simulations,
    run_sleep_consolidation,
    selective_shy,
    spectral_guard_matrix,
    tensor_group_totals,
    validate_dale_projection,
    validate_delay_partition,
    validate_modality_registry,
    validate_variant,
)


class ArchitectureContractTests(unittest.TestCase):
    def test_nine_frontend_modality_groups_preserve_composite_members(self):
        registry = validate_modality_registry()
        self.assertEqual(registry["top_level_group_count"], 9)
        groups = {item["key"]: item["members"] for item in registry["groups"]}
        self.assertEqual(groups["fnirs_scr"], ("fnirs", "virtual_short_channel_scr"))
        self.assertEqual(groups["structural_mri_dti"], ("smri", "dti"))
        self.assertEqual(registry["canonical_tensor_shapes_status"],
                         "OPEN_SOURCE_DOES_NOT_DEFINE_ALL_STREAM_SHAPES")

    def test_all_four_variant_contracts_are_valid(self):
        self.assertEqual(set(VARIANTS), {"sb-base", "sb-large", "sb-frontier", "sb-ultra"})
        for variant in VARIANTS.values():
            with self.subTest(variant=variant.key):
                self.assertEqual(validate_variant(variant), [])
                self.assertEqual(variant.ssm_layers, variant.layers * 3 // 4)
                self.assertEqual(variant.dint_layers, variant.layers // 4)

    def test_unknown_variant_fails_closed(self):
        with self.assertRaises(SuperBrainContractError):
            get_variant("sb-unknown")

    def test_ultra_manifest_has_exact_total_and_twelve_groups(self):
        manifest = architecture_manifest("sb-ultra")
        self.assertEqual(len(manifest["tensor_groups"]), 12)
        self.assertEqual(manifest["variant"]["slow_parameters"], 240_235_764_426)
        self.assertEqual(manifest["variant"]["active_slow_parameters"], 44_274_694_478)
        self.assertFalse(manifest["execution_boundary"]["weights_present"])
        self.assertEqual(len(ULTRA_TENSOR_GROUPS), 12)
        modality_contract = manifest["input_modalities"]
        self.assertEqual(modality_contract["top_level_group_count"], 9)
        self.assertEqual(modality_contract["canonical_tensor_shapes_status"],
                         "OPEN_SOURCE_DOES_NOT_DEFINE_ALL_STREAM_SHAPES")
        policy = manifest["initialization_and_optimization"]
        self.assertEqual(policy["completep_residual_scale"], "1 / layers")
        self.assertEqual(policy["mup_learning_rate_scale"], "eta_base / width")
        self.assertIn("Muon", policy["hidden_unsigned_2d_optimizer"])
        self.assertEqual(policy["dale_target_growth_estimate"], 0.975)
        dint = manifest["dint_attention"]
        self.assertTrue(dint["causal"])
        self.assertTrue(dint["prefix_integral"])
        self.assertTrue(dint["gamma_equals_lambda"])
        self.assertEqual(dint["heads"], 64)
        self.assertEqual(dint["lambda_init_default"], 0.8)
        self.assertIn("optional_reference_lambda_init_schedule", dint)
        self.assertEqual(dint["source_declared_bias_shape"], [64, 260])
        self.assertEqual(dint["server_bias_layout"]["hcp_harmonics"], 256)
        self.assertEqual(dint["server_bias_layout"]["legendre_degrees"], [1, 4])
        self.assertIn("UNDERSPECIFIED", dint["source_packing_status"])
        hcp = manifest["hcp_connectome"]
        self.assertEqual(hcp["standard_hcp_mmp1_cortical_nodes"], 360)
        self.assertEqual(hcp["pdf_declared_cortical_nodes"], 407)
        self.assertEqual(hcp["required_custom_cortical_extension_nodes"], 47)
        self.assertEqual(hcp["subcortical_nodes"], 47)
        self.assertEqual(hcp["total_nodes"], 454)
        self.assertTrue(hcp["node_source_group_required_for_production"])
        self.assertEqual(
            hcp["source_group_values"],
            ["HCP-MMP1.0", "custom_cortical_extension", "subcortical_extension"],
        )
        self.assertEqual(
            hcp["internal_node_id_layout"]["standard_profile"]["standard_hcp_mmp1"],
            [0, 359],
        )
        self.assertEqual(
            hcp["internal_node_id_layout"]["pdf_extended_profile"]["custom_cortical_extension"],
            [360, 406],
        )
        self.assertEqual(
            hcp["internal_node_id_layout"]["pdf_extended_profile"]["subcortical_extension"],
            [407, 453],
        )
        self.assertEqual(
            hcp["count_reconciliation"],
            "360_STANDARD_HCP_MMP1 + 47_CUSTOM_CORTICAL_EXTENSION + 47_SUBCORTICAL",
        )
        self.assertEqual(hcp["harmonic_count"], 256)
        self.assertIn("cortical_extension_sha256", hcp["tractography_provenance_fields"])
        self.assertIn("subcortical_extension_sha256", hcp["tractography_provenance_fields"])
        self.assertIn("PINNED_SYMMETRIC_EIGENSOLVER_REQUIRED", hcp["production_solver"])
        self.assertEqual(hcp["delay_history_limits"]["maximum_nodes"], 454)
        self.assertEqual(hcp["delay_history_limits"]["maximum_frames"], 4096)
        self.assertEqual(hcp["delay_history_limits"]["maximum_delay_ms"], 18.0)
        self.assertIn("solver_artifact_sha256_claim", hcp["production_solver_requirements"])
        self.assertIn("HOST_SIDE_ARTIFACT_VERIFICATION", hcp["solver_artifact_digest_status"])
        ultra_constants = manifest["ultra_constants"]
        self.assertEqual(ultra_constants["standard_hcp_mmp1_cortical_regions"], 360)
        self.assertEqual(ultra_constants["pdf_declared_cortical_regions"], 407)
        self.assertEqual(ultra_constants["custom_cortical_extension_regions"], 47)
        self.assertEqual(ultra_constants["subcortical_structures"], 47)
        self.assertEqual(ultra_constants["total_connectome_nodes"], 454)

    def test_rounded_tensor_group_totals_reconcile_with_exact_summary(self):
        totals = tensor_group_totals()
        self.assertLessEqual(abs(totals["slow_parameters_rounded_groups"] -
                                 totals["slow_parameters_exact_summary"]), 2_000_000)
        self.assertLessEqual(abs(totals["active_parameters_rounded_groups"] -
                                 totals["active_parameters_exact_summary"]), 2_000_000)

    def test_storage_estimates_are_explicit_and_int4_discrepancy_is_exposed(self):
        bf16 = estimate_weight_storage_bytes("sb-ultra", mode="bf16")
        biomix = estimate_weight_storage_bytes("sb-ultra", mode="biomix-4.7")
        int4 = estimate_weight_storage_bytes("sb-ultra", mode="int4")
        self.assertAlmostEqual(bf16["total_weight_gib"], 447.5, delta=0.2)
        self.assertAlmostEqual(biomix["total_weight_gib"], 140.2, delta=0.2)
        self.assertAlmostEqual(int4["total_weight_gib"], 111.87, delta=0.1)
        self.assertEqual(int4["status"], "THEORETICAL_STORAGE_ESTIMATE_NOT_VRAM_REQUIREMENT")

    def test_biomix_split_is_only_declared_for_ultra(self):
        with self.assertRaises(SuperBrainContractError):
            estimate_weight_storage_bytes("sb-base", mode="biomix-4.7")

    def test_storage_modes_reject_unknown_precision(self):
        with self.assertRaises(SuperBrainContractError):
            estimate_weight_storage_bytes("sb-ultra", mode="int2")


class NeuromodulatorTests(unittest.TestCase):
    def test_four_channel_gates_are_finite_and_bounded(self):
        state = NeuromodulatorState(0.5, 0.8, 1.0, -0.5)
        gates = neuromodulation_gates(state)
        self.assertGreaterEqual(gates["dopamine_plasticity_gate"], 0.0)
        self.assertLessEqual(gates["dopamine_plasticity_gate"], 1.0)
        self.assertGreater(gates["norepinephrine_gain"], 1.0)
        self.assertAlmostEqual(
            fast_plasticity_gate(0.8, state),
            0.8 * gates["dopamine_plasticity_gate"] * gates["acetylcholine_learning_gate"],
        )

    def test_acetylcholine_nrem_mode_and_ne_interrupt(self):
        gates = neuromodulation_gates(NeuromodulatorState(0.0, 2.5, -1.0, 0.0))
        self.assertEqual(gates["acetylcholine_mode"], "nrem_consolidation")
        self.assertTrue(gates["neural_interrupt"])

    def test_ne_modulation_fails_closed_on_overflow_risk(self):
        with self.assertRaises(SuperBrainContractError):
            neuromodulation_gates(NeuromodulatorState(0.0, 1000.0, 0.0, 0.0))

    def test_three_factor_gate_requires_unit_interval(self):
        with self.assertRaises(SuperBrainContractError):
            fast_plasticity_gate(1.1, NeuromodulatorState(0.0, 0.0, 0.0, 0.0))

    def test_mup_learning_rate_scales_by_width(self):
        self.assertEqual(mup_learning_rate(0.8, 4096), 0.8 / 4096)
        with self.assertRaises(SuperBrainContractError):
            mup_learning_rate(0.8, 0)


class DendriteAndRouterTests(unittest.TestCase):
    def test_dcaap_peak_at_rheobase_and_xor_truth_table(self):
        threshold = math.log(math.expm1(1.0))
        width = math.log(math.expm1(0.24))
        response = lambda a, b: dcaap_response(a, b, threshold, width)
        outputs = [int(response(a, b) >= 0.5) for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))]
        self.assertEqual(outputs, [0, 1, 1, 0])
        self.assertAlmostEqual(response(1, 0), 1.0, places=12)

    def test_dcaap_rejects_negative_gain_and_combined_signal_overflow(self):
        with self.assertRaises(SuperBrainContractError):
            dcaap_response(1, 0, 0, 0, gain=-1)
        with self.assertRaises(SuperBrainContractError):
            dcaap_response(1e308, 1e308, 0.0, 0.0)

    def test_full_l23_dendritic_reference_combines_basal_apical_and_calcium_terms(self):
        result = dendritic_compartment_reference(
            1.0, 0.0, math.log(math.expm1(1.0)), math.log(math.expm1(0.24))
        )
        self.assertAlmostEqual(result["dcaap_calcium_gate"], 1.0, places=12)
        self.assertGreater(result["apical_amplified_basal"], result["basal_silu"])
        self.assertGreater(result["combined_compartment_output"], result["dcaap_calcium_gate"])

    def test_dendritic_reference_rejects_negative_gains(self):
        with self.assertRaises(SuperBrainContractError):
            dendritic_compartment_reference(1.0, 0.0, 0.0, 0.0, gamma_dcaap=-1.0)

    def test_bac_apical_coincidence_halves_basal_threshold(self):
        without_apical = bac_coincidence_gate(0.6, 0.0, 1.0)
        with_apical = bac_coincidence_gate(0.6, 0.1, 1.0)
        self.assertFalse(without_apical["burst"])
        self.assertTrue(with_apical["burst"])
        self.assertEqual(with_apical["effective_basal_threshold"], 0.5)
        self.assertEqual(with_apical["threshold_reduction_fraction"], 0.5)

    def test_bac_requires_positive_base_threshold(self):
        with self.assertRaises(SuperBrainContractError):
            bac_coincidence_gate(1.0, 1.0, 0.0)

    def test_router_selects_top_k_and_normalizes_weights(self):
        selected = route_topk([float(i) for i in range(60)], tonic_ne=0.5)
        self.assertEqual(len(selected), 6)
        self.assertEqual([item["expert_index"] for item in selected], [59, 58, 57, 56, 55, 54])
        self.assertAlmostEqual(sum(item["weight"] for item in selected), 1.0, places=12)
        self.assertTrue(all(item["group"] == "PERIPH" for item in selected))

    def test_router_rejects_wrong_logit_count_and_extreme_ne(self):
        with self.assertRaises(SuperBrainContractError):
            route_topk([0.0] * 59)
        with self.assertRaises(SuperBrainContractError):
            route_topk([0.0] * 60, tonic_ne=1000)

    def test_ne_temperature_changes_distribution(self):
        logits = [float(i) for i in range(60)]
        cold = route_topk(logits, tonic_ne=-1.0)
        warm = route_topk(logits, tonic_ne=1.0)
        self.assertGreater(cold[0]["weight"], warm[0]["weight"])


class DintAttentionTests(unittest.TestCase):
    def setUp(self):
        self.q1 = [[[0.0, 0.0]], [[0.0, 0.0]], [[0.0, 0.0]]]
        self.q2 = [[[0.0, 0.0]], [[0.0, 0.0]], [[0.0, 0.0]]]
        self.k1 = [[[0.0, 0.0]], [[0.0, 0.0]], [[0.0, 0.0]]]
        self.k2 = [[[0.0, 0.0]], [[0.0, 0.0]], [[0.0, 0.0]]]
        self.values = [[[1.0, 0.0]], [[0.0, 1.0]], [[2.0, 2.0]]]

    def test_dint_final_attention_rows_sum_to_one_under_unified_lambda_gamma(self):
        result = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values, lambda_value=0.8
        )
        self.assertEqual(result["lambda"], result["gamma"])
        for head in result["final_attention"]:
            for row in head:
                self.assertAlmostEqual(sum(row), 1.0, places=12)

    def test_dint_attention_is_causal_for_all_maps(self):
        result = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values, lambda_value=0.8
        )
        for field in ("signal_attention", "differential_attention",
                      "integral_attention", "final_attention"):
            for head in result[field]:
                for query_index, row in enumerate(head):
                    self.assertTrue(all(value == 0.0 for value in row[query_index + 1:]))

    def test_dint_future_values_do_not_change_past_outputs(self):
        baseline = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values, lambda_value=0.8
        )
        changed_values = [list(map(list, token)) for token in self.values]
        changed_values[2][0] = [1000.0, -1000.0]
        changed = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, changed_values, lambda_value=0.8
        )
        self.assertEqual(baseline["output"][0], changed["output"][0])
        self.assertEqual(baseline["output"][1], changed["output"][1])

    def test_dint_integral_map_uses_prefix_average(self):
        result = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values, lambda_value=0.5
        )
        row = result["integral_attention"][0][1]
        expected_first = math.exp(0.75) / (math.exp(0.75) + math.exp(0.25))
        expected_second = 1.0 - expected_first
        self.assertAlmostEqual(row[0], expected_first, places=12)
        self.assertAlmostEqual(row[1], expected_second, places=12)
        self.assertEqual(row[2], 0.0)

    def test_dint_lambda_reparameterization_matches_equation(self):
        value = dint_reparameterized_lambda(
            [0.0, 0.0], [1.0, 1.0], [0.0, 0.0], [1.0, 1.0],
            lambda_init=0.8,
        )
        self.assertEqual(value, 0.8)

    def test_dint_layerwise_lambda_initialization_matches_paper_schedule(self):
        self.assertAlmostEqual(dint_lambda_init_for_layer(1), 0.2, places=12)
        self.assertAlmostEqual(
            dint_lambda_init_for_layer(2), 0.8 - 0.6 * math.exp(-0.3), places=12
        )
        self.assertLess(dint_lambda_init_for_layer(48), 0.8)
        with self.assertRaises(SuperBrainContractError):
            dint_lambda_init_for_layer(0)

    def test_dint_lambda_reparameterization_rejects_bad_shapes_and_overflow(self):
        with self.assertRaises(SuperBrainContractError):
            dint_reparameterized_lambda([0.0], [1.0], [0.0, 1.0], [1.0], lambda_init=0.8)
        with self.assertRaises(SuperBrainContractError):
            dint_reparameterized_lambda([41.0], [1.0], [0.0], [1.0], lambda_init=0.8)
        with self.assertRaises(SuperBrainContractError):
            dint_reparameterized_lambda([7.0], [1.0], [0.0], [1.0], lambda_init=0.8)
        with self.assertRaises(SuperBrainContractError):
            dint_reparameterized_lambda([0.0], [1.0], [0.0], [1.0], lambda_init=1.0)

    def test_dint_attention_bias_is_applied_and_shape_checked(self):
        no_bias = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values, lambda_value=0.8
        )
        signal_bias = [[[0.0, 0.0, 0.0],
                        [3.0, 0.0, 0.0],
                        [0.0, 0.0, 0.0]]]
        with_bias = dint_attention_core(
            self.q1, self.q2, self.k1, self.k2, self.values,
            lambda_value=0.8, signal_bias=signal_bias,
        )
        self.assertNotEqual(
            no_bias["signal_attention"][0][1],
            with_bias["signal_attention"][0][1],
        )
        with self.assertRaises(SuperBrainContractError):
            dint_attention_core(
                self.q1, self.q2, self.k1, self.k2, self.values,
                lambda_value=0.8, signal_bias=[[[0.0]]],
            )

    def test_dint_multihead_projected_layer_returns_residual_shape(self):
        model_dimension = 4
        zeros_qk = [[0.0] * (2 * model_dimension) for _ in range(model_dimension)]
        identity = [[1.0 if row == column else 0.0 for column in range(model_dimension)]
                    for row in range(model_dimension)]
        result = dint_attention_layer(
            [[1.0, 2.0, 3.0, 4.0], [4.0, 3.0, 2.0, 1.0]],
            zeros_qk, zeros_qk, identity, identity,
            heads=2, lambda_value=0.8,
        )
        self.assertEqual(result["scope"], "DINT_MULTIHEAD_ATTENTION_RESIDUAL_NO_FFN")
        self.assertEqual(len(result["output"]), 2)
        self.assertEqual(len(result["output"][0]), model_dimension)
        self.assertTrue(result["row_normalized"])

    def test_dint_multihead_layer_rejects_bad_projection_shapes(self):
        model_dimension = 4
        identity = [[1.0 if row == column else 0.0 for column in range(model_dimension)]
                    for row in range(model_dimension)]
        with self.assertRaises(SuperBrainContractError):
            dint_attention_layer(
                [[1.0, 2.0, 3.0, 4.0]],
                identity, identity, identity, identity,
                heads=2, lambda_value=0.8,
            )

    def test_dint_rejects_inconsistent_tensor_heads_and_dimensions(self):
        with self.assertRaises(SuperBrainContractError):
            dint_attention_core(
                self.q1, self.q2, self.k1, self.k2,
                [[[1.0, 2.0]], [[1.0]], [[1.0, 2.0]]],
                lambda_value=0.8,
            )

    def test_dint_rejects_nonfinite_weighted_value_output(self):
        q1 = [[[0.0]], [[2.0]]]
        q2 = [[[0.0]], [[2.0]]]
        k1 = [[[0.0]], [[2.0]]]
        k2 = [[[0.0]], [[-2.0]]]
        values = [[[1e308]], [[1e308]]]
        with self.assertRaises(SuperBrainContractError):
            dint_attention_core(q1, q2, k1, k2, values, lambda_value=1000.0)


class VectorizedDendriticBlockTests(unittest.TestCase):
    def setUp(self):
        self.basal = [
            [[1.0, 0.0], [0.2, 0.8]],
            [[1.0, 1.0], [0.5, -0.5]],
        ]
        self.apical = [
            [[0.0, 1.0], [0.4, 0.6]],
            [[0.5, 0.5], [1.0, 0.0]],
        ]
        self.projection = [[1.0, 0.0, 1.0, 0.0],
                           [0.0, 1.0, 0.0, 1.0]]
        self.soma = [[1.0, 1.0, 1.0, 1.0, -4.0] for _ in range(4)]

    def run_block(self, **overrides):
        arguments = {
            "basal_inputs": self.basal,
            "apical_contexts": self.apical,
            "w_basal": self.projection,
            "w_apical": self.projection,
            "w_soma_dale": self.soma,
            "threshold_raw": [0.0, 0.0, 0.0, 0.0],
            "width_raw": [0.0, 0.0, 0.0, 0.0],
            "bac_basal_signal": [[0.6, 0.6], [0.6, 0.4]],
            "bac_apical_prediction": [[0.0, 0.1], [0.0, 0.1]],
            "bac_base_threshold": 1.0,
        }
        arguments.update(overrides)
        return dendritic_bac_block(**arguments)

    def test_vectorized_dendritic_block_preserves_batch_token_and_channel_shapes(self):
        result = self.run_block()
        self.assertEqual(result["shape"], {
            "batch": 2, "tokens": 2, "input_dimension": 2,
            "expert_dimension": 4, "output_dimension": 5,
        })
        self.assertEqual(len(result["soma_output"]), 2)
        self.assertEqual(len(result["soma_output"][0]), 2)
        self.assertEqual(len(result["soma_output"][0][0]), 5)

    def test_vectorized_dendritic_block_runs_all_three_pdf_equations(self):
        result = self.run_block()
        self.assertTrue(all(math.isfinite(value)
                            for sample in result["soma_output"]
                            for token in sample for value in token))
        self.assertTrue(all(len(token) == 4 for sample in result["dendritic_hidden"]
                            for token in sample))
        self.assertTrue(any(value > 0.0 for sample in result["dcaap_gates"]
                            for token in sample for value in token))

    def test_vectorized_dendritic_block_validates_dale_output_projection(self):
        result = self.run_block()
        self.assertTrue(result["dale_validation"]["valid"])
        self.assertEqual(result["dale_validation"]["excitatory_columns"], 4)
        self.assertEqual(result["dale_validation"]["inhibitory_columns"], 1)
        self.assertEqual(result["dale_validation"]["max_absolute_row_sum"], 0.0)

    def test_vectorized_bac_path_reduces_threshold_only_for_apical_coincidence(self):
        result = self.run_block()
        self.assertEqual(result["bac"]["effective_threshold"], [[1.0, 0.5], [1.0, 0.5]])
        self.assertEqual(result["bac"]["burst"], [[False, True], [False, False]])

    def test_vectorized_dendritic_block_allows_l23_without_l5_bac_path(self):
        result = self.run_block(
            bac_basal_signal=None, bac_apical_prediction=None, bac_base_threshold=None
        )
        self.assertIsNone(result["bac"])
        self.assertEqual(result["shape"]["batch"], 2)

    def test_vectorized_dendritic_block_requires_all_bac_inputs_together(self):
        with self.assertRaises(SuperBrainContractError):
            self.run_block(bac_apical_prediction=None)

    def test_vectorized_dendritic_block_rejects_bad_projection_signs(self):
        invalid_soma = [row[:-1] + [4.0] for row in self.soma]
        with self.assertRaises(SuperBrainContractError):
            self.run_block(w_soma_dale=invalid_soma)

    def test_vectorized_dendritic_block_rejects_non_balanced_dale_projection(self):
        invalid_soma = [row[:-1] + [-3.0] for row in self.soma]
        with self.assertRaises(SuperBrainContractError):
            self.run_block(w_soma_dale=invalid_soma)

    def test_vectorized_dendritic_block_rejects_batch_and_weight_shape_errors(self):
        with self.assertRaises(SuperBrainContractError):
            self.run_block(apical_contexts=self.apical[:1])
        with self.assertRaises(SuperBrainContractError):
            self.run_block(w_basal=[[1.0, 0.0]])

    def test_vectorized_dendritic_block_rejects_wrong_bac_token_count(self):
        with self.assertRaises(SuperBrainContractError):
            self.run_block(bac_basal_signal=[[0.2], [0.3]])


class DaleMatrixTests(unittest.TestCase):
    def test_dale_matrix_has_80_20_signs_and_zero_row_sum(self):
        result = initialize_dale_matrix(size=40, seed=7)
        matrix = result["matrix"]
        self.assertEqual((result["excitatory_columns"], result["inhibitory_columns"]), (32, 8))
        self.assertTrue(result["dale_signs_valid"])
        self.assertLess(result["max_absolute_row_sum"], 1e-9)
        self.assertTrue(all(value > 0 for row in matrix for value in row[:32]))
        self.assertTrue(all(value < 0 for row in matrix for value in row[32:]))

    def test_dale_initialization_is_deterministic(self):
        left = initialize_dale_matrix(size=25, seed=12)
        right = initialize_dale_matrix(size=25, seed=12)
        self.assertEqual(left["matrix"], right["matrix"])
        self.assertEqual(left["estimated_spectral_radius"], right["estimated_spectral_radius"])

    def test_dale_projection_supports_4096_width_with_rounded_ei_population(self):
        excitatory = round(4096 * 0.8)
        inhibitory = 4096 - excitatory
        inhibitory_weight = -excitatory / inhibitory
        row = [1.0] * excitatory + [inhibitory_weight] * inhibitory
        report = validate_dale_projection([row])
        self.assertEqual(report["excitatory_columns"], 3277)
        self.assertEqual(report["inhibitory_columns"], 819)
        self.assertTrue(report["valid"])
        self.assertLess(report["max_absolute_row_sum"], 1e-8)

    def test_spectral_guard_scales_estimate(self):
        result = spectral_guard_matrix([[3.0, 0.0], [0.0, 1.0]], target=0.985)
        self.assertTrue(result["changed"])
        self.assertAlmostEqual(result["estimated_radius_after"], 0.985, places=12)
        self.assertIn("NOT_EXACT_EIGENVALUE", result["estimator"])

    def test_power_iteration_rejects_non_square_and_bad_size(self):
        with self.assertRaises(SuperBrainContractError):
            power_iteration_growth_estimate([[1.0, 2.0], [1.0]])
        with self.assertRaises(SuperBrainContractError):
            initialize_dale_matrix(size=4)


class StateSpaceAndOscillatorTests(unittest.TestCase):
    def test_mamba3_trapezoidal_step_is_finite(self):
        result = mamba3_step([0j, 0j], [1.0, -0.5], [0.005, 300.0], [2.0, 6.0], 0.001)
        self.assertEqual(len(result["state"]), 2)
        self.assertTrue(all(math.isfinite(v.real) and math.isfinite(v.imag) for v in result["state"]))
        self.assertTrue(math.isfinite(result["output"]))

    def test_mamba3_rejects_time_step_above_guard(self):
        with self.assertRaises(SuperBrainContractError):
            mamba3_step([0j], 1.0, [0.005], [1.0], 0.02)

    def test_mamba3_rejects_shape_mismatch(self):
        with self.assertRaises(SuperBrainContractError):
            mamba3_step([0j, 0j], 1.0, [0.1], [1.0, 2.0], 0.001)

    def test_kuramoto_hopf_step_is_finite(self):
        result = kuramoto_hopf_step(0.2 + 0j, 8.0, 1.0, 1.0, 0.1, [0.25 + 0j], [1.0], 0.001)
        self.assertTrue(math.isfinite(result.real) and math.isfinite(result.imag))

    def test_theta_gamma_delays_are_partitioned(self):
        valid = validate_delay_partition([2, 8, 18], [2, 2])
        invalid = validate_delay_partition([1, 20], [2, 3])
        self.assertTrue(valid["valid"])
        self.assertFalse(invalid["valid"])

    def test_kuramoto_rejects_negative_neighbor_weight(self):
        with self.assertRaises(SuperBrainContractError):
            kuramoto_hopf_step(0j, 1, 1, 1, 0.1, [0.1 + 0j], [-1], 0.001)


class FastAndSleepMemoryTests(unittest.TestCase):
    def test_delta_memory_update_matches_rank_one_rule(self):
        result = delta_memory_update([[1.0, 0.0], [0.0, 1.0]], [1.0, 0.0],
                                     [0.5, -0.5], alpha=1.0, beta=0.25)
        self.assertEqual(result, [[0.875, 0.0], [-0.125, 1.0]])

    def test_delta_memory_requires_unit_bounded_key(self):
        with self.assertRaises(SuperBrainContractError):
            delta_memory_update([[1.0]], [1.5], [1.0], alpha=0.9, beta=0.1)

    def test_delta_memory_rejects_shape_and_factor_errors(self):
        with self.assertRaises(SuperBrainContractError):
            delta_memory_update([[1.0, 0.0]], [1, 0], [1, 0], alpha=1, beta=0.1)
        with self.assertRaises(SuperBrainContractError):
            delta_memory_update([[1.0]], [1], [1], alpha=1.1, beta=0.1)

    def test_fisher_stiffness_protects_high_importance_weights(self):
        result = fisher_weighted_update([1.0, 1.0], [1.0, 1.0], [0.0, 10.0],
                                        learning_rate=0.1, fisher_lambda=1.0, fisher_reference=1.0)
        self.assertEqual(result[0], 1.1)
        self.assertAlmostEqual(result[1], 1.009090909090909)

    def test_selective_shy_reduces_weakest_eighty_percent(self):
        result = selective_shy([0.01, -0.02, 0.03, -1.0, 2.0])
        self.assertAlmostEqual(result["weak_total_factor"], 0.82, places=12)
        self.assertEqual(result["protected_indices"], [4])
        self.assertAlmostEqual(result["weights"][3], -0.82, places=12)
        self.assertEqual(result["weights"][4], 2.0)

    def test_sleep_consolidation_resets_fast_memory(self):
        result = run_sleep_consolidation([0.01, 0.02, 0.03, 1.0, -2.0], [0.2, 0.3])
        self.assertEqual(result["fast_weights_after_wake"], [0.0, 0.0])
        self.assertEqual(result["nrem_cycles"], 5)
        self.assertAlmostEqual(result["shy_total_factor"], 0.82, places=12)

    def test_rem_recombination_is_seeded_and_bounded(self):
        first = rem_recombine([1, 2], [3, 4], mixing=0.5, noise_std=0.01, seed=2)
        second = rem_recombine([1, 2], [3, 4], mixing=0.5, noise_std=0.01, seed=2)
        self.assertEqual(first, second)
        with self.assertRaises(SuperBrainContractError):
            rem_recombine([1], [2], mixing=0.1)


class CompletePAndSuiteTests(unittest.TestCase):
    def test_completep_residual_scales_by_depth(self):
        self.assertEqual(completep_residual([1.0, -1.0], [2.0, 4.0], 4), [1.5, 0.0])

    def test_completep_rejects_bad_shapes_and_depth(self):
        with self.assertRaises(SuperBrainContractError):
            completep_residual([1.0], [1.0, 2.0], 4)
        with self.assertRaises(SuperBrainContractError):
            completep_residual([1.0], [1.0], 0)

    def test_reference_simulation_suite_has_no_failed_scenarios(self):
        result = run_reference_simulations()
        self.assertEqual(result["status"], "SIM_PASS", result["evidence"])
        self.assertGreaterEqual(result["executed_scenarios"], 13)
        self.assertEqual(result["failed_scenarios"], [])
        self.assertEqual(result["results"]["nine_modality_frontend_registry"], "PASS")
        self.assertEqual(result["results"]["dint_architecture_manifest"], "PASS")
        self.assertEqual(result["results"]["dint_causal_integral_attention"], "PASS")
        self.assertEqual(result["results"]["hcp_connectome_provenance_and_normalization"], "PASS")
        self.assertEqual(result["results"]["hcp_graph_harmonic_basis"], "PASS")
        self.assertEqual(result["results"]["dint_hcp_legendre_spatial_bias_v1"], "PASS")
        self.assertEqual(result["results"]["hcp_physical_axon_delay_history"], "PASS")
        self.assertEqual(result["results"]["dale_sb_ultra_4096_population_rounding"], "PASS")
        self.assertEqual(result["results"]["l23_vectorized_dendritic_block"], "PASS")
        self.assertEqual(result["results"]["l5_bac_batch_coincidence_gate"], "PASS")


if __name__ == "__main__":
    unittest.main()
