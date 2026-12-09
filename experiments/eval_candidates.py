# Step 3 evaluation (Hit@1 / Hit@15, exact vs SimHash). Run from the repo root:
#   python experiments/eval_candidates.py
#   python experiments/eval_candidates.py --eclipse path/to/eclipseTest

from __future__ import annotations

import argparse
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True  # no __pycache__ in evaluation/

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
from evaluate import custom_cases, eclipse_cases  # noqa: E402

import lhdiff.candidates as candidates  # noqa: E402
from lhdiff.preprocess import preprocess_file  # noqa: E402
from lhdiff.unchanged import match_unchanged  # noqa: E402

METHODS = ("exact", "simhash")


@dataclass
class Stats:
    evaluated: int = 0          # leftover lines whose ground truth isn't -1
    hit1: int = 0
    hit15: int = 0
    unreachable: int = 0        # correct line already taken by step 2
    top1_true: list = field(default_factory=list)
    top1_deleted: list = field(default_factory=list)
    seconds: list = field(default_factory=list)
    misses: list = field(default_factory=list)


def prepare(case):
    old = preprocess_file(case.old_file)
    new = preprocess_file(case.new_file)
    step2 = match_unchanged(old, new)
    left = [l for l in step2.left if not l.is_blank]
    right = [l for l in step2.right if not l.is_blank]
    return old, new, left, right


def run_step3(method, old, new, left, right, top_k=None):
    saved = candidates.METHOD, candidates.TOP_K
    candidates.METHOD = method
    if top_k is not None:
        candidates.TOP_K = top_k
    try:
        start = time.perf_counter()
        result = candidates.generate_candidates(old, new, left, right)
        return result, time.perf_counter() - start
    finally:
        candidates.METHOD, candidates.TOP_K = saved


def evaluate(cases, method) -> Stats:
    stats = Stats()
    for case in cases:
        old, new, left, right = prepare(case)
        result, seconds = run_step3(method, old, new, left, right)
        stats.seconds.append(seconds)
        right_nums = {l.number for l in right}
        full = None  # full ranking, only built for misses

        for line in left:
            accepted = case.truth.get(line.number)
            if not accepted:
                continue  # not annotated
            correct = {n for target in accepted for n in target if n != -1}
            cands = result.get(line.number, [])
            if not correct:  # deleted line
                if cands:
                    stats.top1_deleted.append(cands[0].score)
                continue

            stats.evaluated += 1
            if cands:
                stats.top1_true.append(cands[0].score)
            ranked = [c.new for c in cands]
            if ranked and ranked[0] in correct:
                stats.hit1 += 1
            if correct & set(ranked):
                stats.hit15 += 1
                if ranked[0] in correct:
                    continue
            if not correct & right_nums:
                stats.unreachable += 1
                continue
            # miss: find the correct line's real rank
            if full is None:
                full, _ = run_step3(method, old, new, left, right, top_k=len(right))
            order = full[line.number]
            rank, best = next((i, c) for i, c in enumerate(order, 1) if c.new in correct)
            stats.misses.append((case, line, order[0], best, rank, old, new))
    return stats


def pct(part, whole):
    return f"{100 * part / whole:5.1f}%" if whole else "   n/a"


def avg(values):
    return f"{statistics.mean(values):.3f}" if values else "  n/a"


def print_table(title, results):
    print(f"\n{title}")
    header = (f"{'method':8} {'lines':>6} {'Hit@1':>7} {'Hit@15':>7} {'unreach':>8} "
              f"{'top1 true':>10} {'top1 -1 (n)':>13} {'ms/case':>9}")
    print(header)
    print("-" * len(header))
    for method, s in results.items():
        deleted = f"{avg(s.top1_deleted)} ({len(s.top1_deleted)})"
        print(f"{method:8} {s.evaluated:6d} {pct(s.hit1, s.evaluated):>7} {pct(s.hit15, s.evaluated):>7} "
              f"{s.unreachable:8d} {avg(s.top1_true):>10} {deleted:>13} "
              f"{1000 * statistics.mean(s.seconds):9.2f}")


def print_misses(title, misses, n=5):
    worst = sorted(misses, key=lambda m: m[2].score - m[3].score, reverse=True)[:n]
    print(f"\n{title}: {len(misses)} reachable misses at rank 1, worst {len(worst)}:")
    for case, line, top, best, rank, old, new in worst:
        text = {l.number: l.text.strip() for l in new}
        print(f"  [{case.case_id}] old {line.number}: {line.text.strip()!r}")
        print(f"      expected new {best.new} (rank {rank}): {text[best.new]!r}  "
              f"score={best.score:.3f} content={best.content:.3f} context={best.context:.3f}")
        print(f"      top-1    new {top.new}:          {text[top.new]!r}  "
              f"score={top.score:.3f} content={top.content:.3f} context={top.context:.3f}")


def time_largest(cases, repeats=3):
    prepared = [(c, *prepare(c)) for c in cases]
    case, old, new, left, right = max(prepared, key=lambda p: len(p[3]) * len(p[4]))
    print(f"\nLargest Eclipse case: {case.case_id} ({len(old)} -> {len(new)} lines, "
          f"{len(left)} x {len(right)} = {len(left) * len(right)} leftover pairs)")
    for method in METHODS:
        times = [run_step3(method, old, new, left, right)[1] for _ in range(repeats)]
        print(f"  {method:8} best of {repeats}: {min(times):.3f} s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate step 3 (candidate generation) on its own.")
    parser.add_argument("--dataset", type=Path, default=ROOT / "dataset")
    parser.add_argument("--eclipse", type=Path, default=ROOT / "eclipseTest")
    args = parser.parse_args()

    suites = [("Custom dataset", custom_cases(args.dataset))]
    if args.eclipse.is_dir():
        eclipse, _skipped = eclipse_cases(args.eclipse, include_v1=False, include_unchecked=False)
        suites.append(("Eclipse benchmark", eclipse))
    else:
        print(f"(no {args.eclipse.name}/ folder found - Eclipse benchmark skipped)")

    for title, cases in suites:
        results = {m: evaluate(cases, m) for m in METHODS}
        print_table(f"{title}: {len(cases)} cases, step 3 only (TOP_K={candidates.TOP_K})", results)
        for method, s in results.items():
            print_misses(f"{title} / {method}", s.misses)
        if title.startswith("Eclipse"):
            time_largest(cases)
    print("\nlines = leftover old lines with a real ground truth; unreach = correct new line not "
          "among step 2's leftovers;\ntop1 true / top1 -1 = mean top-1 score for real vs. deleted "
          "lines (threshold hint for step 4); ms/case = generate_candidates only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
