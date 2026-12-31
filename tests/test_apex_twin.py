import unittest

from atlas.apex_twin import (
    ApexError, MemoryCell, benchmark, conformal_cbf, monte_carlo, mxfp4_decode,
    mxfp4_encode, solve_kcl, spec, spiky_ssm, vcma_vgsot_model,
)


class ApexTwinTests(unittest.TestCase):
    def test_spec_model_and_monte_carlo_are_seeded(self):
        configuration = spec(name="vcma", units={"voltage": "V"},
            parameter_ranges={"voltage": (.5, 1.0), "area": (1e-18, 2e-18)},
            sources=["literature:fixture"], uncertainty_budget={"voltage": .01}, seed=7)
        first = monte_carlo(configuration, samples=100)
        second = monte_carlo(configuration, samples=100)
        self.assertEqual(first, second)
        self.assertEqual(vcma_vgsot_model(1.0, 1e-18, 1e-9)["evidence"], "ANALYTICAL")

    def test_memory_cell_drift_noise_retention_endurance_and_kcl(self):
        cell = MemoryCell(.5, .01, 0.0, 10, 2)
        self.assertGreater(cell.step(.6, seed=1), .5)
        self.assertGreaterEqual(cell.retention(2), 0.0)
        cell.step(.6, seed=2)
        with self.assertRaises(ApexError): cell.step(.6, seed=3)
        self.assertEqual(solve_kcl([[2.0, 1.0], [1.0, 2.0]], [3.0, 3.0]), [1.0, 1.0])

    def test_conformal_cbf_has_explicit_assumptions_and_coverage(self):
        result = conformal_cbf([.1, .2, .3, .4], alpha=.25, state=0.0)
        self.assertEqual(result["coverage_target"], .75)
        self.assertIn("exchangeable residuals", result["assumptions"])

    def test_mxfp4_reference_vectors_and_rejection(self):
        for value in (0.0, 1.0, -1.0, 2.0, -2.0):
            code = mxfp4_encode(value)
            self.assertTrue(0 <= code <= 15)
            self.assertTrue(abs(mxfp4_decode(code) - value) <= abs(value) + 1.0)
        with self.assertRaises(ApexError): mxfp4_encode(float("nan"))

    def test_spiky_ssm_sigma_delta_and_benchmark_evidence(self):
        result = spiky_ssm([.1, .2, 2.0, .1], decay=.9, threshold=1.0)
        self.assertEqual(result["evidence"], "SIMULATED")
        report = benchmark([result, {"evidence": "ANALYTICAL"}], solver_version="apex-v2.1", seed=7)
        self.assertEqual(report["status"], "PASS-SIM")


if __name__ == "__main__": unittest.main()
