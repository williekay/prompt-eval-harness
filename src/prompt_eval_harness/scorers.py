"""Scorers: each takes (output, expected, params, metadata) and returns a
ScoreResult. All are deterministic string/number checks; there is no
LLM-as-judge and no semantic similarity beyond token F1, on purpose.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .errors import ValidationError


@dataclass(frozen=True)
class ScoreResult:
    passed: bool
    score: float
    detail: str


def _norm(s):
    return " ".join(str(s).strip().lower().split())


def exact(output, expected, params=None, metadata=None):
    ok = _norm(output) == _norm(expected)
    return ScoreResult(ok, 1.0 if ok else 0.0,
                       "exact match" if ok else f"got {output!r}, want {expected!r}")


def contains(output, expected, params=None, metadata=None):
    ok = _norm(expected) in _norm(output)
    return ScoreResult(ok, 1.0 if ok else 0.0,
                       "substring present" if ok else f"{expected!r} not in output")


def contains_all(output, expected, params=None, metadata=None):
    """Every term in params['terms'] (or the comma-split expected) appears."""
    terms = (params or {}).get("terms") or [t.strip() for t in str(expected).split(",")]
    terms = [t for t in terms if t]
    if not terms:
        raise ValidationError("contains_all needs params['terms'] or a comma list")
    missing = [t for t in terms if _norm(t) not in _norm(output)]
    score = (len(terms) - len(missing)) / len(terms)
    return ScoreResult(not missing, round(score, 4),
                       "all terms present" if not missing else f"missing {missing}")


def not_contains(output, expected, params=None, metadata=None):
    """Forbidden term(s) must be absent (e.g. no apology, no placeholder)."""
    terms = (params or {}).get("terms") or [expected]
    found = [t for t in terms if t and _norm(t) in _norm(output)]
    return ScoreResult(not found, 0.0 if found else 1.0,
                       f"forbidden term present: {found}" if found
                       else "no forbidden terms")


def regex(output, expected, params=None, metadata=None):
    pattern = (params or {}).get("pattern", expected)
    try:
        ok = re.search(pattern, output) is not None
    except re.error as exc:
        raise ValidationError(f"invalid regex pattern {pattern!r}: {exc}") from exc
    return ScoreResult(ok, 1.0 if ok else 0.0,
                       f"pattern {pattern!r} {'matched' if ok else 'did not match'}")


def numeric(output, expected, params=None, metadata=None):
    tol = float((params or {}).get("tolerance", 0.01))
    if tol < 0:
        raise ValidationError("tolerance cannot be negative")
    m = re.search(r"-?\d+(?:\.\d+)?", output.replace(",", ""))
    if not m:
        return ScoreResult(False, 0.0, "no number in output")
    try:
        want = float(expected)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"numeric expected must be a number, got {expected!r}") from exc
    got = float(m.group())
    diff = abs(got - want)
    ok = diff <= tol
    score = 1.0 if ok else max(0.0, 1.0 - diff / (abs(want) or 1.0))
    return ScoreResult(ok, round(score, 4), f"got {got}, want {want} +/- {tol}")


def latency_cost(output, expected, params=None, metadata=None):
    """Pass only if the answer is right AND within latency/cost budgets.
    Latency and cost here are simulated by the fake model, labelled as such."""
    params, metadata = params or {}, metadata or {}
    base = contains(output, expected)
    max_ms = float(params.get("max_latency_ms", 1000))
    max_cost = float(params.get("max_cost_usd", 0.01))
    lat = float(metadata.get("latency_ms", 0))
    cost = float(metadata.get("cost_usd", 0))
    ok = base.passed and lat <= max_ms and cost <= max_cost
    return ScoreResult(ok, 1.0 if ok else 0.0,
                       f"correct={base.passed} latency={lat:.0f}ms<={max_ms:.0f} "
                       f"cost=${cost:.6f}<={max_cost}")


def json_valid(output, expected, params=None, metadata=None):
    """Output parses as JSON; optionally params['key'] exists and, when
    params['equals'] is given, equals it. Expected is ignored unless no
    params are given, in which case it is treated as the required key."""
    params = params or {}
    try:
        parsed = json.loads(output)
    except (json.JSONDecodeError, TypeError):
        return ScoreResult(False, 0.0, "output is not valid JSON")
    key = params.get("key", expected if expected else None)
    if key:
        if not isinstance(parsed, dict) or key not in parsed:
            return ScoreResult(False, 0.0, f"JSON has no key {key!r}")
        if "equals" in params and parsed[key] != params["equals"]:
            return ScoreResult(False, 0.0,
                               f"key {key!r} is {parsed[key]!r}, want {params['equals']!r}")
    return ScoreResult(True, 1.0, "valid JSON" + (f" with key {key!r}" if key else ""))


def length(output, expected, params=None, metadata=None):
    """Character/word budget: params max_chars, min_chars, max_words."""
    params = params or {}
    chars, words = len(output), len(output.split())
    problems = []
    if "max_chars" in params and chars > int(params["max_chars"]):
        problems.append(f"{chars} chars > {params['max_chars']}")
    if "min_chars" in params and chars < int(params["min_chars"]):
        problems.append(f"{chars} chars < {params['min_chars']}")
    if "max_words" in params and words > int(params["max_words"]):
        problems.append(f"{words} words > {params['max_words']}")
    if not params:
        raise ValidationError("length scorer needs max_chars, min_chars, or max_words")
    return ScoreResult(not problems, 0.0 if problems else 1.0,
                       "; ".join(problems) if problems
                       else f"{chars} chars, {words} words within budget")


def token_f1(output, expected, params=None, metadata=None):
    """Token-overlap F1 against the expected answer, threshold in params.
    Crude but explainable; it rewards covering the right words."""
    threshold = float((params or {}).get("threshold", 0.8))
    if not (0.0 <= threshold <= 1.0):
        raise ValidationError("threshold must be between 0 and 1")
    got = set(re.findall(r"[a-z0-9]+", output.lower()))
    want = set(re.findall(r"[a-z0-9]+", str(expected).lower()))
    if not want:
        raise ValidationError("token_f1 expected must contain a word")
    if not got:
        return ScoreResult(False, 0.0, "empty output")
    overlap = len(got & want)
    precision = overlap / len(got)
    recall = overlap / len(want)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return ScoreResult(f1 >= threshold, round(f1, 4),
                       f"token F1 {f1:.3f} vs threshold {threshold} "
                       f"(precision {precision:.3f}, recall {recall:.3f})")


SCORERS = {
    "exact": exact,
    "contains": contains,
    "contains_all": contains_all,
    "not_contains": not_contains,
    "regex": regex,
    "numeric": numeric,
    "latency_cost": latency_cost,
    "json_valid": json_valid,
    "length": length,
    "token_f1": token_f1,
}


def score_output(name, output, expected, params=None, metadata=None):
    if name not in SCORERS:
        raise ValidationError(f"unknown scorer {name!r}; choose from {sorted(SCORERS)}")
    return SCORERS[name](output, expected, params, metadata)
