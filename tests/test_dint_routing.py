import unittest

from atlas.dint_routing import (
    DINTRoutingError,
    dint_routing_contract_manifest,
    prepare_dint_bias_arguments,
)


def spatial_bias():
    return {
        "schema": "omega.dint_spatial_bias.v1",
        "layout": "omega.super_brain.dint_bias_layout.v1",
        "coefficient_layout": {
            "hcp_harmonics": [0, 256],
            "legendre_degrees": [1, 4],
            "feature_count": 260,
            "source_pdf_shape": [64, 260],
            "source_mapping_status": "SERVER_V1_CONVENTION_PDF_DOES_NOT_DEFINE_260_COEFFICIENT_PACKING",
        },
        "heads": 2,
        "sequence_length": 2,
        "connectome_payload_sha256": "c" * 64,
        "harmonic_basis_sha256": "d" * 64,
        "harmonic_solver_id": "fixture-jacobi/1",
        "solver_artifact_sha256": None,
        "solver_artifact_hash_verified": False,
        "bias": [
            [[0.0, 1.0], [1.0, 0.0]],
            [[0.0, -1.0], [-1.0, 0.0]],
        ],
        "scope": "SPATIAL_PRIOR_ADAPTER_ONLY_NOT_TRAINED_OR_BIOLOGICALLY_CALIBRATED",
    }


class DINTRoutingPolicyTests(unittest.TestCase):
    def test_default_policy_is_disabled_and_no_route_is_preselected(self):
        manifest = dint_routing_contract_manifest()
        self.assertEqual(manifest["default_route"], "disabled")
        self.assertEqual(manifest["production_route_status"],
                         "BLOCKED_UNTIL_AUTHORIZED_TASK_LEVEL_HELDOUT_ABLATION")
        result = prepare_dint_bias_arguments(None)
        self.assertIsNone(result["signal_bias"])
        self.assertIsNone(result["differential_bias"])
        self.assertFalse(result["production_accepted"])

    def test_signal_only_route_never_sets_differential_branch(self):
        result = prepare_dint_bias_arguments(spatial_bias(), route="signal_only")
        self.assertIsNotNone(result["signal_bias"])
        self.assertIsNone(result["differential_bias"])
        self.assertFalse(result["production_accepted"])
        self.assertEqual(result["status"],
                         "EXPERIMENTAL_ONLY_REQUIRES_TASK_LEVEL_HELDOUT_ABLATION")

    def test_differential_only_route_never_sets_signal_branch(self):
        result = prepare_dint_bias_arguments(spatial_bias(), route="differential_only")
        self.assertIsNone(result["signal_bias"])
        self.assertIsNotNone(result["differential_bias"])

    def test_both_route_is_explicitly_experimental(self):
        result = prepare_dint_bias_arguments(spatial_bias(), route="both_experimental")
        self.assertIsNotNone(result["signal_bias"])
        self.assertIsNotNone(result["differential_bias"])
        self.assertFalse(result["production_accepted"])

    def test_non_disabled_route_requires_spatial_bias(self):
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(None, route="signal_only")

    def test_rejects_wrong_bias_schema_layout_and_feature_count(self):
        value = spatial_bias()
        value["schema"] = "wrong"
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="signal_only")
        value = spatial_bias()
        value["coefficient_layout"]["feature_count"] = 259
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="signal_only")

    def test_rejects_wrong_matrix_shape_and_nonfinite_values(self):
        value = spatial_bias()
        value["bias"][0][0].pop()
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="signal_only")
        value = spatial_bias()
        value["bias"][0][0][0] = float("nan")
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="differential_only")

    def test_rejects_missing_connectome_basis_hash_or_solver_identity(self):
        value = spatial_bias()
        value["connectome_payload_sha256"] = "not-a-digest"
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="signal_only")
        value = spatial_bias()
        value["harmonic_solver_id"] = ""
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(value, route="signal_only")

    def test_rejects_unknown_route(self):
        with self.assertRaises(DINTRoutingError):
            prepare_dint_bias_arguments(spatial_bias(), route="automatic")


if __name__ == "__main__":
    unittest.main()
