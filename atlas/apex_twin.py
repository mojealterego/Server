"""APEX-TWIN v2 analytical and simulated research contracts.

Every result carries an evidence class.  These models are not silicon measurements
and do not assert physical device performance.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any, Mapping

EVIDENCE = frozenset({"ANALYTICAL", "SIMULATED", "EMULATED", "SILICON_MEASURED"})


class ApexError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ApexError(message)


def finite(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(float(value))


def spec(*, name: str, units: Mapping[str, str], parameter_ranges: Mapping[str, tuple[float, float]],
         sources: list[str], uncertainty_budget: Mapping[str, float], seed: int) -> dict[str, Any]:
    require(isinstance(name, str) and name and isinstance(units, Mapping) and units,
            "Problem and units are required")
    require(isinstance(parameter_ranges, Mapping) and parameter_ranges and
            all(isinstance(k, str) and isinstance(v, tuple) and len(v) == 2 and
                finite(v[0]) and finite(v[1]) and v[0] <= v[1] for k, v in parameter_ranges.items()),
            "Invalid parameter range")
    require(isinstance(sources, list) and sources and all(isinstance(x, str) and x for x in sources),
            "At least one source is required")
    require(isinstance(uncertainty_budget, Mapping) and uncertainty_budget and
            all(isinstance(k, str) and finite(v) and v >= 0 for k, v in uncertainty_budget.items()),
            "Invalid uncertainty budget")
    require(type(seed) is int and seed >= 0, "Invalid experiment seed")
    return {"schema": "omega.apex_twin.spec.v1", "name": name, "units": dict(units),
            "parameter_ranges": {key: list(value) for key, value in parameter_ranges.items()},
            "sources": list(sources), "uncertainty_budget": dict(uncertainty_budget), "seed": seed}


def vcma_vgsot_model(voltage: float, area_m2: float, pulse_s: float, *, alpha: float = 1.0,
                     beta: float = 1.0) -> dict[str, float | str]:
    require(all(finite(x) and x > 0 for x in (voltage, area_m2, pulse_s, alpha, beta)),
            "VCMA/VGSOT parameters must be positive finite values")
    field_energy = alpha * area_m2 * voltage * voltage
    switching_rate = beta * field_energy / pulse_s
    probability = 1.0 - math.exp(-switching_rate)
    return {"energy_joules_model": field_energy, "switching_rate_model": switching_rate,
            "probability_model": min(1.0, probability), "evidence": "ANALYTICAL"}


def monte_carlo(specification: Mapping[str, Any], *, samples: int = 1000) -> dict[str, Any]:
    require(specification.get("schema") == "omega.apex_twin.spec.v1" and
            type(samples) is int and 1 <= samples <= 100_000, "Invalid Monte Carlo input")
    rng = random.Random(specification["seed"])
    ranges = specification["parameter_ranges"]
    outcomes = []
    for _ in range(samples):
        values = {key: rng.uniform(float(bounds[0]), float(bounds[1])) for key, bounds in ranges.items()}
        outcomes.append(sum(values.values()) / len(values))
    ordered = sorted(outcomes)
    return {"schema": "omega.apex_twin.monte_carlo.v1", "seed": specification["seed"],
            "samples": samples, "mean": sum(outcomes) / samples,
            "p05": ordered[int(.05 * (samples - 1))], "p95": ordered[int(.95 * (samples - 1))],
            "evidence": "SIMULATED"}


@dataclass
class MemoryCell:
    conductance: float
    drift_per_step: float
    noise_sigma: float
    retention_steps: int
    endurance: int
    writes: int = 0

    def step(self, target: float, *, seed: int) -> float:
        require(all(finite(x) and x >= 0 for x in (target, self.conductance, self.drift_per_step,
                                                   self.noise_sigma)), "Invalid memory cell state")
        require(self.writes < self.endurance, "Endurance limit exceeded")
        rng = random.Random(seed)
        self.conductance = max(0.0, target + self.drift_per_step + rng.gauss(0.0, self.noise_sigma))
        self.writes += 1
        return self.conductance

    def retention(self, steps: int) -> float:
        require(type(steps) is int and 0 <= steps <= self.retention_steps, "Retention window exceeded")
        return max(0.0, self.conductance - self.drift_per_step * steps)


def solve_kcl(conductances: list[list[float]], currents: list[float]) -> list[float]:
    """Solve a bounded linear KCL system using deterministic Gaussian elimination."""
    n = len(currents)
    require(1 <= n <= 64 and len(conductances) == n and
            all(len(row) == n and all(finite(x) for x in row) for row in conductances)
            and all(finite(x) for x in currents), "Invalid KCL system")
    matrix = [list(map(float, row)) + [float(currents[i])] for i, row in enumerate(conductances)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(matrix[row][col]))
        require(abs(matrix[pivot][col]) > 1e-12, "Singular KCL system")
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        divisor = matrix[col][col]
        matrix[col] = [value / divisor for value in matrix[col]]
        for row in range(n):
            if row == col: continue
            factor = matrix[row][col]
            matrix[row] = [a - factor * b for a, b in zip(matrix[row], matrix[col])]
    return [matrix[i][-1] for i in range(n)]


def conformal_cbf(residuals: list[float], *, alpha: float = .1, state: float = 0.0,
                  lower: float = -1.0, upper: float = 1.0) -> dict[str, Any]:
    require(residuals and all(finite(x) and x >= 0 for x in residuals) and 0 < alpha < 1,
            "Invalid conformal calibration data")
    require(finite(state) and finite(lower) and finite(upper) and lower < upper,
            "Invalid safety range")
    ordered = sorted(float(x) for x in residuals)
    index = min(len(ordered) - 1, math.ceil((len(ordered) + 1) * (1 - alpha)) - 1)
    radius = ordered[index]
    return {"schema": "omega.apex_twin.conformal_cbf.v1", "alpha": alpha,
            "radius": radius, "safe_interval": [max(lower, state - radius), min(upper, state + radius)],
            "coverage_target": 1 - alpha, "assumptions": ["exchangeable residuals", "bounded state"],
            "evidence": "ANALYTICAL"}


def mxfp4_encode(value: float) -> int:
    require(finite(value), "MXFP4 cannot encode non-finite value")
    if value == 0: return 0
    sign = 8 if value < 0 else 0
    magnitude = abs(float(value))
    candidates = [(abs(magnitude - (2 ** exponent) * (1 + mantissa / 2)), exponent, mantissa)
                  for exponent in range(-1, 3) for mantissa in (0, 1)]
    _, exponent, mantissa = min(candidates)
    return sign | ((exponent + 1) << 1) | mantissa


def mxfp4_decode(code: int) -> float:
    require(type(code) is int and 0 <= code <= 15, "Invalid MXFP4 code")
    if code == 0: return 0.0
    sign = -1.0 if code & 8 else 1.0
    exponent = ((code >> 1) & 3) - 1
    mantissa = code & 1
    return sign * (2 ** exponent) * (1 + mantissa / 2)


def spiky_ssm(sequence: list[float], *, decay: float, threshold: float, sigma_delta: bool = True) -> dict[str, Any]:
    require(sequence and all(finite(x) for x in sequence) and 0 < decay < 1 and threshold > 0,
            "Invalid SpikySSM parameters")
    state = 0.0; outputs = []; error = 0.0
    for value in sequence:
        state = decay * state + float(value)
        spike = 1.0 if abs(state) >= threshold else 0.0
        if spike: state -= math.copysign(threshold, state)
        if sigma_delta:
            error += float(value) - spike
            state += error * .01
        outputs.append(spike)
    return {"schema": "omega.apex_twin.spiky_ssm.v1", "outputs": outputs,
            "sparsity": 1.0 - sum(outputs) / len(outputs), "energy_proxy": sum(outputs),
            "evidence": "SIMULATED"}


def benchmark(records: list[Mapping[str, Any]], *, solver_version: str, seed: int) -> dict[str, Any]:
    require(records and isinstance(solver_version, str) and solver_version and type(seed) is int,
            "Benchmark requires records, solver version and seed")
    require(all(record.get("evidence") in EVIDENCE for record in records), "Unknown evidence class")
    return {"schema": "omega.apex_twin.benchmark.v1", "solver_version": solver_version,
            "seed": seed, "records": len(records),
            "evidence_classes": sorted({record["evidence"] for record in records}),
            "status": "PASS-SIM" if all(record["evidence"] != "SILICON_MEASURED" for record in records)
            else "PASS-MEASURED"}
