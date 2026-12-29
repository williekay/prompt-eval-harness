# Architecture

| Layer | Module | Responsibility |
| --- | --- | --- |
| Domain | `harness.py` | Cases, variant runner, comparison, regression gate, report stats |
| Domain | `scorers.py` | Ten deterministic scorers behind one `score_output` entry point |
| Domain | `model.py` | Deterministic fake model; simulated latency/cost from token counts |
| Input | `dataset.py` | JSON/JSONL/CSV case files, validation, export |
| Storage | `storage.py` | SQLite runs + per-case results, paginated listing |
| Service | `service.py` | Run/compare/store, regression gate vs stored baseline, markdown |
| Interface | `cli.py` | Subcommands with CI-friendly exit codes |
| Cross-cutting | `config.py`, `errors.py`, `logging_setup.py` | Env config, typed errors, JSON logs |

## Why a fake model

The harness is the product here, not a model integration. A deterministic
fake makes every run reproducible offline with no keys, so the tests can
assert exact pass rates and the demo numbers mean the same thing on every
machine. The seam for a real provider is the `model` parameter on
`run_variant`/`EvalService`: anything with `complete(prompt)` returning
text, latency, and cost drops in. I did not ship a provider adapter
because I cannot test one honestly without keys and spend.

## Regression gate semantics

`check_regression` compares a candidate against a baseline report. With
the default `max_drop=0`, any case that passed in the baseline and fails
now trips the gate, even if the candidate fixed other cases and the pass
rate held. That is the behaviour I want in CI: a prompt change should not
silently trade one failure for another. A positive `max_drop` relaxes it
to a pure pass-rate budget.
