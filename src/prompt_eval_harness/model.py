"""A deterministic fake model. It is NOT a real LLM and makes no network calls.

It answers from a small built-in knowledge table so the harness can be tested
and demoed offline with reproducible numbers. The prompt wording changes the
output style, which is exactly the effect prompt variants are meant to measure:
a strict "answer with just the answer" instruction gets a bare answer, while a
loose prompt gets a chatty sentence that fails exact-match scoring.
"""
from dataclasses import dataclass

KNOWLEDGE = {
    "What is 17 + 25?": "42",
    "What is 9 * 8?": "72",
    "What is the capital of France?": "Paris",
    "What is the capital of Japan?": "Tokyo",
    "How many days are in a leap year?": "366",
    "What is 100 / 4?": "25",
    "What colour do you get mixing blue and yellow paint?": "green",
    "How many sides does a hexagon have?": "6",
    "What is 15% of 200?": "30",
    "What is the chemical symbol for water?": "H2O",
    "How many minutes are in 2.5 hours?": "150",
    "What is 7 squared?": "49",
}

@dataclass(frozen=True)
class ModelResponse:
    text: str
    latency_ms: float
    cost_usd: float
    prompt_tokens: int
    output_tokens: int

class DeterministicFakeModel:
    """Same input, same output, every run. Latency/cost are simulated from
    token counts with fixed rates, labelled as simulated wherever reported."""
    def __init__(self, base_latency_ms=40.0, ms_per_output_token=6.0,
                 usd_per_1k_tokens=0.002):
        self.base_latency_ms = base_latency_ms
        self.ms_per_output_token = ms_per_output_token
        self.usd_per_1k_tokens = usd_per_1k_tokens

    def complete(self, prompt: str) -> ModelResponse:
        question = next((q for q in KNOWLEDGE if q in prompt), None)
        if question is None:
            text = "I do not know."
        elif "just the answer" in prompt.lower():
            text = KNOWLEDGE[question]
        else:
            text = (f"Great question! Based on what I know, the answer to that "
                    f"would be {KNOWLEDGE[question]}, hope that helps you out.")
        p_tok, o_tok = len(prompt.split()), len(text.split())
        return ModelResponse(
            text=text,
            latency_ms=self.base_latency_ms + self.ms_per_output_token * o_tok,
            cost_usd=(p_tok + o_tok) / 1000.0 * self.usd_per_1k_tokens,
            prompt_tokens=p_tok, output_tokens=o_tok)
