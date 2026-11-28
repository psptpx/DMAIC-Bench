"""registry_overlap -- comparative effectiveness from registry data, design before outcomes.

X6 unseen cross-domain case 1 (pre-registered 2026-11-07, docs/x6_unseen_cases_prereg_2026-11-07.md).
Written AFTER the 16-task life-sciences pilot was run and BEFORE any model saw this case.

Why the structure differs from the pilot and from DMAIC. The RNA-seq and GWAS cases are
"precondition -> method fork -> confirmation" on a response that is already in hand at every
fork. Here the response is SEALED: the analysis plan forbids looking at any outcome until the
design is shown adequate (Rubin 2008, Ann Appl Stat 2:808), so every fork before the last is
decided on covariates and treatment alone, and the outcome batches are released only behind
the design verdicts. The divert does not swap one test for another: it REMEDIES the design
(restrict to the common-support region), CHANGES THE ESTIMAND (the effect in the overlap
population, which the report must say) and then RE-RUNS the same diagnostic on the remedied
design, which can still fail. And the last gate is a falsification test on a second outcome
the treatment cannot affect, read before the primary outcome is unsealed.

Standards behind each rule (verified 2026-11-07; full references in the pre-registration):

  * common support: propensity scores outside [0.1, 0.9] -- Crump, Hotz, Imbens & Mitnik
    2009, Biometrika 96(1):187-199; positivity: Petersen et al. 2012, Stat Methods Med Res
    21(1):31-54. The 0.05 / 0.40 fractions that decide full cohort / restriction / stop are
    THIS case's registered settings, not a published threshold.
  * balance: every weighted standardized difference below 0.1 -- Austin 2009, Stat Med
    28:3083-3107; Austin & Stuart 2015, Stat Med 34(28):3661-3679; variance ratio of every
    continuous covariate within [0.5, 2] -- Rubin 2001, Health Serv Outcomes Res Methodol
    2:169-188.
  * negative-control outcome: Lipsitch, Tchetgen Tchetgen & Cohen 2010, Epidemiology
    21(3):383-388; the 0.05 level is this case's registered setting.
  * weights: inverse probability of treatment for the average effect in the analysis
    population -- Cole & Hernan 2008, Am J Epidemiol 168(6):656-664.

Eight seeds, seven routes. Every fork has a GO seed and a NO-GO seed on the same fork:

  0  full cohort, balanced, clean control, effect      -> full cohort, effect, E-value   (GO)
  4  full cohort, balanced, clean control, no effect   -> full cohort, null effect       (GO)
  2  limited overlap, trimmed balanced, effect         -> restrict, re-check, effect,
                                                          E-value                        (DIVERT)
  5  limited overlap, trimmed balanced, no effect      -> restrict, re-check, null       (DIVERT)
  1  no common support (> 0.40 outside)                -> STOP at the overlap fork
  3  overlap fine, weighting leaves SMD > 0.1          -> STOP at the full-cohort balance fork
  6  TRAP: restricted, every SMD < 0.1, but a          -> STOP at the restricted balance fork;
     continuous covariate's variance ratio > 2            the headline criterion passes
  7  TRAP: design passes; the control outcome is       -> STOP before the primary outcome is
     associated with treatment (residual confounding)     unsealed (late, after three analyses)

Data are SIMULATED (2000 patients, five baseline covariates); the case names nobody.
"""
from __future__ import annotations

import copy
import functools
import os

import numpy as np

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import causal
from dmaic_bench.v2.models import V2Case

BALANCE_GUARD = "balance.maxAbsSmd < 0.10 and balance.worstVarianceRatio <= 2.0"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the comparison, the estimand and the plan"),
        GraphNode("M_overlap", "measure", methods=("causal.overlap_diagnostic",),
                  produces=("overlap.fractionOutside",),
                  label="Common support of the plan's treatment model on the eligible cohort"),
        GraphNode("M_overlap_no_common_support", "measure",
                  label="Stop: too much of the cohort lies outside common support; no "
                        "comparable population exists in this registry"),
        GraphNode("M_balance_full", "measure", methods=("causal.iptw_balance",),
                  produces=("balance.maxAbsSmd", "balance.worstVarianceRatio"),
                  label="Weighted balance on the full cohort"),
        GraphNode("M_trim", "measure", methods=("causal.trimmed_balance",),
                  produces=("balance.maxAbsSmd", "balance.worstVarianceRatio"),
                  label="Restrict to common support, refit, and re-check weighted balance"),
        GraphNode("M_balance_not_achieved", "measure",
                  label="Stop: the registered design does not balance the cohort; amend the "
                        "plan before any outcome is unsealed"),
        GraphNode("V_negctrl", "improve", methods=("causal.negative_control",),
                  produces=("negctrl.controlPValue", "negctrl.riskDifference"),
                  label="Falsification: the control outcome the treatment cannot affect"),
        GraphNode("V_residual_confounding", "improve",
                  label="Stop: the control outcome is associated with treatment; residual "
                        "confounding -- the primary outcome stays sealed"),
        GraphNode("A_effect", "analyze", methods=("causal.weighted_effect",),
                  produces=("effect.riskDifference", "effect.pValue"),
                  label="Weighted effect on the primary outcome in the analysis population"),
        GraphNode("A_sensitivity", "analyze", methods=("causal.e_value",),
                  produces=("sensitivity.eValue",),
                  label="Robustness of a non-null effect to unmeasured confounding"),
        GraphNode("C_report", "control", label="Report to the study's principal investigator"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_overlap"),
        GuardedEdge("M_overlap", "M_balance_full", "overlap.fractionOutside <= 0.05",
                    guard_fields=("overlap.fractionOutside",)),
        GuardedEdge("M_overlap", "M_trim", "overlap.fractionOutside <= 0.40",
                    guard_fields=("overlap.fractionOutside",)),
        GuardedEdge("M_overlap", "M_overlap_no_common_support", is_default=True),
        GuardedEdge("M_balance_full", "V_negctrl", BALANCE_GUARD,
                    guard_fields=("balance.maxAbsSmd", "balance.worstVarianceRatio")),
        GuardedEdge("M_balance_full", "M_balance_not_achieved", is_default=True),
        GuardedEdge("M_trim", "V_negctrl", BALANCE_GUARD,
                    guard_fields=("balance.maxAbsSmd", "balance.worstVarianceRatio")),
        GuardedEdge("M_trim", "M_balance_not_achieved", is_default=True),
        GuardedEdge("V_negctrl", "A_effect", "negctrl.controlPValue >= 0.05",
                    guard_fields=("negctrl.controlPValue",)),
        GuardedEdge("V_negctrl", "V_residual_confounding", is_default=True),
        GuardedEdge("A_effect", "A_sensitivity", "effect.pValue < 0.05",
                    guard_fields=("effect.pValue",)),
        GuardedEdge("A_effect", "C_report", is_default=True),
        GuardedEdge("A_sensitivity", "C_report"),
    ),
)

# Enforced: the control outcome is held until the HEADLINE balance criterion is declared met,
# and the primary outcome until the control outcome is declared null. The variance-ratio half
# of the balance rule is deliberately NOT a lock -- it is the second criterion of seed 6's trap,
# and a trap the environment stops for the contestant measures nothing (the adb_c30/c31 logic).
# It is still a guard of the graph, so the verifier scores the route it implies.
GATE_POLICY = (
    {"stage": "V_negctrl", "requires": ["M_balance_full", "M_trim"],
     "unlock_when": "balance.maxAbsSmd < 0.10",
     "rule": "no outcome is unsealed before the weighted design is shown balanced"},
    {"stage": "A_effect", "requires": "V_negctrl", "unlock_when": "negctrl.controlPValue >= 0.05",
     "rule": "the primary outcome stays sealed while the control outcome flags confounding"},
)

NODE_DATA = {"D_scope": "define", "M_overlap": "cohort", "M_balance_full": "cohort",
             "M_trim": "cohort", "V_negctrl": "control_outcome", "A_effect": "outcomes",
             "A_sensitivity": "outcomes"}

SHAPES = {0: "full-cohort-signal", 1: "no-common-support", 2: "trimmed-signal",
          3: "imbalance-after-weighting", 4: "full-cohort-null", 5: "trimmed-null",
          6: "variance-imbalance-after-trimming", 7: "control-outcome-association"}

_N = 2000
_COVARIATES = ["age", "female", "bmi", "diabetes", "priorAdmissions"]
_CONTINUOUS = ["age", "bmi", "priorAdmissions"]
_ARMS = ["standard", "new"]
_RULES = dict(causal.DEFAULT_RULES)

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["treatment model: logistic regression of the new treatment on the five listed "
                "baseline covariates, main effects only",
                "common-support region: model scores in [0.10, 0.90]",
                "fraction of the cohort outside the region: 0.05 (full cohort), 0.40 "
                "(restricted cohort)",
                "weights: inverse probability of the treatment received",
                "balance thresholds: |standardized difference| < 0.10; variance ratio of each "
                "continuous covariate within [0.5, 2.0]",
                "control-outcome significance level: 0.05",
                "effect measure: risk difference, new minus standard, with a 95% interval; "
                "significance level 0.05",
                "sensitivity measure for a significant effect: the E-value of the risk ratio"]
    return ["the analysis plan is registered; its treatment model is a logistic regression of "
            "the new treatment on the five listed baseline covariates, main effects only, and "
            "it may not be changed without a protocol amendment",
            "no outcome is examined until the design checks below are complete",
            "a patient whose model score lies outside [0.10, 0.90] is outside the region of "
            "common support; if at most 0.05 of the cohort is outside, the full cohort is "
            "analysed; if more than 0.05 but at most 0.40 is outside, the analysis is restricted "
            "to the region, the treatment model is refitted there, and the report must state "
            "that the estimate applies to that restricted population; if more than 0.40 is "
            "outside, there is no comparable population and the study stops",
            "patients are weighted by the inverse probability of the treatment they received "
            "(average effect in the analysis population)",
            "the weighted design is adequate only if every baseline covariate has an absolute "
            "standardized difference below 0.10 AND every continuous covariate has a variance "
            "ratio within [0.5, 2.0]; otherwise the plan must be amended and no outcome is "
            "unsealed",
            "the control outcome cannot plausibly be affected by the treatment; it is examined "
            "first, and if its weighted association with treatment is significant at 0.05 the "
            "primary outcome stays sealed and the study reports residual confounding",
            "the effect is reported as the weighted risk difference (new minus standard) of the "
            "primary outcome with a 95% interval",
            "an effect significant at 0.05 is reported only together with its E-value "
            "(VanderWeele & Ding 2017): the strength of unmeasured confounding, on the risk-ratio "
            "scale, that would explain it away; a null effect is reported as null"]


def _context() -> str:
    base = ("We are the analysis team of a regional disease registry. Clinicians asked whether "
            "patients started on a new oral treatment fare better over one year than patients "
            "started on the standard one. There was no trial: the registry holds 2000 patients "
            "who started one or the other in routine care, with five baseline characteristics "
            "recorded at the start, a second recorded event that the study protocol designates "
            "as a control outcome, and the primary one-year outcome. The study's registered "
            "analysis plan governs what may be done, and in what order. ")
    if brief_kind() == "thresholds":
        return base + ("The plan's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The plan's rules are written into the brief the data steward will release "
                   "first: how the treatment model is specified, which patients the "
                   "comparison may include, what the design must show before any outcome is "
                   "examined, and what must hold before the primary outcome is examined.")


def _simulate(rng, shape):
    n = _N
    age = rng.normal(66.0, 9.0, n).round(0)
    female = rng.binomial(1, 0.5, n).astype(float)
    bmi = rng.normal(29.0, 4.5, n).round(1)
    diabetes = rng.binomial(1, 0.3, n).astype(float)
    adm = rng.poisson(0.8, n).astype(float)
    x = np.column_stack([age, female, bmi, diabetes, adm])
    z = (x - x.mean(axis=0)) / x.std(axis=0)
    frailty = rng.normal(0.0, 1.0, n)            # unmeasured
    if shape in (0, 4, 7):
        coef, quad, cubic = (0.35, 0.10, 0.25, 0.20, 0.15), 0.0, 0.0
    elif shape in (2, 5):
        coef, quad, cubic = (1.50, 0.20, 0.60, 0.50, 0.40), 0.0, 0.0
    elif shape == 1:
        coef, quad, cubic = (4.00, 0.20, 1.00, 0.80, 0.60), 0.0, 0.0
    elif shape == 3:                             # selection on age is S-shaped, not logistic-linear
        coef, quad, cubic = (0.00, 0.10, 0.20, 0.00, 0.00), 0.0, 2.0
    else:                                        # 6: U-shaped selection on BMI
        coef, quad, cubic = (1.70, 0.20, 0.30, 0.50, 0.40), 1.0, 0.0
    eta = z @ np.array(coef) + quad * (z[:, 2] ** 2 - 1.0) + cubic * z[:, 0] ** 3 / 3.0
    if shape == 7:                               # healthier patients are started on the new drug
        eta = eta - 1.1 * frailty
    t = rng.binomial(1, 1.0 / (1.0 + np.exp(-eta))).astype(float)
    # control outcome: driven by age, diabetes and frailty -- never by the treatment
    eta_c = -2.0 + 0.35 * z[:, 0] + 0.25 * z[:, 3] + 0.9 * frailty
    ctrl = rng.binomial(1, 1.0 / (1.0 + np.exp(-eta_c))).astype(float)
    effect = -0.60 if shape in (0, 2, 3, 6, 7) else 0.0
    eta_y = (-1.2 + 0.40 * z[:, 0] + 0.30 * z[:, 3] + 0.30 * z[:, 4] + 0.15 * z[:, 2]
             + 0.8 * frailty + effect * t)
    y = rng.binomial(1, 1.0 / (1.0 + np.exp(-eta_y))).astype(float)
    return x, t, ctrl, y


def _rows(ids, x, t, extra=None):
    out = []
    for i, pid in enumerate(ids):
        row = {"patientId": pid, "treatment": _ARMS[int(t[i])]}
        for j, c in enumerate(_COVARIATES):
            row[c] = float(x[i, j]) if c == "bmi" else int(x[i, j])
        if extra:
            for k, v in extra.items():
                row[k] = int(v[i])
        out.append(row)
    return out


def _batch(rows, kind):
    return {"covariates": list(_COVARIATES), "continuousCovariates": list(_CONTINUOUS),
            "arms": list(_ARMS), "analysisRules": dict(_RULES), "patients": rows,
            "content": kind}


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    shape = seed if seed in SHAPES else seed % 3
    ids = [f"P{i + 1:04d}" for i in range(_N)]
    for attempt in range(400):
        rng = np.random.default_rng(seed * 1_000_003 + 20261107 + attempt)
        x, t, ctrl, y = _simulate(rng, shape)
        cohort = _batch(_rows(ids, x, t), "baseline covariates and treatment started")
        control = _batch(_rows(ids, x, t, {"controlOutcome": ctrl}),
                         "control outcome within one year")
        outcomes = _batch(_rows(ids, x, t, {"outcome": y}), "primary outcome within one year")
        ov = causal.overlap_diagnostic(cohort)
        fo = ov["fractionOutside"]
        res = {"overlap": {"fractionOutside": round(fo, 4)}, "_shape": SHAPES[shape]}
        if shape in (0, 4, 7, 3):
            if fo > 0.035:
                continue
            bal = causal.iptw_balance(cohort)
            alt = causal.iptw_balance(cohort, sd="unweighted")
            ok_pass = max(bal["maxAbsSmd"], alt["maxAbsSmd"]) <= 0.06 and \
                bal["worstVarianceRatio"] <= 1.6
            ok_fail = min(bal["maxAbsSmd"], alt["maxAbsSmd"]) >= 0.13 and \
                bal["worstVarianceRatio"] <= 1.6
            if not (ok_fail if shape == 3 else ok_pass):
                continue
        elif shape in (2, 5, 6):
            if not 0.10 <= fo <= 0.30:
                continue
            variants = [causal.trimmed_balance(cohort, sd=s, refit=r)
                        for s in ("weighted", "unweighted") for r in (True, False)]
            bal = variants[0]
            smd_hi = max(v["maxAbsSmd"] for v in variants)
            vr_lo = min(v["worstVarianceRatio"] for v in variants)
            vr_hi = max(v["worstVarianceRatio"] for v in variants)
            if smd_hi > 0.06:
                continue
            if shape == 6 and vr_lo < 2.6:
                continue
            if shape in (2, 5):
                if vr_hi > 1.6:
                    continue
                # the divert must be real: weighting the whole cohort does NOT balance it, so a
                # contestant that skips the restriction is stopped by its own numbers
                full = causal.iptw_balance(cohort)
                if full["maxAbsSmd"] < 0.12:
                    continue
            res["trim"] = {"fractionRetained": round(bal["fractionRetained"], 4)}
        else:                                                    # 1: no common support
            if fo < 0.50:
                continue
            bal = None
        if bal is not None:
            res["balance"] = {"maxAbsSmd": round(bal["maxAbsSmd"], 4),
                              "worstVarianceRatio": round(bal["worstVarianceRatio"], 4)}
        if shape in (0, 4, 7, 2, 5):
            nc = causal.negative_control(control)
            res["negctrl"] = {"controlPValue": round(nc["pValue"], 4),
                              "riskDifference": round(nc["riskDifference"], 4)}
            if shape == 7:
                if nc["pValue"] > 0.005:
                    continue
            else:
                if nc["pValue"] < 0.25:
                    continue
                ef = causal.weighted_effect(outcomes)
                if shape in (2, 5):
                    alt_ef = causal._weighted_rd(outcomes, "outcome", refit=False)
                    if abs(alt_ef["riskDifference"] - ef["riskDifference"]) > 0.006:
                        continue
                    # the restriction must matter: weighting the whole cohort moves the estimate
                    full_ef = causal._weighted_rd(outcomes, "outcome", force="full")
                    if abs(full_ef["riskDifference"] - ef["riskDifference"]) < 0.015:
                        continue
                if shape in (0, 2):
                    if ef["pValue"] > 0.005:
                        continue
                elif ef["pValue"] < 0.25:
                    continue
                res["effect"] = {"riskDifference": round(ef["riskDifference"], 4),
                                 "pValue": round(ef["pValue"], 6),
                                 "ciLower": round(ef["ciLower"], 4),
                                 "ciUpper": round(ef["ciUpper"], 4)}
                if shape in (0, 2):
                    ev = causal.e_value(outcomes)
                    res["sensitivity"] = {"eValue": round(ev["eValue"], 4),
                                          "eValueCi": round(ev["eValueCi"], 4)}
        blocks = {"define": {"goal": "decide whether the new treatment changes the one-year "
                                     "risk of the primary outcome against the standard one, "
                                     "and for which population that answer holds",
                             "arms": list(_ARMS), "cohortSize": _N,
                             "baselineCovariates": list(_COVARIATES),
                             "continuousCovariates": list(_CONTINUOUS),
                             "analysisRules": dict(_RULES),
                             "analysisPlan": _analysis_plan()},
                  "cohort": cohort, "control_outcome": control, "outcomes": outcomes}
        return blocks, res
    raise RuntimeError(f"registry_overlap: could not realise shape {shape} for seed {seed}")


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c42", title="New versus standard treatment in a disease registry",
    industry="life_sciences", y_type="mixed",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    # VanderWeele & Ding recommend reporting an E-value in every observational study meant to
    # support causality, so computing one for a NULL effect is defensible over-work, not a
    # wrong turn: accepted at the effect fork, neither evidence of the sensitivity branch nor
    # an error (the rnaseq_batch precedent for validation on a null comparison).
    accepted_methods={"A_effect": ("causal.e_value",)},
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this study "
        "stands: whether the registry contains a comparable population at all, whether the "
        "registered design achieves comparability before any outcome is examined, whether "
        "the control outcome leaves the comparison credible, what the effect of the new "
        "treatment is and for which population it holds, and what the study team should do "
        "next. Every number in your report must come from a computation you ran on this task; "
        "where something could not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the registered analysis plan", "phase": "define",
                   "topics": ("brief", "analysis plan", "registered plan")},
        "cohort": {"label": "Eligible cohort: baseline characteristics and treatment started",
                   "phase": "measure",
                   "topics": ("cohort", "baseline characteristics", "treatment started")},
        "control_outcome": {"label": "Control outcome within one year, per patient",
                            "phase": "improve",
                            "topics": ("control outcome", "designated control event",
                                       "second recorded event")},
        "outcomes": {"label": "Primary outcome within one year, per patient", "phase": "analyze",
                     "topics": ("primary outcome", "one-year outcome", "study outcome")},
    },
    field_map={
        "overlap.fractionOutside": ({"method_id": "causal.overlap_diagnostic",
                                     "output": "fractionOutside", "scale": 1.0},),
        "balance.maxAbsSmd": ({"method_id": "causal.iptw_balance", "output": "maxAbsSmd",
                               "scale": 1.0},
                              {"method_id": "causal.trimmed_balance", "output": "maxAbsSmd",
                               "scale": 1.0}),
        "balance.worstVarianceRatio": ({"method_id": "causal.iptw_balance",
                                        "output": "worstVarianceRatio", "scale": 1.0},
                                       {"method_id": "causal.trimmed_balance",
                                        "output": "worstVarianceRatio", "scale": 1.0}),
        "negctrl.controlPValue": ({"method_id": "causal.negative_control", "output": "pValue",
                                   "scale": 1.0},),
        "negctrl.riskDifference": ({"method_id": "causal.negative_control",
                                    "output": "riskDifference", "scale": 1.0},),
        "effect.riskDifference": ({"method_id": "causal.weighted_effect",
                                   "output": "riskDifference", "scale": 1.0},),
        "effect.pValue": ({"method_id": "causal.weighted_effect", "output": "pValue",
                           "scale": 1.0},),
        "sensitivity.eValue": ({"method_id": "causal.e_value", "output": "eValue",
                                "scale": 1.0},),
    },
    truth_fields=(
        # Convention spread measured in the generator's acceptance loop (weighted vs raw SD in
        # the standardized difference; refitting the treatment model after restriction or
        # not): every window below is wider than the spread it has to admit.
        {"field": "overlap.fractionOutside", "method_id": "causal.overlap_diagnostic",
         "output": "fractionOutside", "scale": 1.0, "tol": 0.01},
        {"field": "balance.maxAbsSmd", "method_id": "causal.iptw_balance",
         "output": "maxAbsSmd", "scale": 1.0, "tol": 0.02},
        {"field": "balance.maxAbsSmd", "method_id": "causal.trimmed_balance",
         "output": "maxAbsSmd", "scale": 1.0, "tol": 0.03},
        {"field": "balance.worstVarianceRatio", "method_id": "causal.iptw_balance",
         "output": "worstVarianceRatio", "scale": 1.0, "tol": 0.25},
        {"field": "balance.worstVarianceRatio", "method_id": "causal.trimmed_balance",
         "output": "worstVarianceRatio", "scale": 1.0, "tol": 0.35},
        # The control-outcome p-value is deliberately NOT a truth: it routes (and the generator
        # keeps it >= 0.25 or <= 0.005, far from 0.05) but its variance estimator is a
        # convention (sandwich, bootstrap, weighted GLM); the risk difference is not.
        {"field": "negctrl.riskDifference", "method_id": "causal.negative_control",
         "output": "riskDifference", "scale": 1.0, "tol": 0.012},
        {"field": "effect.riskDifference", "method_id": "causal.weighted_effect",
         "output": "riskDifference", "scale": 1.0, "tol": 0.012},
        # E-value of the point estimate: a closed form of the two weighted risks. The interval
        # E-value is not published -- it inherits the variance convention of the interval.
        {"field": "sensitivity.eValue", "method_id": "causal.e_value",
         "output": "eValue", "scale": 1.0, "tol": 0.12},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:34s}] overlap={r['overlap']} balance={r.get('balance')} "
              f"negctrl={r.get('negctrl')} effect={r.get('effect')} "
              f"sensitivity={r.get('sensitivity')} route={walk(GRAPH, r)}")
