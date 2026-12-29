# CLI and dataset notes

Global flags: `--db PATH`, `--json`. Templates must contain `{question}`.
Variants are passed as `--variant name=template` and can repeat.

| Command | Effect |
| --- | --- |
| `demo` | Strict vs loose on the 12 synthetic default cases |
| `run --variant name=template [--dataset F] [--scorer S] [--tag T] [--markdown]` | Run and store one variant |
| `compare --variant a=... --variant b=...` | Run, store, and rank variants |
| `validate-dataset F` | Parse and validate a .json/.jsonl/.csv case file |
| `export-dataset F` | Write the synthetic default cases to a file |
| `scorers` | List the ten scorer names |
| `runs [--limit --offset --variant]` | Paginated stored runs |
| `show-run ID` | One stored run with per-case results |
| `regression --baseline NAME --candidate name=template [--max-drop D]` | Gate vs latest baseline run; exit 1 if regressed |
| `health` | Status and stored-run counts |

Dataset case fields: `case_id`, `question`, `expected`, optional `scorer`
(default `exact`), `params` (JSON object), `tags` (list; semicolon-separated
in CSV). Duplicate `case_id` values and unknown scorers are rejected at
load time, not mid-run.

Scorers: `exact`, `contains`, `contains_all`, `not_contains`, `regex`,
`numeric`, `latency_cost`, `json_valid`, `length`, `token_f1`. Latency and
cost are simulated by the fake model and labelled simulated in summaries
and reports.
