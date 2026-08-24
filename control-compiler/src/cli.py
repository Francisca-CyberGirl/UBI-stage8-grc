"""
cli.py

Runs the complete required lifecycle once, unattended, against a fresh
sandbox, and writes every evidence artifact the submission root needs:
before/, after/, security-results.json, service-results.xml,
idempotence.json, rollback/.

Usage: python3 cli.py --workdir /tmp/sandbox-run --outroot ../..
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree

from compiler import load_schema, plan, apply_plan, rollback_plan

HERE = Path(__file__).parent
SCHEMA_PATH = HERE.parent.parent / "control-schema" / "controls.yaml"
PORTABLE_HOST = HERE / "portable_host.py"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run_portable_host(*args: str) -> tuple[int, dict]:
    result = subprocess.run(
        [sys.executable, str(PORTABLE_HOST), *args], capture_output=True, text=True,
    )
    return result.returncode, json.loads(result.stdout)


def _service_results_xml(stage: str, check_result: dict, out_path: Path) -> None:
    """JUnit-style XML so any standard test-report reader can parse it, per
    the submission contract's 'emit machine-readable results' requirement."""
    testsuite = Element("testsuite", {
        "name": f"service-acceptance-{stage}",
        "tests": str(len(check_result["service"])),
        "failures": str(sum(1 for v in check_result["service"].values() if not v)),
        "timestamp": _now(),
    })
    for name, passed in check_result["service"].items():
        testcase = SubElement(testsuite, "testcase", {
            "classname": "service", "name": name,
        })
        if not passed:
            failure = SubElement(testcase, "failure", {"message": f"{name} is false"})
            failure.text = f"service.{name} expected true, was false at stage {stage}"
    ElementTree(testsuite).write(out_path, encoding="unicode", xml_declaration=True)


def run_lifecycle(workdir: Path, outroot: Path) -> dict:
    controls = load_schema(SCHEMA_PATH)
    before_dir, after_dir, rollback_dir = outroot / "before", outroot / "after", outroot / "rollback"
    for d in (before_dir, after_dir, rollback_dir):
        d.mkdir(parents=True, exist_ok=True)

    log = {"started_utc": _now(), "stages": []}

    # ---- stage 1: baseline (before) ------------------------------------
    subprocess.run(
        [sys.executable, str(PORTABLE_HOST), "build", "--out", str(workdir)],
        check=True, capture_output=True,
    )
    rc_baseline, baseline_check = _run_portable_host("check", "--root", str(workdir))
    (before_dir / "baseline-check.json").write_text(json.dumps(baseline_check, indent=2))
    for f in (workdir / "baseline-manifest.json",):
        if f.exists():
            (before_dir / f.name).write_text(f.read_text())
    log["stages"].append({"stage": "baseline", "exit_code": rc_baseline, "security_passed": baseline_check["security_passed"]})
    all_security_results = {"stages": {"baseline": baseline_check["security"]}}

    # ---- stage 2: apply --------------------------------------------------
    steps = plan(controls, workdir)
    apply_log = apply_plan(controls, workdir, steps)
    applied_ids = [s.control_id for s in steps]
    rc_apply, apply_check = _run_portable_host("check", "--root", str(workdir))
    log["stages"].append({
        "stage": "apply", "exit_code": rc_apply,
        "security_passed": apply_check["security_passed"],
        "controls_applied": applied_ids,
    })
    all_security_results["stages"]["apply"] = apply_check["security"]
    _service_results_xml("apply", apply_check, outroot / "service-results.xml")

    # ---- stage 3: second-run idempotence ---------------------------------
    second_steps = plan(controls, workdir)
    idempotence = {
        "checked_utc": _now(),
        "second_run_step_count": len(second_steps),
        "zero_change_confirmed": len(second_steps) == 0,
        "second_run_control_ids": [s.control_id for s in second_steps],
    }
    (outroot / "idempotence.json").write_text(json.dumps(idempotence, indent=2))
    log["stages"].append({"stage": "idempotence", "zero_change_confirmed": idempotence["zero_change_confirmed"]})

    # ---- stage 4: rollback ------------------------------------------------
    rollback_log = rollback_plan(controls, workdir, applied_ids)
    rc_rb, rb_verify = _run_portable_host("verify-rollback", "--root", str(workdir))
    rc_rb_check, rb_check = _run_portable_host("check", "--root", str(workdir))
    (rollback_dir / "rollback-log.json").write_text(json.dumps(rollback_log, indent=2))
    (rollback_dir / "verify-rollback.json").write_text(json.dumps(rb_verify, indent=2))
    (rollback_dir / "check-after-rollback.json").write_text(json.dumps(rb_check, indent=2))
    log["stages"].append({
        "stage": "rollback", "baseline_restored": rb_verify["baseline_restored"],
        "mismatches": rb_verify["mismatches"], "security_passed_after_rollback": rb_check["security_passed"],
    })
    all_security_results["stages"]["after_rollback"] = rb_check["security"]

    # ---- stage 5: reapply (final state) ------------------------------------
    reapply_steps = plan(controls, workdir)
    apply_plan(controls, workdir, reapply_steps)
    rc_final, final_check = _run_portable_host("check", "--root", str(workdir))
    (after_dir / "final-check.json").write_text(json.dumps(final_check, indent=2))
    for f in (workdir / "etc",):
        pass  # config snapshot captured via final-check.json's values, not raw file copy, to keep evidence self-contained
    log["stages"].append({
        "stage": "reapply", "exit_code": rc_final,
        "security_passed": final_check["security_passed"],
        "service_green": final_check["service_green"],
        "controls_reapplied": [s.control_id for s in reapply_steps],
    })
    all_security_results["stages"]["reapply"] = final_check["security"]
    _service_results_xml("reapply", final_check, outroot / "service-results.xml")

    all_security_results["summary"] = {
        "baseline_security_passed": baseline_check["security_passed"],
        "final_security_passed": final_check["security_passed"],
        "security_total": final_check["security_total"],
        "deltas_achieved": final_check["security_passed"] - baseline_check["security_passed"],
        "zero_unresolved_service_regressions": (
            baseline_check["service_green"] and apply_check["service_green"]
            and rb_check.get("service_green", True) and final_check["service_green"]
        ),
    }
    (outroot / "security-results.json").write_text(json.dumps(all_security_results, indent=2))

    log["finished_utc"] = _now()
    log["final_state"] = "PASS" if (rc_final == 0 and idempotence["zero_change_confirmed"] and rb_verify["baseline_restored"]) else "FAIL"
    return log


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--outroot", required=True)
    args = parser.parse_args()
    result = run_lifecycle(Path(args.workdir), Path(args.outroot))
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["final_state"] == "PASS" else 1)
