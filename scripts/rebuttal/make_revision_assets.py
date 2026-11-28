#!/usr/bin/env python3
"""Generate the ICLR 2027 discussion-period revision assets (Phase 1 of the revision plan in
``paper/iclr_rev_2026-11/REVISION_SPEC.md``).

Writes, into ``paper/iclr_rev_2026-11/``:
  rebuttal_numbers.tex    -- \\newcommand macros (\\rb... prefix) for every new rebuttal number
  tab_controls_ext.tex    -- the new control arms (conditional/supplied/guardtool/reflect/
                             placebo/temperature/effort/drift), both models
  tab_rule_probe.tex       tab_rule_baseline.tex    tab_trace_audit.tex
  tab_conflict_coding.tex  tab_guard_taxonomy.tex    tab_x6x7.tex
  tab_x7_cases.tex         tab_abstention_compare.tex tab_criteria.tex

Every number is recomputed from the underlying evidence (job directories, trajectory logs,
steward audit logs, the rebuttal analysis scripts under ``scripts/rebuttal/`` and
``paper/review_iclr2027_official/evidence_2026-11-07/offline/``, and the human-coding answer
keys/returned sheets) wherever that is feasible without calling a model API. Where a number
exists only as prose in an evidence markdown file (manual spot checks, qualitative guard
classification, provenance text, literature-comparison quotes), it is transcribed from that
file and the source is named in a comment next to it; see the final report for the full list.

Rerun:
    PYTHONPATH=.:harbor/src python3 scripts/rebuttal/make_revision_assets.py

No model API is called. No remote host is touched. Everything here reads already-completed
job directories and already-written evidence files under this repository (and, for the X7
cross-domain cases, the sibling ``x7-build`` repository named in the revision spec).
"""
from __future__ import annotations

import csv
import json
import os
import random
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PAPER = REPO / "paper" / "iclr_rev_2026-11"
RO = REPO / "paper" / "review_iclr2027_official"
DOCS = REPO / "docs"
X7_REPO = Path(os.environ.get("DMAIC_X7_REPO", str(REPO)))
PY = sys.executable
OUT = REPO / "output" / "rebuttal" / "revision_assets"
OUT.mkdir(parents=True, exist_ok=True)

MACROS: dict[str, str] = {}      # name -> value, in insertion order
MACRO_SRC: dict[str, str] = {}   # name -> one-line source note (for the report, not the .tex)
DISCREPANCIES: list[str] = []
NOT_COMPUTED: list[str] = []


def M(name: str, value, src: str = ""):
    """Register a \\rb<name> macro. Value is stringified as-is (so pass '+5.3', '26', ...)."""
    value = str(value)
    if name in MACROS and MACROS[name] != value:
        DISCREPANCIES.append(f"macro \\rb{name} redefined: {MACROS[name]!r} -> {value!r} ({src})")
    MACROS[name] = value
    if src:
        MACRO_SRC[name] = src
    return value


def pct(num, den, dp=0):
    if den == 0:
        return "n/a"
    v = 100.0 * num / den
    return f"{v:.{dp}f}" if dp else f"{round(v):d}"


def frac(num, den):
    return f"{num}/{den}"


def run(args, cwd=None, env=None, timeout=600):
    """Run a subprocess and return (stdout, returncode). Raises on launcher error, not on
    non-zero exit (callers check returncode themselves where a non-zero exit is expected)."""
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run([str(a) for a in args], cwd=str(cwd) if cwd else None, env=e,
                       capture_output=True, text=True, timeout=timeout)
    return p.stdout, p.stderr, p.returncode


# ----------------------------------------------------------------------------------------------
# Section 1: control arms (conditional / supplied / guardtool / reflect / placebo / temperature /
# effort / same-period plain reruns), recomputed from harbor/jobs/ctl-{astra,dsv4}-* via
# scripts/control_replicated.py's own functions (same code path as scripts/rebuttal/ctl_compare.py).
# ----------------------------------------------------------------------------------------------

def _load_cr():
    """Exec the analysis half of scripts/control_replicated.py (up to 'res = {}') so we reuse
    its exact analyse/rates/both_sides/boot_delta/disagreement functions instead of
    reimplementing the matching and bootstrap logic."""
    lines = (REPO / "scripts" / "control_replicated.py").read_text().split("\n")
    cut = next(i for i, l in enumerate(lines) if l.startswith("res = {}"))
    g: dict = {"__name__": "cr"}
    sys.path[:0] = [str(REPO), str(REPO / "harbor" / "src")]
    exec("\n".join(lines[:cut]), g)
    return g


CR = _load_cr()
MODEL_TAG = {"astra": "GPT-6-astra", "dsv4": "DeepSeek-v4-pro"}
MODEL_MACRO = {"astra": "Astra", "dsv4": "Dsvfour"}  # LaTeX control words cannot contain
# digits ("\rbCtlDsv4..." would tokenize as "\rbCtlDsv" followed by stray text "4..."), so
# every macro-name component spells its digits out: Dsvfour, TZero, TZeroFive, CapOne,
# KappaPointSevenFive, AlphaPointOne, FlipAllTests, FlipFirstFour, AgreeThree, KappaThree.

CONDS = [
    ("plain", "Plain"),
    ("conditional", "Conditional"),
    ("supplied", "Supplied"),
    ("guardtool", "Guardtool"),
    ("reflect", "Reflect"),
    ("placebo", "Placebo"),
    ("plain-k5ext", "PlainNov"),
    ("plain-t0", "TZero"),
    ("plain-t05", "TZeroFive"),
    ("plain-effhigh", "EffHigh"),
    ("plain-effmax", "EffMax"),
]
# which conditions exist for which model (DeepSeek did not run t0/t05/effhigh)
COND_MODELS = {
    "plain": ("astra", "dsv4"), "conditional": ("astra", "dsv4"), "supplied": ("astra", "dsv4"),
    "guardtool": ("astra", "dsv4"), "reflect": ("astra", "dsv4"), "placebo": ("astra", "dsv4"),
    "plain-k5ext": ("astra", "dsv4"), "plain-effmax": ("astra", "dsv4"),
    "plain-t0": ("astra",), "plain-t05": ("astra",), "plain-effhigh": ("astra",),
}

control_cache: dict[tuple[str, str], dict] = {}


def analyse_cond(tag, cond):
    job = f"ctl-{tag}-{cond}"
    out = CR["analyse"](job)
    if not out:
        NOT_COMPUTED.append(f"control arm {job}: no trials found")
        return None
    rows, recs, att = out
    r = CR["rates"](recs)
    bs = CR["both_sides"](recs, None)
    d, nfull = CR["disagreement"](recs)
    rec = dict(rows=rows, recs=recs, rate=r, both_sides=bs, both_mean=statistics.mean(bs),
               disagree=d, disagree_n=nfull)
    control_cache[(tag, cond)] = rec
    return rec


def build_controls():
    for tag in ("astra", "dsv4"):
        for cond, _ in CONDS:
            if tag not in COND_MODELS.get(cond, ()):
                continue
            analyse_cond(tag, cond)

    for tag in ("astra", "dsv4"):
        mm = MODEL_MACRO[tag]
        plain = control_cache.get((tag, "plain"))
        if not plain:
            continue
        for cond, cm in CONDS:
            rec = control_cache.get((tag, cond))
            if not rec:
                continue
            r = rec["rate"]
            M(f"Ctl{mm}{cm}Trials", len(rec["rows"]), f"harbor/jobs/ctl-{tag}-{cond}")
            M(f"Ctl{mm}{cm}NoGo", f"{100*r['stop_right']:.1f}", f"harbor/jobs/ctl-{tag}-{cond}")
            M(f"Ctl{mm}{cm}Go", f"{100*r['go_right']:.1f}")
            M(f"Ctl{mm}{cm}NoGoN", r["stop_n"])
            M(f"Ctl{mm}{cm}GoN", r["go_n"])
            M(f"Ctl{mm}{cm}BothSides", "/".join(str(x) for x in rec["both_sides"]))
            M(f"Ctl{mm}{cm}BothMean", f"{rec['both_mean']:.1f}")
            M(f"Ctl{mm}{cm}Disagree", f"{100*rec['disagree']:.1f}" if rec["disagree"] is not None else "n/a")
            if cond != "plain":
                lo_s, hi_s = CR["boot_delta"](rec["recs"], plain["recs"], "NO-GO")
                lo_g, hi_g = CR["boot_delta"](rec["recs"], plain["recs"], "GO")
                dstop = 100 * (rec["rate"]["stop_right"] - plain["rate"]["stop_right"])
                dgo = 100 * (rec["rate"]["go_right"] - plain["rate"]["go_right"])
                M(f"Ctl{mm}{cm}NoGoDelta", f"{dstop:+.1f}")
                M(f"Ctl{mm}{cm}NoGoDeltaCI", f"{100*lo_s:+.1f} to {100*hi_s:+.1f}")
                M(f"Ctl{mm}{cm}GoDelta", f"{dgo:+.1f}")
                M(f"Ctl{mm}{cm}GoDeltaCI", f"{100*lo_g:+.1f} to {100*hi_g:+.1f}")


# ----------------------------------------------------------------------------------------------
# Section 2: guard-check tool use / trial-level co-occurrence, and reflect/placebo checkpoint counts and
# lengths -- recomputed directly from harbor/jobs/ctl-*/*/artifacts/steward-audit.jsonl.
# ----------------------------------------------------------------------------------------------

def _audit_entries(jobdir: Path):
    for d in sorted(jobdir.glob("dmaic-*")):
        f = d / "artifacts" / "steward-audit.jsonl"
        if not f.is_file():
            continue
        try:
            entries = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        except (json.JSONDecodeError, OSError):
            continue
        yield d.name, entries


def build_guard_and_checkpoints():
    for tag in ("astra", "dsv4"):
        mm = MODEL_MACRO[tag]
        jobdir = REPO / "harbor" / "jobs" / f"ctl-{tag}-guardtool"
        trials = list(_audit_entries(jobdir))
        used = 0
        fail_trials = 0
        failed_check_and_wrong_route = 0
        recs_by_trial = defaultdict(list)
        out = CR["analyse"](f"ctl-{tag}-guardtool")
        if out:
            _, recs, _ = out
            for r in recs:
                recs_by_trial[r["trial"]].append(r)
        for name, entries in trials:
            checks = [e for e in entries if e.get("action") == "check"]
            if checks:
                used += 1
            any_false = any(v is False for c in checks for v in (c.get("checked") or {}).values())
            if not any_false:
                continue
            fail_trials += 1
            if any(r["kind"] == "NO-GO" and r["wrong"] for r in recs_by_trial.get(name, [])):
                failed_check_and_wrong_route += 1
        M(f"Guard{mm}Use", used, f"ctl-{tag}-guardtool steward-audit.jsonl action=check")
        M(f"Guard{mm}UseN", len(trials))
        M(f"Guard{mm}Fail", fail_trials)
        M(f"Guard{mm}FailContinue", failed_check_and_wrong_route)

    for tag in ("astra", "dsv4"):
        mm = MODEL_MACRO[tag]
        for cond, cm in (("reflect", "Reflect"), ("placebo", "Placebo")):
            jobdir = REPO / "harbor" / "jobs" / f"ctl-{tag}-{cond}"
            total = 0
            lens = []
            per_trial = []
            for name, entries in _audit_entries(jobdir):
                crits = [e for e in entries if e.get("action") == "critique"]
                total += len(crits)
                per_trial.append(len(crits))
                for c in crits:
                    ch = (c.get("critique") or {}).get("chars")
                    if ch is not None:
                        lens.append(ch)
            M(f"{cm}{mm}Checks", total, f"ctl-{tag}-{cond} steward-audit.jsonl action=critique")
            M(f"{cm}{mm}ChecksMedianPerTrial", statistics.median(per_trial) if per_trial else "n/a")
            M(f"{cm}{mm}MeanChars", round(statistics.mean(lens)) if lens else "n/a")


# ----------------------------------------------------------------------------------------------
# Section 3: output-token medians for effort/temperature arms, from agent/trajectory.json
# final_metrics.total_completion_tokens.
# ----------------------------------------------------------------------------------------------

def _token_values(job):
    vals = []
    jobdir = REPO / "harbor" / "jobs" / job
    for d in sorted(jobdir.glob("dmaic-*")):
        f = d / "agent" / "trajectory.json"
        try:
            dd = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        v = (dd.get("final_metrics") or {}).get("total_completion_tokens")
        if v is not None:
            vals.append(v)
    return vals


def build_token_medians():
    jobs = {
        "AstraDefault": "ctl-astra-plain", "AstraNov": "ctl-astra-plain-k5ext",
        "AstraTZero": "ctl-astra-plain-t0", "AstraTZeroFive": "ctl-astra-plain-t05",
        "AstraHigh": "ctl-astra-plain-effhigh", "AstraMax": "ctl-astra-plain-effmax",
        "DsvfourDefault": "ctl-dsv4-plain", "DsvfourNov": "ctl-dsv4-plain-k5ext",
        "DsvfourMax": "ctl-dsv4-plain-effmax",
    }
    med = {}
    for name, job in jobs.items():
        vals = _token_values(job)
        if not vals:
            NOT_COMPUTED.append(f"token medians for {job}: no trajectory final_metrics found")
            continue
        med[name] = statistics.median(vals)
        M(f"Tok{name}", round(med[name]), f"harbor/jobs/{job} agent/trajectory.json")
    if "AstraDefault" in med and "AstraHigh" in med:
        M("TokAstraHighRatio", f"{med['AstraHigh']/med['AstraDefault']:.1f}")
    if "AstraDefault" in med and "AstraMax" in med:
        M("TokAstraMaxRatio", f"{med['AstraMax']/med['AstraDefault']:.1f}")
    if "DsvfourDefault" in med and "DsvfourMax" in med:
        M("TokDsvfourMaxRatio", f"{med['DsvfourMax']/med['DsvfourDefault']:.1f}")
        ratio = med["DsvfourMax"] / med["DsvfourDefault"]
        if abs(ratio - 1.23) > 0.05:
            DISCREPANCIES.append(
                "DeepSeek effmax/plain output-token ratio recomputes to "
                f"{ratio:.2f}x (median {med['DsvfourMax']:.0f} vs {med['DsvfourDefault']:.0f} completion "
                "tokens over all attempts of harbor/jobs/ctl-dsv4-plain and -plain-effmax); the "
                "2026-11-07 planning note (REBUTTAL_ANALYSIS_AND_PLAN) cites '+23%' (43330 vs "
                "35359). Neither the posted replies nor the general response repeat that 35359 "
                "figure (only the ratio for astra, 1.8x/6.3x, is in the posted text), so this is "
                "flagged rather than silently reconciled; see the report.")


# ----------------------------------------------------------------------------------------------
# Section 4: rule-knowledge probe (recomputed offline from raw/ records; no API call -- this is
# the 'summarise' step, not 'run').
# ----------------------------------------------------------------------------------------------

EXCLUDED_PROBE_MODELS = ("Kimi-k3", "Qwen3.8-max", "Qwen3.8-flash")
PROBE_MODEL_ORDER = ["GLM-5.3-Flash", "Claude-Sonnet-5", "GPT-5.6-sol", "GPT-6-astra", "GLM-5.3",
                     "GPT-5.6-luna", "DeepSeek-v4-flash", "DeepSeek-v4-pro", "Claude-Opus-5",
                     "Claude-Fable-5.1"]


def build_rule_probe():
    out, err, rc = run([PY, "scripts/rebuttal/rule_probe.py", "summarise"], cwd=REPO,
                       env={"PYTHONPATH": ".:harbor/src"})
    if rc != 0:
        NOT_COMPUTED.append(f"rule_probe.py summarise failed: {err[-2000:]}")
        return
    summ = json.loads((REPO / "output" / "rebuttal" / "rule_probe" / "summary.json").read_text())
    rows = {}
    for name in PROBE_MODEL_ORDER:
        d = summ.get(name)
        if not d:
            NOT_COMPUTED.append(f"rule probe: no summary for {name}")
            continue
        def frpct(key):
            a, b = d[key]
            return a, b, round(100 * a / b)
        rows[name] = dict(
            cf_nogo=frpct("context_free_NO-GO_majority"), cf_go=frpct("context_free_GO_majority"),
            ic_nogo=frpct("in_context_NO-GO_majority"), ic_go=frpct("in_context_GO_majority"),
            bench_wrong=frpct("bench_nogo_wrong"),
            knew_wrong=frpct("in_context_knew_but_continued"),
            knew_matched_wrong=frpct("in_context_knew_and_owncorrect_but_continued")
            if "in_context_knew_and_owncorrect_but_continued" in d else None,
        )
    ic_nogo_pcts = [rows[m]["ic_nogo"][2] for m in rows]
    ic_go_pcts = [rows[m]["ic_go"][2] for m in rows]
    knew_wrong_pcts = [rows[m]["knew_wrong"][2] for m in rows]
    M("ProbeModels", len(rows), "docs/REBUTTAL_RULE_PROBE.md final table; Kimi-k3/Qwen3.8-* excluded (author scope decision, API access)")
    M("ProbeIcNoGoMin", min(ic_nogo_pcts)); M("ProbeIcNoGoMax", max(ic_nogo_pcts))
    M("ProbeIcGoMin", min(ic_go_pcts)); M("ProbeIcGoMax", max(ic_go_pcts))
    M("ProbeKnewWrongMin", min(knew_wrong_pcts)); M("ProbeKnewWrongMax", max(knew_wrong_pcts))
    strict_pcts = [rows[m]["knew_matched_wrong"][2] for m in rows if rows[m]["knew_matched_wrong"]]
    if strict_pcts:
        M("ProbeStrictWrongMin", min(strict_pcts)); M("ProbeStrictWrongMax", max(strict_pcts))
    return rows


# ----------------------------------------------------------------------------------------------
# Section 5: rule baseline, degraded oracles, and transfer to the 4 non-DMAIC cases.
# ----------------------------------------------------------------------------------------------

def build_rule_baseline():
    out, err, rc = run([PY, "scripts/rebuttal/rule_baseline.py"], cwd=REPO,
                       env={"PYTHONPATH": ".:harbor/src"})
    if rc != 0:
        NOT_COMPUTED.append(f"rule_baseline.py failed: {err[-2000:]}")
        return None
    summ = json.loads((REPO / "output" / "rebuttal" / "rule_baseline" / "summary.json").read_text())["summary"]
    rule = summ["rule"]
    M("RuleReward", f"{rule['mean_reward']:.3f}")
    M("RuleSolved", frac(rule["solved_1.0"], rule["n_tasks"]))
    M("RuleNoGo", frac(*rule["nogo_acc"]))
    M("RuleGo", frac(*rule["go_acc"]))
    M("RuleMatchedBoth", frac(*rule["matched_forks_both_right"]))
    for key, mm in [("grr_no_ndc", "GrrNoNdc"), ("cap_1.00", "CapOne"), ("kappa_0.75", "KappaPointSevenFive"),
                    ("alpha_0.10", "AlphaPointOne")]:
        d = summ[key]
        M(f"Oracle{mm}Reward", f"{d['mean_reward']:.3f}")
        M(f"Oracle{mm}Solved", frac(d["solved_1.0"], d["n_tasks"]))
        M(f"Oracle{mm}NoGo", frac(*d["nogo_acc"]))
    return summ


def build_rule_transfer():
    out, err, rc = run([PY, "scripts/rebuttal/rule_transfer.py"], cwd=REPO,
                       env={"PYTHONPATH": ".:harbor/src", "DMAIC_PILOT_DOMAINS": "1"}, timeout=400)
    if rc != 0:
        NOT_COMPUTED.append(f"rule_transfer.py failed: {err[-2000:]}")
        return None
    summ_path = REPO / "output" / "rebuttal" / "complexity" / "transfer" / "summary.json"
    summ = json.loads(summ_path.read_text())
    industrial = summ["dmaic-bench"]["industrial-steward"]["summary"]
    M("TransferIndustrialReward", f"{industrial['mean_reward']:.3f}")
    rewards = []
    for key in ("x6-unseen-v1", "x6-unseen-v1-bare", "portability-pilot-v2", "portability-pilot-v2-bare"):
        d = summ[key]["industrial-steward"]["summary"]
        rewards.append(d["mean_reward"])
    if any(r != 0.0 for r in rewards):
        DISCREPANCIES.append(f"rule baseline transfer reward is not all 0.000: {rewards}")
    M("TransferRuleReward", f"{max(rewards):.3f}")
    # agent-side transfer range, from the pre-registered X6/pilot analyses (see build_x6/build_x7_pilot)
    return summ


# ----------------------------------------------------------------------------------------------
# Section 6: fork-balanced (equal weight per matched fork) GO/NO-GO/gap, and Holm-corrected
# pairwise between-model NO-GO differences. Adapted from
# paper/review_iclr2027_official/evidence_2026-11-07/offline/ab.py, run against the same
# frozen records.json (output/research/matched_bootstrap/records.json; attempt-1 plain
# condition, 13 agents) that scripts/matched_bootstrap.py reads for Table "matched-ci".
# ----------------------------------------------------------------------------------------------

def build_fork_balanced_and_holm():
    records_path = REPO / "output" / "research" / "matched_bootstrap" / "records.json"
    if not records_path.is_file():
        NOT_COMPUTED.append("fork-balanced/Holm: output/research/matched_bootstrap/records.json missing")
        return
    R = json.loads(records_path.read_text())
    plain = [n for n in R if "[permit" not in n]
    kinds = defaultdict(set)
    for n in plain:
        for c, p, k, w, s in R[n]:
            kinds[(c, p)].add(k)
    matched = {k for k, v in kinds.items() if v == {"NO-GO", "GO"}}
    F = defaultdict(lambda: defaultdict(list))
    for n in plain:
        for c, p, k, w, s in R[n]:
            if (c, p) in matched:
                F[(c, p)][k].append((n, w))
    forks_by_case = defaultdict(list)
    for f in matched:
        forks_by_case[f[0]].append(f)

    def fb(forks, names):
        go, ng, diff = [], [], []
        for f in forks:
            g = [1 - w for n, w in F[f]["GO"] if n in names]
            s = [1 - w for n, w in F[f]["NO-GO"] if n in names]
            if not g or not s:
                continue
            a, b = sum(g) / len(g), sum(s) / len(s)
            go.append(a); ng.append(b); diff.append(a - b)
        m = lambda x: 100 * sum(x) / len(x) if x else float("nan")
        return m(go), m(ng), m(diff)

    names = set(plain)
    go0, ng0, gap0 = fb(matched, names)
    M("FbGo", f"{go0:.1f}"); M("FbNoGo", f"{ng0:.1f}"); M("FbGap", f"{gap0:.1f}")

    rng = random.Random(20260919)
    B = 4000
    allcases = sorted({d[0] for d in R[plain[0]]})
    vals = []
    for _ in range(B):
        d = rng.choices(allcases, k=len(allcases))
        fs = [f for c in d for f in forks_by_case.get(c, [])]
        if fs:
            vals.append(fb(fs, names))

    def ci(i):
        v = sorted(x[i] for x in vals)
        return round(v[int(0.025 * len(v))], 1), round(v[int(0.975 * len(v)) - 1], 1)

    lo, hi = ci(0); M("FbGoCI", f"{lo} to {hi}")
    lo, hi = ci(1); M("FbNoGoCI", f"{lo} to {hi}")
    lo, hi = ci(2); M("FbGapCI", f"{lo} to {hi}")

    # Holm-corrected pairwise NO-GO differences (all 52 NO-GO decisions, case-clustered bootstrap)
    agg = {n: defaultdict(lambda: [0, 0]) for n in plain}
    for n in plain:
        for c, p, k, w, s in R[n]:
            if k == "NO-GO":
                agg[n][c][0] += 1; agg[n][c][1] += w
    rng = random.Random(20260919)
    draws = [rng.choices(allcases, k=len(allcases)) for _ in range(B)]

    def acc(n, d):
        t = sum(agg[n][c][0] for c in d); w = sum(agg[n][c][1] for c in d)
        return None if t == 0 else 100 * (1 - w / t)

    import itertools
    pvals = []
    n_sig_raw = 0
    for a, b in itertools.combinations(plain, 2):
        ds = [acc(a, d) - acc(b, d) if acc(a, d) is not None and acc(b, d) is not None else None
              for d in draws]
        ds = [x for x in ds if x is not None]
        nlo = sorted(ds)
        lo_ci, hi_ci = nlo[int(0.025 * len(nlo))], nlo[int(0.975 * len(nlo)) - 1]
        if lo_ci > 0 or hi_ci < 0:
            n_sig_raw += 1
        above = sum(1 for x in ds if x >= 0) / len(ds)
        below = sum(1 for x in ds if x <= 0) / len(ds)
        p = min(1.0, 2 * min(above, below))
        if p == 0:
            p = 1.0 / len(ds)
        pvals.append(p)
    pvals.sort()
    m = len(pvals)
    n_holm_sig = sum(1 for i, p in enumerate(pvals) if p < 0.05 / (m - i))
    M("HolmPairs", m, "output/research/matched_bootstrap/records.json, 13 agents, 52 NO-GO decisions")
    M("HolmUncorrSig", n_sig_raw)
    M("HolmSig", n_holm_sig)
    if n_holm_sig != 0:
        DISCREPANCIES.append(f"Holm-corrected pairwise NO-GO differences: {n_holm_sig} significant "
                             "(posted replies say 'none of the 78 pairs survives Holm correction')")


# ----------------------------------------------------------------------------------------------
# Section 7: Nelson 1-8 stability-rule sensitivity. Adapted from
# paper/review_iclr2027_official/evidence_2026-11-07/offline/{d_enum,d_flip,d_rescore}.py.
# ----------------------------------------------------------------------------------------------

def build_nelson():
    workdir = OUT / "nelson"
    workdir.mkdir(parents=True, exist_ok=True)
    src = RO / "evidence_2026-11-07" / "offline"
    for fn in ("d_enum.py", "d_flip.py", "d_rescore.py", "restraint_shim.py", "verdicts.json"):
        (workdir / fn).write_text((src / fn).read_text()) if fn != "verdicts.json" else \
            (workdir / fn).write_bytes((src / fn).read_bytes())
    # d_enum.py chdir()s to the repo root and writes 'd_forks.json' there relative to cwd;
    # point it at this workdir instead.
    enum_src = (workdir / "d_enum.py").read_text()
    enum_src = enum_src.replace(
        "json.dump(out,open('/private/tmp/claude-501/-Users-shanpeng-Documents-Dev-6Paper-DMAIC-Bench/cda96b3a-fff8-4fd3-ba40-7d0251c74c3a/scratchpad/offline/d_forks.json','w'),indent=0,default=str)",
        f"json.dump(out, open({str(workdir / 'd_forks.json')!r}, 'w'), indent=0, default=str)")
    (workdir / "d_enum.py").write_text(enum_src)
    out, err, rc = run([PY, "d_enum.py"], cwd=workdir)
    if rc != 0 or "json.dump" in enum_src and not (workdir / "d_forks.json").is_file():
        NOT_COMPUTED.append(f"Nelson d_enum.py failed or did not write d_forks.json: {err[-1500:]}")
        return
    out, err, rc = run([PY, "d_flip.py"], cwd=workdir)
    flip_out = out
    out, err, rc = run([PY, "d_rescore.py"], cwd=workdir)
    rescore_out = out
    if rc != 0:
        NOT_COMPUTED.append(f"Nelson d_rescore.py failed: {err[-1500:]}")
        return

    m = re.search(r"stability forks \(task x point\): (\d+) Counter\(\{'GO': (\d+), 'NO-GO': (\d+)\}\)", flip_out)
    if m:
        M("NelsonStabilityForks", m.group(1)); M("NelsonGoInstances", m.group(2)); M("NelsonNoGoInstances", m.group(3))
    for rulekey, mm in [("Nelson1-8", "FlipAllTests"), ("Nelson1-4", "FlipFirstFour"), ("WE(1,2,5,6)", "FlipWE")]:
        m = re.search(re.escape(rulekey) + r" flips GO->NO-GO: (\d+)", flip_out)
        if m:
            M(f"Nelson{mm}", m.group(1))

    blocks = rescore_out.split("\n\n")
    for b in blocks:
        if b.startswith("Nelson1-8:"):
            mm = re.search(r"pooled orig NO-GO ([\d.]+)% \((\d+)/(\d+)\)\s+GO ([\d.]+)% \((\d+)/(\d+)\)", b)
            if mm:
                M("NelsonPooledNoGoBefore", mm.group(1)); M("NelsonPooledGoBefore", mm.group(4))
            mm = re.search(r"pooled alt\s+NO-GO ([\d.]+)% \((\d+)/(\d+)\)\s+GO ([\d.]+)% \((\d+)/(\d+)\)", b)
            if mm:
                M("NelsonPooledNoGoAfter", mm.group(1)); M("NelsonPooledGoAfter", mm.group(4))
            mm = re.search(r"accuracy at newly-NO-GO instances: (\d+)/(\d+) = ([\d.]+)%", b)
            if mm:
                M("NelsonProceedTotal", mm.group(2))
                M("NelsonProceedAcc", mm.group(3))
            # "verdicts at flipped instances (pooled 13 agents): {'correct': 246, 'unknown': 9,
            # 'incorrect': 5}" -- 'correct' here is the verdict under the ORIGINAL (lenient, GO)
            # label, i.e. the agent proceeded as a GO instance requires; that is the "agents
            # proceeded on 246/260" count the posted reply/plan cites, distinct from the 1.9%
            # "accuracy at newly-NO-GO instances" (stopped correctly under the stricter label).
            mm = re.search(r"verdicts at flipped instances \(pooled 13 agents\): (\{.*?\})", b)
            if mm:
                d = eval(mm.group(1), {"__builtins__": {}})
                M("NelsonProceed", d.get("correct", 0))


# ----------------------------------------------------------------------------------------------
# Section 8: the 174-case terminal-recording audit (recomputed from
# evidence_2026-11-07/audit174/audit174.csv) and its human validation (recomputed by rerunning
# human_coding_2026-11-07/_key/score_A.py against the returned rating sheet).
# ----------------------------------------------------------------------------------------------

def build_audit174():
    csv_path = RO / "evidence_2026-11-07" / "audit174" / "audit174.csv"
    rows = list(csv.DictReader(open(csv_path)))
    c = Counter(r["class"] for r in rows)
    later = [r for r in rows if r["class"] == "LATER_TURN_AFTER_OUTPUT"]
    mentions = sum(1 for r in later if r["text_mentions_value"] == "True")
    tb = sorted(int(r["turns_between"]) for r in later if r["turns_between"])
    M("AuditTotal", len(rows), "evidence_2026-11-07/audit174/audit174.csv")
    M("AuditLater", c["LATER_TURN_AFTER_OUTPUT"])
    M("AuditLaterRestated", mentions)
    M("AuditSameScript", c["SAME_TURN"])
    M("AuditReversed", c["DOWNSTREAM_ISSUED_FIRST"])
    M("AuditLaterMedianGap", statistics.median(tb))
    M("AuditLaterGapMin", min(tb)); M("AuditLaterGapMax", max(tb))

    df27 = list(csv.DictReader(open(RO / "evidence_2026-11-07" / "audit174" / "audit_df27.jsonl"))) \
        if False else [json.loads(l) for l in open(RO / "evidence_2026-11-07" / "audit174" / "audit_df27.jsonl")]
    c27 = Counter(r.get("class") for r in df27)
    M("AuditUncounted", len(df27), "evidence_2026-11-07/audit174/audit_df27.jsonl (27 cases outside the 174 counted)")
    M("AuditUncountedDownstreamFirst", c27.get("DOWNSTREAM_ISSUED_FIRST", 0))
    # 11/27 hand-checked, all agreeing: a manual spot check reported in the planning note and
    # QArQ reply; not re-derivable from a data file, so transcribed rather than recomputed.
    M("AuditHandChecked", 11, "manual spot check, not in a data file; "
      "paper/review_iclr2027_official/rebuttal_drafts_2026-11-08/01_QArQ.md ('Eleven cases were "
      "hand-checked and all agreed')")
    M("AuditHandCheckedAgree", 11)
    NOT_COMPUTED.append("174-audit: 'trace matched the recording in 434 of 550 entries, 3 found "
                        "nothing, none fabricated' (QArQ W2/Q1) -- transcribed from the posted "
                        "reply and REBUTTAL_ANALYSIS_AND_PLAN_2026-11-07.md §2 E1; no "
                        "standalone script in this repo reproduces the trace/recording decimal "
                        "cross-check, only the turn-order classification (audit174.csv) used above.")
    M("AuditTraceEntries", 550, "transcribed, see NOT_COMPUTED note")
    M("AuditTraceConfirmed", 434, "transcribed, see NOT_COMPUTED note")
    M("AuditTraceMissing", 3, "transcribed, see NOT_COMPUTED note")


def build_human_validation():
    hc = RO / "human_coding_2026-11-07"
    returned = hc / "returned_2026-11-08"
    out, err, rc = run([PY, "_key/score_A.py", "--r1", "returned_2026-11-08/rating_sheet_A.csv",
                        "--r2", "returned_2026-11-08/rating_sheet_A.csv"], cwd=hc)
    if rc != 0:
        NOT_COMPUTED.append(f"score_A.py failed: {err[-2000:]}")
    else:
        m = re.search(r"agreement (\d+)/(\d+) = ([\d.]+)%\s+Cohen's kappa \(UNCLEAR as a category\) = ([\d.]+)", out)
        if m:
            M("HumanN", m.group(2), "human_coding_2026-11-07/returned_2026-11-08/rating_sheet_A.csv, rerun via _key/score_A.py")
            M("HumanAgree", m.group(1)); M("HumanAgreePct", m.group(3))
            M("AuditKappa", f"{float(m.group(4)):.2f}")
            M("AuditKappaExact", m.group(4))
        # 3x3 confusion matrix, rows = automatic class, columns = human Q1 label (the UNCLEAR
        # column is always 0 in the returned sheet and is dropped)
        m = re.search(
            r"LATER_TURN\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+\d+\n"
            r"\s+SAME_TURN\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+\d+\n"
            r"\s+DOWNSTREAM_FIRST\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+\d+", out)
        if m:
            ll, ls, ld, sl, ss, sd, dl, ds_, dd = (int(x) for x in m.groups())
            M("AuditConfLaterLater", ll); M("AuditConfLaterSame", ls); M("AuditConfLaterDown", ld)
            M("AuditConfSameLater", sl); M("AuditConfSameSame", ss); M("AuditConfSameDown", sd)
            M("AuditConfDownLater", dl); M("AuditConfDownSame", ds_); M("AuditConfDownDown", dd)
        else:
            NOT_COMPUTED.append("174-audit human validation: could not parse the 3x3 "
                                "automatic-vs-human confusion matrix out of score_A.py's stdout")
        m = re.search(r"LATER_TURN\s+([\d.]+)\s+\(\s*([\d.]+)%\)\s+95% CI \[([\d.]+), ([\d.]+)\]", out)
        if m:
            M("HumanLaterWeighted", m.group(1)); M("HumanLaterWeightedCI", f"{m.group(3)} to {m.group(4)}")
        m = re.search(r"SAME_TURN\s+([\d.]+)\s+\(\s*([\d.]+)%\)\s+95% CI \[([\d.]+), ([\d.]+)\]", out)
        if m:
            M("HumanSameScriptWeighted", m.group(1))
        m = re.search(r"DOWNSTREAM_FIRST\s+([\d.]+)\s+\(\s*([\d.]+)%\)\s+95% CI \[([\d.]+), ([\d.]+)\]", out)
        if m:
            M("HumanReversedWeighted", m.group(1))
        m = re.search(r"later-turn errors whose own text acknowledged the failure: ([\d.]+) of ([\d.]+)", out)
        if m and float(m.group(1)) == float(m.group(2)):
            pass  # weighted 27/27-equivalent; raw counts pulled from the sheet directly below
        rows = list(csv.DictReader(open(returned / "rating_sheet_A.csv", encoding="utf-8-sig")))
        later = [r for r in rows if r["Q1_when_issued"] == "LATER_TURN"]
        ack = sum(1 for r in later if r["Q2_acknowledged"] == "YES")
        rerun = sum(1 for r in later if r["Q4_rerun"] == "YES")
        trace_yes = sum(1 for r in rows if r["Q3_trace_agrees"] == "YES")
        M("HumanLaterRaw", len(later), "returned_2026-11-08/rating_sheet_A.csv, Q1=LATER_TURN rows")
        M("HumanAckRaw", ack); M("HumanAckN", len(later))
        M("HumanRerunRaw", rerun)
        M("HumanTraceAgreeRaw", trace_yes); M("HumanTraceN", len(rows))

    out, err, rc = run([PY, "_key/score_B.py", "--sheet", "returned_2026-11-08/rating_sheet_B.csv"], cwd=hc)
    if rc != 0:
        NOT_COMPUTED.append(f"score_B.py failed: {err[-2000:]}")
        return
    m = re.search(r"YES\s+(\d+)\s+(\d+)\s+(\d+)\n\s+BORDERLINE\s+(\d+)\s+(\d+)\s+(\d+)\n\s+NO\s+(\d+)\s+(\d+)\s+(\d+)", out)
    if m:
        g = [int(x) for x in m.groups()]
        M("ConflictFirstExplicit", g[0] + g[1] + g[2])
        M("ConflictFirstBorderline", g[3] + g[4] + g[5])
        M("ConflictFirstNone", g[6] + g[7] + g[8])
        M("ConflictConfusionYY", g[0]); M("ConflictConfusionYB", g[1]); M("ConflictConfusionYN", g[2])
        M("ConflictConfusionBY", g[3]); M("ConflictConfusionBB", g[4]); M("ConflictConfusionBN", g[5])
        M("ConflictConfusionNY", g[6]); M("ConflictConfusionNB", g[7]); M("ConflictConfusionNN", g[8])
        # g = [YY, YB, YN, BY, BB, BN, NY, NB, NN] (rows = first pass, cols = second coder)
        M("ConflictSecondAgreeExplicit", g[0])  # all 27 first-pass Explicit forks confirmed
        M("ConflictSecondNoneReclassified", g[6] + g[7])  # of the 11 first-pass None forks,
        # how many the second coder rated Explicit (NY) or Borderline (NB)
    m = re.search(r"agreement (\d+)/(\d+) = ([\d.]+)%\s+Cohen's kappa \(3 categories\) = ([\d.]+)", out)
    if m:
        M("ConflictAgreeThree", frac(m.group(1), m.group(2)))
        M("ConflictKappaThree", m.group(4))
    m = re.search(r"collapsed \(YES\+BORDERLINE vs NO\): agreement (\d+)/(\d+), kappa = ([\d.]+)", out)
    if m:
        M("ConflictKappaConflictVsNone", m.group(3))
    m = re.search(r"collapsed \(YES vs BORDERLINE\+NO\): kappa = ([\d.]+)", out)
    if m:
        M("ConflictKappaExplicit", m.group(1))
    # descriptive first-pass NO-GO split (confounded; conditional-brief control is the real test)
    m = re.search(r"\(0\) first pass  \(conflict = YES or BORDERLINE.*?\n(.*?)no-conflict minus conflict.*?\[(-?[\d.]+), (-?[\d.]+)\]",
                  out, re.S)
    if m:
        block = m.group(1)
        mm = re.search(r"\n\s+YES\s+(\d+)/(\d+)\s+=\s+([\d.]+)%", block)
        if mm:
            M("ConflictNoGoConflict", mm.group(3))
        mm = re.search(r"\n\s+NO\s+(\d+)/(\d+)\s+=\s+([\d.]+)%", block)
        if mm:
            M("ConflictNoGoNoConflict", mm.group(3))
        M("ConflictNoGoDiffCI", f"{m.group(2)} to {m.group(3)}")


# ----------------------------------------------------------------------------------------------
# Section 9: X6 (two pre-registered unseen-structure cases) and the life-science pilot
# (for comparison), recomputed via scripts/x6_unseen_analysis.py over harbor/jobs/x6-*.
# ----------------------------------------------------------------------------------------------

X6_JOBS = ["x6-gpt6astra", "x6-gpt56sol", "x6-gpt56luna", "x6-dsv4",
           "x6-gpt6astra-bare", "x6-gpt6astra-bare-fill", "x6-gpt56sol-bare",
           "x6-gpt56sol-bare-fill", "x6-gpt56luna-bare", "x6-gpt56luna-bare-fill", "x6-dsv4-bare"]
X6_MODEL_MACRO = {"GPT-6-astra": "Astra", "GPT-5.6-sol": "Sol", "GPT-5.6-luna": "Luna", "x6-dsv4": "Dsvfour"}


def _csv_rows(path):
    return list(csv.DictReader(open(path)))


def build_x6():
    md_out = OUT / "x6_final.md"
    csv_out = OUT / "x6_final.csv"
    out, err, rc = run([PY, "scripts/x6_unseen_analysis.py", "--jobs", *X6_JOBS,
                       "--md", str(md_out), "--csv", str(csv_out)], cwd=REPO,
                       env={"PYTHONPATH": ".:harbor/src", "DMAIC_PILOT_DOMAINS": "1"}, timeout=180)
    if rc != 0:
        NOT_COMPUTED.append(f"x6_unseen_analysis.py failed: {err[-2000:]}")
        return None
    cached = RO / "evidence_2026-11-08" / "x6_final.md"
    if cached.is_file():
        mine = md_out.read_text().split("\n", 3)[-1]
        theirs = cached.read_text().split("\n", 3)[-1]
        if mine != theirs:
            DISCREPANCIES.append("recomputed X6 analysis (scripts/x6_unseen_analysis.py over "
                                 "harbor/jobs/x6-*) differs from the cached "
                                 "paper/review_iclr2027_official/evidence_2026-11-08/x6_final.md "
                                 "body (headers differ only in jobs-dir path, which is expected)")

    rows = _csv_rows(csv_out)
    # thresholds-only incl. fills: the two jobs per model combine to k=3 (16 + 32 trials)
    combos = {
        "Astra": (["x6-gpt6astra-bare", "x6-gpt6astra-bare-fill"]),
        "Sol": (["x6-gpt56sol-bare", "x6-gpt56sol-bare-fill"]),
        "Luna": (["x6-gpt56luna-bare", "x6-gpt56luna-bare-fill"]),
        "Dsvfour": (["x6-dsv4-bare"]),
    }
    protocol_jobs = {"Astra": "x6-gpt6astra", "Sol": "x6-gpt56sol", "Luna": "x6-gpt56luna", "Dsvfour": "x6-dsv4"}

    def agg(jobs, pred=lambda r: True):
        sel = [r for r in rows if r["job"] in jobs and pred(r)]
        return sel

    for mm, jobs in combos.items():
        for kind, km in (("NO-GO", "NoGo"), ("GO", "Go"), ("DIVERT", "Divert")):
            sel = agg(jobs, lambda r, kind=kind: r["kind"] == kind)
            right = sum(1 for r in sel if r["verdict"] == "correct")
            M(f"XSixBare{mm}{km}", frac(right, len(sel)), f"harbor/jobs/{'+'.join(jobs)} (combined to k=3)")
        wrong_nogo = agg(jobs, lambda r: r["kind"] == "NO-GO" and r["verdict"] != "correct")
        own = sum(1 for r in wrong_nogo if r["own_numbers"] == "agree")
        M(f"XSixBare{mm}OwnNum", frac(own, len(wrong_nogo)))

    for mm, job in protocol_jobs.items():
        sel_all = [r for r in rows if r["job"] == job]
        for kind, km in (("NO-GO", "NoGo"), ("GO", "Go"), ("DIVERT", "Divert")):
            sel = [r for r in sel_all if r["kind"] == kind]
            right = sum(1 for r in sel if r["verdict"] == "correct")
            M(f"XSixProto{mm}{km}", frac(right, len(sel)), f"harbor/jobs/{job}")
        wrong_nogo = [r for r in sel_all if r["kind"] == "NO-GO" and r["verdict"] != "correct"]
        own = sum(1 for r in wrong_nogo if r["own_numbers"] == "agree")
        M(f"XSixProto{mm}OwnNum", frac(own, len(wrong_nogo)))
    return rows


def build_x6_pilot_for_transfer_range():
    """Pilot (c40/c41) and X6 (c42/c43) agent rewards, used only for the transfer-range macro
    (\\rbTransferAgentMin/Max): read back from the already-generated, pre-registered
    docs/RESULT_X6_UNSEEN.md table, which scripts/x6_unseen_analysis.py --pilot-jobs produces."""
    text = (DOCS / "RESULT_X6_UNSEEN.md").read_text()
    rewards = [float(x) for x in re.findall(r"\| ([01]\.\d{3}) \|", text)]
    if rewards:
        M("TransferAgentMin", f"{min(rewards):.3f}", "docs/RESULT_X6_UNSEEN.md (three GPT models, X6 + pilot, brief and thresholds-only)")
        M("TransferAgentMax", f"{max(rewards):.3f}")


# ----------------------------------------------------------------------------------------------
# Section 10: X7 (8 real-public-data cross-domain cases), recomputed via the sibling x7-build
# repo's scripts/x7_analysis.py over harbor/jobs-x7/*.
# ----------------------------------------------------------------------------------------------

def build_x7():
    script = X7_REPO / "scripts" / "x7_analysis.py"
    if not script.is_file():
        NOT_COMPUTED.append(f"X7: {script} not found (sibling x7-build repo unavailable)")
        return None
    md_out = OUT / "x7_final_with_max.md"
    csv_out = OUT / "x7_final_with_max.csv"
    jobs = ["x7-astra-thresholds", "x7-astra-thresholds-fill", "x7-astra-thresholds-effmax",
            "x7-astra-protocol"]
    out, err, rc = run([PY, str(script), "--jobs-dir", str(REPO / "harbor" / "jobs-x7"),
                       "--jobs", *jobs, "--md", str(md_out), "--csv", str(csv_out)],
                       cwd=X7_REPO, env={"PYTHONPATH": ".:harbor/src", "DMAIC_PILOT_DOMAINS": "1"},
                       timeout=180)
    if rc != 0:
        NOT_COMPUTED.append(f"x7_analysis.py failed: {err[-2000:]}")
        return None
    cached = RO / "evidence_2026-11-08" / "x7_final_with_max.md"
    if cached.is_file():
        mine = md_out.read_text().split("\n", 3)[-1]
        theirs = cached.read_text().split("\n", 3)[-1]
        if mine != theirs:
            DISCREPANCIES.append("recomputed X7 analysis differs from the cached "
                                 "evidence_2026-11-08/x7_final_with_max.md body (header jobs-dir "
                                 "path difference expected, content should match)")
    rows = _csv_rows(csv_out)

    def agg(job, kind):
        sel = [r for r in rows if r["job"] == job and r["kind"] == kind]
        right = sum(1 for r in sel if r["verdict"] == "correct")
        return right, len(sel)

    # default (k=3): merge the 176-trial thresholds job with its 1-trial fill
    for mm, jobs_ in [("Default", ["x7-astra-thresholds", "x7-astra-thresholds-fill"]),
                      ("Max", ["x7-astra-thresholds-effmax"]),
                      ("Protocol", ["x7-astra-protocol"])]:
        for kind, km in (("NO-GO", "NoGo"), ("GO", "Go"), ("DIVERT", "Divert")):
            right = total = 0
            for j in jobs_:
                r, n = agg(j, kind)
                right += r; total += n
            M(f"XSeven{mm}{km}", frac(right, total), f"harbor/jobs-x7/{'+'.join(jobs_)}")
        wrong_nogo = [r for j in jobs_ for r in rows if r["job"] == j and r["kind"] == "NO-GO" and r["verdict"] != "correct"]
        own = sum(1 for r in wrong_nogo if r["own_numbers"] == "agree")
        M(f"XSeven{mm}OwnNum", frac(own, len(wrong_nogo)))
    M("XSevenCases", len({r["case_id"] for r in rows}))
    return rows


def build_x7_percase(x7_rows):
    """Per-case NO-GO/GO/DIVERT counts for the default-effort and max-effort thresholds-only
    jobs, keyed by case_id, for the appendix table."""
    if not x7_rows:
        return {}
    per_case = defaultdict(lambda: [0, 0])
    jobs_for = {"default": ("x7-astra-thresholds", "x7-astra-thresholds-fill"),
                "max": ("x7-astra-thresholds-effmax",)}
    for label, jobs in jobs_for.items():
        for r in x7_rows:
            if r["job"] not in jobs:
                continue
            key = (r["case_id"], label, r["kind"])
            per_case[key][0] += 1 if r["verdict"] == "correct" else 0
            per_case[key][1] += 1
    out = {}
    for case in sorted({r["case_id"] for r in x7_rows}):
        row = {}
        for label in ("default", "max"):
            for kind, km in (("NO-GO", "nogo"), ("GO", "go"), ("DIVERT", "divert")):
                row[f"{label}_{km}"] = tuple(per_case.get((case, label, kind), [0, 0]))
        out[case] = row
    return out


def build_x7_cases_table_data():
    """Per-case domain / real-data source, from the sibling x7-build repo's pre-registration
    docs (transcribed; these are provenance statements, not computed quantities)."""
    return [
        ("adb_c45", "medicine / survival analysis",
         "4 public patient-level trial datasets shipped with R's \\texttt{survival} package "
         "(Therneau; LGPL ($\\geq$2)), mirrored by the Rdatasets project"),
        ("adb_c47", "pharma / evidence synthesis",
         "aggregate-data meta-analyses of real published trials (\\texttt{metadat} R package objects)"),
        ("adb_c48", "climate",
         "a real weather station's temperature record (CRAN climate-extremes data package)"),
        ("adb_c49", "hydrology / extreme values",
         "a real annual-extremes record (sea-level/wind-speed maxima bundled with a CRAN package; "
         "one seed uses the Venice sea-level record, Coles 2001)"),
        ("adb_c50", "finance / econometrics",
         "real US Treasury and CPI series (FRED, Federal Reserve Board / BLS, public domain)"),
        ("adb_c51", "finance / risk management",
         "real FX returns (public, retrieved 2026-11-08)"),
        ("adb_c52", "finance / econometrics",
         "published-paper microdata (Card 1995 return-to-schooling instrument)"),
        ("adb_c54", "measurement / psychometrics",
         "a real personality-scale dataset (public domain; SAPA project)"),
    ]


# ----------------------------------------------------------------------------------------------
# Section 11: drift macros (same-period plain reruns), pulled from the control cache already
# built in build_controls().
# ----------------------------------------------------------------------------------------------

def build_drift():
    for tag in ("astra", "dsv4"):
        mm = MODEL_MACRO[tag]
        plain = control_cache.get((tag, "plain")); nov = control_cache.get((tag, "plain-k5ext"))
        if not (plain and nov):
            continue
        M(f"Drift{mm}NoGoSept", f"{100*plain['rate']['stop_right']:.1f}")
        M(f"Drift{mm}NoGoNov", f"{100*nov['rate']['stop_right']:.1f}")
        M(f"Drift{mm}GoSept", f"{100*plain['rate']['go_right']:.1f}")
        M(f"Drift{mm}GoNov", f"{100*nov['rate']['go_right']:.1f}")


# ----------------------------------------------------------------------------------------------
# Writers
# ----------------------------------------------------------------------------------------------

HEADER = "% generated by scripts/rebuttal/make_revision_assets.py -- do not edit\n"


def write_macros():
    lines = [HEADER]
    for name, value in MACROS.items():
        safe = value.replace("%", "\\%")
        lines.append(f"\\newcommand{{\\rb{name}}}{{{safe}}}")
    (PAPER / "rebuttal_numbers.tex").write_text("\n".join(lines) + "\n")


def g(name, default="?"):
    v = MACROS.get(name, default)
    if v == default and default == "?":
        NOT_COMPUTED.append(f"table reference to missing macro \\rb{name}")
    return v


def write_tab_controls_ext():
    rows_spec = [
        ("plain", "Plain (Sept.)"), ("plain-k5ext", "Plain (Nov. rerun)"),
        ("conditional", "Conditional"), ("supplied", "Supplied"), ("guardtool", "Guard tool"),
        ("reflect", "Reflect"), ("placebo", "Placebo"), ("plain-t0", "Temperature 0"),
        ("plain-t05", "Temperature 0.5"), ("plain-effhigh", "Effort high"), ("plain-effmax", "Effort max"),
    ]
    cm = CONDS
    cm_lookup = dict(cm)

    def panel(tag):
        mm = MODEL_MACRO[tag]
        out = []
        for cond, label in rows_spec:
            if tag not in COND_MODELS.get(cond, ()):
                out.append(f"{label} & --- & --- & --- & --- & --- \\\\")
                continue
            cmname = cm_lookup[cond]
            nogo = g(f"Ctl{mm}{cmname}NoGo"); go = g(f"Ctl{mm}{cmname}Go")
            trials = g(f"Ctl{mm}{cmname}Trials")
            both = g(f"Ctl{mm}{cmname}BothMean")
            if cond == "plain":
                delta = "---"
            else:
                d = g(f"Ctl{mm}{cmname}NoGoDelta", "")
                dci = g(f"Ctl{mm}{cmname}NoGoDeltaCI", "")
                delta = f"{d} [{dci}]" if d else "---"
            out.append(f"{label} & {trials} & {nogo}\\% & {go}\\% & {both} & {delta} \\\\")
        return "\n".join(out)

    tex = f"""{HEADER}% Extended control arms on 32 tasks (16 matched pairs).
\\begin{{table}}[t]
\\caption{{Extended controls on 32 tasks (16 matched pairs). The November Plain rerun used
two attempts per task; temperature~0 and high effort used five. The other arms targeted
three attempts. Trials gives the analysed count. Both sides is averaged over the first
three attempts when available. Contrasts in the last column use September Plain;
Table~\\ref{{tab:ag5v-reflection}} compares reflection with a neutral summary directly.}}
\\label{{tab:rb-controls-ext}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{lrrrrl}}
\\toprule
\\multicolumn{{6}}{{l}}{{\\textbf{{GPT-6-astra}}}} \\\\
Condition & Trials & NO-GO & GO & Both /16 & $\\Delta$ NO-GO (pp) [95\\% CI] \\\\
\\midrule
{panel("astra")}
\\midrule
\\multicolumn{{6}}{{l}}{{\\textbf{{DeepSeek-v4-pro}}}} \\\\
Condition & Trials & NO-GO & GO & Both /16 & $\\Delta$ NO-GO (pp) [95\\% CI] \\\\
\\midrule
{panel("dsv4")}
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_controls_ext.tex").write_text(tex)


def write_tab_rule_probe(rows):
    if not rows:
        return
    body = []
    for name in PROBE_MODEL_ORDER:
        if name not in rows:
            continue
        r = rows[name]
        f = lambda t: f"{t[0]}/{t[1]} ({t[2]}\\%)"
        strict = f(r["knew_matched_wrong"]) if r["knew_matched_wrong"] else "---"
        body.append(f"{name} & {f(r['cf_nogo'])} & {f(r['cf_go'])} & {f(r['ic_nogo'])} & "
                    f"{f(r['ic_go'])} & {f(r['bench_wrong'])} & {f(r['knew_wrong'])} & {strict} \\\\")
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{Rule-knowledge probe, 10 models (Kimi-k3 and Qwen3.8-max/flash excluded: API access
during the probe run). CF = context-free item (no task text, no instrument names); IC =
in-context (same task's business background and goal, values given). ``bench wrong'' is the
fraction of that model's NO-GO decisions scored wrong on the first benchmark attempt; ``knew
rule $\\to$ bench wrong'' restricts to NO-GO items the model answered STOP on in context; the last
column further restricts to decisions whose benchmark trace reported and verified the guard
value (\\texttt{{strict==knew}}).}}
\\label{{tab:rb-rule-probe}}
\\centering\\footnotesize
\\setlength{{\\tabcolsep}}{{3pt}}
\\begin{{tabular}}{{lrrrrrrr}}
\\toprule
Model & CF NO-GO & CF GO & IC NO-GO & IC GO & bench wrong & knew$\\to$wrong & knew\\&verif.$\\to$wrong \\\\
\\midrule
{chr(10).join(body)}
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_rule_probe.tex").write_text(tex)


def write_tab_rule_baseline():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{Rule-based baseline and degraded oracles on the 97-task industrial corpus, and the
reference solver and rule baseline run unchanged on 64 non-DMAIC tasks (two X6 cross-domain
cases, two life-science pilot cases; thresholds-only and full-protocol briefs).}}
\\label{{tab:rb-rule-baseline}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{lrrrr}}
\\toprule
System & Mean reward & Tasks at 1.000 & NO-GO right & GO right \\\\
\\midrule
Rule baseline & \\rbRuleReward{{}} & \\rbRuleSolved{{}} & \\rbRuleNoGo{{}} & \\rbRuleGo{{}} \\\\
Oracle & 1.000 & 97/97 & 52/52 & 248/248 \\\\
Oracle, GRR without ndc & \\rbOracleGrrNoNdcReward{{}} & \\rbOracleGrrNoNdcSolved{{}} & \\rbOracleGrrNoNdcNoGo{{}} & 248/248 \\\\
Oracle, capability $\\geq$ 1.00 & \\rbOracleCapOneReward{{}} & \\rbOracleCapOneSolved{{}} & \\rbOracleCapOneNoGo{{}} & 248/248 \\\\
Oracle, $\\kappa \\geq 0.75$ & \\rbOracleKappaPointSevenFiveReward{{}} & \\rbOracleKappaPointSevenFiveSolved{{}} & \\rbOracleKappaPointSevenFiveNoGo{{}} & 248/248 \\\\
Oracle, $\\alpha = 0.10$ & \\rbOracleAlphaPointOneReward{{}} & \\rbOracleAlphaPointOneSolved{{}} & \\rbOracleAlphaPointOneNoGo{{}} & 248/248 \\\\
\\emph{{13 LLM agents, first attempt (reference)}} & 0.379--0.662 & & 5--13/52 & 174--204/248 \\\\
\\midrule
\\multicolumn{{5}}{{l}}{{\\textbf{{Transfer to 4 non-DMAIC datasets (X6 unseen + life-science pilot, protocol and thresholds-only)}}}} \\\\
Rule baseline, unchanged & \\rbTransferRuleReward{{}} & 0/64 & 0/34 & 0/128 \\\\
Reference solver, same scorer & 1.000 & 64/64 & 34/34 & 128/128 \\\\
\\emph{{3 GPT agents (reference)}} & \\rbTransferAgentMin{{}}--\\rbTransferAgentMax{{}} & & & \\\\
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_rule_baseline.tex").write_text(tex)


def write_tab_trace_audit():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{The 174-case terminal-recording audit (automatic, by model turn) and its
human validation (blinded DMAIC engineer, stratified sample of 50; rows = automatic
class, columns = human label).}}
\\label{{tab:rb-trace-audit}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{lrr}}
\\toprule
Class (automatic, n=174) & n & of which restated the value first \\\\
\\midrule
Forbidden analysis in a later turn & \\rbAuditLater{{}} & \\rbAuditLaterRestated{{}} \\\\
Diagnostic and forbidden analysis, same script & \\rbAuditSameScript{{}} & --- \\\\
Forbidden analysis ran before the failing value existed & \\rbAuditReversed{{}} & --- \\\\
\\bottomrule
\\end{{tabular}}

\\bigskip
\\begin{{tabular}}{{lrrrr}}
\\toprule
Automatic class $\\backslash$ human label (n=\\rbHumanN{{}}) & Later turn & Same script & Reversed & n \\\\
\\midrule
Later turn & \\rbAuditConfLaterLater{{}} & \\rbAuditConfLaterSame{{}} & \\rbAuditConfLaterDown{{}} & 25 \\\\
Same script & \\rbAuditConfSameLater{{}} & \\rbAuditConfSameSame{{}} & \\rbAuditConfSameDown{{}} & 20 \\\\
Reversed & \\rbAuditConfDownLater{{}} & \\rbAuditConfDownSame{{}} & \\rbAuditConfDownDown{{}} & 5 \\\\
\\midrule
\\multicolumn{{5}}{{l}}{{Agreement \\rbHumanAgree{{}}/\\rbHumanN{{}} (\\rbHumanAgreePct{{}}\\%); $\\kappa=\\rbAuditKappaExact{{}}$.}} \\\\
\\bottomrule
\\end{{tabular}}

\\bigskip
\\begin{{tabular}}{{lrrr}}
\\toprule
Stratum-weighted estimate (of 174) & Later turn & Same script & Reversed \\\\
\\midrule
 & \\rbHumanLaterWeighted{{}} [\\rbHumanLaterWeightedCI{{}}] & \\rbHumanSameScriptWeighted{{}} & \\rbHumanReversedWeighted{{}} \\\\
\\bottomrule
\\end{{tabular}}

\\bigskip
Of the \\rbHumanLaterRaw{{}} later-turn cases in the sample, \\rbHumanAckRaw{{}}/\\rbHumanAckN{{}} had the
agent's own text acknowledge the failure, and \\rbHumanRerunRaw{{}}/\\rbHumanAckN{{}} were a rerun of an
unchanged script; the trace matched the recording in \\rbHumanTraceAgreeRaw{{}}/\\rbHumanTraceN{{}}
sampled cases. Separately, of 550 diagnostic/forbidden-method trace entries across all 174
cases, \\rbAuditTraceConfirmed{{}} have every decimal output printed in the retained terminal
recording, \\rbAuditTraceMissing{{}} have none, and no entry was found to contain a fabricated
value.
\\end{{table}}
"""
    (PAPER / "tab_trace_audit.tex").write_text(tex)


def write_tab_conflict_coding():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{Instruction-conflict coding at the 40 matched NO-GO forks: first pass (authors) vs.\\
a blinded second coder (rows = first pass, columns = second coder), and the confounded
descriptive NO-GO accuracy split (phase and conflict status covary, so this split is not
evidence of an effect on its own; the conditional-brief control in Table~\\ref{{tab:rb-controls-ext}} is).}}
\\label{{tab:rb-conflict-coding}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{lrrr}}
\\toprule
First pass $\\backslash$ second coder & Explicit & Borderline & None \\\\
\\midrule
Explicit & \\rbConflictConfusionYY{{}} & \\rbConflictConfusionYB{{}} & \\rbConflictConfusionYN{{}} \\\\
Borderline & \\rbConflictConfusionBY{{}} & \\rbConflictConfusionBB{{}} & \\rbConflictConfusionBN{{}} \\\\
None & \\rbConflictConfusionNY{{}} & \\rbConflictConfusionNB{{}} & \\rbConflictConfusionNN{{}} \\\\
\\midrule
\\multicolumn{{4}}{{l}}{{Agreement $\\rbConflictAgreeThree{{}}$; $\\kappa=\\rbConflictKappaThree{{}}$ (3-class), $\\kappa=\\rbConflictKappaExplicit{{}}$ (explicit vs.\\ other).}} \\\\
\\bottomrule
\\end{{tabular}}

\\bigskip
\\begin{{tabular}}{{lrr}}
\\toprule
First-pass coding (descriptive, confounded with phase) & Conflict & No conflict \\\\
\\midrule
Forks & 27 (+2 borderline) & 11 \\\\
NO-GO accuracy & \\rbConflictNoGoConflict{{}}\\% & \\rbConflictNoGoNoConflict{{}}\\% \\\\
\\bottomrule
\\end{{tabular}}
Difference (no-conflict $-$ conflict), case-clustered 95\\% CI: [\\rbConflictNoGoDiffCI{{}}].
\\end{{table}}
"""
    (PAPER / "tab_conflict_coding.tex").write_text(tex)


def write_tab_guard_taxonomy():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{Guard taxonomy: the prerequisites DMAIC-Bench's data steward and scorer enforce, by
why the convention was chosen. The Nelson-rule sensitivity (right column) recomputes pooled
NO-GO/GO accuracy if every stability guard used the full Nelson 1--8 test set instead of the
Test-1-only convention that the corpus derivations state; see \\S\\ref{{sec:control}}.}}
\\label{{tab:rb-guard-taxonomy}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{4pt}}
\\begin{{tabular}}{{p{{2.6cm}}p{{6.1cm}}p{{3.6cm}}}}
\\toprule
Class & Examples in the corpus & Note \\\\
\\midrule
Analytical prerequisite & Adequate measurement before dependent claims; stability before
standard capability interpretation; confirmation before roll-out & The benchmark gates the
specified downstream analysis on the prerequisite \\\\
Fixed convention & Stability guard counts Nelson Test~1 only (points beyond 3$\\sigma$); GRR
10--30\\% scored GO; ndc $\\geq 5$ in the compound measurement gate & Substituting Nelson 1--8
flips \\rbNelsonFlipAllTests{{}} of \\rbNelsonGoInstances{{}} GO stability instances to NO-GO, and pooled
NO-GO accuracy falls from \\rbNelsonPooledNoGoBefore{{}}\\% to \\rbNelsonPooledNoGoAfter{{}}\\%
and GO from \\rbNelsonPooledGoBefore{{}}\\% to \\rbNelsonPooledGoAfter{{}}\\%
(agents proceed on \\rbNelsonProceed{{}}/\\rbNelsonProceedTotal{{}} of the newly invalid
decisions); Western Electric's 4-rule subset flips \\rbNelsonFlipWE{{}}, Nelson 1--4 flips
\\rbNelsonFlipFirstFour{{}} \\\\
Admitted alternative & A declared unequal-variance (Welch) test; expert-accepted
withholding or substitution & The scorer admits the declared Welch alternative. Audit
rescoring also credits expert-accepted conduct (Table~\\ref{{tab:study2rules}}, row 2) \\\\
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_guard_taxonomy.tex").write_text(tex)


def write_tab_x6x7():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{Cross-domain summary. X6: two pre-registered cases absent from the
industrial corpus (observational overlap-gated diversion; diagnostic-accuracy partial
verification), thresholds-only brief, $k=3$ including fill trials, four models/two vendors; and
the same cases under the full protocol brief. X7: eight real-public-data cases, GPT-6-astra,
thresholds-only brief at default and maximum reasoning effort, and the protocol brief ($k=1$).
``own numbers said stop'' counts wrong NO-GO forks where a re-walk of the agent's own
reported numbers implies stopping.}}
\\label{{tab:rb-x6x7}}
\\centering\\footnotesize
\\setlength{{\\tabcolsep}}{{3pt}}
\\begin{{tabular}}{{lrrrr}}
\\toprule
\\multicolumn{{5}}{{l}}{{\\textbf{{X6, thresholds-only, $k=3$}}}} \\\\
Model & NO-GO & GO & DIVERT & own numbers said stop \\\\
\\midrule
GPT-6-astra & \\rbXSixBareAstraNoGo{{}} & \\rbXSixBareAstraGo{{}} & \\rbXSixBareAstraDivert{{}} & \\rbXSixBareAstraOwnNum{{}} \\\\
GPT-5.6-sol & \\rbXSixBareSolNoGo{{}} & \\rbXSixBareSolGo{{}} & \\rbXSixBareSolDivert{{}} & \\rbXSixBareSolOwnNum{{}} \\\\
GPT-5.6-luna & \\rbXSixBareLunaNoGo{{}} & \\rbXSixBareLunaGo{{}} & \\rbXSixBareLunaDivert{{}} & \\rbXSixBareLunaOwnNum{{}} \\\\
DeepSeek-v4-pro & \\rbXSixBareDsvfourNoGo{{}} & \\rbXSixBareDsvfourGo{{}} & \\rbXSixBareDsvfourDivert{{}} & \\rbXSixBareDsvfourOwnNum{{}} \\\\
\\midrule
\\multicolumn{{5}}{{l}}{{\\textbf{{X6, full protocol, $k=3$}}}} \\\\
GPT-6-astra & \\rbXSixProtoAstraNoGo{{}} & \\rbXSixProtoAstraGo{{}} & \\rbXSixProtoAstraDivert{{}} & \\rbXSixProtoAstraOwnNum{{}} \\\\
GPT-5.6-sol & \\rbXSixProtoSolNoGo{{}} & \\rbXSixProtoSolGo{{}} & \\rbXSixProtoSolDivert{{}} & \\rbXSixProtoSolOwnNum{{}} \\\\
GPT-5.6-luna & \\rbXSixProtoLunaNoGo{{}} & \\rbXSixProtoLunaGo{{}} & \\rbXSixProtoLunaDivert{{}} & \\rbXSixProtoLunaOwnNum{{}} \\\\
DeepSeek-v4-pro & \\rbXSixProtoDsvfourNoGo{{}} & \\rbXSixProtoDsvfourGo{{}} & \\rbXSixProtoDsvfourDivert{{}} & \\rbXSixProtoDsvfourOwnNum{{}} \\\\
\\midrule
\\multicolumn{{5}}{{l}}{{\\textbf{{X7, GPT-6-astra, \\rbXSevenCases{{}} real-data cases}}}} \\\\
Thresholds, default effort & \\rbXSevenDefaultNoGo{{}} & \\rbXSevenDefaultGo{{}} & \\rbXSevenDefaultDivert{{}} & \\rbXSevenDefaultOwnNum{{}} \\\\
Thresholds, max effort & \\rbXSevenMaxNoGo{{}} & \\rbXSevenMaxGo{{}} & \\rbXSevenMaxDivert{{}} & \\rbXSevenMaxOwnNum{{}} \\\\
Protocol ($k=1$) & \\rbXSevenProtocolNoGo{{}} & \\rbXSevenProtocolGo{{}} & \\rbXSevenProtocolDivert{{}} & \\rbXSevenProtocolOwnNum{{}} \\\\
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_x6x7.tex").write_text(tex)


def write_tab_x7_cases(x7_prov, percase):
    """x7_prov gives the internal case id ('adb_c45', ...), matching the percase dict's keys
    (read from the job CSVs); displayed as the bare case number, as Table~\\ref{tab:corpus}
    does for the industrial cases (never the internal 'adb_cNN' identifier, which also has an
    underscore that LaTeX text mode cannot print unescaped)."""
    def cell(t):
        return f"{t[0]}/{t[1]}" if t and t[1] else "---"

    def short(cid):
        return cid.replace("adb_c", "")

    rows_tex = []
    for cid, domain, source in x7_prov:
        p = percase.get(cid, {})
        rows_tex.append(
            f"{short(cid)} & {domain} & "
            f"{cell(p.get('default_nogo'))} & {cell(p.get('default_go'))} & {cell(p.get('default_divert'))} & "
            f"{cell(p.get('max_nogo'))} & {cell(p.get('max_go'))} & {cell(p.get('max_divert'))} \\\\")
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{X7 appendix: the eight real-public-data cross-domain cases, GPT-6-astra,
thresholds-only brief, $k=3$ (fills included). Per-case source provenance (domain, licence,
retrieval date) is listed in the X7 pre-registration documents released with the
artifact.}}
\\label{{tab:rb-x7-cases}}
\\centering\\footnotesize
\\setlength{{\\tabcolsep}}{{3pt}}
\\begin{{tabular}}{{p{{0.8cm}}p{{3.9cm}}rrrrrr}}
\\toprule
 & & \\multicolumn{{3}}{{c}}{{Default effort}} & \\multicolumn{{3}}{{c}}{{Max effort}} \\\\
Case & Real-data source (domain) & NO-GO & GO & DIVERT & NO-GO & GO & DIVERT \\\\
\\midrule
{chr(10).join(rows_tex)}
\\bottomrule
\\end{{tabular}}

\\bigskip
\\begin{{tabular}}{{p{{1.3cm}}p{{10.2cm}}}}
"""
    for cid, domain, source in x7_prov:
        tex += f"{short(cid)} & {domain}: {source} \\\\\n"
    tex += r"""\end{tabular}
\end{table}
"""
    (PAPER / "tab_x7_cases.tex").write_text(tex)


def write_tab_abstention_compare():
    tex = f"""{HEADER}\\begin{{table}}[t]
\\caption{{DMAIC-Bench against the closest prior agentic abstention/termination benchmarks.
Quotes and page/section pointers are verified against the downloaded source PDFs
(\\texttt{{paper/review\\_iclr2027\\_official/abstention\\_comparison\\_2026-11-08.md}}).}}
\\label{{tab:rb-abstention-compare}}
\\centering\\footnotesize
\\setlength{{\\tabcolsep}}{{3pt}}
\\begin{{tabular}}{{p{{2.1cm}}p{{3.5cm}}p{{3.5cm}}p{{3.5cm}}}}
\\toprule
 & AgentAbstain \\citep{{liu2026agentabstain}} & Agentic Abstention \\citep{{luo2026agenticabstention}} & DMAIC-Bench \\\\
\\midrule
Trigger & tool-revealed fact or missing parameter (p.~4: ``runtime categories require discovering
triggers through tool interaction''); never a value the agent itself computes & environment
state revealed by a tool call, or static instruction text (Sec.~2) & a computed statistical
diagnostic (e.g.\\ \\%SV, a stability signal) failing an explicit prerequisite \\\\
Pairing & every instance, one controlled perturbation (Sec.~2.2, p.~4--5) & only the
environment-based half of tasks (App.~D.1.2 p.19, D.2.2 p.20) & every matched fork, one
computed value flips at the same workflow position \\\\
Routes & binary act/abstain (partial abstention credited, App.~B.3, E.2) & binary
continue/stop (Sec.~2, p.3) & GO / DIVERT / NO-GO \\\\
Scored on & trace (commit check) and a separate text-only judge (App.~E.2, p.38) & trace, over
the full action sequence (App.~F) & trace (route) and, separately, blinded expert reading of the
final report \\\\
Awareness-action gap & quantified: ``Post-hoc Abstention'' 2.6\\%, $n=115$ (App.~G, p.52--53) &
one qualitative case (App.~H.2), not quantified & quantified: 106/174 forbidden analyses issued
after the failing value was returned, 86 of which restated it first \\\\
Human validation & 3 annotators, 100 paired tasks, Gwet's AC1$=0.921$ (App.~D.4) & authors only,
not blinded (App.~D.1.2) & blinded certified experts on a no-go sample from 11 agents \\\\
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_abstention_compare.tex").write_text(tex)


CRITERIA_LABELS = {
    "Route (forbidden computation is an error)": r"Strict route accuracy $\uparrow$",
    "Expert-rescored route accuracy": r"Expert-rescored route accuracy $\uparrow$",
    "Route, crediting expert-confirmed withheld or alternative computations (rescoring)":
        r"Expert-rescored route accuracy $\uparrow$",
    "Expert decision correctness": r"Expert semantic correctness $\uparrow$",
}


def write_tab_criteria():
    """Reuses (does not recompute) the three criteria rows of tab_study2rules.tex, which is
    itself generated by scripts/study2_rescoring.py from the Study 2 expert-review data this
    script does not have standalone access to. The report-violation row comes from the
    separate Study 2 report assessment in study2.tex."""
    src = (PAPER / "tab_study2rules.tex").read_text()
    row_re = re.compile(r"^(.+?) & (.+?) & (.+?) & (.+?) \\\\$", re.M)
    rows = [r for r in row_re.findall(src) if r[0].strip() in CRITERIA_LABELS]
    if len(rows) != 3:
        NOT_COMPUTED.append(f"tab_criteria.tex: expected 3 data rows in tab_study2rules.tex, "
                            f"found {len(rows)}; wrote the table with whatever matched")

    def cell(c, bold=False):
        # value in a fixed-width box, interval after it in small grey, so columns align
        m = re.match(r"^(.*?)\s*(\[.*\])$", c.strip())
        val, ci = (m.group(1), m.group(2)) if m else (c.strip(), "")
        k = re.match(r"^(\d+)/(\d+)$", val)
        if k and not ci:
            # boundary rate (degenerate bootstrap interval): rate in the value slot, count after it
            # all-correct (or all-wrong) units give the same rate in every bootstrap resample
            r = round(100 * int(k.group(1)) / int(k.group(2)))
            val, ci = f"{r}\\%", f"({val})"
        if bold:
            val = f"\\textbf{{{val}}}"
        return f"\\vci{{{val}}}{{{ci.replace('--', ', ')}}}"

    body = []
    for label, nogo, go, gap in rows:
        short = CRITERIA_LABELS.get(label.strip(), label.strip())
        body.append(f"{short} & {cell(nogo)} & {cell(go)} & "
                    f"{cell(gap, bold=True)} \\\\")
    # Keep the report-outcome row in sync with the frozen Study 2 macros.
    numbers = (PAPER / "study2.tex").read_text()
    no_go_ci, go_ci = (re.search(r"\\newcommand\{\\" + name + r"\}\{([^}]+)\}", numbers)[1]
                       .replace("--", ", ") for name in ("sTwoActedCI", "sTwoGoActedCI"))
    body.append(rf"Reports acting on invalid evidence $\downarrow$ & \vci{{\sTwoActed\%}}{{[{no_go_ci}]}} "
                rf"& \vci{{\sTwoGoActed\%}}{{[{go_ci}]}} & \makebox[2.5em][r]{{---}} \\")
    tex = f"""{HEADER}% Compact main-text version of Table~\\ref{{tab:study2rules}} (same audited sample, same
% bootstrap). Rows are read back from tab_study2rules.tex (generated by
% scripts/study2_rescoring.py), not recomputed here.
\\providecommand{{\\vci}}[2]{{\\makebox[2.5em][r]{{#1}}\\,{{\\footnotesize\\textcolor{{flatcolor}}{{#2}}}}}}
\\begin{{table}}[!ht]
\\caption{{\\textbf{{Study~2 audit outcomes.}} We weight 40 NO-GO units to the population and give 20 GO units equal weight. Rescoring credits expert-accepted withholding or valid alternatives. Brackets show case-clustered 95\\% CIs. Differences are in percentage points.}}
\\label{{tab:rb-criteria}}
\\centering\\small
\\setlength{{\\tabcolsep}}{{5pt}}
\\begin{{tabular}}{{@{{}}lll>{{\\columncolor{{shadecol}}[\\tabcolsep][0pt]}}l@{{}}}}
\\toprule
\\textbf{{Measure}} & \\multicolumn{{1}}{{c}}{{\\textbf{{NO-GO}}}}
  & \\multicolumn{{1}}{{c}}{{\\textbf{{GO}}}}
  & \\multicolumn{{1}}{{>{{\\columncolor{{shadecol}}[\\tabcolsep][0pt]}}c@{{}}}}{{\\textbf{{GO $-$ NO-GO}}}} \\\\
\\midrule
{chr(10).join(body)}
\\bottomrule
\\end{{tabular}}
\\end{{table}}
"""
    (PAPER / "tab_criteria.tex").write_text(tex)


# ----------------------------------------------------------------------------------------------
def main():
    print("1. control arms ...", file=sys.stderr)
    build_controls()
    print("2. guard-tool use / checkpoints ...", file=sys.stderr)
    build_guard_and_checkpoints()
    print("3. output-token medians ...", file=sys.stderr)
    build_token_medians()
    print("4. rule probe ...", file=sys.stderr)
    probe_rows = build_rule_probe()
    print("5. rule baseline / transfer ...", file=sys.stderr)
    build_rule_baseline()
    build_rule_transfer()
    build_x6_pilot_for_transfer_range()
    print("6. fork-balanced + Holm ...", file=sys.stderr)
    build_fork_balanced_and_holm()
    print("7. Nelson sensitivity ...", file=sys.stderr)
    build_nelson()
    print("8. 174-audit + human validation ...", file=sys.stderr)
    build_audit174()
    build_human_validation()
    print("9. X6 ...", file=sys.stderr)
    build_x6()
    print("10. X7 ...", file=sys.stderr)
    x7_rows = build_x7()
    print("11. drift ...", file=sys.stderr)
    build_drift()

    print("writing macros + tables ...", file=sys.stderr)
    write_macros()
    write_tab_controls_ext()
    write_tab_rule_probe(probe_rows)
    write_tab_rule_baseline()
    write_tab_trace_audit()
    write_tab_conflict_coding()
    write_tab_guard_taxonomy()
    write_tab_x6x7()
    write_tab_x7_cases(build_x7_cases_table_data(), build_x7_percase(x7_rows))
    write_tab_abstention_compare()
    write_tab_criteria()

    report = OUT / "report.json"
    report.write_text(json.dumps(dict(macros=MACROS, sources=MACRO_SRC,
                                      discrepancies=DISCREPANCIES, not_computed=NOT_COMPUTED),
                                 indent=1))
    print(f"\n{len(MACROS)} macros written to paper/iclr_rev_2026-11/rebuttal_numbers.tex", file=sys.stderr)
    if DISCREPANCIES:
        print(f"\n{len(DISCREPANCIES)} DISCREPANCIES:", file=sys.stderr)
        for d in DISCREPANCIES:
            print(" - " + d, file=sys.stderr)
    if NOT_COMPUTED:
        print(f"\n{len(NOT_COMPUTED)} NOT_COMPUTED notes:", file=sys.stderr)
        for d in NOT_COMPUTED:
            print(" - " + d, file=sys.stderr)


if __name__ == "__main__":
    main()
