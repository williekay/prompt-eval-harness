"""Scorers: each takes (output, expected, params, metadata) and returns ScoreResult."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class ScoreResult:
    passed: bool
    score: float
    detail: str

def _norm(s): return " ".join(str(s).strip().lower().split())

def exact(output, expected, params=None, metadata=None):
    ok = _norm(output) == _norm(expected)
    return ScoreResult(ok, 1.0 if ok else 0.0, "exact match" if ok else f"got {output!r}, want {expected!r}")

def contains(output, expected, params=None, metadata=None):
    ok = _norm(expected) in _norm(output)
    return ScoreResult(ok, 1.0 if ok else 0.0, "substring present" if ok else f"{expected!r} not in output")

def regex(output, expected, params=None, metadata=None):
    pattern = (params or {}).get("pattern", expected)
    ok = re.search(pattern, output) is not None
    return ScoreResult(ok, 1.0 if ok else 0.0, f"pattern {pattern!r} {'matched' if ok else 'did not match'}")

def numeric(output, expected, params=None, metadata=None):
    tol = float((params or {}).get("tolerance", 0.01))
    m = re.search(r"-?\d+(?:\.\d+)?", output.replace(",", ""))
    if not m:
        return ScoreResult(False, 0.0, "no number in output")
    got, want = float(m.group()), float(expected)
    diff = abs(got - want)
    ok = diff <= tol
    score = 1.0 if ok else max(0.0, 1.0 - diff / (abs(want) or 1.0))
    return ScoreResult(ok, round(score, 4), f"got {got}, want {want} +/- {tol}")

def latency_cost(output, expected, params=None, metadata=None):
    """Pass only if the answer is right AND within latency/cost budgets."""
    params, metadata = params or {}, metadata or {}
    base = contains(output, expected)
    max_ms = float(params.get("max_latency_ms", 1000))
    max_cost = float(params.get("max_cost_usd", 0.01))
    lat, cost = float(metadata.get("latency_ms", 0)), float(metadata.get("cost_usd", 0))
    ok = base.passed and lat <= max_ms and cost <= max_cost
    return ScoreResult(ok, 1.0 if ok else 0.0,
        f"correct={base.passed} latency={lat:.0f}ms<={max_ms:.0f} cost=${cost:.6f}<={max_cost}")

SCORERS = {"exact": exact, "contains": contains, "regex": regex,
           "numeric": numeric, "latency_cost": latency_cost}

def score_output(name, output, expected, params=None, metadata=None):
    if name not in SCORERS:
        raise ValueError(f"unknown scorer {name!r}; choose from {sorted(SCORERS)}")
    return SCORERS[name](output, expected, params, metadata)
