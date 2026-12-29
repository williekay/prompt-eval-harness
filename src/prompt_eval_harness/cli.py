"""CLI: demo, run/compare variants, validate datasets, inspect stored
runs, and gate regressions. Templates must contain {question}.
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import Settings
from .dataset import dump_dataset, load_dataset
from .demo import LOOSE, STRICT, run_demo
from .errors import EvalError, ValidationError
from .harness import default_cases, filter_cases
from .scorers import SCORERS
from .service import EvalService, render_markdown
from .storage import RunRepository


def _cases(args):
    cases = load_dataset(args.dataset) if getattr(args, "dataset", None) \
        else default_cases()
    if getattr(args, "scorer", None) or getattr(args, "tag", None):
        cases = filter_cases(cases, scorer=args.scorer, tag=args.tag)
    return cases


def _variants(pairs):
    variants = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise ValidationError(f"variant must be name=template, got {pair!r}")
        name, template = pair.split("=", 1)
        variants[name.strip()] = template
    return variants


def main(argv=None):
    parser = argparse.ArgumentParser(prog="prompt-eval-harness")
    parser.add_argument("--db", default=None)
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("demo")
    for name in ("run", "compare"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--variant", action="append", required=True,
                         help="name=template with {question}; repeat for compare")
        cmd.add_argument("--dataset", default=None, help=".json/.jsonl/.csv cases")
        cmd.add_argument("--scorer", default=None)
        cmd.add_argument("--tag", default=None)
        cmd.add_argument("--markdown", action="store_true")
    validate = sub.add_parser("validate-dataset")
    validate.add_argument("dataset")
    export = sub.add_parser("export-dataset",
                            help="write the synthetic default cases to a file")
    export.add_argument("path")
    sub.add_parser("scorers")
    runs = sub.add_parser("runs")
    runs.add_argument("--limit", type=int, default=20)
    runs.add_argument("--offset", type=int, default=0)
    runs.add_argument("--variant", default=None)
    show = sub.add_parser("show-run")
    show.add_argument("run_id", type=int)
    gate = sub.add_parser("regression",
                          help="gate a candidate against the latest baseline run")
    gate.add_argument("--baseline", required=True)
    gate.add_argument("--candidate", required=True, help="name=template")
    gate.add_argument("--dataset", default=None)
    gate.add_argument("--max-drop", type=float, default=None)
    sub.add_parser("health")

    args = parser.parse_args(argv)
    if args.command is None or args.command == "demo":
        run_demo()
        return 0
    settings = Settings.from_env()
    if args.db:
        settings = Settings(
            database_path=args.db,
            regression_max_drop=settings.regression_max_drop,
            log_level=settings.log_level,
            base_latency_ms=settings.base_latency_ms,
            ms_per_output_token=settings.ms_per_output_token,
            usd_per_1k_tokens=settings.usd_per_1k_tokens)
    service = EvalService(settings=settings,
                          repository=RunRepository(settings.database_path))
    try:
        if args.command == "scorers":
            print(json.dumps({"scorers": sorted(SCORERS)}, indent=2))
        elif args.command == "validate-dataset":
            cases = load_dataset(args.dataset)
            print(json.dumps({"dataset": args.dataset, "cases": len(cases),
                              "scorers": sorted({c.scorer for c in cases})},
                             indent=2))
        elif args.command == "export-dataset":
            print(json.dumps({"written": dump_dataset(default_cases(), args.path),
                              "cases": len(default_cases())}, indent=2))
        elif args.command in ("run", "compare"):
            variants = _variants(args.variant)
            if args.command == "compare" and len(variants) < 2:
                raise ValidationError("compare needs at least two --variant values")
            cases = _cases(args)
            if len(variants) == 1:
                name, template = next(iter(variants.items()))
                stored = [service.run_and_store(name, template, cases)]
            else:
                stored = service.compare_and_store(variants, cases)
            if args.markdown:
                print(render_markdown([r for _id, r in stored]))
            else:
                print(json.dumps(
                    {"runs": [{"run_id": run_id, **report.summary()}
                              for run_id, report in stored]}, indent=2))
        elif args.command == "runs":
            print(json.dumps(service.repository.list_runs(
                args.limit, args.offset, args.variant), indent=2))
        elif args.command == "show-run":
            print(json.dumps(service.repository.get_run(args.run_id), indent=2))
        elif args.command == "regression":
            candidate = _variants([args.candidate])
            name, template = next(iter(candidate.items()))
            cases = load_dataset(args.dataset) if args.dataset else default_cases()
            _run_id, verdict = service.regression_gate(
                args.baseline, name, template, cases, max_drop=args.max_drop)
            print(json.dumps(verdict, indent=2))
            return 1 if verdict["regressed"] else 0
        elif args.command == "health":
            print(json.dumps(service.health(), indent=2))
    except EvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
