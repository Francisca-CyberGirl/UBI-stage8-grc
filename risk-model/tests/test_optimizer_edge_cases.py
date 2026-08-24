import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from optimizer import Treatment, ValidationError, select_portfolio, validate_treatments  # noqa: E402


class TestDependencyHandling(unittest.TestCase):
    def test_dependency_forces_prerequisite_into_selection(self):
        treatments = [
            Treatment("T-X", cost=1000, mean_reduction=9000, dependencies=("T-Y",)),
            Treatment("T-Y", cost=1000, mean_reduction=100, dependencies=()),
            Treatment("T-Z", cost=1000, mean_reduction=200, dependencies=()),
            Treatment("T-W", cost=1000, mean_reduction=150, dependencies=()),
        ]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["validation"], "valid")
        self.assertIn("T-X", result["selected_treatment_ids"])
        self.assertIn("T-Y", result["selected_treatment_ids"])

    def test_dependency_on_nonexistent_treatment_rejected_at_validation(self):
        treatments = [
            Treatment("T-X", cost=100, mean_reduction=100000, dependencies=("T-MISSING",)),
            Treatment("T-A", cost=100, mean_reduction=10, dependencies=()),
            Treatment("T-B", cost=100, mean_reduction=20, dependencies=()),
            Treatment("T-C", cost=100, mean_reduction=30, dependencies=()),
        ]
        with self.assertRaises(ValidationError):
            validate_treatments(treatments)

    def test_dependency_within_catalog_but_unaffordable_together(self):
        treatments = [
            Treatment("T-X", cost=8000, mean_reduction=50000, dependencies=("T-Y",)),
            Treatment("T-Y", cost=8000, mean_reduction=100, dependencies=()),
            Treatment("T-A", cost=1000, mean_reduction=500, dependencies=()),
            Treatment("T-B", cost=1000, mean_reduction=400, dependencies=()),
            Treatment("T-C", cost=1000, mean_reduction=300, dependencies=()),
        ]
        result = select_portfolio(treatments, budget=10000, required_count=3)
        self.assertEqual(result["validation"], "valid")
        self.assertNotIn("T-X", result["selected_treatment_ids"])
        self.assertEqual(sorted(result["selected_treatment_ids"]), ["T-A", "T-B", "T-C"])

    def test_self_dependency_rejected_at_validation(self):
        treatments = [Treatment("T-X", cost=100, mean_reduction=100, dependencies=("T-X",))]
        with self.assertRaises(ValidationError):
            validate_treatments(treatments)


class TestBudgetBoundaries(unittest.TestCase):
    def test_total_cost_exactly_equal_to_budget_is_valid(self):
        treatments = [Treatment("T-A", 1000, 100), Treatment("T-B", 1000, 100), Treatment("T-C", 1000, 100)]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["validation"], "valid")
        self.assertEqual(result["total_cost"], 3000.0)

    def test_total_cost_one_cent_over_budget_is_infeasible(self):
        treatments = [Treatment("T-A", 1000.01, 100), Treatment("T-B", 1000, 100), Treatment("T-C", 1000, 100)]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["validation"], "infeasible")

    def test_fewer_than_required_count_treatments_is_infeasible(self):
        treatments = [Treatment("T-A", 100, 50), Treatment("T-B", 100, 50)]
        result = select_portfolio(treatments, budget=10000, required_count=3)
        self.assertEqual(result["validation"], "infeasible")

    def test_zero_budget_infeasible_unless_all_free(self):
        treatments = [Treatment("T-A", 0, 10), Treatment("T-B", 0, 20), Treatment("T-C", 0, 30)]
        result = select_portfolio(treatments, budget=0, required_count=3)
        self.assertEqual(result["validation"], "valid")
        self.assertEqual(result["total_cost"], 0.0)


class TestTieBreaking(unittest.TestCase):
    def test_exact_tie_chooses_lexicographically_smaller_id_list(self):
        treatments = [
            Treatment("T-A", 1000, 300.0), Treatment("T-B", 1000, 300.0),
            Treatment("T-C", 1000, 300.0), Treatment("T-D", 1000, 300.0),
        ]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["validation"], "valid")
        self.assertEqual(result["selected_treatment_ids"], ["T-A", "T-B", "T-C"])

    def test_near_tie_within_one_cent_treated_as_tie(self):
        treatments = [
            Treatment("T-A", 1000, 300.0), Treatment("T-B", 1000, 300.0),
            Treatment("T-C", 1000, 300.0), Treatment("T-D", 1000, 299.996),
        ]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["selected_treatment_ids"], ["T-A", "T-B", "T-C"])

    def test_difference_of_one_cent_or_more_is_not_a_tie(self):
        treatments = [
            Treatment("T-A", 1000, 300.0), Treatment("T-B", 1000, 300.0),
            Treatment("T-C", 1000, 300.0), Treatment("T-D", 1000, 300.02),
        ]
        result = select_portfolio(treatments, budget=3000, required_count=3)
        self.assertEqual(result["selected_treatment_ids"], ["T-A", "T-B", "T-D"])


class TestValidationLayer(unittest.TestCase):
    def test_duplicate_treatment_id_rejected(self):
        with self.assertRaises(ValidationError):
            validate_treatments([Treatment("T-A", 100, 50), Treatment("T-A", 200, 60)])

    def test_negative_cost_rejected(self):
        with self.assertRaises(ValidationError):
            validate_treatments([Treatment("T-A", -1, 50)])


if __name__ == "__main__":
    unittest.main()
