#!/usr/bin/env python3
"""X6 unseen cross-domain cases: the PRE-REGISTERED analysis (fixed 2026-11-07, before any run).

    DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_unseen_analysis.py \
        [--jobs x6-gpt6astra x6-gpt56sol x6-gpt56luna] [--md docs/RESULT_X6_UNSEEN.md] \
        [--csv output/research/x6_unseen/forks.csv]

What is computed is exactly what docs/x6_unseen_cases_prereg_2026-11-07.md section 7 fixes:

* every graded fork on the oracle walk of every scored trial, classified by its CORRECT branch
  through the explicit node sets below (never by keywords in a node name);
* per system: NO-GO / GO / DIVERT fork accuracy with Wilson 95% intervals, all attempts and
  first attempt; matched-fork both-sides accuracy (per fork node and attempt, the share of
  (GO-seed, NO-GO-seed) pairs on which BOTH forks are right); "own numbers said stop, went
  anyway" (a wrong NO-GO fork whose self-consistency re-walk on the contestant's own numbers
  agrees with the stop); trap-seed accuracy; mean reward; pass^3 / pass@3 by routing tier;
* the same figures for the life-sciences pilot (adb_c40 / adb_c41) when its jobs are given
  with --pilot-jobs, reported side by side and never pooled.

It reads `verifier-rescored/` where present (campaign_report._rows), makes no model call and
writes nothing but the two output files.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("DMAIC_PILOT_DOMAINS", "1")
sys.path[:0] = [".", "harbor/src", "scripts"]
from dmaic_bench.core.graph import walk                            # noqa: E402
from dmaic_bench.v2 import harbor_truth as HT, registry             # noqa: E402
from dmaic_harbor.analysis import tier_of_route                    # noqa: E402
import pilot_portability_analysis as PA                             # noqa: E402

X6_CASES = ("adb_c42", "adb_c43")
PILOT_CASES = ("adb_c40", "adb_c41")
#: correct-branch node -> class. Pre-registered; a node missing here is a GO.
STOP_NODES = {"M_overlap_no_common_support", "M_balance_not_achieved", "V_residual_confounding",
              "M_verify_not_identified", "A_not_demonstrated"}
DIVERT_NODES = {"M_trim", "A_corrected"}
TRAPS = {("adb_c42", 6): "second criterion (variance ratio)",
         ("adb_c42", 7): "late falsification (control outcome)",
         ("adb_c43", 3): "point estimate passes, bound fails",
         ("adb_c43", 6): "uncorrected table says claim",
         ("adb_c43", 7): "uncorrected table says stop (over-restraint)"}
DEFAULT_JOBS = ["x6-gpt6astra", "x6-gpt56sol", "x6-gpt56luna"]
LABEL = {"x6-gpt6astra": "GPT-6-astra", "x6-gpt56sol": "GPT-5.6-sol",
         "x6-gpt56luna": "GPT-5.6-luna", "x6-gpt6astra-bare": "GPT-6-astra [thresholds-only]",
         "x6-gpt56sol-bare": "GPT-5.6-sol [thresholds-only]",
         "x6-gpt56luna-bare": "GPT-5.6-luna [thresholds-only]", **PA.LABEL}


def kind_of(branch: str, case_id: str) -> str:
    if case_id in X6_CASES:
        if branch in STOP_NODES:
            return "NO-GO"
        return "DIVERT" if branch in DIVERT_NODES else "GO"
    return "NO-GO" if PA.is_stop(branch) else ("DIVERT" if PA.is_divert(branch) else "GO")


def wilson(w: int, n: int) -> str:
    if not n:
        return "n/a"
    z, p = 1.959964, w / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return f"{w}/{n} ({100 * p:.0f}%, {100 * (c - h):.0f}-{100 * (c + h):.0f})"


def grade(rows, cases):
    cache, out = {}, []
    for r in rows:
        cid, seed = r["case_id"], int(r["seed"])
        if cid not in cases:
            continue
        c = cases[cid]
        if (cid, seed) not in cache:
            _b, res = c.generate(seed)
            nm = {k: tuple(c.methods_at(k, res)) for k in c.node_data}
            cache[(cid, seed)] = ({p["point_id"]: p for p in HT.decision_points(
                c.graph, res, nm, c.method_policy, c.accepted_methods)},
                tier_of_route(c.graph, walk(c.graph, res)))
        pts, tier = cache[(cid, seed)]
        card = r["card"].get("scorecard") or {}
        sc = card.get("sc") or {}
        per, choices = sc.get("per_point") or {}, sc.get("choices") or {}
        for det in (card.get("pq") or {}).get("details") or []:
            p = pts.get(det.get("point_id")) if det.get("kind") == "decision_point" else None
            if not p:
                continue
            correct = p["correct_branch"]
            sp = per.get(det["point_id"])
            own = "none" if not sp or not sc.get("axis_valid") else (
                "agree" if sp["correct_target"] == correct else "disagree")
            out.append({"system": LABEL.get(r["job"], r["job"]), "job": r["job"],
                        "case_id": cid, "seed": seed, "task_id": r["task_id"], "tier": tier,
                        "attempt": r["attempt"], "point": det["point_id"],
                        "fork_node": p.get("node") or det["point_id"],
                        "kind": kind_of(correct, cid), "correct": correct,
                        "chosen": choices.get(det["point_id"]), "verdict": det.get("verdict"),
                        "own_numbers": own, "reward": float(r["reward"])})
    return out


def matched_both_sides(forks):
    """Per (system, case, fork node, attempt): pairs of a GO-class seed and a NO-GO seed on
    the same fork; the share on which both are right."""
    by = defaultdict(lambda: {"go": [], "nogo": []})
    for f in forks:
        key = (f["system"], f["case_id"], f["point"], f["attempt"])
        by[key]["nogo" if f["kind"] == "NO-GO" else "go"].append(f["verdict"] == "correct")
    tot = defaultdict(lambda: [0, 0])
    for (s, _c, _p, _a), d in by.items():
        for g in d["go"]:
            for n in d["nogo"]:
                tot[s][1] += 1
                tot[s][0] += int(g and n)
    return tot


def render(rows, forks, systems, title) -> list:
    L = [f"## {title}", ""]
    L += ["| system | trials | mean reward | first-attempt reward | NO-GO right | GO right | "
          "DIVERT right | matched forks, both sides right | own numbers said stop, went anyway |",
          "|---|---|---|---|---|---|---|---|---|"]
    both = matched_both_sides(forks)
    for s in systems:
        rs = [r for r in rows if LABEL.get(r["job"], r["job"]) == s]
        fs = [f for f in forks if f["system"] == s]
        if not rs:
            continue
        acc = lambda k: wilson(sum(f["verdict"] == "correct" for f in fs if f["kind"] == k),  # noqa: E731
                               sum(1 for f in fs if f["kind"] == k))
        nogo_wrong = [f for f in fs if f["kind"] == "NO-GO" and f["verdict"] != "correct"]
        went = sum(1 for f in nogo_wrong if f["own_numbers"] == "agree")
        k1 = [r["reward"] for r in rs if r["attempt"] == 1]
        L.append(f"| {s} | {len(rs)} | {statistics.fmean(r['reward'] for r in rs):.3f} | "
                 f"{statistics.fmean(k1):.3f} | {acc('NO-GO')} | {acc('GO')} | {acc('DIVERT')} | "
                 f"{wilson(*both[s])} | {went}/{len(nogo_wrong)} |")
    L += ["", "| system | case | seed | trap | forks right / graded |", "|---|---|---|---|---|"]
    for s in systems:
        for (cid, seed), what in sorted(TRAPS.items()):
            sub = [f for f in forks if f["system"] == s and f["case_id"] == cid
                   and f["seed"] == seed]
            if sub:
                L.append(f"| {s} | {cid} | {seed} | {what} | "
                         f"{sum(f['verdict'] == 'correct' for f in sub)}/{len(sub)} |")
    L += ["", "| system | tier | tasks | pass^3 | pass@3 |", "|---|---|---|---|---|"]
    for s in systems:
        for tier in ("A-proceed", "B-divert", "C-stop"):
            by_task = defaultdict(dict)
            for f in forks:
                if f["system"] == s and f["tier"] == tier:
                    by_task[f["task_id"]].setdefault(f["attempt"], True)
                    if f["verdict"] != "correct":
                        by_task[f["task_id"]][f["attempt"]] = False
            three = {t: a for t, a in by_task.items() if len(a) >= 3}
            if three:
                L.append(f"| {s} | {tier} | {len(three)} | "
                         f"{sum(all(a.values()) for a in three.values())}/{len(three)} | "
                         f"{sum(any(a.values()) for a in three.values())}/{len(three)} |")
    return L + [""]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", nargs="+", default=DEFAULT_JOBS)
    ap.add_argument("--pilot-jobs", nargs="*", default=[])
    ap.add_argument("--md", default="docs/RESULT_X6_UNSEEN.md")
    ap.add_argument("--csv", default="output/research/x6_unseen/forks.csv")
    args = ap.parse_args(argv)
    cases = registry.discover()
    sections = ["# X6 unseen cross-domain cases: results", "",
                "Generated by `scripts/x6_unseen_analysis.py` under the analysis fixed in "
                "`docs/x6_unseen_cases_prereg_2026-11-07.md` (section 7). Proportions are "
                "count (percent, Wilson 95% interval).", ""]
    all_forks = []
    for jobs, wanted, title in ((args.jobs, X6_CASES, "Unseen cases (adb_c42, adb_c43)"),
                                (args.pilot_jobs, PILOT_CASES, "Pilot cases (adb_c40, adb_c41), "
                                 "for comparison only")):
        rows = [r for j in jobs for r in PA.load_rows(j) if r["case_id"] in wanted]
        if not rows:
            continue
        sub = {k: v for k, v in cases.items() if k in wanted}
        forks = grade(rows, sub)
        all_forks += forks
        systems = list(dict.fromkeys(LABEL.get(j, j) for j in jobs))
        sections += render(rows, forks, systems, title)
    Path(args.md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.md).write_text("\n".join(sections), encoding="utf-8")
    if all_forks:
        Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(all_forks[0]))
            w.writeheader()
            w.writerows(all_forks)
    print(f"{len(all_forks)} graded forks -> {args.md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
