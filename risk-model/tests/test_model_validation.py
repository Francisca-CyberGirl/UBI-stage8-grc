import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from model import RiskRow, ValidationError, validate_risk_rows  # noqa: E402


def _row(**overrides):
    base = dict(
        risk_id="R-001", asset_id="asset-1",
        freq_min=1.0, freq_mode=2.0, freq_max=5.0,
        loss_min=1000.0, loss_mode=5000.0, loss_max=20000.0,
        control_min=0.2, control_max=0.6, dependency_multiplier=1.0,
    )
    base.update(overrides)
    return RiskRow(**base)


class TestValidation(unittest.TestCase):
    def test_valid_row_passes(self):
        validate_risk_rows([_row()])

    def test_duplicate_risk_id_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(risk_id="R-001"), _row(risk_id="R-001")])

    def test_missing_asset_id_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(asset_id="")])

    def test_inverted_frequency_range_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(freq_min=5.0, freq_mode=2.0, freq_max=1.0)])

    def test_inverted_loss_range_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(loss_min=20000.0, loss_mode=5000.0, loss_max=1000.0)])

    def test_control_above_one_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(control_min=0.5, control_max=1.5)])

    def test_control_below_zero_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(control_min=-0.1, control_max=0.5)])

    def test_control_min_greater_than_max_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(control_min=0.7, control_max=0.3)])

    def test_nonpositive_dependency_multiplier_rejected(self):
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(dependency_multiplier=0.0)])
        with self.assertRaises(ValidationError):
            validate_risk_rows([_row(dependency_multiplier=-2.0)])

    def test_boundary_control_zero_and_one_accepted(self):
        validate_risk_rows([_row(control_min=0.0, control_max=1.0)])

    def test_equal_min_mode_max_accepted(self):
        validate_risk_rows([_row(freq_min=2.0, freq_mode=2.0, freq_max=2.0)])


if __name__ == "__main__":
    unittest.main()
