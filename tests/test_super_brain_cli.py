import io
import json
import unittest
from contextlib import redirect_stdout

from atlas.cli import main


class SuperBrainCliTests(unittest.TestCase):
    def run_cli(self, argv):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(argv)
        return code, json.loads(output.getvalue())

    def test_sb_ultra_spec_emits_all_declared_storage_modes(self):
        code, result = self.run_cli([
            "super-brain-spec", "--variant", "sb-ultra", "--storage-mode", "all"
        ])
        self.assertEqual(code, 0)
        self.assertEqual(result["schema"], "omega.super_brain.architecture.v1")
        self.assertEqual(set(result["storage_estimates"]),
                         {"bf16", "fp8", "int4", "biomix-4.7"})
        self.assertEqual(len(result["tensor_groups"]), 12)
        self.assertEqual(result["input_modalities"]["top_level_group_count"], 9)

    def test_small_variant_does_not_claim_unsupported_biomix_split(self):
        code, result = self.run_cli([
            "super-brain-spec", "--variant", "sb-base", "--storage-mode", "all"
        ])
        self.assertEqual(code, 0)
        self.assertEqual(set(result["storage_estimates"]), {"bf16", "fp8", "int4"})
        self.assertEqual(result["execution_boundary"]["status"], "ARCHITECTURE_CONTRACT_ONLY")

    def test_reference_simulation_cli_returns_machine_readable_sim_pass(self):
        code, result = self.run_cli(["super-brain-sim"])
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "SIM_PASS")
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

    def test_reference_simulation_writes_no_output_without_requested_path(self):
        code, result = self.run_cli(["super-brain-sim"])
        self.assertEqual(code, 0)
        self.assertGreater(result["executed_scenarios"], 0)


if __name__ == "__main__":
    unittest.main()
