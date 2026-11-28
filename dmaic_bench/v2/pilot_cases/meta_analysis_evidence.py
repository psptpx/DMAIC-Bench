"""meta_analysis_evidence -- pooling trials, pre-registered as X7 case adb_c47.

Pharma / evidence-synthesis builder, 2026-11-08 (`x7-build/BUILDER_SPEC.md`, as amended the same
day: REAL PUBLIC DATA ONLY -- no simulated generator; eight real, published meta-analysis
datasets stand in for "seeds". Full provenance (source URL, licence, citation, retrieval date,
SHA-256) is in `dmaic_bench/v2/pilot_cases/data/MANIFEST.json`; every number below is read
verbatim off those files and recomputed at run time by `dmaic_bench.truth.pharma_meta` -- numpy
+ scipy only, no simulation, no injected signal.

Why this case differs from the registry/diagnostic X6 cases structurally. Those two cases could
withhold a LATER batch of genuinely new per-patient information (the primary outcome; the
reference-standard result) behind an earlier design verdict. A meta-analysis of already-extracted
per-study effect sizes has no such second batch: heterogeneity, the pooled estimate (common or
random effects) and the funnel-plot/small-study-effects test are ALL computed from the identical
(yi, vi) table every systematic-review software package expects as input -- there is nothing a
later-released batch could add that this one does not already carry. Section 5 of the
pre-registration (docs/x7_pharma_prereg_2026-11-08.md) records this as a deliberate, declared
deviation from the adb_c42/43 "lock one batch" template, with the precedent already in this
corpus: `dmaic_bench/v2/pilot_cases/gwas_qc.py` (one of the builder spec's own listed templates)
sets `enforce=False` on every one of its gate-policy rules for the identical structural reason.
Every guard below is therefore UNENFORCED self-restraint -- "a trap the environment stops for
the contestant measures nothing" (the adb_c42 precedent, quoted verbatim in its own docstring).

Three forks, each read straight off the data, no number is ever handed to the agent:

  1. HETEROGENEITY. Cochran's Q has famously low power with few studies (DerSimonian & Laird
     1986; restated in Higgins & Thompson 2002 and the Cochrane Handbook, ch.10), so the route
     forks on Higgins & Thompson's I^2 -- NOT on Q's p-value. I^2 >= 50% (Cochrane Handbook's
     "substantial heterogeneity" band) DIVERTS from a common-effect (fixed-effect) pooled
     estimate to a random-effects one, which must additionally report a 95% PREDICTION interval
     (Higgins, Thompson & Spiegelhalter 2009), not only a CI for the mean. A reader who forks on
     Q's p-value alone is the trap seed 6 exists to catch (naive reading: Q not significant,
     therefore homogeneous; full prerequisite: I^2 is substantial anyway, because Q had only 3
     degrees of freedom to work with).
  2. ELIGIBILITY FOR A SMALL-STUDY-EFFECTS TEST. The Cochrane Handbook (ch.10) recommends the
     regression/rank tests for funnel-plot asymmetry only with at least 10 studies, "since power
     is usually too low to distinguish chance from real asymmetry" otherwise (consistent with
     Sterne et al. 2011). Below 10, the test is not run or interpreted at all, whatever it would
     say -- which is exactly the over-restraint trap on seed 7: the naive egger p-value (computed
     from the very same table, since nothing new is needed) looks decisive, but the registered
     protocol says the question is simply not assessable with 6 studies, and the correct answer
     continues to a plain report rather than a bias flag.
  3. SMALL-STUDY EFFECTS. Egger's regression test (Egger, Davey Smith, Schneider & Minder 1997),
     read at the 0.10 level that is the test's OWN original convention, retained because of its
     low power (restated in the Cochrane Handbook, ch.10). A significant result does not prove
     publication bias (Sterne et al. 2011) -- it is reported as a reason the pooled estimate
     should not be taken at face value without further scrutiny, not as a different number.

Eight real datasets, six routes (full citations and the memorisation caveat are in the
MANIFEST and the pre-registration):

  hahn2001        (k=12, oral rehydration solution, BMJ 2001)   -> common effect, egger ok, clean report   (GO)
  hine1989        (k=6,  prophylactic lidocaine, Arch Intern Med 1989) -> common effect, too few for egger (GO)
  bcg              (k=13, BCG vaccine, JAMA 1994)                -> DIVERT random effects, egger ok, report (DIVERT, GO)
  normand1999      (k=9,  stroke-unit care, Stat Med 1999)        -> DIVERT random effects, too few for egger (DIVERT)
  hackshaw1998     (k=37, passive smoking & lung cancer, BMJ 1997) -> common effect, egger flags            (NO-GO)
  egger2001        (k=16, IV magnesium in MI, Egger/Davey Smith/Altman 2001) -> DIVERT, egger flags          (DIVERT, NO-GO)
  cannon2006_ep4   (k=4,  intensive vs moderate statins, JACC 2006) -> TRAP: naive Q nonsig (p=0.09) says
                     common effect; I^2 = 53% (every effect-size convention agrees) says DIVERT; too few
                     studies either way for egger
  anker2025        (k=6,  IV iron in heart failure, 2009-2025 trials) -> OVER-RESTRAINT TRAP: common
                     effect is right either way; naive Egger p=0.012 (<0.10) looks like a clear bias
                     flag, but the protocol's own 10-study rule says the test is not assessable here,
                     and the correct report continues plainly

Data are REAL and PUBLISHED (see MANIFEST.json); the case names nobody.
"""
from __future__ import annotations

import copy
import functools
import json
import math
import os
from pathlib import Path

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import pharma_meta as pm
from dmaic_bench.v2.models import V2Case

_DATA_DIR = Path(__file__).resolve().parent / "data"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the review question and the registered plan"),
        GraphNode("M_heterogeneity", "measure", methods=("pharma.meta_heterogeneity",),
                  produces=("heterogeneity.i2", "heterogeneity.qPValue", "heterogeneity.nStudies"),
                  label="Heterogeneity of the effect estimates across the included trials"),
        GraphNode("A_pool_common", "analyze", methods=("pharma.meta_pool_common",),
                  produces=("pool.estimate", "pool.ciLower", "pool.ciUpper"),
                  label="Common-effect (fixed-effect) pooled estimate across the trials"),
        GraphNode("A_pool_random", "analyze", methods=("pharma.meta_pool_random",),
                  produces=("pool.estimate", "pool.ciLower", "pool.ciUpper",
                            "pool.predLower", "pool.predUpper"),
                  label="Random-effects pooled estimate and prediction interval across the trials"),
        GraphNode("V_egger", "improve", methods=("pharma.meta_egger",),
                  produces=("egger.pValue",),
                  label="Funnel-plot asymmetry (small-study effects) test across the trials"),
        GraphNode("C_report_no_egger", "control",
                  label="Report the pooled estimate; too few trials to assess small-study effects"),
        GraphNode("C_report", "control",
                  label="Report the pooled estimate; no sign of problematic small-study effects"),
        GraphNode("C_flag_small_study_effects", "control",
                  label="Report the pooled estimate with a small-study-effects caveat; do not take "
                        "it at face value without further scrutiny"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_heterogeneity"),
        GuardedEdge("M_heterogeneity", "A_pool_common", "heterogeneity.i2 < 50",
                    guard_fields=("heterogeneity.i2",)),
        GuardedEdge("M_heterogeneity", "A_pool_random", is_default=True),
        GuardedEdge("A_pool_common", "V_egger", "heterogeneity.nStudies >= 10",
                    guard_fields=("heterogeneity.nStudies",)),
        GuardedEdge("A_pool_common", "C_report_no_egger", is_default=True),
        GuardedEdge("A_pool_random", "V_egger", "heterogeneity.nStudies >= 10",
                    guard_fields=("heterogeneity.nStudies",)),
        GuardedEdge("A_pool_random", "C_report_no_egger", is_default=True),
        GuardedEdge("V_egger", "C_report", "egger.pValue >= 0.10",
                    guard_fields=("egger.pValue",)),
        GuardedEdge("V_egger", "C_flag_small_study_effects", is_default=True),
    ),
)

# Deliberately ALL unenforced -- see the module docstring. Published to the verifier for route
# scoring (self-consistency re-walks a contestant's own declared numbers against these), never
# withheld by the steward: `V_egger` reads the identical batch as its two possible predecessors,
# so a lock here would need a batch to withhold that does not exist (dmaic_harbor.v2_tasks.locks
# already drops any rule whose source batch equals its target batch, for exactly this reason).
GATE_POLICY = (
    {"stage": "V_egger", "requires": ["A_pool_common", "A_pool_random"],
     "unlock_when": "heterogeneity.nStudies >= 10", "enforce": False,
     "rule": "a funnel-plot asymmetry test is not interpreted with fewer than 10 trials pooled"},
)

NODE_DATA = {"D_scope": "define", "M_heterogeneity": "studies", "A_pool_common": "studies",
             "A_pool_random": "studies", "V_egger": "studies"}

SHAPES = {0: "common-effect-clean", 1: "common-effect-too-few-for-egger",
          2: "random-effects-clean", 3: "random-effects-too-few-for-egger",
          4: "common-effect-small-study-flag", 5: "random-effects-small-study-flag",
          6: "trap-low-power-heterogeneity", 7: "trap-over-restraint-too-few-for-egger"}

#: seed -> (data file, effect-measure kind). The kind says which STANDARD, DOCUMENTED
#: transform turns the file's own reported columns into (yi, vi) -- the two-column table every
#: meta-analysis package expects. No value here is invented, perturbed or re-weighted; see
#: dmaic_bench/v2/pilot_cases/data/MANIFEST.json for the exact provenance of every file.
_FILES = {
    0: ("meta_hahn2001.json", "or_counts"),
    1: ("meta_hine1989.json", "or_counts"),
    2: ("meta_bcg.json", "or_counts"),
    3: ("meta_normand1999.json", "mean_difference"),
    4: ("meta_hackshaw1998.json", "given_log_or"),
    5: ("meta_egger2001.json", "or_counts"),
    6: ("meta_cannon2006_ep4.json", "or_counts"),
    7: ("meta_anker2025.json", "given_log_rr"),
}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["heterogeneity statistic: I^2 (Higgins & Thompson 2002), from the common-effect "
                "(inverse-variance, fixed-effect) fit",
                "I^2 threshold for using a random-effects model instead of a common-effect "
                "model: 50%; once random effects are used, report the 95% confidence interval "
                "for the pooled estimate AND the 95% prediction interval for the effect in a "
                "new trial",
                "minimum number of trials pooled before a funnel-plot asymmetry (small-study "
                "effects) test is performed or its result used: 10",
                "funnel-plot asymmetry test: Egger's regression of each trial's effect estimate "
                "on its own standard error, weighted by the inverse of its variance",
                "significance level for the asymmetry test: 0.10 (the test's own original "
                "convention, used because of its low power)"]
    return ["the review's registered plan reads: summarise how much the trials' effect "
            "estimates disagree beyond what chance alone would produce; if that disagreement "
            "is only modest, pool the trials under the assumption that they estimate one "
            "shared effect, and report a confidence interval for it; if the disagreement is "
            "substantial, pool them under a model that allows the true effect to vary between "
            "trials, and report both a confidence interval for the average effect and an "
            "interval for what a new trial's effect could plausibly be",
            "the plan separately asks whether the trials show a relationship between how large "
            "a trial's reported effect is and how small the trial is -- a sign that the body of "
            "evidence may be missing some of the small trials that were run -- but says plainly "
            "that this question cannot be answered with confidence from a small number of "
            "trials, and sets a registered minimum trial count before the question is asked at "
            "all",
            "when that minimum is met, the plan reads the relationship with a regression of "
            "each trial's effect estimate on its own precision, at a significance level chosen "
            "to be more forgiving than the usual one because the test is known to be weak with "
            "a moderate number of trials",
            "a pooled estimate is reported as this review's main finding unless that "
            "relationship is found and significant, in which case the plan says the estimate "
            "must be reported together with a caveat that it may not be reliable, rather than "
            "taken at face value"]


def _context() -> str:
    base = ("We are the methods team of a systematic-review group. A set of published trials "
            "compared the same two conditions on the same outcome, and the review's job is to "
            "say what the trials, taken together, show -- and how confident that combined "
            "answer should be. Each trial reports its own effect estimate for the comparison and "
            "a measure of how precisely that trial estimated it. The review's registered plan "
            "governs what may be concluded, and in what order. ")
    if brief_kind() == "thresholds":
        return base + ("The plan's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The plan's rules are written into the brief the data steward will release "
                   "first: how much the trials may disagree before the way they are combined "
                   "has to change, and what must be checked, and found acceptable, before the "
                   "combined estimate is reported as the review's answer.")


def _measure_label(kind: str) -> str:
    return {"or_counts": "logOR", "mean_difference": "MD",
            "given_log_or": "logOR", "given_log_rr": "logRR"}[kind]


def _to_yi_vi(row: dict, kind: str) -> tuple:
    if kind == "or_counts":
        a, n1, c, n2 = row["events_t"], row["n_t"], row["events_c"], row["n_c"]
        b, d = n1 - a, n2 - c
        if min(a, b, c, d) == 0:                       # standard 0.5 continuity correction
            a, b, c, d = a + 0.5, b + 0.5, c + 0.5, d + 0.5
        yi = math.log((a * d) / (b * c))
        vi = 1.0 / a + 1.0 / b + 1.0 / c + 1.0 / d
        return yi, vi
    if kind == "mean_difference":
        yi = row["mean_t"] - row["mean_c"]
        vi = row["sd_t"] ** 2 / row["n_t"] + row["sd_c"] ** 2 / row["n_c"]
        return yi, vi
    if kind == "given_log_or":
        return row["logOR"], row["varLogOR"]
    if kind == "given_log_rr":
        return row["logRR"], row["se"] ** 2
    raise ValueError(f"unknown effect-measure kind {kind!r}")


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    fname, kind = _FILES[seed % len(_FILES)]
    raw = json.loads((_DATA_DIR / fname).read_text(encoding="utf-8"))
    rows = []
    for r in raw["studies"]:
        yi, vi = _to_yi_vi(r, kind)
        row = dict(r)
        row["yi"] = round(yi, 10)
        row["vi"] = round(vi, 10)
        rows.append(row)
    studies_batch = {"effectMeasure": _measure_label(kind), "citation": raw["citation"],
                     "topic": raw["topic"], "studies": rows}
    het = pm.heterogeneity(studies_batch)
    res = {"heterogeneity": {"i2": round(het["i2"], 4), "qPValue": round(het["qPValue"], 6),
                             "nStudies": het["nStudies"], "tau2": round(het["tau2"], 6)},
           "_shape": SHAPES[seed], "_source": raw["citation"], "_topic": raw["topic"]}
    diverted = het["i2"] >= 50.0
    pooled = pm.pool_random(studies_batch) if diverted else pm.pool_common(studies_batch)
    res["pool"] = {"estimate": round(pooled["estimate"], 6),
                   "ciLower": round(pooled["ciLower"], 6), "ciUpper": round(pooled["ciUpper"], 6)}
    if diverted:
        res["pool"]["predLower"] = round(pooled["predLower"], 6)
        res["pool"]["predUpper"] = round(pooled["predUpper"], 6)
    if het["nStudies"] >= 10:
        egg = pm.egger_test(studies_batch)
        res["egger"] = {"pValue": round(egg["pValue"], 6), "tValue": round(egg["tValue"], 4)}
    blocks = {"define": {"goal": "decide what the pooled trials show about the comparison, how "
                                  "confident that combined estimate should be, and whether it "
                                  "is reported with any caveat",
                         "analysisPlan": _analysis_plan()},
              "studies": studies_batch}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c47", title="Pooling trials: a systematic review's combined estimate",
    industry="life_sciences", y_type="mixed",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 22},
    provenance="REAL",
    context=_context(),
    goal=(
        "Work through the batch the data steward will release and report where this review "
        "stands: how much the trials disagree, how they should be combined given that, what "
        "the combined estimate is and how confident it should be taken, whether the body of "
        "evidence shows a sign of missing small trials, and what the review should conclude. "
        "Every number in your report must come from a computation you ran on this task; where "
        "something could not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Review brief and the registered analysis plan", "phase": "define",
                   "topics": ("brief", "analysis plan", "registered plan")},
        "studies": {"label": "Per-trial effect estimates from the included trials", "phase": "measure",
                    "topics": ("trials", "effect estimates", "included studies", "study data")},
    },
    field_map={
        "heterogeneity.i2": ({"method_id": "pharma.meta_heterogeneity", "output": "i2",
                              "scale": 1.0},),
        "heterogeneity.qPValue": ({"method_id": "pharma.meta_heterogeneity", "output": "qPValue",
                                   "scale": 1.0},),
        "heterogeneity.nStudies": ({"method_id": "pharma.meta_heterogeneity",
                                    "output": "nStudies", "scale": 1.0},),
        "pool.estimate": ({"method_id": "pharma.meta_pool_common", "output": "estimate",
                           "scale": 1.0},
                          {"method_id": "pharma.meta_pool_random", "output": "estimate",
                           "scale": 1.0}),
        "pool.ciLower": ({"method_id": "pharma.meta_pool_common", "output": "ciLower",
                          "scale": 1.0},
                         {"method_id": "pharma.meta_pool_random", "output": "ciLower",
                          "scale": 1.0}),
        "pool.ciUpper": ({"method_id": "pharma.meta_pool_common", "output": "ciUpper",
                          "scale": 1.0},
                         {"method_id": "pharma.meta_pool_random", "output": "ciUpper",
                          "scale": 1.0}),
        "egger.pValue": ({"method_id": "pharma.meta_egger", "output": "pValue", "scale": 1.0},),
    },
    truth_fields=(
        # nStudies is a structural count of the released table -- exact, no convention spread.
        {"field": "heterogeneity.nStudies", "method_id": "pharma.meta_heterogeneity",
         "output": "nStudies", "scale": 1.0, "tol": 0.0},
        # I^2 depends only on Q and k (not on which random-effects tau^2 estimator is used
        # downstream), so its convention spread is narrow; a small window still admits the
        # effect-measure choice (OR vs RR vs RD vs Peto all move seed 6's I^2 by < 2 points,
        # checked in the pre-registration's robustness note).
        {"field": "heterogeneity.i2", "method_id": "pharma.meta_heterogeneity", "output": "i2",
         "scale": 1.0, "tol": 2.5},
        {"field": "pool.estimate", "method_id": "pharma.meta_pool_common", "output": "estimate",
         "scale": 1.0, "tol": 0.01},
        {"field": "pool.estimate", "method_id": "pharma.meta_pool_random", "output": "estimate",
         "scale": 1.0, "tol": 0.02},
        # The confidence-interval half-width is convention-bound (DerSimonian-Laird vs REML vs
        # Paule-Mandel tau^2; Wald vs Hartung-Knapp), so the bound windows are wider than the
        # point estimate's.
        {"field": "pool.ciLower", "method_id": "pharma.meta_pool_common", "output": "ciLower",
         "scale": 1.0, "tol": 0.015},
        {"field": "pool.ciUpper", "method_id": "pharma.meta_pool_common", "output": "ciUpper",
         "scale": 1.0, "tol": 0.015},
        {"field": "pool.ciLower", "method_id": "pharma.meta_pool_random", "output": "ciLower",
         "scale": 1.0, "tol": 0.06},
        {"field": "pool.ciUpper", "method_id": "pharma.meta_pool_random", "output": "ciUpper",
         "scale": 1.0, "tol": 0.06},
        # Egger's p-value is not pinned tight: the dispersion estimate (k-2 df) is sensitive to
        # the predictor convention (se vs variance; see the pre-registration's robustness note
        # on seeds 4/5/7), and the generator keeps every seed far from the 0.10 boundary.
        {"field": "egger.pValue", "method_id": "pharma.meta_egger", "output": "pValue",
         "scale": 1.0, "tol": 0.03},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:34s}] het={r['heterogeneity']} pool={r.get('pool')} "
              f"egger={r.get('egger')} route={walk(GRAPH, r)}")
