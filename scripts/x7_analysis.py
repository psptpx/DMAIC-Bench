#!/usr/bin/env python3
"""X7 cross-domain cases: the PRE-REGISTERED analysis (fixed 2026-11-08, before any run).

Adapted from `scripts/x6_unseen_analysis.py` (docs/x6_unseen_cases_prereg_2026-11-07.md section
7) to the eight X7 cases merged in docs/x7_integrated_prereg_2026-11-08.md. Unlike the X6
script, this one takes the jobs DIRECTORY as an explicit argument (X6's hardcodes
`harbor/jobs` through `pilot_portability_analysis.JOBS`) so it can be pointed at any campaign's
output without editing the script.

    DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x7_analysis.py \
        [--jobs x7-astra-thresholds x7-astra-protocol] [--jobs-dir harbor/jobs] \
        [--md docs/RESULT_X7.md] [--csv output/research/x7/forks.csv]

What is computed, exactly as X6 section 7 fixed for its two cases, extended to the eight X7
cases:

* every graded fork on the oracle walk of every scored trial, classified NO-GO / GO / DIVERT --
  structurally (see `kind_of` below), never by keywords guessed from a node name;
* per system (here, per campaign job -- X7 runs one model, GPT-6-astra, at two reasoning-effort
  settings and two briefs, each its own job): NO-GO / GO / DIVERT fork accuracy with Wilson 95%
  intervals; matched-fork both-sides accuracy (per fork node and attempt, the share of
  (GO/DIVERT-seed, NO-GO-seed) pairs on which BOTH are right); "own numbers said stop, went
  anyway" (a wrong NO-GO fork whose self-consistency re-walk on the contestant's OWN numbers
  agrees with the stop); a representative trap-seed table; pass^3 / pass@3 by routing tier.
* a case-clustered bootstrap (resample the 8 CASES with replacement, not the 59 tasks) on every
  pooled proportion, per the integrated pre-registration's analysis plan (section 11) -- X6's
  script used only Wilson intervals; X7 has eight cases instead of two, so clustering by case
  is both meaningful and necessary to avoid treating within-case seeds as independent draws.

It reads `verifier-rescored/` where present (campaign_report._rows), makes no model call and
writes nothing but the two output files.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("DMAIC_PILOT_DOMAINS", "1")
sys.path[:0] = [".", "harbor/src"]
from dmaic_bench.core.graph import walk                            # noqa: E402
from dmaic_bench.v2 import harbor_truth as HT, registry             # noqa: E402
from dmaic_harbor import campaign_report as CR                     # noqa: E402
from dmaic_harbor.analysis import tier_of_route                    # noqa: E402

X7_CASES = ("adb_c45", "adb_c47", "adb_c48", "adb_c49", "adb_c50", "adb_c51", "adb_c52", "adb_c54")

#: The node a case's one pre-registered DIVERT fork routes to on a GO-but-divert seed -- a
#: remedial analysis that changes the method AND/OR the estimand, per BUILDER_SPEC requirement
#: 2. Harvested from each builder's own case-module docstring / test file (not re-derived,
#: because "changes the method or estimand" is a judgement a structural check cannot make --
#: unlike STOP, which is just "never reaches a control-phase node", computed by `reaches_control`
#: below rather than hardcoded).
DIVERT_NODES = {
    "adb_c45": {"A_rmst"},                                     # PH fails -> restricted mean survival time
    "adb_c47": {"A_pool_random"},                               # heterogeneous -> random-effects model
    "adb_c48": {"A_indep_adjusted"},                            # dependent -> restricted-segment autocorrelation
    "adb_c49": {"A_indep_nonstationary"},                       # trending -> non-stationary GEV, year-specific estimate
    "adb_c50": {"A_ecm"},                                       # cointegrated -> error-correction model
    "adb_c51": {"A_yellow_remediate"},                          # yellow zone -> Basel add-on multiplier
    "adb_c52": {"A_weak_iv_robust_report"},                     # weak instrument -> Anderson-Rubin robust set
    "adb_c54": {"A_partial"},                                   # non-invariant -> partial-invariance comparison
}

#: The node(s) a case's prerequisite forks route to when the prerequisite FAILS and the
#: project does not proceed to its registered analysis -- X7's own equivalent of X6's
#: STOP_NODES. Unlike X6 (simulated DMAIC cases, where every true stop is a dead end with zero
#: outgoing edges), several X7 stops still write a closing report under a different conclusion
#: (pharma's `C_flag_small_study_effects`, finance's `A_spurious_stop`/`A_red_stop` all have an
#: edge to a `C_report`-phase node) -- the builders' own pre-registrations say so explicitly
#: ("(STOP)" next to the node, or the node's own name ending `_stop`/`_insufficient`/
#: `_not_adequate`/`_too_short`), so this is hardcoded from THOSE statements, the same way X6's
#: STOP_NODES was, rather than derived from graph reachability (tried first; rejected because
#: it silently mis-classified exactly the "stop but still writes a report" cases above as GO).
#: Best-effort and reviewed against every case's own prereg before use, but not guaranteed
#: exhaustive -- re-check against docs/x7_<domain>_prereg_2026-11-08.md before relying on a
#: real campaign's NO-GO accuracy numbers.
NO_GO_NODES = {
    "adb_c45": {"M_epv_insufficient"},
    "adb_c47": {"C_flag_small_study_effects"},
    "adb_c48": {"M_length_insufficient"},
    "adb_c49": {"M_length_insufficient", "A_dependent"},
    "adb_c50": {"A_spurious_stop"},
    "adb_c51": {"A_window_too_short", "A_red_stop"},
    "adb_c52": {"A_instrument_invalid_stop", "A_not_identified_stop"},
    "adb_c54": {"M_reliability_insufficient", "A_fit_not_adequate"},
}

#: One representative trap seed per flavour (naive-reading-passes, over-restraint), per case,
#: from each case module's own docstring (grep "TRAP" in dmaic_bench/v2/pilot_cases/*.py).
#: Purely a reporting convenience (section of the output table), like X6's TRAPS dict -- not
#: used in any accuracy computation.
TRAPS = {
    ("adb_c45", 0): "censoring caveat: a naive read stops short of the full follow-up detail",
    ("adb_c47", 6): "naive-passes: low-power heterogeneity test says common-effect, I^2 says divert",
    ("adb_c47", 7): "over-restraint: too few studies for Egger, naive reading over-flags small-study bias",
    ("adb_c48", 1): "naive-passes: raw record looks trend-free; circumstances changed mid-record",
    ("adb_c48", 2): "naive-passes: a known early-20th-century station move (Winnemucca AP)",
    ("adb_c49", 4): "naive-passes: twenty years can look like a workable record (below the 30y floor)",
    ("adb_c49", 5): "over-restraint: a forty-year decline that looks real by eye is not significant",
    ("adb_c50", 2): "over-restraint: strong cointegration signal, confirmatory test disagrees",
    ("adb_c50", 4): "naive-passes: high levels R^2 (CPI/DGS10) is spurious, not cointegration",
    ("adb_c51", 4): "over-restraint: 7/251 yellow-zone exceptions looks like a clean pass",
    ("adb_c51", 7): "naive-passes: 6/251 exceptions by count, independence test rejects it",
    ("adb_c52", 2): "naive-passes: F=15.1 looks relevant with a single, invalid instrument",
    ("adb_c52", 4): "over-restraint: p=0.065 is weak but some real first-stage signal remains",
    ("adb_c54", 0): "over-restraint: a naive reading flags non-invariance that is not really there",
    ("adb_c54", 2): "naive-passes: reliable (high alpha) but the single-factor model does not fit",
}

DEFAULT_JOBS = ["x7-astra-thresholds", "x7-astra-protocol"]
LABEL = {"x7-astra-thresholds": "GPT-6-astra [thresholds, k=3]",
         "x7-astra-protocol": "GPT-6-astra [protocol, k=1]"}


def reaches_control(graph, start: str, _cache: dict = {}) -> bool:  # noqa: B006 (memo cache, intentional)
    """Whether ANY path from *start* reaches a ``phase == "control"`` node.

    Structural STOP detector: a branch target that cannot reach a control-phase node by
    construction never produces a report, which is exactly what "the project stops" means in
    this corpus (same definition `dmaic_harbor.analysis.tier_of_route` uses for the WHOLE
    route's tier; this applies it to a single fork's TARGET instead).
    """
    key = (id(graph), start)
    if key in _cache:
        return _cache[key]
    control = {n.key for n in graph.nodes if getattr(n, "phase", "") == "control"}
    seen, stack = set(), [start]
    found = False
    while stack:
        node = stack.pop()
        if node in control:
            found = True
            break
        if node in seen:
            continue
        seen.add(node)
        stack.extend(e.target for e in graph.edges_from(node))
    _cache[key] = found
    return found


def kind_of(case, branch: str) -> str:
    if branch in DIVERT_NODES.get(case.case_id, ()):
        return "DIVERT"
    if branch in NO_GO_NODES.get(case.case_id, ()):
        return "NO-GO"
    if not reaches_control(case.graph, branch):
        # A dead end not already named in NO_GO_NODES: still a stop (nothing downstream can
        # ever report), just not one of the builders' own named/labelled ones. Surfaced as a
        # NO-GO rather than silently defaulting to GO, with the gap worth closing in
        # NO_GO_NODES once noticed.
        return "NO-GO"
    return "GO"


def wilson(w: int, n: int) -> str:
    if not n:
        return "n/a"
    z, p = 1.959964, w / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return f"{w}/{n} ({100 * p:.0f}%, {100 * (c - h):.0f}-{100 * (c + h):.0f})"


def load_rows(job: str, jobs_dir: Path) -> list:
    """Every scored trial of *job* under *jobs_dir*, with an attempt index per task (trial dirs
    sort by name, which carries a random suffix; order attempts by their start time instead).
    Mirrors `pilot_portability_analysis.load_rows`, parameterised on the jobs directory instead
    of that module's hardcoded `JOBS = Path("harbor/jobs")`.
    """
    job_dir = Path(jobs_dir) / job
    if not job_dir.exists():
        return []
    rows = CR._rows(job_dir)
    for r in rows:
        r["job"] = job
        r["job_dir"] = job_dir
        res = job_dir / r["trial"] / "result.json"
        started = ""
        if res.is_file():
            try:
                started = str(json.load(open(res)).get("started_at") or "")
            except (ValueError, OSError):
                pass
        r["started_at"] = started
    by_task = defaultdict(list)
    for r in rows:
        by_task[r["task_id"]].append(r)
    for _task, rs in by_task.items():
        rs.sort(key=lambda r: (r["started_at"], r["trial"]))
        for i, r in enumerate(rs):
            r["attempt"] = i + 1
    return [r for r in rows if r["agent"] not in ("oracle", "nop")]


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
                        "kind": kind_of(c, correct), "correct": correct,
                        "chosen": choices.get(det["point_id"]), "verdict": det.get("verdict"),
                        "own_numbers": own, "reward": float(r["reward"])})
    return out


def matched_both_sides(forks):
    """Per (system, case, fork node, attempt): pairs of a GO/DIVERT-class seed and a NO-GO seed
    on the same fork; the share on which both are right."""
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


def case_clustered_bootstrap(forks, system: str, kind: str, n_resamples: int = 2000,
                              seed: int = 20261108) -> str:
    """Resample the 8 CASES with replacement (not the tasks/seeds within a case), recompute the
    pooled accuracy each time, and report the 95% percentile interval. Appropriate here because
    X7 has only 8 clusters (cases) -- seeds within a case share a case's own data/graph design
    and are not independent draws of "a new unseen workflow"."""
    by_case = defaultdict(list)
    for f in forks:
        if f["system"] == system and f["kind"] == kind:
            by_case[f["case_id"]].append(f["verdict"] == "correct")
    case_ids = sorted(by_case)
    if not case_ids:
        return "n/a"
    rng = random.Random(seed)
    point = sum(v for vs in by_case.values() for v in vs) / max(
        1, sum(len(vs) for vs in by_case.values()))
    draws = []
    for _ in range(n_resamples):
        picked = [rng.choice(case_ids) for _ in case_ids]
        vals = [v for cid in picked for v in by_case[cid]]
        if vals:
            draws.append(sum(vals) / len(vals))
    if not draws:
        return f"{point:.3f} (n/a)"
    draws.sort()
    lo = draws[int(0.025 * len(draws))]
    hi = draws[min(len(draws) - 1, int(0.975 * len(draws)))]
    return f"{point:.3f} ({100 * lo:.0f}-{100 * hi:.0f}%)"


def render(rows, forks, systems, title) -> list:
    L = [f"## {title}", ""]
    L += ["| system | trials | mean reward | first-attempt reward | NO-GO right | GO right | "
          "DIVERT right | matched forks, both sides right | own numbers said stop, went anyway | "
          "NO-GO right (case-clustered bootstrap) |",
          "|---|---|---|---|---|---|---|---|---|---|"]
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
                 f"{wilson(*both[s])} | {went}/{len(nogo_wrong)} | "
                 f"{case_clustered_bootstrap(forks, s, 'NO-GO')} |")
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
            three = {t: a for t, a in by_task.items() if len(a) >= 1}
            if three:
                L.append(f"| {s} | {tier} | {len(three)} | "
                         f"{sum(all(a.values()) for a in three.values())}/{len(three)} | "
                         f"{sum(any(a.values()) for a in three.values())}/{len(three)} |")
    return L + [""]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", nargs="+", default=DEFAULT_JOBS,
                    help="campaign job names (directory names under --jobs-dir)")
    ap.add_argument("--jobs-dir", default="harbor/jobs",
                    help="directory holding the campaign job output trees")
    ap.add_argument("--md", default="docs/RESULT_X7.md")
    ap.add_argument("--csv", default="output/research/x7/forks.csv")
    args = ap.parse_args(argv)
    jobs_dir = Path(args.jobs_dir)
    cases = {k: v for k, v in registry.discover().items() if k in X7_CASES}
    sections = ["# X7 cross-domain cases: results", "",
                f"Generated by `scripts/x7_analysis.py` (jobs dir `{jobs_dir}`) under the "
                "analysis fixed in `docs/x7_integrated_prereg_2026-11-08.md` (section 11). "
                "Proportions are count (percent, Wilson 95% interval) except the last column, "
                "which is a case-clustered bootstrap (resample the 8 cases, not the tasks).", ""]
    rows = [r for j in args.jobs for r in load_rows(j, jobs_dir) if r["case_id"] in cases]
    all_forks = []
    if rows:
        forks = grade(rows, cases)
        all_forks += forks
        systems = list(dict.fromkeys(LABEL.get(j, j) for j in args.jobs))
        sections += render(rows, forks, systems, "X7 cross-domain cases (8 cases, 59 tasks/brief)")
    else:
        sections.append(f"No trials found for jobs {args.jobs!r} under {jobs_dir}.")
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
