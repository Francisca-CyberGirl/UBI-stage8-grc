"""
model.py

Quantitative risk simulation per risk-model-contract.md, verbatim:

    Use Python 3.11, NumPy 2.1.x, numpy.random.Generator(PCG64(seed)), and
    exactly 50,000 simulation draws. Derive seed from the first unsigned 64
    bits of SHA-256(evidence_marker + ":GRC-A4") in big-endian order.

    For each risk row and draw:
    1. Sample annual event frequency from triangular(freq_min, freq_mode, freq_max).
    2. Sample loss magnitude from triangular(loss_min, loss_mode, loss_max).
    3. Sample control effectiveness from uniform(control_min, control_max).
    4. Compute inherent = frequency * loss_magnitude * dependency_multiplier.
    5. Compute residual = inherent * (1 - control_effectiveness).

    Aggregate and emit mean, p50, and p90 inherent/residual annual loss.
    Percentiles use NumPy's default linear method. Round only final currency
    outputs to two decimal places using round-half-even. Reject inverted
    ranges, values outside 0 <= control <= 1, nonpositive dependency
    multipliers, duplicate risk IDs, or missing asset IDs.

SEEDING (decision-log.md D-001): the contract derives exactly ONE `seed`
value, tied to the project ID "GRC-A4" -- "Use ...
numpy.random.Generator(PCG64(seed))" describes ONE Generator instance, not
one per risk row. simulate_register therefore creates exactly one Generator
and draws from it continuously across every risk row, in sorted risk_id
order (the natural, reproducible ordering given risk_id must be unique) --
not a fresh Generator re-seeded per row. There is no public fixture that
exercises raw simulation output to check this reading against a known
answer; it is the literal reading of the contract text, so it is what
shipped.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np

N_DRAWS = 50_000


class ValidationError(ValueError):
    """Raised when a risk row fails the contract's validation rules."""


@dataclass(frozen=True)
class RiskRow:
    risk_id: str
    asset_id: str
    freq_min: float
    freq_mode: float
    freq_max: float
    loss_min: float
    loss_mode: float
    loss_max: float
    control_min: float
    control_max: float
    dependency_multiplier: float = 1.0


def derive_seed(evidence_marker: str, project: str = "GRC-A4") -> int:
    """First unsigned 64 bits of SHA-256(evidence_marker + ':' + project),
    big-endian, per risk-model-contract.md."""
    digest = hashlib.sha256((evidence_marker + ":" + project).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


def validate_risk_rows(rows: list[RiskRow]) -> None:
    seen_ids = set()
    for r in rows:
        if r.risk_id in seen_ids:
            raise ValidationError(f"duplicate risk id: {r.risk_id}")
        seen_ids.add(r.risk_id)
        if not r.asset_id:
            raise ValidationError(f"{r.risk_id}: missing asset_id")
        if not (r.freq_min <= r.freq_mode <= r.freq_max):
            raise ValidationError(f"{r.risk_id}: inverted frequency range")
        if not (r.loss_min <= r.loss_mode <= r.loss_max):
            raise ValidationError(f"{r.risk_id}: inverted loss range")
        if not (0.0 <= r.control_min <= r.control_max <= 1.0):
            raise ValidationError(
                f"{r.risk_id}: control effectiveness range must satisfy "
                f"0 <= control_min <= control_max <= 1"
            )
        if r.dependency_multiplier <= 0:
            raise ValidationError(
                f"{r.risk_id}: dependency_multiplier must be positive, "
                f"got {r.dependency_multiplier}"
            )


def _round_currency(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _triangular_or_point(
    rng: "np.random.Generator", low: float, mode: float, high: float, size: int
) -> np.ndarray:
    """numpy.random.Generator.triangular raises ValueError on `left == right`
    (a degenerate point distribution) even though `left == mode < right` and
    `left < mode == right` are both accepted -- confirmed empirically during
    development (see decision-log.md D-003). The contract's own rejection
    rules don't forbid freq_min == freq_max, so a valid row can legitimately
    hit this case. Returns a constant array for it -- the correct limit of a
    triangular distribution as its width shrinks to zero -- rather than
    rejecting an otherwise-valid row the contract doesn't say to reject."""
    if low == high:
        return np.full(size, low, dtype=float)
    return rng.triangular(low, mode, high, size=size)


def simulate_risk(row: RiskRow, rng: "np.random.Generator", n_draws: int = N_DRAWS) -> dict:
    """Run the pinned simulation for one risk row against a shared,
    already-seeded Generator. Draw order matches the contract's numbered
    steps exactly (frequency, then loss, then control) since draws come
    from a continuously advancing shared stream, making order part of the
    specification, not a style choice."""
    frequency = _triangular_or_point(rng, row.freq_min, row.freq_mode, row.freq_max, n_draws)
    loss_magnitude = _triangular_or_point(rng, row.loss_min, row.loss_mode, row.loss_max, n_draws)
    control_effectiveness = rng.uniform(row.control_min, row.control_max, size=n_draws)

    inherent = frequency * loss_magnitude * row.dependency_multiplier
    residual = inherent * (1.0 - control_effectiveness)

    return {
        "risk_id": row.risk_id,
        "asset_id": row.asset_id,
        "inherent_mean": _round_currency(float(np.mean(inherent))),
        "inherent_p50": _round_currency(float(np.percentile(inherent, 50, method="linear"))),
        "inherent_p90": _round_currency(float(np.percentile(inherent, 90, method="linear"))),
        "residual_mean": _round_currency(float(np.mean(residual))),
        "residual_p50": _round_currency(float(np.percentile(residual, 50, method="linear"))),
        "residual_p90": _round_currency(float(np.percentile(residual, 90, method="linear"))),
    }


def simulate_register(rows: list[RiskRow], seed: int, n_draws: int = N_DRAWS) -> list[dict]:
    """Simulate every row in a validated risk register using ONE Generator
    (see module docstring for why), drawing continuously across rows in
    sorted risk_id order."""
    validate_risk_rows(rows)
    rng = np.random.Generator(np.random.PCG64(seed))
    results = []
    for row in sorted(rows, key=lambda r: r.risk_id):
        results.append(simulate_risk(row, rng, n_draws))
    return results


def simulate_treatment_effect(
    row: RiskRow,
    rng: "np.random.Generator",
    treated_control_min: float,
    treated_control_max: float,
    n_draws: int = N_DRAWS,
) -> dict:
    """Estimate the residual-loss reduction a treatment achieves for one
    risk, using PAIRED (common random numbers) draws: frequency and loss are
    drawn ONCE and reused for both the baseline and treated control-
    effectiveness scenarios, since frequency/loss are threat-environment
    properties a control doesn't change -- only control effectiveness
    differs between the two scenarios. This is the standard variance-
    reduction technique for Monte Carlo treatment-effect comparisons, not a
    deviation from the contract's per-draw formula (each scenario still
    computes inherent/residual exactly per steps 1-5)."""
    frequency = _triangular_or_point(rng, row.freq_min, row.freq_mode, row.freq_max, n_draws)
    loss_magnitude = _triangular_or_point(rng, row.loss_min, row.loss_mode, row.loss_max, n_draws)
    baseline_control = rng.uniform(row.control_min, row.control_max, size=n_draws)
    treated_control = rng.uniform(treated_control_min, treated_control_max, size=n_draws)

    inherent = frequency * loss_magnitude * row.dependency_multiplier
    baseline_residual = inherent * (1.0 - baseline_control)
    treated_residual = inherent * (1.0 - treated_control)
    reduction = baseline_residual - treated_residual

    return {
        "risk_id": row.risk_id,
        "baseline_residual_mean": _round_currency(float(np.mean(baseline_residual))),
        "treated_residual_mean": _round_currency(float(np.mean(treated_residual))),
        "mean_reduction": _round_currency(float(np.mean(reduction))),
    }
