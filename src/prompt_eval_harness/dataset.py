"""Dataset file loading: JSON, JSONL, and CSV eval cases.

Format per case: case_id, question, expected, optional scorer, params
(JSON object), tags (list, or semicolon-separated in CSV).
"""
from __future__ import annotations

import csv
import io
import json
import pathlib

from .errors import DatasetError
from .harness import EvalCase


def _validate(cases, source):
    if not cases:
        raise DatasetError(f"{source}: no cases found")
    ids = [c.case_id for c in cases]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise DatasetError(f"{source}: duplicate case_id values: {duplicates}")
    return cases


def parse_dataset_text(text, suffix, source="<text>"):
    suffix = suffix.lower()
    try:
        if suffix == ".json":
            data = json.loads(text)
            rows = data["cases"] if isinstance(data, dict) else data
            if not isinstance(rows, list):
                raise DatasetError(f"{source}: JSON must be a list or {{'cases': [...]}}")
            cases = [EvalCase.from_dict(row) for row in rows]
        elif suffix in (".jsonl", ".ndjson"):
            cases = [EvalCase.from_dict(json.loads(line))
                     for line in text.splitlines() if line.strip()]
        elif suffix == ".csv":
            cases = []
            for row in csv.DictReader(io.StringIO(text)):
                params = json.loads(row["params"]) if row.get("params") else {}
                tags = tuple(t.strip() for t in (row.get("tags") or "").split(";")
                             if t.strip())
                cases.append(EvalCase(
                    case_id=row.get("case_id", ""), question=row.get("question", ""),
                    expected=row.get("expected", ""),
                    scorer=row.get("scorer") or "exact", params=params, tags=tags))
        else:
            raise DatasetError(
                f"{source}: unsupported dataset type {suffix!r}; use .json, .jsonl, or .csv")
    except DatasetError:
        raise
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise DatasetError(f"{source}: {exc}") from exc
    return _validate(cases, source)


def load_dataset(path):
    path = pathlib.Path(path)
    if not path.exists():
        raise DatasetError(f"dataset file not found: {path}")
    return parse_dataset_text(path.read_text(encoding="utf-8"), path.suffix, str(path))


def dump_dataset(cases, path):
    """Write cases as JSON (or JSONL/CSV by suffix). Returns the path."""
    path = pathlib.Path(path)
    if path.suffix == ".jsonl":
        text = "\n".join(json.dumps(c.to_dict()) for c in cases) + "\n"
    elif path.suffix == ".csv":
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf, fieldnames=["case_id", "question", "expected", "scorer",
                             "params", "tags"])
        writer.writeheader()
        for case in cases:
            row = case.to_dict()
            row["params"] = json.dumps(row["params"])
            row["tags"] = ";".join(row["tags"])
            writer.writerow(row)
        text = buf.getvalue()
    elif path.suffix == ".json":
        text = json.dumps({"cases": [c.to_dict() for c in cases]}, indent=2) + "\n"
    else:
        raise DatasetError(f"unsupported dataset type {path.suffix!r}")
    path.write_text(text, encoding="utf-8")
    return str(path)
