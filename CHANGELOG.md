# Changelog

## 0.2.0 - 2026-12-29

- Layered architecture: domain harness/scorers, dataset loaders, SQLite run
  repository, service layer, CLI with subcommands.
- Five new scorers (contains_all, not_contains, json_valid, length, token_f1)
  for ten total, with typed parameter validation.
- Dataset files in JSON/JSONL/CSV with validation and export; case tags and
  scorer/tag filtering; per-scorer breakdown, median/p95 simulated latency.
- Stored runs with pagination, markdown reports, and a regression gate that
  names newly failing cases and exits non-zero in the CLI.
- Env config, structured JSON logging, Dockerfile + compose, expanded tests.

## 0.1.0

- Initial version: core implementation, demo, and unit tests.
