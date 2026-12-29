import unittest
from prompt_eval_harness.harness import EvalCase, compare_variants, default_cases, run_variant
from prompt_eval_harness.model import DeterministicFakeModel

STRICT = "Answer with just the answer, nothing else. {question}"
LOOSE = "Please answer this question for me: {question}"

class TestHarness(unittest.TestCase):
    def test_fake_model_is_deterministic(self):
        m = DeterministicFakeModel()
        a, b = m.complete(STRICT.format(question="What is 17 + 25?")), m.complete(STRICT.format(question="What is 17 + 25?"))
        self.assertEqual(a, b)
        self.assertEqual(a.text, "42")
    def test_unknown_question(self):
        self.assertEqual(DeterministicFakeModel().complete("What is the meaning of life?").text, "I do not know.")
    def test_strict_beats_loose_on_default_cases(self):
        reports = compare_variants({"loose": LOOSE, "strict": STRICT}, default_cases())
        self.assertEqual(reports[0].variant, "strict")
        self.assertGreater(reports[0].pass_rate, reports[1].pass_rate)
    def test_strict_passes_all_default_cases(self):
        r = run_variant("strict", STRICT, default_cases())
        self.assertEqual(r.passed, r.total)
        self.assertEqual(r.total, 12)
    def test_template_must_contain_question(self):
        with self.assertRaises(ValueError):
            run_variant("bad", "no placeholder", default_cases())
    def test_report_aggregates(self):
        cases = [EvalCase("a", "What is 17 + 25?", "42"), EvalCase("b", "What is 9 * 8?", "71")]
        r = run_variant("strict", STRICT, cases)
        self.assertEqual((r.passed, r.total), (1, 2))
        self.assertAlmostEqual(r.pass_rate, 0.5)
        self.assertGreater(r.total_cost_usd, 0)

if __name__ == "__main__":
    unittest.main()
