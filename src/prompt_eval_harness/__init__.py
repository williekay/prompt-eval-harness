"""Prompt evaluation harness. No real LLM calls; see model.py."""
from .config import Settings
from .dataset import dump_dataset, load_dataset
from .errors import DatasetError, EvalError, ValidationError
from .harness import (
    EvalCase, RunReport, check_regression, compare_variants, default_cases,
    run_variant,
)
from .model import DeterministicFakeModel, ModelResponse
from .scorers import SCORERS, ScoreResult, score_output
from .service import EvalService, render_markdown
from .storage import RunRepository

__all__ = [
    "EvalCase", "RunReport", "compare_variants", "run_variant",
    "check_regression", "default_cases", "DeterministicFakeModel",
    "ModelResponse", "SCORERS", "ScoreResult", "score_output",
    "EvalService", "RunRepository", "render_markdown", "load_dataset",
    "dump_dataset", "Settings", "EvalError", "ValidationError", "DatasetError",
]
__version__ = "0.2.0"
