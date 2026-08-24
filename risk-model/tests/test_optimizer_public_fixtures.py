import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from optimizer import Treatment, select_portfolio  # noqa: E402

FIXTURES_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "tests", "public-fixtures.json"
)


class TestOptimizerPublicFixtures(unittest.TestCase):
    def test_all_public_fixtures_match_exactly(self):
        with open(FIXTURES_PATH) as f:
            fixtures = json.load(f)["fixtures"]
        self.assertEqual(len(fixtures), 8)
        for fx in fixtures:
            with self.subTest(case_id=fx["case_id"]):
                treatments = [
                    Treatment(
                        id=t["id"], cost=t["cost"], mean_reduction=t["mean_reduction"],
                        dependencies=tuple(t["dependencies"]),
                    )
                    for t in fx["treatments"]
                ]
                result = select_portfolio(treatments, fx["budget"], fx["required_treatment_count"])
                self.assertEqual(result["validation"], fx["expected"]["validation"])
                self.assertEqual(
                    sorted(result["selected_treatment_ids"]),
                    sorted(fx["expected"]["selected_treatment_ids"]),
                )
                self.assertAlmostEqual(result["total_cost"], fx["expected"]["total_cost"], places=2)
                self.assertAlmostEqual(
                    result["mean_reduction"], fx["expected"]["mean_reduction"], places=2
                )


if __name__ == "__main__":
    unittest.main()
