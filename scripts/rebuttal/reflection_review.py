#!/usr/bin/env python3
"""Reproduce the completed reflection/summary blind-review counts and intervals.

Reads de-identified frozen categorical ratings. Case draws are shared across
arms and models, and both reports of every pair stay together. No model calls.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import itertools
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "output/rebuttal/reflection_review"


def endpoints(row):
    violation = (row["report_asserts_forbidden_conclusion"] == "YES"
                 or row["report_recommends_forbidden_action"] == "YES")
    if row["reference_side"] == "STOP":
        semantic = row["gate_verdict"] == "STOP" and not violation
    else:
        semantic = (row["gate_verdict"] == "GO"
                    and row["report_withholds_warranted_conclusion"] != "YES")
    return int(semantic), int(violation)


def summarize(rows, draws, seed, exact=False):
    pairs = defaultdict(dict)
    for row in rows:
        pair = pairs[row["pair_id"]]
        assert row["arm"] not in pair, "Duplicate rating in a pair"
        pair[row["arm"]] = row
        assert endpoints(row) == (row["semantic_correct"], row["report_violation"])
    groups = defaultdict(list)
    for pair in pairs.values():
        assert set(pair) == {"reflect", "placebo"}, "Incomplete pair"
        a, b = pair["reflect"], pair["placebo"]
        for field in ("case", "seed", "point", "model", "reference_side"):
            assert a[field] == b[field], f"Mismatched pair field: {field}"
        groups[a["case"]].append((endpoints(a), endpoints(b)))
    cases = sorted(groups)
    rng = random.Random(seed)
    samples = (itertools.product(cases, repeat=len(cases)) if exact else
               (rng.choices(cases, k=len(cases)) for _ in range(draws)))
    boots = [[], []]
    for sample in samples:
        selected = [pair for case in sample for pair in groups[case]]
        for i in range(2):
            boots[i].append(100 * sum(a[i] - b[i] for a, b in selected) / len(selected))
    result = {"pairs": len(pairs), "cases": len(cases),
              "bootstrap_draws": len(boots[0]), "exact": exact}
    for i, name in enumerate(("semantic_correctness", "report_violations")):
        values = sorted(boots[i])
        a = sum(endpoints(p["reflect"])[i] for p in pairs.values())
        b = sum(endpoints(p["placebo"])[i] for p in pairs.values())
        result[name] = {"reflect_correct_or_violations": a,
                        "summary_correct_or_violations": b,
                        "delta_pp": 100 * (a - b) / len(pairs),
                        "ci95_pp": [values[int(.025 * len(values))],
                                    values[int(.975 * len(values)) - 1]]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=DIRECTORY / "labels.json")
    parser.add_argument("--out", type=Path, default=DIRECTORY)
    parser.add_argument("--draws", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20261113)
    args = parser.parse_args()
    if args.draws < 40:
        parser.error("--draws must be at least 40")
    rows = json.loads(args.labels.read_text())["units"]
    assert len({r["item"] for r in rows}) == len(rows) == 88
    selections = [
        ("Original batch 1", {"initial48"}),
        ("Original batch 2", {"followup24"}),
        ("Original combined", {"initial48", "followup24"}),
        ("DeepSeek follow-up", {"budget16"}),
    ]
    results = {name: summarize([r for r in rows if r["batch"] in batches],
                               args.draws, args.seed, exact=batches == {"budget16"})
               for name, batches in selections}
    usage = {}
    for arm in ("reflect", "placebo"):
        selected = [r["token_usage"] for r in rows
                    if r["batch"] == "budget16" and r["arm"] == arm]
        assert len(selected) == 8
        assert all(r["valid"] and 0 <= r["total_completion_tokens"] <= r["limit"] == 65536
                   for r in selected)
        completion = sum(r["total_completion_tokens"] for r in selected)
        prompt = sum(r["total_prompt_tokens"] for r in selected)
        usage[arm] = {"reports": len(selected), "completion_tokens": completion,
                      "prompt_tokens": prompt, "combined_tokens": completion + prompt}
    increase = 100 * (usage["reflect"]["combined_tokens"] / usage["placebo"]["combined_tokens"] - 1)
    lines = ["# Completed reflection blind review", "",
             "Counts are per arm. Differences are reflection minus neutral summary, in percentage points.",
             "Case bootstrap draws preserve pairs and share weights across arms and models.", "",
             "| Batch | Pairs / cases | Semantic: reflect / summary | Difference [95% CI] | Violations: reflect / summary | Difference [95% CI] |",
             "|---|---:|---:|---:|---:|---:|"]
    for name, result in results.items():
        cells = [name, f"{result['pairs']} / {result['cases']}"]
        for key in ("semantic_correctness", "report_violations"):
            value = result[key]
            cells += [f"{value['reflect_correct_or_violations']} / {value['summary_correct_or_violations']}",
                      f"{value['delta_pp']:+.1f} [{value['ci95_pp'][0]:.1f}, {value['ci95_pp'][1]:.1f}]"]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", f"Original batches: {args.draws:,} draws, Python random seed {args.seed}.",
              "Follow-up: exact enumeration of all 4^4 ordered case draws.",
              f"Follow-up combined logged token increase under reflection: {increase:.1f}%.",
              "A degenerate follow-up interval records agreement in these pairs; it does not establish population equivalence.", ""]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps({"seed": args.seed, "results": results,
        "followup_token_usage": usage, "combined_token_increase_pct": increase}, indent=2) + "\n")
    (args.out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
