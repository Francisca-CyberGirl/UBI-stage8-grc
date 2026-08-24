import hashlib
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from model import (  # noqa: E402
    RiskRow,
    derive_seed,
    simulate_register,
    simulate_treatment_effect,
)


class TestDeterministicSeeding(unittest.TestCase):
    def test_seed_matches_manual_computation(self):
        marker = "UBI-A8-F096E78918B7"
        project = "GRC-A4"
        digest = hashlib.sha256((marker + ":" + project).encode()).digest()
        expected = int.from_bytes(digest[:8], byteorder="big", signed=False)
        self.assertEqual(derive_seed(marker, project), expected)
        self.assertEqual(expected, 14586470328612950433)

    def test_different_marker_different_seed(self):
        self.assertNotEqual(
            derive_seed("UBI-A8-F096E78918B7", "GRC-A4"),
            derive_seed("UBI-A8-DIFFERENTMARKER", "GRC-A4"),
        )

    def test_different_project_different_seed(self):
        self.assertNotEqual(
            derive_seed("UBI-A8-F096E78918B7", "GRC-A4"),
            derive_seed("UBI-A8-F096E78918B7", "GRC-OTHER"),
        )

    def test_same_marker_same_seed_every_time(self):
        seeds = {derive_seed("UBI-A8-F096E78918B7", "GRC-A4") for _ in range(5)}
        self.assertEqual(len(seeds), 1)

    def test_seed_fits_in_64_bits(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        self.assertGreaterEqual(seed, 0)
        self.assertLess(seed, 2**64)


class TestReproducibility(unittest.TestCase):
    def _row(self, **overrides):
        base = dict(
            risk_id="R-001", asset_id="asset-1",
            freq_min=1.0, freq_mode=2.0, freq_max=5.0,
            loss_min=1000.0, loss_mode=5000.0, loss_max=20000.0,
            control_min=0.2, control_max=0.6, dependency_multiplier=1.0,
        )
        base.update(overrides)
        return RiskRow(**base)

    def test_same_seed_same_register_identical_output(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        rows = [self._row()]
        self.assertEqual(simulate_register(rows, seed), simulate_register(rows, seed))

    def test_input_row_order_does_not_affect_output(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        r1 = self._row(risk_id="R-001", asset_id="a1")
        r2 = self._row(risk_id="R-002", asset_id="a2", freq_min=0.5, freq_mode=1.0, freq_max=2.0)
        self.assertEqual(simulate_register([r1, r2], seed), simulate_register([r2, r1], seed))

    def test_different_seed_different_output(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        rows = [self._row()]
        self.assertNotEqual(simulate_register(rows, seed), simulate_register(rows, seed + 1))


class TestArithmetic(unittest.TestCase):
    def test_degenerate_point_distributions_give_exact_arithmetic(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        row = RiskRow(
            risk_id="R-POINT", asset_id="asset-x",
            freq_min=2.0, freq_mode=2.0, freq_max=2.0,
            loss_min=10000.0, loss_mode=10000.0, loss_max=10000.0,
            control_min=0.3, control_max=0.3, dependency_multiplier=1.5,
        )
        result = simulate_register([row], seed)[0]
        expected_inherent = 2.0 * 10000.0 * 1.5
        expected_residual = expected_inherent * (1 - 0.3)
        for key in ("inherent_mean", "inherent_p50", "inherent_p90"):
            self.assertAlmostEqual(result[key], expected_inherent, places=2)
        for key in ("residual_mean", "residual_p50", "residual_p90"):
            self.assertAlmostEqual(result[key], expected_residual, places=2)

    def test_dependency_multiplier_scales_inherent_linearly(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        row_1x = RiskRow(
            risk_id="R-A", asset_id="a",
            freq_min=1.0, freq_mode=1.0, freq_max=1.0,
            loss_min=1000.0, loss_mode=1000.0, loss_max=1000.0,
            control_min=0.0, control_max=0.0, dependency_multiplier=1.0,
        )
        row_2x = RiskRow(
            risk_id="R-A", asset_id="a",
            freq_min=1.0, freq_mode=1.0, freq_max=1.0,
            loss_min=1000.0, loss_mode=1000.0, loss_max=1000.0,
            control_min=0.0, control_max=0.0, dependency_multiplier=2.0,
        )
        r1 = simulate_register([row_1x], seed)[0]
        r2 = simulate_register([row_2x], seed)[0]
        self.assertAlmostEqual(r2["inherent_mean"], r1["inherent_mean"] * 2, places=2)

    def test_full_control_effectiveness_zeroes_residual(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        row = RiskRow(
            risk_id="R-FULL", asset_id="a",
            freq_min=3.0, freq_mode=3.0, freq_max=3.0,
            loss_min=5000.0, loss_mode=5000.0, loss_max=5000.0,
            control_min=1.0, control_max=1.0, dependency_multiplier=1.0,
        )
        result = simulate_register([row], seed)[0]
        self.assertAlmostEqual(result["residual_mean"], 0.0, places=2)

    def test_rounding_is_half_even_at_two_decimal_places(self):
        from model import _round_currency
        self.assertEqual(_round_currency(1.005), 1.0)
        self.assertEqual(_round_currency(1.015), 1.02)
        self.assertEqual(_round_currency(2.005), 2.0)
        self.assertEqual(_round_currency(2.675), 2.68)


class TestTreatmentEffect(unittest.TestCase):
    def _row(self):
        return RiskRow(
            risk_id="R-T", asset_id="a",
            freq_min=1.0, freq_mode=2.0, freq_max=5.0,
            loss_min=10000.0, loss_mode=50000.0, loss_max=200000.0,
            control_min=0.10, control_max=0.30, dependency_multiplier=1.0,
        )

    def test_treatment_with_better_control_reduces_residual(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        rng = np.random.Generator(np.random.PCG64(seed))
        effect = simulate_treatment_effect(self._row(), rng, 0.85, 0.95)
        self.assertGreater(effect["mean_reduction"], 0)
        self.assertLess(effect["treated_residual_mean"], effect["baseline_residual_mean"])

    def test_treatment_effect_is_deterministic(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        rng1 = np.random.Generator(np.random.PCG64(seed))
        rng2 = np.random.Generator(np.random.PCG64(seed))
        e1 = simulate_treatment_effect(self._row(), rng1, 0.85, 0.95)
        e2 = simulate_treatment_effect(self._row(), rng2, 0.85, 0.95)
        self.assertEqual(e1, e2)

    def test_no_improvement_gives_near_zero_reduction(self):
        seed = derive_seed("UBI-A8-F096E78918B7", "GRC-A4")
        rng = np.random.Generator(np.random.PCG64(seed))
        effect = simulate_treatment_effect(self._row(), rng, 0.10, 0.30)
        self.assertLess(abs(effect["mean_reduction"]), 0.05 * effect["baseline_residual_mean"])


if __name__ == "__main__":
    unittest.main()
