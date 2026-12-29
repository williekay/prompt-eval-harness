"""Configuration from environment variables, validated at startup.
No API keys: the model is a deterministic fake by design."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .errors import ConfigError


def _num(env, name, default, cast):
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return cast(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    database_path: str = "prompt-eval.db"
    regression_max_drop: float = 0.0   # allowed pass-rate drop vs baseline
    log_level: str = "WARNING"
    base_latency_ms: float = 40.0
    ms_per_output_token: float = 6.0
    usd_per_1k_tokens: float = 0.002

    def __post_init__(self):
        if not (0.0 <= self.regression_max_drop <= 1.0):
            raise ConfigError("regression_max_drop must be between 0 and 1")
        if self.base_latency_ms < 0 or self.ms_per_output_token < 0:
            raise ConfigError("simulated latency rates cannot be negative")
        if self.usd_per_1k_tokens < 0:
            raise ConfigError("simulated token price cannot be negative")

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(
            database_path=env.get("PEH_DATABASE_PATH", "prompt-eval.db"),
            regression_max_drop=_num(env, "PEH_REGRESSION_MAX_DROP", 0.0, float),
            log_level=env.get("PEH_LOG_LEVEL", "WARNING"),
            base_latency_ms=_num(env, "PEH_BASE_LATENCY_MS", 40.0, float),
            ms_per_output_token=_num(env, "PEH_MS_PER_OUTPUT_TOKEN", 6.0, float),
            usd_per_1k_tokens=_num(env, "PEH_USD_PER_1K_TOKENS", 0.002, float),
        )

    def model(self):
        from .model import DeterministicFakeModel

        return DeterministicFakeModel(
            base_latency_ms=self.base_latency_ms,
            ms_per_output_token=self.ms_per_output_token,
            usd_per_1k_tokens=self.usd_per_1k_tokens)
