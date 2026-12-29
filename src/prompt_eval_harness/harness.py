"""Eval cases, variant runner, comparison, and regression gate (domain)."""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .errors import ValidationError
from .model import DeterministicFakeModel
from .scorers import SCORERS, score_output


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    question: str
    expected: str
    scorer: str = "exact"
    params: dict = field(default_factory=dict)
    tags: tuple = ()

    def __post_init__(self):
        if not self.case_id or not str(self.case_id).strip():
            raise ValidationError("case_id must be non-empty")
        if not self.question or not str(self.question).strip():
            raise ValidationError(f"case {self.case_id}: question must be non-empty")
        if self.scorer not in SCORERS:
            raise ValidationError(
                f"case {self.case_id}: unknown scorer {self.scorer!r}; "
                f"choose from {sorted(SCORERS)}")

    def to_dict(self):
        return {"case_id": self.case_id, "question": self.question,
                "expected": self.expected, "scorer": self.scorer,
                "params": dict(self.params), "tags": list(self.tags)}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValidationError("each case must be a JSON object")
        missing = {"case_id", "question", "expected"} - set(data)
        if missing:
            raise ValidationError(f"case missing fields: {sorted(missing)}")
        return cls(case_id=str(data["case_id"]), question=str(data["question"]),
                   expected=str(data["expected"]),
                   scorer=str(data.get("scorer", "exact")),
                   params=dict(data.get("params") or {}),
                   tags=tuple(data.get("tags") or ()))


@dataclass
class CaseResult:
    case_id: str
    output: str
    passed: bool
    score: float
    detail: str
    latency_ms: float
    cost_usd: float
    scorer: str = "exact"

    def to_dict(self):
        return {"case_id": self.case_id, "output": self.output,
                "passed": self.passed, "score": self.score,
                "detail": self.detail, "latency_ms": self.latency_ms,
                "cost_usd": self.cost_usd, "scorer": self.scorer}


def _percentile(values, pct):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


@dataclass
class RunReport:
    variant: str
    results: list

    @property
    def total(self):
        return len(self.results)

    @property
    def passed(self):
        return sum(1 for r in self.results if r.passed)

    @property
    def pass_rate(self):
        return self.passed / self.total if self.total else 0.0

    @property
    def mean_score(self):
        return sum(r.score for r in self.results) / self.total if self.total else 0.0

    @property
    def avg_latency_ms(self):
        return sum(r.latency_ms for r in self.results) / self.total if self.total else 0.0

    @property
    def median_latency_ms(self):
        return statistics.median([r.latency_ms for r in self.results]) if self.total else 0.0

    @property
    def p95_latency_ms(self):
        return _percentile([r.latency_ms for r in self.results], 95)

    @property
    def total_cost_usd(self):
        return sum(r.cost_usd for r in self.results)

    def failures(self):
        return [r for r in self.results if not r.passed]

    def by_scorer(self):
        out = {}
        for r in self.results:
            bucket = out.setdefault(r.scorer, {"passed": 0, "total": 0})
            bucket["total"] += 1
            bucket["passed"] += int(r.passed)
        for bucket in out.values():
            bucket["pass_rate"] = round(bucket["passed"] / bucket["total"], 4)
        return dict(sorted(out.items()))

    def summary(self):
        return {
            "variant": self.variant, "passed": self.passed, "total": self.total,
            "pass_rate": round(self.pass_rate, 4),
            "mean_score": round(self.mean_score, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "median_latency_ms": round(self.median_latency_ms, 2),
            "p95_latency_ms": round(self.p95_latency_ms, 2),
            "total_cost_usd": round(self.total_cost_usd, 6),
            "by_scorer": self.by_scorer(),
            "failures": [r.case_id for r in self.failures()],
            "simulated": True,
        }

    def to_dict(self):
        return {"summary": self.summary(),
                "results": [r.to_dict() for r in self.results]}


def filter_cases(cases, scorer=None, tag=None):
    selected = [c for c in cases
                if (scorer is None or c.scorer == scorer)
                and (tag is None or tag in c.tags)]
    if not selected:
        raise ValidationError("no cases match the given filter")
    return selected


def run_variant(variant_name, template, cases, model=None):
    """template must contain {question}. Returns a RunReport."""
    if not variant_name or not str(variant_name).strip():
        raise ValidationError("variant name must be non-empty")
    if "{question}" not in template:
        raise ValidationError("template must contain {question}")
    if not cases:
        raise ValidationError("at least one eval case is required")
    ids = [c.case_id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValidationError("case_id values must be unique")
    model = model or DeterministicFakeModel()
    results = []
    for case in cases:
        resp = model.complete(template.format(question=case.question))
        s = score_output(case.scorer, resp.text, case.expected, case.params,
                         {"latency_ms": resp.latency_ms, "cost_usd": resp.cost_usd})
        results.append(CaseResult(case.case_id, resp.text, s.passed, s.score,
                                  s.detail, resp.latency_ms, resp.cost_usd,
                                  case.scorer))
    return RunReport(variant_name, results)


def compare_variants(variants, cases, model=None):
    """variants: dict name -> template. Returns reports sorted best pass rate
    first, then lowest simulated cost."""
    if len(variants) < 2:
        raise ValidationError("compare_variants needs at least two variants")
    reports = [run_variant(n, t, cases, model) for n, t in variants.items()]
    return sorted(reports, key=lambda r: (-r.pass_rate, r.total_cost_usd))


def check_regression(baseline, candidate, max_drop=0.0):
    """Gate a candidate prompt against a baseline RunReport.

    Returns a dict; `regressed` is True when the pass-rate drop exceeds
    max_drop or a case that passed in the baseline now fails (when
    max_drop is 0). New failures are always named.
    """
    if not (0.0 <= max_drop <= 1.0):
        raise ValidationError("max_drop must be between 0 and 1")
    baseline_pass = {r.case_id for r in baseline.results if r.passed}
    candidate_pass = {r.case_id for r in candidate.results if r.passed}
    new_failures = sorted(baseline_pass - candidate_pass)
    fixed = sorted(candidate_pass - baseline_pass)
    drop = baseline.pass_rate - candidate.pass_rate
    regressed = drop > max_drop or (max_drop == 0 and bool(new_failures))
    return {
        "baseline_variant": baseline.variant,
        "candidate_variant": candidate.variant,
        "baseline_pass_rate": round(baseline.pass_rate, 4),
        "candidate_pass_rate": round(candidate.pass_rate, 4),
        "pass_rate_drop": round(drop, 4),
        "max_drop": max_drop,
        "new_failures": new_failures,
        "fixed": fixed,
        "regressed": regressed,
    }


def default_cases():
    from .model import KNOWLEDGE

    scorers = ["exact", "exact", "exact", "contains", "numeric", "numeric",
               "exact", "numeric", "numeric", "regex", "latency_cost", "numeric"]
    cases = []
    for i, ((q, a), scorer) in enumerate(zip(KNOWLEDGE.items(), scorers), 1):
        params = {}
        if scorer == "regex":
            params = {"pattern": r"H2O"}
        if scorer == "latency_cost":
            params = {"max_latency_ms": 120, "max_cost_usd": 0.001}
        if scorer == "numeric":
            params = {"tolerance": 0.01}
        tag = "arithmetic" if any(ch.isdigit() for ch in q) else "knowledge"
        cases.append(EvalCase(f"case-{i:02d}", q, a, scorer, params, (tag,)))
    return cases
