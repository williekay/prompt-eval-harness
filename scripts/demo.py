"""Offline demo: two prompt variants against the deterministic fake model."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from prompt_eval_harness.demo import run_demo

if __name__ == "__main__":
    run_demo()
