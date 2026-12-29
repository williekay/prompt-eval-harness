# Prompt Eval Harness

I built this because "the new prompt feels better" is not a measurement.
This harness runs a set of eval cases against prompt variants, scores every
output, and reports pass rate, simulated latency, and simulated cost side
by side so the better prompt wins on numbers. Runs are stored in SQLite,
and a regression gate can fail CI when a candidate prompt breaks a case
the baseline passed.

There are no real LLM calls here. The model is a deterministic fake I
wrote (`DeterministicFakeModel`): it answers from a small knowledge table,
returns a bare answer when the prompt asks for just the answer, and a
chatty sentence otherwise. Latency and cost are simulated from token
counts at fixed rates and labelled simulated wherever they appear. That
makes every run reproducible offline, and it means the numbers below
measure the harness and the prompt-wording effect, not any real model.

Python 3.11+, standard library only. No dependencies, no API keys, works
offline.

## Architecture

```mermaid
flowchart LR
    CLI[cli.py] --> Service[service.py<br/>run / compare / gate]
    Dataset[dataset.py<br/>JSON / JSONL / CSV] --> Service
    Service --> Harness[harness.py<br/>runner + regression]
    Harness --> Model[model.py<br/>deterministic fake]
    Harness --> Scorers[scorers.py<br/>10 scorers]
    Service --> Repo[(storage.py<br/>SQLite runs)]
    Config[config.py<br/>env settings] --> Service
```

Ten scorers: `exact`, `contains`, `contains_all`, `not_contains`,
`regex`, `numeric` (first number, within tolerance), `latency_cost`
(right answer AND inside simulated budgets), `json_valid`, `length`, and
`token_f1`. Cases carry tags and can be filtered by scorer or tag.
Reports include per-scorer breakdowns, mean score, median and p95
simulated latency, and named failures. Detail in
[docs/architecture.md](docs/architecture.md) and
[docs/api.md](docs/api.md).

## Quickstart

```bash
python scripts/demo.py
PYTHONPATH=src python -m prompt_eval_harness compare \
  --variant 'strict=Answer with just the answer, nothing else. {question}' \
  --variant 'loose=Please answer this question for me: {question}'
PYTHONPATH=src python -m prompt_eval_harness export-dataset cases.json
PYTHONPATH=src python -m prompt_eval_harness validate-dataset cases.json
PYTHONPATH=src python -m prompt_eval_harness runs --limit 5
make test
docker compose run --rm prompt-eval-harness   # demo in a container
```

Configuration is environment-only (see `.env.example`): database path,
regression tolerance, log level, and the simulated latency/cost rates.

## CLI usage, real output

The compare command above, against the 12 synthetic default cases:

```json
{"runs": [
  {"run_id": 1, "variant": "strict", "passed": 12, "total": 12,
   "pass_rate": 1.0, "mean_score": 1.0, "avg_latency_ms": 46.0,
   "p95_latency_ms": 46.0, "total_cost_usd": 0.000342, "simulated": true},
  {"run_id": 2, "variant": "loose", "passed": 7, "total": 12,
   "pass_rate": 0.5833, "avg_latency_ms": 154.0,
   "total_cost_usd": 0.00075, "simulated": true}
]}
```

(Trimmed: the real output also carries the per-scorer breakdown and the
failure list.) The regression gate compares a candidate against the latest
stored baseline run and exits 1 when it regresses:

```bash
PYTHONPATH=src python -m prompt_eval_harness regression \
  --baseline strict --candidate 'loose=Please answer this question for me: {question}'
# {"regressed": true, "new_failures": ["case-01", "case-02", "case-03",
#  "case-07", "case-11"], ...}  and exit code 1
```

## Demo results, measured

`python scripts/demo.py`, 12 synthetic cases I wrote, same fake model for
both variants, re-run 2026-12-29:

```
Variant 'strict': 12/12 passed (100.0%), avg simulated latency 46.0 ms, p95 simulated latency 46.0 ms, total simulated cost $0.000342
Variant 'loose': 7/12 passed (58.3%), avg simulated latency 154.0 ms, p95 simulated latency 154.0 ms, total simulated cost $0.000750
Winner: 'strict' at 100.0% vs 'loose' at 58.3% (+41.7 points)
regression gate (strict baseline -> loose candidate): regressed=True, new failures=['case-01', 'case-02', 'case-03', 'case-07', 'case-11']
```

The loose prompt fails every exact-match case because the fake model wraps
the answer in a sentence, and it fails the latency budget case at a
simulated 154 ms against a 120 ms cap. Contains, numeric, and regex
scorers still pass, which is the point: scorer choice decides what
"better" means, and the per-scorer breakdown makes that visible instead of
hiding it inside one pass rate.

## Tests

30 tests, standard library `unittest`, all offline and deterministic:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

They cover the original scorers, the five new ones (including partial
credit and invalid-parameter errors), report statistics, case filtering,
duplicate-ID rejection, the regression gate's new-failure semantics,
JSON/JSONL/CSV dataset round-trips and validation errors, stored-run
pagination/show/delete, markdown reporting, config validation, and CLI
round-trips including the gate's exit code. CI runs them on Python 3.11
and 3.12, runs the demo, and greps for common credential shapes.

## Design decisions and tradeoffs

- **Fake model over a provider adapter.** Reproducibility beats realism
  for testing the harness itself. The `model` parameter is the seam; a
  real adapter needs keys and spend I cannot test honestly here.
- **Deterministic scorers over LLM-as-judge.** String/number checks are
  explainable and free. They cannot judge meaning, and token F1 is a crude
  stand-in that I label as such.
- **Regression gate names cases, not just rates.** With zero tolerance,
  trading one failure for another still trips the gate. That is the CI
  behaviour I want; `--max-drop` relaxes it to a rate budget.
- **SQLite run history.** Prompt work is iterative; comparing against last
  week's run should not depend on scrollback.

## Honest limitations

- The fake model knows 12 answers. Custom dataset questions outside its
  table get "I do not know.", so the harness is only as meaningful as the
  model behind it.
- Simulated latency/cost are formulas from token counts, not measurements
  of a network call, and the simulated prices are invented rates.
- No semantic scoring: a correct paraphrase can fail `exact` and score
  poorly on `token_f1`.
- One run per variant, no repetition or variance statistics, because the
  fake model has no variance to measure.

## Roadmap

- A provider adapter interface with a recorded-fixture implementation, so
  real-model behaviour can be replayed in tests without live calls.
- Case weighting and per-tag pass-rate gates.
- Run-to-run diff view in the markdown report.

## License

MIT. See [LICENSE](LICENSE).

Docker build and run verified Dec 29, 2026: image `williekay/prompt-eval-harness:local` built from this Dockerfile and the container default demo command exited 0.
