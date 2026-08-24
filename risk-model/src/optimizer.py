"""
optimizer.py

Treatment-portfolio selection per risk-model-contract.md:

    "Treatment selection must choose exactly three options whose total cost
    does not exceed the supplied budget and whose dependencies are satisfied.
    Optimize the sum of mean annual residual-loss reduction. If two
    portfolios differ by less than one cent, choose the lexicographically
    smaller ordered treatment-ID list."

This module is deliberately decoupled from the simulation in model.py: it
consumes a plain list of treatment candidates, each already carrying an
`id`, `cost`, `dependencies` (list of treatment IDs that must ALSO be in the
selected set), and `mean_reduction` (a currency amount). Where that
`mean_reduction` comes from -- a public fixture's literal value, or a value
this project computed by diffing two simulation runs -- is out of scope
here, by design, so the optimizer itself is testable against
public-fixtures.json's 8 cases directly, with no simulation involved.

Dependency semantics (not fully exercised by the 8 public fixtures, all of
which use empty dependency lists -- see decision-log.md D-002): if
treatment X is selected and X.dependencies is non-empty, every ID in
X.dependencies must ALSO be present in the selected set. This is the
standard "prerequisite" reading of "whose dependencies are satisfied" -- the
alternative (dependencies meaning mutual exclusivity) was considered and
rejected: mutual exclusivity would need its own field name to avoid
colliding with the ordinary English sense of "depends on".
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from itertools import combinations


class ValidationError(ValueError):
    """Raised when a treatment candidate list fails the contract's validation rules."""


@dataclass(frozen=True)
class Treatment:
    id: str
    cost: float
    mean_reduction: float
    dependencies: tuple[str, ...] = ()


def _round_currency(x: float) -> float:
    """Round-half-even to 2 decimal places, per risk-model-contract.md."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def validate_treatments(treatments: list[Treatment]) -> None:
    seen_ids = set()
    catalog_ids = {t.id for t in treatments}
    for t in treatments:
        if t.id in seen_ids:
            raise ValidationError(f"duplicate treatment id: {t.id}")
        seen_ids.add(t.id)
        if t.cost < 0:
            raise ValidationError(f"{t.id}: cost must be non-negative, got {t.cost}")
        for dep in t.dependencies:
            if dep == t.id:
                raise ValidationError(f"{t.id}: a treatment cannot depend on itself")
            if dep not in catalog_ids:
                raise ValidationError(
                    f"{t.id}: dependency {dep!r} does not exist in the treatment catalog"
                )


def select_portfolio(
    treatments: list[Treatment],
    budget: float,
    required_count: int = 3,
) -> dict:
    """
    Return the best-feasible portfolio of exactly `required_count` treatments.

    "infeasible" (never raised as an exception) is returned when no
    combination of exactly `required_count` treatments satisfies the budget
    and dependency constraints simultaneously.
    """
    validate_treatments(treatments)
    by_id = {t.id: t for t in treatments}

    best: tuple[float, tuple[str, ...]] | None = None
    best_cost = None

    # combinations() over a sorted input yields combos in lexicographically
    # increasing order -- meaning any later combo is always lexicographically
    # larger than any earlier one, so a running "first tie wins" comparison
    # naturally keeps the lexicographically smallest tied combo without
    # needing a separate tie-break pass at the end.
    for combo in combinations(sorted(by_id), required_count):
        combo_set = set(combo)
        deps_ok = all(
            all(dep in combo_set for dep in by_id[tid].dependencies) for tid in combo
        )
        if not deps_ok:
            continue

        total_cost = sum(by_id[tid].cost for tid in combo)
        if total_cost > budget:
            continue

        total_reduction = sum(by_id[tid].mean_reduction for tid in combo)

        if best is None:
            best = (total_reduction, combo)
            best_cost = total_cost
            continue

        if abs(total_reduction - best[0]) < 0.01:
            if combo < best[1]:
                best = (total_reduction, combo)
                best_cost = total_cost
        elif total_reduction > best[0]:
            best = (total_reduction, combo)
            best_cost = total_cost

    if best is None:
        return {
            "selected_treatment_ids": [],
            "total_cost": 0.0,
            "mean_reduction": 0.0,
            "validation": "infeasible",
        }

    reduction, combo = best
    return {
        "selected_treatment_ids": list(combo),
        "total_cost": _round_currency(best_cost),
        "mean_reduction": _round_currency(reduction),
        "validation": "valid",
    }
