import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "control-compiler" / "src"))
from compiler import REQUIRED_REASON_CODES, load_schema, plan, apply_plan, rollback_plan  # noqa: E402

SCHEMA_PATH = Path(__file__).parent.parent / "control-schema" / "controls.yaml"
PORTABLE_HOST = Path(__file__).parent.parent / "control-compiler" / "src" / "portable_host.py"


def _fresh_sandbox(tmp_root: Path) -> Path:
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    subprocess.run(
        [sys.executable, str(PORTABLE_HOST), "build", "--out", str(tmp_root)],
        check=True, capture_output=True,
    )
    return tmp_root


def _run_check(root: Path) -> tuple[int, dict]:
    import json
    result = subprocess.run(
        [sys.executable, str(PORTABLE_HOST), "check", "--root", str(root)],
        capture_output=True, text=True,
    )
    return result.returncode, json.loads(result.stdout)


def _run_verify_rollback(root: Path) -> tuple[int, dict]:
    import json
    result = subprocess.run(
        [sys.executable, str(PORTABLE_HOST), "verify-rollback", "--root", str(root)],
        capture_output=True, text=True,
    )
    return result.returncode, json.loads(result.stdout)


class TestSchemaValidity(unittest.TestCase):
    def test_schema_loads(self):
        self.assertEqual(len(load_schema(SCHEMA_PATH)), 10)

    def test_at_least_eight_controls(self):
        self.assertGreaterEqual(len(load_schema(SCHEMA_PATH)), 8)

    def test_all_seven_reason_codes_covered(self):
        controls = load_schema(SCHEMA_PATH)
        self.assertEqual({c.reason_code for c in controls}, REQUIRED_REASON_CODES)

    def test_no_control_ids_or_findings_reference_candidate_markers(self):
        for c in load_schema(SCHEMA_PATH):
            self.assertNotIn("UBI-", c.id)
            self.assertNotIn("UBI-", c.finding)
            self.assertNotIn("VF-", c.id)

    def test_every_change_key_has_matching_rollback_key(self):
        for c in load_schema(SCHEMA_PATH):
            self.assertEqual({ch["key"] for ch in c.changes}, {rb["key"] for rb in c.rollback})


class TestPlanningAndIdempotence(unittest.TestCase):
    def setUp(self):
        self.root = _fresh_sandbox(Path("/tmp/test-sandbox-planning"))
        self.controls = load_schema(SCHEMA_PATH)

    def test_fresh_sandbox_plans_all_ten_controls(self):
        self.assertEqual(len(plan(self.controls, self.root)), 10)

    def test_second_plan_after_apply_is_empty(self):
        steps = plan(self.controls, self.root)
        apply_plan(self.controls, self.root, steps)
        self.assertEqual(len(plan(self.controls, self.root)), 0)

    def test_apply_makes_real_check_pass(self):
        steps = plan(self.controls, self.root)
        apply_plan(self.controls, self.root, steps)
        returncode, result = _run_check(self.root)
        self.assertEqual(returncode, 0)
        self.assertEqual(result["security_passed"], 10)
        self.assertTrue(result["service_green"])

    def test_baseline_before_apply_fails_check(self):
        returncode, result = _run_check(self.root)
        self.assertEqual(returncode, 1)
        self.assertEqual(result["security_passed"], 0)


class TestRollbackAndReapply(unittest.TestCase):
    def setUp(self):
        self.root = _fresh_sandbox(Path("/tmp/test-sandbox-rollback"))
        self.controls = load_schema(SCHEMA_PATH)

    def test_rollback_restores_byte_exact_baseline(self):
        steps = plan(self.controls, self.root)
        apply_plan(self.controls, self.root, steps)
        rollback_plan(self.controls, self.root, [s.control_id for s in steps])
        returncode, result = _run_verify_rollback(self.root)
        self.assertEqual(returncode, 0)
        self.assertTrue(result["baseline_restored"])
        self.assertEqual(result["mismatches"], [])

    def test_rollback_makes_check_fail_again(self):
        steps = plan(self.controls, self.root)
        apply_plan(self.controls, self.root, steps)
        rollback_plan(self.controls, self.root, [s.control_id for s in steps])
        returncode, result = _run_check(self.root)
        self.assertEqual(returncode, 1)
        self.assertEqual(result["security_passed"], 0)

    def test_reapply_after_rollback_passes_check_again(self):
        first_steps = plan(self.controls, self.root)
        apply_plan(self.controls, self.root, first_steps)
        rollback_plan(self.controls, self.root, [s.control_id for s in first_steps])

        second_steps = plan(self.controls, self.root)
        self.assertEqual(len(second_steps), 10)
        apply_plan(self.controls, self.root, second_steps)
        returncode, result = _run_check(self.root)
        self.assertEqual(returncode, 0)
        self.assertEqual(result["security_passed"], 10)
        self.assertTrue(result["service_green"])


class TestModernTransportServiceConflict(unittest.TestCase):
    def setUp(self):
        self.root = _fresh_sandbox(Path("/tmp/test-sandbox-tls"))
        self.controls = load_schema(SCHEMA_PATH)

    def test_parameterized_fix_satisfies_both_checks(self):
        steps = plan(self.controls, self.root)
        self.assertEqual(len([s for s in steps if s.control_id == "modern-transport-parameterized"]), 1)
        apply_plan(self.controls, self.root, steps)
        _, result = _run_check(self.root)
        self.assertTrue(result["security"]["modern_transport"])
        self.assertTrue(result["service"]["legacy_dependency_preserved"])

    def test_naive_fix_would_have_broken_service_check(self):
        """Proves the trap is real, not just asserted: manually applying
        ONLY min_tls + a dropped legacy_client, without compatibility_proxy,
        breaks legacy_dependency_preserved. The actual compiler never does
        this -- this demonstrates why the parameterization matters."""
        from state import write_kv
        app_conf = self.root / "etc/netforge/app.conf"
        write_kv(app_conf, {"min_tls": "1.2", "legacy_client": "false"})
        _, result = _run_check(self.root)
        self.assertTrue(result["security"]["modern_transport"])
        self.assertFalse(result["service"]["legacy_dependency_preserved"])
        self.assertFalse(result["service_green"])


if __name__ == "__main__":
    unittest.main()
