"""Service layer: run variants, persist them, gate regressions, render
reports. The model is the deterministic fake; latency/cost are simulated
and labelled that way in every summary.
"""
from __future__ import annotations

from .config import Settings
from .harness import check_regression, compare_variants, run_variant
from .logging_setup import get_logger, log_event
from .storage import RunRepository


class EvalService:
    def __init__(self, settings=None, repository=None, model=None):
        self.settings = settings or Settings()
        self.repository = repository or RunRepository(self.settings.database_path)
        self.model = model or self.settings.model()
        self.logger = get_logger(level=self.settings.log_level)

    def run_and_store(self, variant, template, cases):
        report = run_variant(variant, template, cases, self.model)
        run_id = self.repository.save_run(report, template)
        log_event(self.logger, "info", "eval run stored", run_id=run_id,
                  variant=variant, passed=report.passed, total=report.total)
        return run_id, report

    def compare_and_store(self, variants, cases):
        reports = compare_variants(variants, cases, self.model)
        stored = []
        for report in reports:
            run_id = self.repository.save_run(report, variants[report.variant])
            stored.append((run_id, report))
        return stored

    def regression_gate(self, baseline_variant, candidate_variant,
                        candidate_template, cases, max_drop=None):
        """Run the candidate, compare against the latest stored baseline run
        for baseline_variant, store the candidate, return (run_id, verdict).
        """
        from .harness import CaseResult, RunReport

        baseline_data = self.repository.get_run(
            self.repository.latest_run_id(baseline_variant))
        baseline = RunReport(baseline_variant, [
            CaseResult(r["case_id"], r["output"], r["passed"], r["score"],
                       r["detail"], r["latency_ms"], r["cost_usd"], r["scorer"])
            for r in baseline_data["results"]])
        run_id, candidate = self.run_and_store(
            candidate_variant, candidate_template, cases)
        verdict = check_regression(
            baseline, candidate,
            self.settings.regression_max_drop if max_drop is None else max_drop)
        verdict["candidate_run_id"] = run_id
        verdict["baseline_run_id"] = baseline_data["id"]
        return run_id, verdict

    def health(self):
        return {"status": "ok", "model": "deterministic fake (simulated)",
                **self.repository.counts()}


def render_markdown(reports):
    """reports: list of RunReport. Simulated numbers are labelled."""
    lines = ["# Prompt eval report", "",
             "Model: deterministic fake. Latency and cost are simulated.", "",
             "| Variant | Passed | Pass rate | Mean score | Avg latency (sim) | "
             "p95 latency (sim) | Total cost (sim) |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in reports:
        lines.append(
            f"| {r.variant} | {r.passed}/{r.total} | {r.pass_rate:.1%} | "
            f"{r.mean_score:.3f} | {r.avg_latency_ms:.1f} ms | "
            f"{r.p95_latency_ms:.1f} ms | ${r.total_cost_usd:.6f} |")
    for r in reports:
        failures = r.failures()
        lines += ["", f"## {r.variant} failures ({len(failures)})", ""]
        if not failures:
            lines.append("None.")
        for f in failures:
            lines.append(f"- `{f.case_id}` ({f.scorer}): {f.output!r} - {f.detail}")
    return "\n".join(lines) + "\n"
