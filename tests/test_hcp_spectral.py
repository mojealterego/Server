import unittest

from atlas.hcp_connectome import HCPConnectomeError
from atlas.hcp_spectral import make_eigsh_solver


class FakeNumpy:
    float64 = "float64"

    @staticmethod
    def asarray(values, dtype=None):
        return list(values)


class FakeLinearOperator:
    def __init__(self, *, shape, matvec, dtype):
        self.shape = shape
        self.matvec = matvec
        self.dtype = dtype


class FakeLaplacian:
    node_count = 3

    @staticmethod
    def matvec(vector):
        return list(vector)


class SpectralSolverAdapterTests(unittest.TestCase):
    def test_adapter_uses_smallest_algebraic_and_canonicalizes_sign(self):
        observed = {}

        def eigsh(operator, **kwargs):
            observed.update(kwargs)
            self.assertEqual(operator.shape, (3, 3))
            return [0.25], [[-1.0], [0.0], [0.0]]

        solver = make_eigsh_solver(
            FakeNumpy, FakeLinearOperator, eigsh,
            solver_id="test-eigsh/1", artifact_sha256="a" * 64,
        )
        values, vectors = solver.solve(FakeLaplacian(), 1)
        self.assertEqual(values, [0.25])
        self.assertEqual(vectors, [[1.0], [-0.0], [-0.0]])
        self.assertEqual(observed["which"], "SA")
        self.assertEqual(observed["k"], 1)
        self.assertEqual(observed["ncv"], 3)
        self.assertEqual(len(observed["v0"]), 3)

    def test_adapter_refuses_invalid_harmonic_count_and_digest(self):
        with self.assertRaises(HCPConnectomeError):
            make_eigsh_solver(
                FakeNumpy, FakeLinearOperator, lambda *_args, **_kwargs: None,
                solver_id="test-eigsh/1", artifact_sha256="bad",
            )
        solver = make_eigsh_solver(
            FakeNumpy, FakeLinearOperator, lambda *_args, **_kwargs: None,
            solver_id="test-eigsh/1", artifact_sha256="a" * 64,
        )
        with self.assertRaises(HCPConnectomeError):
            solver.solve(FakeLaplacian(), 2)

    def test_adapter_rejects_malformed_eigenpair_shapes(self):
        solver = make_eigsh_solver(
            FakeNumpy, FakeLinearOperator,
            lambda *_args, **_kwargs: ([0.1], [[1.0], [0.0]]),
            solver_id="test-eigsh/1", artifact_sha256="a" * 64,
        )
        with self.assertRaises(HCPConnectomeError):
            solver.solve(FakeLaplacian(), 1)

    def test_adapter_rejects_nonfinite_results(self):
        solver = make_eigsh_solver(
            FakeNumpy, FakeLinearOperator,
            lambda *_args, **_kwargs: ([float("nan")], [[1.0], [0.0], [0.0]]),
            solver_id="test-eigsh/1", artifact_sha256="a" * 64,
        )
        with self.assertRaises(HCPConnectomeError):
            solver.solve(FakeLaplacian(), 1)

    def test_arpack_nonconvergence_fails_closed(self):
        class NonConvergence(RuntimeError):
            pass

        def fail(*_args, **_kwargs):
            raise NonConvergence("partial vectors")

        solver = make_eigsh_solver(
            FakeNumpy, FakeLinearOperator, fail,
            solver_id="test-eigsh/1", artifact_sha256="a" * 64,
            convergence_error_type=NonConvergence,
        )
        with self.assertRaisesRegex(HCPConnectomeError, "partial eigenpairs"):
            solver.solve(FakeLaplacian(), 1)


if __name__ == "__main__":
    unittest.main()
