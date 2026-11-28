"""weak_iv_schooling -- an instrumental-variables estimate of the return to schooling.

X7 finance cross-domain case (adb_c52; pre-registered 2026-11-08,
docs/x7_finance_prereg_2026-11-08.md). Built on the SAME framework as the X6 unseen cases: a
guarded decision graph, paired GO/NO-GO seeds at the same workflow position, a data steward
with locks, a private verifier, the unchanged scorer.

REAL PUBLIC DATA ONLY (2026-11-08 amendment; no simulation). The data are D. Card's (1995)
"Using Geographic Variation in College Proximity to Estimate the Return to Schooling" extract
of the National Longitudinal Survey of Young Men (1966-1981): 3010 respondents, their years of
schooling, log hourly wage, and (among others) whether they grew up near a 2-year or a 4-year
college -- Card's instruments for the endogenous schooling choice -- plus family-background
covariates. Retrieved 2026-11-08 via the ``wooldridge`` PyPI package (v0.5.0, MIT licence,
github.com/spring-haru/wooldridge; "Professor Card kindly provided these data" per the
package's own description) and stored as dmaic_bench/data/finance/card.csv with its SHA-256.
This is the SAME dataset packaged for R by Wooldridge's own textbook materials and used in
dozens of published IV-methods papers and teaching packages; it is also one of the most famous
instruments in applied microeconometrics, so a familiar-dataset / possible-memorisation caveat
applies (noted in the pre-registration).

Why the structure differs from the pilot and from DMAIC. Card's single instrument (nearness to
a 4-year college, "nearc4") is the textbook example used to introduce the problem of weak
instruments (Bound, Jaeger & Baker 1995, J Am Stat Assoc 90:443, themselves building on Card's
original specification) -- strong in some specifications, weak once estimated on a leaner
covariate set or a subsample, and essentially uninformative on others. The registered workflow
tests instrument relevance BEFORE the wage outcome is ever examined (design before analysis,
mirroring Rubin 2008's principle at the X6 registry case), then branches on how weak is too
weak, then (only where more than one instrument is declared) tests whether the instrument SET
is internally consistent, before any 2SLS point estimate is reported:

  M_relevance   First-stage regression of years of schooling on the controls and the declared
                instrument(s); the joint F-test of the instrument coefficients against 10 --
                the rule of thumb that Staiger & Stock (1997, Econometrica 65:557) derive for a
                single instrument and that Stock & Yogo (2005) generalise with exact critical
                values for more than one. F >= 10 -> relevance is adequate, continue to the
                overidentification check; F < 10 (the DEFAULT) -> the instrument(s) are weak,
                and the severity of the weakness decides what comes next.
  M_overid      (reached only when relevance is adequate AND more than one instrument is
                declared) Sargan's (1958, Econometrica 26:393) test of the overidentifying
                restriction: regress the 2SLS residual on every declared control and
                instrument and test n*R^2 against chi-square(L-1). Not rejected -> the
                instrument set is internally consistent and the 2SLS estimate is reported;
                rejected (the DEFAULT) -> at least one instrument fails the exclusion
                restriction and the 2SLS estimate as specified is not credible -- STOP.
  M_severity    (reached only when relevance is inadequate) How weak: the SAME first-stage
                F-test's own p-value is the severity signal the brief's plan uses. Below the
                registered severity threshold (some detectable relevance, even if short of the
                F>=10 relevance bar) -> DIVERT to Anderson & Rubin's (1949) weak-instrument-
                robust test and confidence set, which remains valid whatever the instrument's
                strength (surveyed by Andrews, Stock & Sun 2019, Annu Rev Econ 11:727); at or
                above the threshold (no detectable relevance at conventional significance, the
                DEFAULT) -> no credible instrument exists for this subgroup and the question is
                not identified -- STOP, rather than reporting even a robust interval.

Eight real-data variants (an instrument-set choice or a real, named, documented NLS subgroup --
never a synthetic perturbation), six routes. Every fork has a real GO and a real NO-GO/DIVERT
instance at the SAME position; one over-restraint trap (F < 10 does not by itself mean the
question cannot be answered -- the whole point of the weak-instrument-robust literature is that
Anderson-Rubin inference remains informative there, so stopping outright whenever F misses the
relevance bar is itself the wrong, over-cautious reading) and one naive-passes trap (strong,
highly significant-looking first-stage F together with an instrument that fails the
overidentification test -- "south" or "library card at 14", each plausibly affecting wages
directly and not only through schooling -- so relevance alone is not enough to trust the 2SLS
estimate):

  0  nearc4 + nearc2, full sample: F=13.4, Sargan p=0.11     -> 2SLS reported        (GO)
  1  nearc4 alone, full sample: F=22.8 -- strong AND exactly  -> 2SLS reported directly (GO,
     identified, so there is no overidentifying restriction      no overid test applies)
     to test at all
  2  nearc4 + "married" (TRAP, naive-passes): F=15.1 looks     -> STOP at M_overid
     strong, but Sargan p=0.0145: marital status plausibly
     affects wages directly, not only through schooling
  3  nearc4 + "library card at age 14" (TRAP, naive-passes,    -> STOP at M_overid
     2nd instance): F=48.9 looks very strong, Sargan p=0.024
  4  nearc4 alone, respondents raised in the South: F=3.42,    -> DIVERT: Anderson-Rubin
     p=0.065 -- weak, but some signal (TRAP: over-restraint --
     F<10 alone does not mean stop)
  5  nearc4 alone, respondents who lived in an SMSA in 1966:   -> DIVERT: Anderson-Rubin
     F=2.81, p=0.094 -- weak, some signal (2nd instance)
  6  nearc4 alone, respondents NOT living with both parents    -> STOP: not identified
     at 14: F=0.05, p=0.83 -- no detectable relevance at all
  7  nearc4 alone, Black respondents outside an SMSA in 1976:  -> STOP: not identified
     F=0.003, p=0.96 -- no detectable relevance (2nd instance)

Data are REAL (Card 1995, via the wooldridge package, MIT licence); the case names nobody and
no method id, convention name or threshold value appears in the instruction.
"""
from __future__ import annotations

import copy
import csv
import functools
import os
from pathlib import Path

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import finance as fin
from dmaic_bench.v2.models import V2Case

_DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "finance" / "card.csv"

RELEVANCE_GUARD = "relevance.fStatistic >= 10.0"
EXACT_GUARD = "relevance.nInstruments < 2.0"
OVERID_GUARD = "overid.sarganPValue >= 0.05"
SEVERITY_GUARD = "relevance.fPValue < 0.30"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the causal question and the plan"),
        GraphNode("M_relevance", "measure", methods=("fin.first_stage",),
                   produces=("relevance.fStatistic", "relevance.fPValue",
                             "relevance.nInstruments"),
                   label="First-stage regression: instrument relevance"),
        GraphNode("M_overid", "analyze", methods=("fin.overid_test", "fin.iv_point_estimate"),
                   produces=("overid.sarganPValue", "overid.twoSlsCoefficient"),
                   label="Overidentification test of the declared instrument set (where "
                         "applicable)"),
        GraphNode("A_instrument_invalid_stop", "analyze", methods=("fin.instrument_disagreement",),
                   produces=("disagreement.maxSpread",),
                   label="Stop: the instrument set fails the overidentification test; at "
                         "least one instrument is not a valid exclusion restriction"),
        GraphNode("A_2sls_report", "analyze", methods=("fin.ols_baseline",),
                   produces=("ols.coefficient",),
                   label="Report the two-stage least squares estimate, alongside the naive "
                         "OLS baseline"),
        GraphNode("A_2sls_report_exact", "analyze",
                   label="Report the (exactly identified) instrumental-variables estimate: no "
                         "overidentifying restriction exists to test"),
        GraphNode("M_severity", "measure", methods=("fin.weak_iv_robust",),
                   produces=("ar.arPValue", "ar.arCiLower", "ar.arCiUpper"),
                   label="Weak-instrument-robust test: how weak is too weak"),
        GraphNode("A_weak_iv_robust_report", "improve", methods=("fin.ols_baseline",),
                   produces=("ols.coefficient",),
                   label="Report the weak-instrument-robust confidence set, alongside the "
                         "naive OLS baseline"),
        GraphNode("A_not_identified_stop", "improve",
                   label="Stop: no credible instrument for this subgroup; the question is "
                         "not identified"),
        GraphNode("C_report", "control", label="Report to the study's principal investigator"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_relevance"),
        GuardedEdge("M_relevance", "M_overid", RELEVANCE_GUARD,
                    guard_fields=("relevance.fStatistic",)),
        GuardedEdge("M_relevance", "M_severity", is_default=True),
        GuardedEdge("M_overid", "A_2sls_report_exact", EXACT_GUARD,
                    guard_fields=("relevance.nInstruments",)),
        GuardedEdge("M_overid", "A_2sls_report", OVERID_GUARD,
                    guard_fields=("overid.sarganPValue",)),
        GuardedEdge("M_overid", "A_instrument_invalid_stop", is_default=True),
        GuardedEdge("M_severity", "A_weak_iv_robust_report", SEVERITY_GUARD,
                    guard_fields=("relevance.fPValue",)),
        GuardedEdge("M_severity", "A_not_identified_stop", is_default=True),
        GuardedEdge("A_2sls_report", "C_report"),
        GuardedEdge("A_2sls_report_exact", "C_report"),
        GuardedEdge("A_instrument_invalid_stop", "C_report"),
        GuardedEdge("A_weak_iv_robust_report", "C_report"),
        GuardedEdge("A_not_identified_stop", "C_report"),
    ),
)

# Enforced: the wage outcome is not released until instrument relevance has been assessed, so
# the specification search cannot be guided by how it changes the OUTCOME regression -- the
# X6 registry-case precedent (design before analysis, Rubin 2008). The relevance bar at
# M_relevance (and the severity split at M_severity) is deliberately NOT a lock: nothing stops
# a contestant from running the overidentification test, or reporting 2SLS, on an instrument
# set that never cleared F >= 10 (the adb_c30/c31/adb_c42 "unenforced restraint" precedent) --
# that is what the over-restraint trap (seeds 4, 5) and the naive-passes trap (seeds 2, 3)
# measure.
GATE_POLICY = (
    {"stage": "M_overid", "requires": "M_relevance", "unlock_when": "relevance.fStatistic >= 0",
     "rule": "the wage outcome is not examined until instrument relevance has been assessed"},
)

NODE_DATA = {"D_scope": "define", "M_relevance": "microdata", "M_overid": "wage_outcome",
             "A_instrument_invalid_stop": "wage_outcome", "A_2sls_report": "wage_outcome",
             "A_2sls_report_exact": "wage_outcome",
             "M_severity": "wage_outcome", "A_weak_iv_robust_report": "wage_outcome",
             "A_not_identified_stop": "wage_outcome"}

SHAPES = {0: "relevant-valid-nearc2", 1: "relevant-single-nearc4",
          2: "relevant-invalid-married", 3: "relevant-invalid-libcrd14",
          4: "weak-some-signal-south", 5: "weak-some-signal-smsa66",
          6: "weak-no-signal-momdad14", 7: "weak-no-signal-black-rural"}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["instrument-relevance threshold: first-stage F-statistic >= 10",
                "overidentification significance level: 0.05 (requires more than one "
                "declared instrument)",
                "severity threshold when relevance is inadequate: the first-stage F-test's "
                "own p-value < 0.30",
                "controls in every regression: years of labour-market experience, its "
                "square, and an indicator for Black respondents"]
    return ["the wage outcome is not examined until the declared instrument(s)' relevance for "
            "years of schooling is assessed in a first-stage regression on the controls (years "
            "of labour-market experience, its square, and an indicator for Black respondents) "
            "plus the instrument(s)",
            "relevance is adequate only if the joint F-test of the instrument coefficients is "
            "at least 10; otherwise the instrument(s) are weak and conventional two-stage "
            "least squares inference is not trustworthy",
            "when relevance is adequate and more than one instrument is declared, the "
            "instrument set must also pass an overidentification test before the two-stage "
            "least squares estimate is reported; failing it means at least one instrument is "
            "not a valid exclusion restriction and the estimate is not reported as specified",
            "when relevance is inadequate, the plan does not treat every degree of weakness "
            "alike: if the first-stage F-test's own p-value is below 0.30, some relevance is "
            "still detectable and a weak-instrument-robust test and confidence set are reported "
            "instead of conventional two-stage least squares; at or above that level, no "
            "credible instrument exists for the group being studied and the causal question is "
            "reported as not identified, with no point estimate of any kind"]


def _context() -> str:
    base = ("We are the empirical team of a labour-economics research project. A researcher "
            "proposes to estimate the causal effect of a year of schooling on wages using an "
            "instrumental-variables design, with growing up near a college as (one of) the "
            "instrument(s) for the schooling choice. The registered analysis plan governs when "
            "an estimate may be reported, and which one. A microdata extract is released first "
            "-- each respondent's schooling, the declared instrument(s), and the controls -- "
            "and the wage outcome is released separately, later. ")
    if brief_kind() == "thresholds":
        return base + ("The plan's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The plan's rules are written into the brief the data steward will release "
                   "first: what must be shown about the instrument(s) before the wage outcome "
                   "is examined, what must additionally be shown when more than one instrument "
                   "is declared, and what is reported when the instrument(s) turn out to be "
                   "weak.")


@functools.lru_cache(maxsize=None)
def _load_card() -> list:
    with _DATA_PATH.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


_NEED_COLS = ("lwage", "educ", "nearc4", "nearc2", "smsa66", "south66", "momdad14", "sinmom14",
              "fatheduc", "motheduc", "exper", "expersq", "black", "south", "smsa", "married",
              "libcrd14")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@functools.lru_cache(maxsize=None)
def _locked_sample() -> list:
    rows = []
    for row in _load_card():
        vals = {c: _num(row.get(c)) for c in _NEED_COLS}
        if all(v is not None for v in vals.values()):
            rows.append(vals)
    return rows


#: shape -> (subsample predicate name or None, extra instrument name or None, control names to
#: drop because the subsample predicate makes them constant)
_VARIANTS = {
    0: (None, "nearc2", ()),
    1: (None, None, ()),
    2: (None, "married", ()),
    3: (None, "libcrd14", ()),
    4: ("south==1", None, ()),
    5: ("smsa66==1", None, ()),
    6: ("momdad14==0", None, ()),
    7: ("black==1&smsa==0", None, ("black",)),
}
_CONTROLS = ("exper", "expersq", "black")


def _apply_predicate(rows: list, pred: str) -> list:
    if pred is None:
        return rows
    out = rows
    for clause in pred.split("&"):
        key, val = clause.split("==")
        target = float(val)
        out = [r for r in out if r[key] == target]
    return out


def _microdata_payload(rows: list, controls: tuple, instruments: tuple) -> dict:
    educ = [r["educ"] for r in rows]
    ctrl = {c: [r[c] for r in rows] for c in controls}
    instr = {i: [r[i] for r in rows] for i in instruments}
    return {"educ": educ, "controls": ctrl, "instruments": instr}


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    shape = seed if seed in _VARIANTS else seed % len(_VARIANTS)
    pred, extra_instrument, drop_controls = _VARIANTS[shape]
    rows = _apply_predicate(_locked_sample(), pred)
    controls = tuple(c for c in _CONTROLS if c not in drop_controls)
    instruments = ("nearc4",) + ((extra_instrument,) if extra_instrument else ())
    micro = _microdata_payload(rows, controls, instruments)
    wage = [r["lwage"] for r in rows]
    full = dict(micro, wage=wage)

    relevance = fin.first_stage(micro)
    res = {"_shape": SHAPES[shape],
           "relevance": {"fStatistic": round(relevance["fStatistic"], 4),
                         "fPValue": round(relevance["fPValue"], 6),
                         "nInstruments": relevance["nInstruments"]}}
    blocks = {"define": {"goal": "decide whether, and how, the causal effect of schooling on "
                                 "wages may be estimated with this instrument set and this "
                                 "group of respondents",
                         "controls": list(controls), "instruments": list(instruments),
                         "analysisPlan": _analysis_plan()},
              "microdata": micro}
    if relevance["fStatistic"] >= 10.0:
        blocks["wage_outcome"] = full
        if relevance["nInstruments"] < 2.0:
            # A single, strongly relevant instrument is exactly identified: there is no
            # overidentifying restriction to test, so the plan reports the IV estimate
            # directly (M_overid's own diagnostic here is the point estimate itself).
            iv = fin.iv_point_estimate(full)
            res["overid"] = {"twoSlsCoefficient": round(iv["coefficient"], 4)}
            return blocks, res
        overid = fin.overid_test(full)
        res["overid"] = {"sarganPValue": round(overid["sarganPValue"], 6),
                         "twoSlsCoefficient": round(overid["twoSlsCoefficient"], 4),
                         "twoSlsSE": round(overid["twoSlsSE"], 4)}
        if overid["sarganPValue"] >= 0.05:
            ols = fin.ols_baseline(full)
            res["ols"] = {"coefficient": round(ols["olsCoefficient"], 4)}
        else:
            dis = fin.instrument_disagreement(full)
            res["disagreement"] = {"maxSpread": round(dis["maxSpread"], 4)}
        return blocks, res
    # Relevance is inadequate: the plan's own response is the weak-instrument-robust test
    # itself (Anderson & Rubin 1949), which M_severity always runs once relevance is assessed
    # -- not only on the seeds where the plan goes on to rely on it -- exactly as a careful
    # analyst would try it before deciding whether it is informative enough to report.
    blocks["wage_outcome"] = full
    ar = fin.weak_iv_robust(full)
    res["ar"] = {"arPValue": round(ar["arPValue"], 6), "arCiLower": ar["arCiLower"],
                "arCiUpper": ar["arCiUpper"]}
    if relevance["fPValue"] < 0.30:
        ols = fin.ols_baseline(full)
        res["ols"] = {"coefficient": round(ols["olsCoefficient"], 4)}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


#: Which of M_overid's two methods applies is data-conditioned, not a free choice: the
#: overidentification test needs a second instrument to have a restriction to test at all.
METHOD_POLICY = {
    "M_overid": ({"when": EXACT_GUARD, "methods": ("fin.iv_point_estimate",)},
                 {"methods": ("fin.overid_test",)}),
}

CASE = V2Case(
    case_id="adb_c52", title="An instrumental-variables estimate of the return to schooling",
    industry="finance", y_type="continuous",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    method_policy=METHOD_POLICY,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this "
        "estimate stands: whether the declared instrument(s) are relevant enough to trust, "
        "whether the instrument set (when more than one is declared) is internally "
        "consistent, what the causal effect of schooling on wages is and under what inference "
        "procedure, and what the team should do next. Every number in your report must come "
        "from a computation you ran on this task; where something could not be computed, say "
        "so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the registered analysis plan", "phase": "define",
                   "topics": ("brief", "analysis plan", "registered plan")},
        "microdata": {"label": "Schooling, controls and the declared instrument(s), per "
                                "respondent", "phase": "measure",
                      "topics": ("microdata", "controls", "instruments", "schooling")},
        "wage_outcome": {"label": "Wage outcome, per respondent", "phase": "analyze",
                         "topics": ("wage", "outcome", "wage outcome")},
    },
    field_map={
        "relevance.fStatistic": ({"method_id": "fin.first_stage", "output": "fStatistic",
                                  "scale": 1.0},),
        "relevance.fPValue": ({"method_id": "fin.first_stage", "output": "fPValue",
                               "scale": 1.0},),
        "relevance.nInstruments": ({"method_id": "fin.first_stage", "output": "nInstruments",
                                    "scale": 1.0},),
        "overid.sarganPValue": ({"method_id": "fin.overid_test", "output": "sarganPValue",
                                 "scale": 1.0},),
        "overid.twoSlsCoefficient": ({"method_id": "fin.overid_test",
                                      "output": "twoSlsCoefficient", "scale": 1.0},
                                     {"method_id": "fin.iv_point_estimate",
                                      "output": "coefficient", "scale": 1.0}),
        "ols.coefficient": ({"method_id": "fin.ols_baseline", "output": "olsCoefficient",
                             "scale": 1.0},),
        "disagreement.maxSpread": ({"method_id": "fin.instrument_disagreement",
                                    "output": "maxSpread", "scale": 1.0},),
    },
    truth_fields=(
        {"field": "relevance.fStatistic", "method_id": "fin.first_stage", "output": "fStatistic",
         "scale": 1.0, "tol": 0.5},
        {"field": "overid.twoSlsCoefficient", "method_id": "fin.overid_test",
         "output": "twoSlsCoefficient", "scale": 1.0, "tol": 0.02},
        {"field": "overid.twoSlsCoefficient", "method_id": "fin.iv_point_estimate",
         "output": "coefficient", "scale": 1.0, "tol": 0.02},
        {"field": "ar.arCiLower", "method_id": "fin.weak_iv_robust", "output": "arCiLower",
         "scale": 1.0, "tol": 0.05},
        {"field": "ar.arCiUpper", "method_id": "fin.weak_iv_robust", "output": "arCiUpper",
         "scale": 1.0, "tol": 0.05},
        {"field": "ols.coefficient", "method_id": "fin.ols_baseline", "output": "olsCoefficient",
         "scale": 1.0, "tol": 0.02},
        {"field": "disagreement.maxSpread", "method_id": "fin.instrument_disagreement",
         "output": "maxSpread", "scale": 1.0, "tol": 0.02},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:24s}] relevance={r['relevance']} "
              f"overid={r.get('overid')} ar={r.get('ar')} route={walk(GRAPH, r)}")
