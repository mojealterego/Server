"""Pinned SciPy/ARPACK adapter for production symmetric graph harmonics.

The adapter fingerprints the Python eigsh driver and key NumPy/SciPy native modules.
It does not fingerprint every dynamically linked BLAS/LAPACK dependency; deployment
must retain the package lock and wheel hashes separately for a complete supply-chain pin.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib
import inspect
import json
import math
import os
from pathlib import Path
import platform
import stat
import sys
from typing import Any, Callable, Sequence

from .hcp_connectome import (
    HCPConnectome,
    HCPConnectomeError,
    HCP_HARMONICS,
    HarmonicBasis,
    build_hcp_harmonics,
    normalized_laplacian,
    validate_harmonic_basis,
)


@dataclass(frozen=True)
class SpectralSolver:
    solver_id: str
    artifact_sha256: str
    solve: Callable[..., tuple[Sequence[float], Sequence[Sequence[float]]]]
    fingerprint_scope: str


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    descriptor = -1
    try:
        flags = (
            os.O_RDONLY
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 0 or before.st_size > 512 * 1024 * 1024:
            raise HCPConnectomeError("Spectral solver module is not a bounded regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 512 * 1024 * 1024:
                    raise HCPConnectomeError("Spectral solver module exceeds fingerprint size bound")
                digest.update(chunk)
        after = os.fstat(descriptor)
        if (
            before.st_dev != after.st_dev
            or before.st_ino != after.st_ino
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or size != after.st_size
        ):
            raise HCPConnectomeError("Spectral solver module changed during fingerprinting")
    except OSError as exc:
        raise HCPConnectomeError("Cannot fingerprint an installed spectral solver module") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return digest.hexdigest(), size


def _canonicalize_eigenpairs(
    values: Sequence[Any],
    vectors: Sequence[Sequence[Any]],
    *,
    node_count: int,
    expected_count: int,
) -> tuple[list[float], list[list[float]]]:
    if len(values) != expected_count or len(vectors) != node_count:
        raise HCPConnectomeError("Spectral solver returned an unexpected eigenpair shape")
    columns: list[list[float]] = []
    for row in vectors:
        if isinstance(row, (str, bytes)) or len(row) != expected_count:
            raise HCPConnectomeError("Spectral solver returned a ragged eigenvector matrix")
        converted = []
        for value in row:
            if type(value) not in (int, float) or not math.isfinite(float(value)):
                raise HCPConnectomeError("Spectral solver returned a non-finite eigenvector")
            converted.append(float(value))
        columns.append(converted)
    converted_values: list[float] = []
    for value in values:
        if type(value) not in (int, float) or not math.isfinite(float(value)):
            raise HCPConnectomeError("Spectral solver returned a non-finite eigenvalue")
        converted_values.append(float(value))
    order = sorted(range(expected_count), key=lambda index: (converted_values[index], index))
    sorted_values = [converted_values[index] for index in order]
    sorted_vectors = [
        [columns[row][column] for column in order]
        for row in range(node_count)
    ]
    # Eigenvector signs are arbitrary. Fix the sign using the largest-magnitude entry.
    # This does not resolve rotations inside repeated-eigenvalue subspaces.
    for column in range(expected_count):
        pivot = max(range(node_count), key=lambda row: abs(sorted_vectors[row][column]))
        if sorted_vectors[pivot][column] < 0:
            for row in range(node_count):
                sorted_vectors[row][column] = -sorted_vectors[row][column]
    return sorted_values, sorted_vectors


def make_eigsh_solver(
    numpy_module: Any,
    linear_operator_type: Any,
    eigsh_function: Callable[..., Any],
    *,
    solver_id: str,
    artifact_sha256: str,
    tolerance: float = 1e-9,
    max_iterations: int | None = None,
    convergence_error_type: type[BaseException] | None = None,
) -> SpectralSolver:
    """Create an injected sparse symmetric eigensolver with deterministic controls."""
    if not isinstance(solver_id, str) or not solver_id.strip():
        raise HCPConnectomeError("Spectral solver_id must be non-empty")
    digest = artifact_sha256.lower() if isinstance(artifact_sha256, str) else ""
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        raise HCPConnectomeError("Spectral solver artifact fingerprint must be SHA-256")
    if type(tolerance) not in (int, float) or not math.isfinite(float(tolerance)) or tolerance <= 0:
        raise HCPConnectomeError("Spectral solver tolerance must be positive and finite")

    def solve(laplacian: Any, eigenpair_count: int):
        node_count = laplacian.node_count
        if type(eigenpair_count) is not int or not 1 <= eigenpair_count < node_count - 1:
            raise HCPConnectomeError("ARPACK requires 1 <= harmonic_count < node_count - 1")
        ncv = min(node_count, max(2 * eigenpair_count + 1, eigenpair_count + 2))
        iterations = max_iterations if max_iterations is not None else max(1000, 20 * node_count)
        if type(iterations) is not int or iterations <= 0:
            raise HCPConnectomeError("Spectral solver max_iterations must be positive")
        operator = linear_operator_type(
            shape=(node_count, node_count),
            matvec=lambda vector: numpy_module.asarray(
                laplacian.matvec(vector), dtype=numpy_module.float64
            ),
            dtype=numpy_module.float64,
        )
        initial_vector = numpy_module.asarray(
            [1.0 + (index + 1) / (3.0 * node_count) for index in range(node_count)],
            dtype=numpy_module.float64,
        )
        try:
            values, vectors = eigsh_function(
                operator,
                k=eigenpair_count,
                which="SA",
                tol=float(tolerance),
                maxiter=iterations,
                ncv=ncv,
                v0=initial_vector,
            )
        except Exception as exc:
            if convergence_error_type is not None and isinstance(exc, convergence_error_type):
                raise HCPConnectomeError(
                    "ARPACK did not converge; partial eigenpairs are not accepted"
                ) from exc
            raise
        return _canonicalize_eigenpairs(
            list(values), vectors, node_count=node_count, expected_count=eigenpair_count
        )

    return SpectralSolver(
        solver_id=solver_id.strip(),
        artifact_sha256=digest,
        solve=solve,
        fingerprint_scope="CALLER_SUPPLIED_NUMPY_SCIPY_RUNTIME_ARTIFACT_FINGERPRINT",
    )


def create_scipy_eigsh_solver(
    *,
    tolerance: float = 1e-9,
    max_iterations: int | None = None,
) -> SpectralSolver:
    """Load SciPy ARPACK and fingerprint its Python/native implementation modules."""
    try:
        import numpy as np
        import scipy
        from scipy.sparse.linalg import LinearOperator, eigsh
        arpack_python = importlib.import_module("scipy.sparse.linalg._eigen.arpack.arpack")
        arpack_native = importlib.import_module("scipy.sparse.linalg._eigen.arpack._arpack")
        blas_native = importlib.import_module("scipy.linalg._fblas")
        lapack_native = importlib.import_module("scipy.linalg._flapack")
        try:
            numpy_native = importlib.import_module("numpy._core._multiarray_umath")
        except ImportError:
            numpy_native = importlib.import_module("numpy.core._multiarray_umath")
        from scipy.sparse.linalg._eigen.arpack.arpack import ArpackNoConvergence
    except ImportError as exc:
        raise HCPConnectomeError(
            "Production HCP harmonics require the optional NumPy and SciPy dependencies"
        ) from exc

    modules = (
        ("eigsh_driver", Path(inspect.getfile(eigsh))),
        ("arpack_python", Path(arpack_python.__file__)),
        ("arpack_native", Path(arpack_native.__file__)),
        ("blas_native", Path(blas_native.__file__)),
        ("lapack_native", Path(lapack_native.__file__)),
        ("numpy_native", Path(numpy_native.__file__)),
    )
    module_fingerprints = []
    for name, path in modules:
        module_digest, module_size = _sha256_file(path)
        module_fingerprints.append(
            {"module": name, "filename": path.name, "sha256": module_digest, "size_bytes": module_size}
        )
    identity = {
        "schema": "omega.hcp_spectral_runtime_fingerprint.v1",
        "solver": "scipy.sparse.linalg.eigsh",
        "scipy_version": str(scipy.__version__),
        "numpy_version": str(np.__version__),
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "modules": module_fingerprints,
        "scope": "PYTHON_DRIVER_AND_KEY_NUMPY_SCIPY_NATIVE_MODULES_ONLY",
    }
    encoded = json.dumps(
        identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")
    fingerprint = hashlib.sha256(encoded).hexdigest()
    solver_id = f"scipy-eigsh/{scipy.__version__}+numpy/{np.__version__}"
    return make_eigsh_solver(
        np,
        LinearOperator,
        eigsh,
        solver_id=solver_id,
        artifact_sha256=fingerprint,
        tolerance=tolerance,
        max_iterations=max_iterations,
        convergence_error_type=ArpackNoConvergence,
    )


def build_production_harmonic_basis(
    connectome: HCPConnectome,
    *,
    solver: SpectralSolver | None = None,
    harmonic_count: int = HCP_HARMONICS,
) -> tuple[HarmonicBasis, dict[str, Any]]:
    """Build and numerically validate harmonics; no partial ARPACK result is accepted."""
    selected = solver or create_scipy_eigsh_solver()
    basis = build_hcp_harmonics(
        connectome,
        harmonic_count=harmonic_count,
        solver=selected.solve,
        solver_id=selected.solver_id,
        solver_artifact_sha256=selected.artifact_sha256,
    )
    validation = validate_harmonic_basis(
        normalized_laplacian(connectome),
        basis.eigenvalues,
        basis.eigenvectors,
        expected_harmonics=harmonic_count,
    )
    return basis, {
        "status": "HARMONIC_BASIS_PASS",
        "node_count": connectome.node_count,
        "harmonic_count": harmonic_count,
        "basis_sha256": basis.basis_sha256,
        "solver_id": basis.solver_id,
        "solver_runtime_fingerprint_sha256": basis.solver_artifact_sha256,
        "solver_fingerprint_scope": selected.fingerprint_scope,
        "validation": validation,
        "limitations": [
            "The runtime fingerprint covers selected Python and NumPy/SciPy native modules, not every dynamically linked BLAS/LAPACK library.",
            "The package manager lock and original wheel hashes must be retained for a full supply-chain pin.",
            "Eigenvector sign is canonicalized; orientation inside repeated-eigenvalue subspaces may vary by solver/runtime.",
            "A valid basis does not establish that the input connectome is real HCP tractography.",
        ],
    }
