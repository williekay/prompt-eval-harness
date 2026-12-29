"""Prompt evaluation harness. No real LLM calls; see model.py."""
from .harness import EvalCase, RunReport, compare_variants, run_variant
from .model import DeterministicFakeModel, ModelResponse
from .scorers import SCORERS, ScoreResult, score_output
__all__ = ["EvalCase","RunReport","compare_variants","run_variant","DeterministicFakeModel","ModelResponse","SCORERS","ScoreResult","score_output"]
