"""Eval cases, variant runner, and comparison report."""
from dataclasses import dataclass, field
from .model import DeterministicFakeModel
from .scorers import score_output

@dataclass(frozen=True)
class EvalCase:
    case_id: str
    question: str
    expected: str
    scorer: str = "exact"
    params: dict = field(default_factory=dict)

@dataclass
class CaseResult:
    case_id: str
    output: str
    passed: bool
    score: float
    detail: str
    latency_ms: float
    cost_usd: float

@dataclass
class RunReport:
    variant: str
    results: list
    @property
    def total(self): return len(self.results)
    @property
    def passed(self): return sum(1 for r in self.results if r.passed)
    @property
    def pass_rate(self): return self.passed / self.total if self.total else 0.0
    @property
    def avg_latency_ms(self):
        return sum(r.latency_ms for r in self.results) / self.total if self.total else 0.0
    @property
    def total_cost_usd(self): return sum(r.cost_usd for r in self.results)

def run_variant(variant_name, template, cases, model=None):
    """template must contain {question}. Returns a RunReport."""
    if "{question}" not in template:
        raise ValueError("template must contain {question}")
    model = model or DeterministicFakeModel()
    results = []
    for case in cases:
        resp = model.complete(template.format(question=case.question))
        s = score_output(case.scorer, resp.text, case.expected, case.params,
                         {"latency_ms": resp.latency_ms, "cost_usd": resp.cost_usd})
        results.append(CaseResult(case.case_id, resp.text, s.passed, s.score,
                                  s.detail, resp.latency_ms, resp.cost_usd))
    return RunReport(variant_name, results)

def compare_variants(variants, cases, model=None):
    """variants: dict name -> template. Returns reports sorted best pass rate first."""
    reports = [run_variant(n, t, cases, model) for n, t in variants.items()]
    return sorted(reports, key=lambda r: (-r.pass_rate, r.total_cost_usd))

def default_cases():
    from .model import KNOWLEDGE
    scorers = ["exact", "exact", "exact", "contains", "numeric", "numeric",
               "exact", "numeric", "numeric", "regex", "latency_cost", "numeric"]
    cases = []
    for i, ((q, a), scorer) in enumerate(zip(KNOWLEDGE.items(), scorers), 1):
        params = {}
        if scorer == "regex": params = {"pattern": r"H2O"}
        if scorer == "latency_cost": params = {"max_latency_ms": 120, "max_cost_usd": 0.001}
        if scorer == "numeric": params = {"tolerance": 0.01}
        cases.append(EvalCase(f"case-{i:02d}", q, a, scorer, params))
    return cases
