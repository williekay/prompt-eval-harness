# Prompt Eval Harness

I built this because "the new prompt feels better" is not a measurement. This
harness runs a set of eval cases against two prompt variants, scores every
output, and reports pass rate, latency, and cost side by side so the better
prompt wins on numbers.

There are no real LLM calls here. The model is a deterministic fake I wrote
(`DeterministicFakeModel`): it answers from a small knowledge table, returns a
bare answer when the prompt asks for just the answer, and a chatty sentence
otherwise. Latency and cost are simulated from token counts at fixed rates.
That makes every run reproducible offline, and it means the numbers below
measure the harness and the prompt wording effect, not any real model.

## Architecture

- `src/prompt_eval_harness/scorers.py`: five scorers, `exact`, `contains`,
  `regex`, `numeric` (first number in the output, within a tolerance), and
  `latency_cost` (right answer AND inside latency/cost budgets).
- `src/prompt_eval_harness/model.py`: the deterministic fake model.
- `src/prompt_eval_harness/harness.py`: `EvalCase`, the variant runner, and
  `compare_variants`, which ranks variants by pass rate then cost.
- `scripts/demo.py`: strict vs loose prompt on 12 cases.

## Quickstart

```bash
python scripts/demo.py
PYTHONPATH=src python -m unittest discover -s tests -v
```

Python 3.11+, standard library only. No dependencies, no API keys, works offline.

## Demo results (measured)

`python scripts/demo.py`, 12 cases, same fake model for both variants:

```
Variant 'strict': 12/12 passed (100.0%), avg simulated latency 46.0 ms, total simulated cost $0.000342
Variant 'loose':   7/12 passed (58.3%),  avg simulated latency 154.0 ms, total simulated cost $0.000750
Winner: 'strict' at 100.0% vs 'loose' at 58.3% (+41.7 points)
```

The loose prompt fails every exact-match case because the fake model wraps the
answer in a sentence, and it fails the latency budget case at 154 ms against a
120 ms cap. Contains, numeric, and regex scorers still pass, which is the
point: scorer choice decides what "better" means.

13 unit tests, all passing.

## Limitations

- The fake model is a stand-in. Real evaluation needs a real provider adapter,
  which I left out on purpose so the repo runs anywhere with no keys.
- Scorers are string and number checks. There is no LLM-as-judge and no
  semantic similarity scoring.
- Simulated latency/cost are formulas, not measurements of a network call.
- Cases are Python objects; there is no dataset file loader yet.

## License

MIT. See [LICENSE](LICENSE).
