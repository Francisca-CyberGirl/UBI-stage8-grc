"""
compiler.py

Loads control-schema/controls.yaml and, given a sandbox root's current
state, produces an ORDERED PLAN of eligible controls, applies it, and
produces its exact rollback. Generic interpreter of the schema's shape --
no knowledge of "Stage 8", "GRC-A4", or any candidate marker.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from state import read_values, write_values


class SchemaError(ValueError):
    pass


@dataclass
class Control:
    id: str
    reason_code: str
    finding: str
    target_file: str
    file_format: str
    validation: list[str]
    precondition: list[dict]
    changes: list[dict]
    rollback: list[dict]
    dependencies: list[str] = field(default_factory=list)
    service_risk: str = "none"
    note: str = ""


REQUIRED_REASON_CODES = {
    "authentication", "privilege", "service_exposure", "logging",
    "file_permissions", "kernel_network_policy", "account_lifecycle",
}


def load_schema(path: str | Path) -> list[Control]:
    with open(path) as f:
        data = yaml.safe_load(f)
    controls = []
    seen_ids = set()
    for raw in data["controls"]:
        c = Control(
            id=raw["id"], reason_code=raw["reason_code"], finding=raw["finding"],
            target_file=raw["target_file"], file_format=raw["file_format"],
            validation=raw["validation"], precondition=raw["precondition"],
            changes=raw["changes"], rollback=raw["rollback"],
            dependencies=raw.get("dependencies", []),
            service_risk=raw.get("service_risk", "none"), note=raw.get("note", ""),
        )
        if c.id in seen_ids:
            raise SchemaError(f"duplicate control id: {c.id}")
        seen_ids.add(c.id)
        change_keys = {ch["key"] for ch in c.changes}
        rollback_keys = {rb["key"] for rb in c.rollback}
        if change_keys != rollback_keys:
            raise SchemaError(f"{c.id}: changes keys {change_keys} != rollback keys {rollback_keys}")
        controls.append(c)

    catalog_ids = {c.id for c in controls}
    for c in controls:
        for dep in c.dependencies:
            if dep not in catalog_ids:
                raise SchemaError(f"{c.id}: dependency {dep!r} not found in catalog")
            if dep == c.id:
                raise SchemaError(f"{c.id}: cannot depend on itself")

    missing = REQUIRED_REASON_CODES - {c.reason_code for c in controls}
    if missing:
        raise SchemaError(f"schema does not cover required reason codes: {sorted(missing)}")
    return controls


def _topological_order(controls: list[Control]) -> list[Control]:
    by_id = {c.id: c for c in controls}
    visited, temp, order = set(), set(), []

    def visit(c: Control):
        if c.id in visited:
            return
        if c.id in temp:
            raise SchemaError(f"dependency cycle involving {c.id}")
        temp.add(c.id)
        for dep in c.dependencies:
            visit(by_id[dep])
        temp.discard(c.id)
        visited.add(c.id)
        order.append(c)

    for c in controls:
        visit(c)
    return order


def _precondition_holds(control: Control, root: Path) -> bool:
    current = read_values(root / control.target_file, control.file_format)
    return all(
        str(current.get(cond["key"])) == str(cond["current_equals"])
        for cond in control.precondition
    )


def _already_applied(control: Control, root: Path) -> bool:
    current = read_values(root / control.target_file, control.file_format)
    return all(str(current.get(ch["key"])) == str(ch["set_to"]) for ch in control.changes)


@dataclass
class PlanStep:
    control_id: str
    reason_code: str
    finding: str
    target_file: str
    changes: list[dict]
    dependencies: list[str]
    service_risk: str


def plan(controls: list[Control], root: Path) -> list[PlanStep]:
    """Controls already at their desired state are silently skipped -- this
    IS the idempotence mechanism, not a special case for the second run."""
    ordered = _topological_order(controls)
    steps, planned_ids = [], set()
    for c in ordered:
        if _already_applied(c, root):
            continue
        deps_satisfied = all(
            dep in planned_ids or _already_applied(next(x for x in controls if x.id == dep), root)
            for dep in c.dependencies
        )
        if not deps_satisfied:
            raise SchemaError(f"{c.id}: dependency not satisfied and not yet planned")
        if not _precondition_holds(c, root):
            continue
        steps.append(PlanStep(
            control_id=c.id, reason_code=c.reason_code, finding=c.finding,
            target_file=c.target_file, changes=c.changes,
            dependencies=c.dependencies, service_risk=c.service_risk,
        ))
        planned_ids.add(c.id)
    return steps


def apply_plan(controls: list[Control], root: Path, steps: list[PlanStep]) -> list[dict]:
    by_id = {c.id: c for c in controls}
    log = []
    for step in steps:
        control = by_id[step.control_id]
        path = root / control.target_file
        before = read_values(path, control.file_format)
        updates = {ch["key"]: ch["set_to"] for ch in step.changes}
        write_values(path, control.file_format, updates)
        after = read_values(path, control.file_format)
        log.append({
            "control_id": step.control_id, "target_file": step.target_file,
            "before": {k: before.get(k) for k in updates},
            "after": {k: after.get(k) for k in updates},
        })
    return log


def rollback_plan(controls: list[Control], root: Path, control_ids: list[str]) -> list[dict]:
    """Reverse order of the given control_ids -- undo last-applied first."""
    by_id = {c.id: c for c in controls}
    log = []
    for cid in reversed(control_ids):
        control = by_id[cid]
        path = root / control.target_file
        before = read_values(path, control.file_format)
        updates = {rb["key"]: rb["restore_to"] for rb in control.rollback}
        write_values(path, control.file_format, updates)
        after = read_values(path, control.file_format)
        log.append({
            "control_id": cid, "target_file": control.target_file,
            "before": {k: before.get(k) for k in updates},
            "after": {k: after.get(k) for k in updates},
        })
    return log
