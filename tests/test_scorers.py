import unittest
from prompt_eval_harness.scorers import score_output

class TestScorers(unittest.TestCase):
    def test_exact_pass_and_fail(self):
        self.assertTrue(score_output("exact", " Paris ", "paris").passed)
        self.assertFalse(score_output("exact", "The answer is Paris", "Paris").passed)
    def test_contains(self):
        self.assertTrue(score_output("contains", "capital is Paris today", "Paris").passed)
        self.assertFalse(score_output("contains", "capital is Lyon", "Paris").passed)
    def test_regex(self):
        self.assertTrue(score_output("regex", "symbol H2O here", "", {"pattern": r"H2O"}).passed)
        self.assertFalse(score_output("regex", "symbol CO2", "", {"pattern": r"H2O"}).passed)
    def test_numeric_within_tolerance(self):
        self.assertTrue(score_output("numeric", "about 42.005 units", "42", {"tolerance": 0.01}).passed)
    def test_numeric_outside_tolerance_and_missing(self):
        self.assertFalse(score_output("numeric", "41", "42", {"tolerance": 0.01}).passed)
        self.assertFalse(score_output("numeric", "no digits", "42").passed)
    def test_latency_cost_budget(self):
        meta = {"latency_ms": 50, "cost_usd": 0.0001}
        self.assertTrue(score_output("latency_cost", "150", "150",
            {"max_latency_ms": 120, "max_cost_usd": 0.001}, meta).passed)
        slow = {"latency_ms": 500, "cost_usd": 0.0001}
        self.assertFalse(score_output("latency_cost", "150", "150",
            {"max_latency_ms": 120, "max_cost_usd": 0.001}, slow).passed)
    def test_unknown_scorer_raises(self):
        with self.assertRaises(ValueError):
            score_output("vibes", "x", "x")

if __name__ == "__main__":
    unittest.main()
