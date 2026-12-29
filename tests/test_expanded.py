import json
import os
import tempfile
import unittest

from prompt_eval_harness import (
    EvalCase, EvalService, Settings, check_regression, default_cases,
    load_dataset, run_variant, score_output,
)
from prompt_eval_harness.cli import main as cli_main
from prompt_eval_harness.dataset import dump_dataset, parse_dataset_text
from prompt_eval_harness.demo import LOOSE, STRICT
from prompt_eval_harness.errors import ConfigError, DatasetError, ValidationError
from prompt_eval_harness.harness import filter_cases
from prompt_eval_harness.service import render_markdown
from prompt_eval_harness.storage import RunRepository


class NewScorerTests(unittest.TestCase):
    def test_contains_all_partial_credit(self):
        result = score_output("contains_all", "Paris is in France", "",
                              {"terms": ["Paris", "France", "Spain"]})
        self.assertFalse(result.passed)
        self.assertAlmostEqual(result.score, 2 / 3, places=3)

    def test_not_contains(self):
        self.assertTrue(score_output("not_contains", "42", "sorry").passed)
        self.assertFalse(
            score_output("not_contains", "sorry, 42", "sorry").passed)

    def test_json_valid_with_key_and_equals(self):
        self.assertTrue(score_output(
            "json_valid", '{"answer": 42}', "",
            {"key": "answer", "equals": 42}).passed)
        self.assertFalse(score_output("json_valid", "not json", "").passed)
        self.assertFalse(score_output(
            "json_valid", '{"other": 1}', "", {"key": "answer"}).passed)

    def test_length_budgets(self):
        self.assertTrue(score_output(
            "length", "short", "", {"max_chars": 10, "max_words": 2}).passed)
        self.assertFalse(score_output(
            "length", "a much longer answer", "", {"max_words": 2}).passed)
        with self.assertRaises(ValidationError):
            score_output("length", "x", "", {})

    def test_token_f1(self):
        result = score_output("token_f1", "the capital is Paris",
                              "capital Paris", {"threshold": 0.5})
        self.assertTrue(result.passed)
        self.assertGreater(result.score, 0.5)
        self.assertFalse(score_output(
            "token_f1", "London", "capital Paris", {"threshold": 0.5}).passed)

    def test_invalid_params_raise_typed_errors(self):
        with self.assertRaises(ValidationError):
            score_output("regex", "x", "", {"pattern": "[unclosed"})
        with self.assertRaises(ValidationError):
            score_output("numeric", "42", "not-a-number")
        with self.assertRaises(ValidationError):
            EvalCase("c1", "q?", "a", scorer="vibes")


class HarnessStatsTests(unittest.TestCase):
    def test_summary_breakdown_and_percentiles(self):
        report = run_variant("loose", LOOSE, default_cases())
        summary = report.summary()
        self.assertEqual(summary["passed"], 7)
        self.assertTrue(summary["simulated"])
        self.assertIn("exact", summary["by_scorer"])
        self.assertEqual(len(summary["failures"]), 5)
        self.assertGreaterEqual(report.p95_latency_ms, report.median_latency_ms)

    def test_filter_cases_by_scorer_and_tag(self):
        cases = default_cases()
        self.assertTrue(all(c.scorer == "numeric"
                            for c in filter_cases(cases, scorer="numeric")))
        self.assertTrue(filter_cases(cases, tag="arithmetic"))
        with self.assertRaises(ValidationError):
            filter_cases(cases, tag="nope")

    def test_duplicate_case_ids_rejected(self):
        cases = [EvalCase("a", "What is 17 + 25?", "42"),
                 EvalCase("a", "What is 9 * 8?", "72")]
        with self.assertRaises(ValidationError):
            run_variant("strict", STRICT, cases)

    def test_regression_gate_names_new_failures(self):
        baseline = run_variant("strict", STRICT, default_cases())
        candidate = run_variant("loose", LOOSE, default_cases())
        verdict = check_regression(baseline, candidate)
        self.assertTrue(verdict["regressed"])
        self.assertEqual(len(verdict["new_failures"]), 5)
        same = check_regression(baseline, baseline)
        self.assertFalse(same["regressed"])
        lenient = check_regression(baseline, candidate, max_drop=0.5)
        self.assertFalse(lenient["regressed"])


class DatasetTests(unittest.TestCase):
    def test_json_jsonl_csv_round_trips(self):
        cases = default_cases()
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in (".json", ".jsonl", ".csv"):
                path = os.path.join(tmp, f"cases{suffix}")
                dump_dataset(cases, path)
                loaded = load_dataset(path)
                self.assertEqual([c.case_id for c in loaded],
                                 [c.case_id for c in cases], suffix)
                self.assertEqual(loaded[0].scorer, cases[0].scorer)

    def test_dataset_validation_errors(self):
        with self.assertRaises(DatasetError):
            parse_dataset_text("[]", ".json")
        with self.assertRaises(DatasetError):
            parse_dataset_text('[{"case_id": "a"}]', ".json")
        with self.assertRaises(DatasetError):
            parse_dataset_text("{}", ".yaml")
        duplicate = json.dumps([
            {"case_id": "a", "question": "q", "expected": "x"},
            {"case_id": "a", "question": "q2", "expected": "y"}])
        with self.assertRaises(DatasetError):
            parse_dataset_text(duplicate, ".json")
        with self.assertRaises(DatasetError):
            load_dataset("/nonexistent/cases.json")


class ServiceAndStorageTests(unittest.TestCase):
    def setUp(self):
        self.service = EvalService(repository=RunRepository(":memory:"))
        self.cases = default_cases()

    def test_run_store_list_show_delete(self):
        run_id, report = self.service.run_and_store("strict", STRICT, self.cases)
        self.assertEqual(report.passed, 12)
        page = self.service.repository.list_runs(limit=1)
        self.assertEqual(page["total"], 1)
        stored = self.service.repository.get_run(run_id)
        self.assertEqual(len(stored["results"]), 12)
        self.assertEqual(stored["summary"]["pass_rate"], 1.0)
        self.assertTrue(self.service.repository.delete_run(run_id))
        self.assertEqual(self.service.repository.list_runs()["total"], 0)

    def test_compare_and_regression_gate(self):
        stored = self.service.compare_and_store(
            {"loose": LOOSE, "strict": STRICT}, self.cases)
        self.assertEqual(stored[0][1].variant, "strict")
        _id, verdict = self.service.regression_gate(
            "strict", "loose", LOOSE, self.cases)
        self.assertTrue(verdict["regressed"])
        self.assertEqual(self.service.health()["status"], "ok")

    def test_markdown_report_labels_simulated(self):
        _id, report = self.service.run_and_store("loose", LOOSE, self.cases)
        markdown = render_markdown([report])
        self.assertIn("simulated", markdown)
        self.assertIn("loose failures (5)", markdown)

    def test_config_validation(self):
        settings = Settings.from_env({"PEH_REGRESSION_MAX_DROP": "0.1"})
        self.assertEqual(settings.regression_max_drop, 0.1)
        with self.assertRaises(ConfigError):
            Settings(regression_max_drop=2)
        with self.assertRaises(ConfigError):
            Settings.from_env({"PEH_BASE_LATENCY_MS": "fast"})


class CliTests(unittest.TestCase):
    def test_cli_compare_runs_and_regression(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "eval.db")
            dataset = os.path.join(tmp, "cases.json")
            self.assertEqual(cli_main(["--db", db, "export-dataset", dataset]), 0)
            self.assertEqual(cli_main(["--db", db, "validate-dataset", dataset]), 0)
            self.assertEqual(cli_main([
                "--db", db, "compare",
                "--variant", f"strict={STRICT}",
                "--variant", f"loose={LOOSE}",
                "--dataset", dataset]), 0)
            self.assertEqual(cli_main(["--db", db, "runs", "--limit", "2"]), 0)
            self.assertEqual(cli_main(["--db", db, "show-run", "1"]), 0)
            self.assertEqual(cli_main(["--db", db, "scorers"]), 0)
            self.assertEqual(cli_main(["--db", db, "health"]), 0)
            # Loose candidate against strict baseline must trip the gate.
            self.assertEqual(cli_main([
                "--db", db, "regression", "--baseline", "strict",
                "--candidate", f"loose={LOOSE}"]), 1)


if __name__ == "__main__":
    unittest.main()
