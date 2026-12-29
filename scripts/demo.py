"""Offline demo: two prompt variants against the deterministic fake model."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from prompt_eval_harness.harness import compare_variants, default_cases

def main():
    cases = default_cases()
    variants = {
        "loose": "Please answer this question for me: {question}",
        "strict": "Answer with just the answer, nothing else. {question}",
    }
    print("Prompt eval harness demo (deterministic fake model, no real LLM calls)")
    print(f"Cases: {len(cases)}")
    reports = compare_variants(variants, cases)
    for r in reports:
        print(f"\nVariant {r.variant!r}: {r.passed}/{r.total} passed "
              f"({r.pass_rate:.1%}), avg simulated latency {r.avg_latency_ms:.1f} ms, "
              f"total simulated cost ${r.total_cost_usd:.6f}")
        for res in r.results:
            mark = "PASS" if res.passed else "FAIL"
            print(f"  [{mark}] {res.case_id}: {res.output!r} ({res.detail})")
    best, worst = reports[0], reports[-1]
    print(f"\nWinner: {best.variant!r} at {best.pass_rate:.1%} vs "
          f"{worst.variant!r} at {worst.pass_rate:.1%} "
          f"(+{(best.pass_rate - worst.pass_rate) * 100:.1f} points)")

if __name__ == "__main__":
    main()
