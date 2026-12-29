"""Offline demo: strict vs loose prompt on the 12 synthetic default cases,
with per-scorer breakdown, a stored run, and a regression gate check.
Deterministic fake model; latency and cost are simulated.
"""
from .harness import compare_variants, default_cases
from .service import EvalService, render_markdown
from .storage import RunRepository

STRICT = "Answer with just the answer, nothing else. {question}"
LOOSE = "Please answer this question for me: {question}"


def run_demo():
    cases = default_cases()
    variants = {"loose": LOOSE, "strict": STRICT}
    print("Prompt eval harness demo (deterministic fake model, no real LLM calls)")
    print(f"Cases: {len(cases)} (synthetic, written by me)")
    reports = compare_variants(variants, cases)
    for r in reports:
        print(f"\nVariant {r.variant!r}: {r.passed}/{r.total} passed "
              f"({r.pass_rate:.1%}), avg simulated latency {r.avg_latency_ms:.1f} ms, "
              f"p95 simulated latency {r.p95_latency_ms:.1f} ms, "
              f"total simulated cost ${r.total_cost_usd:.6f}")
        print(f"  by scorer: {r.by_scorer()}")
        for res in r.results:
            mark = "PASS" if res.passed else "FAIL"
            print(f"  [{mark}] {res.case_id}: {res.output!r} ({res.detail})")
    best, worst = reports[0], reports[-1]
    print(f"\nWinner: {best.variant!r} at {best.pass_rate:.1%} vs "
          f"{worst.variant!r} at {worst.pass_rate:.1%} "
          f"(+{(best.pass_rate - worst.pass_rate) * 100:.1f} points)")

    service = EvalService(repository=RunRepository(":memory:"))
    service.run_and_store("strict", STRICT, cases)
    _run_id, verdict = service.regression_gate("strict", "loose", LOOSE, cases)
    print(f"regression gate (strict baseline -> loose candidate): "
          f"regressed={verdict['regressed']}, "
          f"new failures={verdict['new_failures']}")
    print("\nMarkdown report (first lines):")
    print("\n".join(render_markdown(reports).splitlines()[:8]))


if __name__ == "__main__":
    run_demo()
