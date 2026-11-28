"""survival_comparison -- a two-group time-to-event comparison, on REAL public clinical data.

X7 cross-domain case, medicine (pre-registered 2026-11-08, docs/x7_medicine_prereg_2026-11-08.md).
Unlike every other case in this corpus, the data are not simulated: all four variants are real,
publicly released patient-level datasets shipped with R's ``survival`` package (Therneau; LGPL
>= 2) and mirrored as CSV by the Rdatasets project. Full provenance, licence, citation and the
SHA-256 of every stored file are in ``dmaic_bench/data/survival/PROVENANCE.md``. No row, column
or value was generated, altered or injected; the only transforms applied are standard,
documented ones a competent analyst would use on this exact data (log-transforming a skewed
biomarker, dummy-coding a categorical factor, holding follow-up TIME back from the baseline
batch until the events-per-variable check passes, and subsetting by a covariate the study
itself recorded).

Why the structure differs from the X6 pilot and from DMAIC. There is no "method fork on an
estimate that's already in hand": the FIRST fork is a precondition on whether the registered
model may be fit AT ALL (events per covariate), checked from baseline data before follow-up
time is released; the SECOND fork is a model-adequacy check (does a single hazard ratio even
mean anything for this fit) whose failure changes the ESTIMAND, not just the test, to restricted
mean survival time (RMST); the THIRD is a plausibility check on the comparison's own follow-up
pattern, read from the same batch as the second and left deliberately unlocked. Two of the four
real variants carry a genuine trap documented with this case's own computed numbers (see below).

Standards behind each guard (verified by web search 2026-11-07/08; full references in the
pre-registration and in ``dmaic_bench/truth/survival.py``'s module docstring):

  * events per covariate >= 10 for a Cox model -- Peduzzi, Concato, Feinstein & Holford 1995,
    J Clin Epidemiol 48:1503-1510 (the registered threshold is Peduzzi et al.'s own number, not
    a case-specific setting); Vittinghoff & McCulloch 2007, Am J Epidemiol 165:710-718 (shows
    the rule cannot be relaxed much below 5-9).
  * the global Schoenfeld-residual proportional-hazards test, alpha = 0.05 -- Grambsch &
    Therneau 1994, Biometrika 81:515-526; Clark, Bradburn, Love & Altman 2003, Br J Cancer
    89:605-611 ("Survival Analysis Part III", the clinician-facing restatement of the same
    precondition). On failure: restricted mean survival time -- Royston & Parmar 2013, BMC Med
    Res Methodol 13:152; Uno, Claggett, Tian et al. 2014, J Clin Oncol 32:2380-2385.
  * follow-up comparability between the two groups (reverse log-rank on the censoring
    indicator), alpha = 0.05 -- Clark, Bradburn, Love & Altman 2003, Br J Cancer 89:781-786
    ("Survival Analysis Part IV"). The 0.05 levels are this case's registered settings; the
    methods themselves and the >=10 EPV number are the cited sources' own numbers.

Four real variants (not seeds in the simulated sense -- see AMENDMENT 2026-11-08, "real public
data only"), three graded forks, every fork paired GO/NO-GO at the SAME position:

  0  lung cancer cohort (NCCTG, by sex): EPV ok, PH holds, hazard ratio reported     -> but the
     two sexes' CENSORING pattern differs (log-rank p=0.013) -- report with a caveat   (NO-GO
     at the LAST fork; GO at the first two)
  1  VA lung-cancer trial (by treatment arm): EPV ok, PH FAILS globally (p=0.0004)    -> DIVERT
     to RMST; censoring balanced -- report cleanly. TRAP: the treatment covariate's OWN
     Schoenfeld p-value is 0.58 ("looks fine" to a reviewer who checks only the covariate of
     interest); the correct, full/global test is what actually gates the divert, and it fails.
  2  PBC trial (randomized subset, by treatment arm): EPV ok on the REGISTERED 3-covariate
     model (41.7), PH holds, censoring balanced -- the clean reference route.  TRAP
     (over-restraint): the SAME baseline batch carries every one of PBC's ~15 real recorded
     covariates, and naively adjusting for all of them in a complete-case model gives EPV =
     6.9 (< 10) -- a naive, kitchen-sink reading would stop here; the registered, pre-specified
     3-covariate model is what the plan actually commits to, and its EPV clears the bar with a
     wide margin.
  3  colon-cancer trial, restricted to the real, documented "bowel perforation at surgery"
     subgroup (Obs vs Lev+5FU arms): EPV = 1.8 -- STOP, the registered model cannot be reliably
     fit on this subgroup; no comparative estimate is reportable.

A memorisation caveat (repeated in the pre-registration): variants 0-2 are well-known teaching
datasets that ship with R itself; variant 3 (a 17-patient real subgroup of a less-famous trial)
is much less likely to be in any model's training data verbatim.
"""
from __future__ import annotations

import copy
import csv
import functools
import math
import os
from pathlib import Path

import numpy as np

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import survival as sv
from dmaic_bench.v2.models import V2Case

_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "survival"

PH_GUARD = "ph.globalPValue >= 0.05"
CENSOR_GUARD = "censor.pValue >= 0.05"
EPV_GUARD = "epv.eventsPerCovariate >= 10"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the two groups, the event, the plan"),
        GraphNode("M_epv", "measure", methods=("med.events_per_variable",),
                  produces=("epv.eventsPerCovariate",),
                  label="Events available per covariate in the registered adjustment model"),
        GraphNode("M_epv_insufficient", "measure",
                  label="Stop: too few events for the registered model's covariates; no "
                        "adjusted comparison can be reliably fit on this cohort"),
        GraphNode("M_ph_test", "measure", methods=("med.schoenfeld_test",),
                  produces=("ph.globalPValue",),
                  label="Whether the registered model's hazard ratio is stable over follow-up"),
        GraphNode("A_cox", "analyze", methods=("med.cox_hr",),
                  produces=("cox.hr", "cox.hrLower", "cox.hrUpper", "cox.pValue"),
                  label="Hazard ratio between the two groups from the registered model"),
        GraphNode("A_rmst", "analyze", methods=("med.rmst",),
                  produces=("rmst.difference", "rmst.pValue", "rmst.tau"),
                  label="Restricted mean survival time difference between the two groups"),
        GraphNode("M_censoring", "improve", methods=("med.censoring_balance",),
                  produces=("censor.pValue",),
                  label="Whether loss to follow-up differs enough between the groups to "
                        "threaten the comparison"),
        GraphNode("A_followup_detail", "improve", methods=("med.followup_summary",),
                  produces=("censor.fractionCensoredArm0", "censor.fractionCensoredArm1"),
                  label="Quantify the follow-up difference per group for the caveat"),
        GraphNode("C_report", "control", label="Report to the study's principal investigator"),
        GraphNode("C_report_caveat", "control",
                  label="Report with an explicit caveat: follow-up differs between the groups"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_epv"),
        GuardedEdge("M_epv", "M_ph_test", EPV_GUARD, guard_fields=("epv.eventsPerCovariate",)),
        GuardedEdge("M_epv", "M_epv_insufficient", is_default=True),
        GuardedEdge("M_ph_test", "A_cox", PH_GUARD, guard_fields=("ph.globalPValue",)),
        GuardedEdge("M_ph_test", "A_rmst", is_default=True),
        GuardedEdge("A_cox", "M_censoring"),
        GuardedEdge("A_rmst", "M_censoring"),
        GuardedEdge("M_censoring", "C_report", CENSOR_GUARD, guard_fields=("censor.pValue",)),
        GuardedEdge("M_censoring", "A_followup_detail", is_default=True),
        GuardedEdge("A_followup_detail", "C_report_caveat"),
    ),
)

# Enforced: follow-up TIME is held back until events-per-variable is declared adequate from the
# baseline-only batch (status is known there; time is not). The PH fork and the censoring fork
# read the SAME later batch as their on-route neighbours, so neither can be locked without the
# batch being a prerequisite for itself -- both are scored, not enforced (the adb_c42 pattern).
GATE_POLICY = (
    {"stage": "M_ph_test", "requires": "M_epv", "unlock_when": EPV_GUARD,
     "rule": "follow-up time is not released until the registered model is shown to have "
             "enough events per covariate to be fit at all"},
)

NODE_DATA = {"D_scope": "define", "M_epv": "enrolment", "M_ph_test": "followup",
             "A_cox": "followup", "A_rmst": "followup", "M_censoring": "followup",
             "A_followup_detail": "followup"}

VARIANTS = {0: "lung-sex-censoring-caveat", 1: "veteran-trt-ph-divert",
           2: "pbc-randomized-clean", 3: "colon-perforation-epv-stop"}
SHAPES = dict(VARIANTS)

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["minimum events per covariate in the registered adjustment model: 10",
                "model-adequacy (global hazard-ratio stability) test level: 0.05",
                "follow-up comparability test level: 0.05"]
    return ["follow-up time is not examined until the registered model is shown to have "
            "enough events relative to the number of covariates it adjusts for: fewer than "
            "10 events per covariate means the model cannot be reliably fit, and the study "
            "stops without a comparative estimate",
            "a single comparative hazard ratio from the registered model is reported only if "
            "a global test confirms the hazard ratio does not change materially over "
            "follow-up (significance level 0.05); when that test fails, the estimand changes "
            "to the restricted mean survival time difference between the two groups instead "
            "of a hazard ratio",
            "before the headline comparison is presented as a clean, like-for-like one, "
            "follow-up itself is checked for comparability between the two groups "
            "(significance level 0.05); if follow-up differs enough to be detected, the "
            "report must say so as an explicit caveat rather than presenting the estimate "
            "unqualified"]


def _context() -> str:
    base = ("We are the analysis team asked to compare how long patients in two groups go "
            "without a defined clinical event (death, in every batch here) in a historical "
            "clinical dataset. The two groups, the baseline characteristics recorded for each "
            "patient, and the registered analysis plan that governs what may be done and in "
            "what order are in the study brief the data steward will release first. ")
    if brief_kind() == "thresholds":
        return base + "The plan's numeric settings are written into that brief."
    return base + ("The plan's rules are written into that brief: what must hold before the "
                   "registered model may even be fit, what must hold before a single "
                   "comparative number is reported from it, and what is reported if the two "
                   "groups were not followed comparably.")


# --------------------------------------------------------------------------- real-data loading

def _read_csv(name: str) -> list:
    with open(_DATA_DIR / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(v, default=None):
    if v in (None, "", "NA"):
        return default
    return float(v)


def _veteran_variant():
    rows = _read_csv("veteran")
    celltypes = sorted({r["celltype"] for r in rows})
    dummy_cols = [f"celltype_{c}" for c in celltypes[1:]]
    registered = ["trt", "karno", "diagtime", "age", "prior"] + dummy_cols
    arms = ["standard", "test"]
    enrol, follow = [], []
    for i, r in enumerate(rows):
        pid = f"V{i + 1:04d}"
        arm = arms[int(r["trt"]) - 1]
        event = float(r["status"])
        base = {"patientId": pid, "arm": arm, "event": event,
                "trt": float(r["trt"]), "karno": float(r["karno"]),
                "diagtime": float(r["diagtime"]), "age": float(r["age"]),
                "prior": float(r["prior"]), "celltype": r["celltype"]}
        for c in dummy_cols:
            base[c] = 1.0 if f"celltype_{r['celltype']}" == c else 0.0
        enrol.append(base)
        follow.append({**{k: v for k, v in base.items() if k != "celltype"},
                       "time": float(r["time"])})
    return {
        "studyDescription": ("137 patients with advanced inoperable lung cancer, randomised to "
                             "a standard or a test chemotherapy regimen, followed for death "
                             "from any cause. Baseline fields: performance status (karno), "
                             "time since diagnosis (diagtime), age, prior therapy, and the "
                             "histological cell type of the tumour."),
        "arms": arms, "registeredCovariates": registered, "enrol": enrol, "follow": follow,
    }


def _lung_variant():
    rows = [r for r in _read_csv("cancer") if r["ph.ecog"] not in ("", "NA")
            and r["sex"] not in ("", "NA") and r["age"] not in ("", "NA")]
    arms = ["male", "female"]
    registered = ["sexCovariate", "age", "ph.ecog"]
    enrol, follow = [], []
    for i, r in enumerate(rows):
        pid = f"L{i + 1:04d}"
        sexv = float(r["sex"])
        arm = arms[int(sexv) - 1]
        event = 1.0 if r["status"] == "2" else 0.0
        base = {"patientId": pid, "arm": arm, "event": event, "sexCovariate": sexv,
                "age": float(r["age"]), "ph.ecog": float(r["ph.ecog"])}
        enrol.append(base)
        follow.append({**base, "time": float(r["time"])})
    return {
        "studyDescription": ("227 patients with advanced lung cancer enrolled across several "
                             "study institutions, followed for death from any cause. Baseline "
                             "fields: sex, age, and the physician-rated ECOG performance "
                             "status (0 = fully active)."),
        "arms": arms, "registeredCovariates": registered, "enrol": enrol, "follow": follow,
    }


def _pbc_variant():
    rows = [r for r in _read_csv("pbc") if r["trt"] not in ("", "NA")]
    arms = ["D-penicillamine", "placebo"]
    registered = ["trtCovariate", "age", "logBilirubin"]
    kitchen_sink = ["age", "edema", "ascites", "hepato", "spiders", "bilirubin", "cholesterol",
                   "albumin", "copper", "alkPhosphatase", "ast", "triglycerides", "platelets",
                   "prothrombinTime", "stage"]
    enrol, follow = [], []
    for i, r in enumerate(rows):
        pid = f"B{i + 1:04d}"
        trtv = int(float(r["trt"]))
        arm = arms[trtv - 1]
        event = 1.0 if r["status"] == "2" else 0.0
        base = {"patientId": pid, "arm": arm, "event": event,
                "trtCovariate": float(trtv == 2), "age": float(r["age"]),
                "logBilirubin": float(math.log(float(r["bili"]))),
                # the FULL real baseline record -- every field PBC actually recorded, released
                # as-is, because the registered plan (not the data) is what limits the model
                "edema": _num(r["edema"]), "ascites": _num(r["ascites"]),
                "hepato": _num(r["hepato"]), "spiders": _num(r["spiders"]),
                "bilirubin": _num(r["bili"]), "cholesterol": _num(r["chol"]),
                "albumin": _num(r["albumin"]), "copper": _num(r["copper"]),
                "alkPhosphatase": _num(r["alk.phos"]), "ast": _num(r["ast"]),
                "triglycerides": _num(r["trig"]), "platelets": _num(r["platelet"]),
                "prothrombinTime": _num(r["protime"]), "stage": _num(r["stage"])}
        enrol.append(base)
        follow.append({k: v for k, v in base.items() if k != "stage"} | {
            "time": float(r["time"]), "stage": base["stage"]})
    return {
        "studyDescription": ("312 patients with primary biliary cirrhosis, randomised to "
                             "D-penicillamine or placebo, followed for death from any cause "
                             "(liver transplant treated as censoring). The baseline record "
                             "includes every clinical and laboratory field this trial collected."),
        "arms": arms, "registeredCovariates": registered, "enrol": enrol, "follow": follow,
        "_kitchenSinkNote": kitchen_sink,
    }


def _colon_variant():
    rows = [r for r in _read_csv("colon")
            if r["etype"] == "2" and r["perfor"] == "1" and r["rx"] in ("Obs", "Lev+5FU")]
    arms = ["observation", "levamisole+5-FU"]
    registered = ["rxCovariate", "age", "sex", "extent", "node4"]
    enrol, follow = [], []
    for i, r in enumerate(rows):
        pid = f"C{i + 1:04d}"
        arm = "observation" if r["rx"] == "Obs" else "levamisole+5-FU"
        event = float(r["status"])
        base = {"patientId": pid, "arm": arm, "event": event,
                "rxCovariate": 1.0 if r["rx"] == "Lev+5FU" else 0.0,
                "age": float(r["age"]), "sex": float(r["sex"]), "extent": float(r["extent"]),
                "node4": float(r["node4"])}
        enrol.append(base)
        follow.append({**base, "time": float(r["time"])})
    return {
        "studyDescription": ("A real-world subgroup of a colon-cancer adjuvant-chemotherapy "
                             "trial: the patients for whom the operative record documented a "
                             "bowel perforation at surgery, comparing the observation arm "
                             "against the combination chemotherapy arm, followed for death."),
        "arms": arms, "registeredCovariates": registered, "enrol": enrol, "follow": follow,
    }


_BUILDERS = {0: _lung_variant, 1: _veteran_variant, 2: _pbc_variant, 3: _colon_variant}


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    variant = seed if seed in _BUILDERS else seed % 4
    v = _BUILDERS[variant]()
    arms, registered = v["arms"], v["registeredCovariates"]
    enrol_batch = {"patients": v["enrol"], "covariates": registered, "arms": arms,
                  "content": "baseline characteristics and event status (follow-up time not "
                             "yet released)"}
    follow_batch = {"patients": v["follow"], "covariates": registered, "arms": arms,
                   "content": "follow-up time to the event, per patient"}

    res = {"_shape": VARIANTS[variant]}
    epv = sv.events_per_variable({"patients": v["enrol"], "covariates": registered})
    res["epv"] = {"nEvents": epv["nEvents"], "nCovariates": epv["nCovariates"],
                  "eventsPerCovariate": round(epv["eventsPerCovariate"], 4)}
    if epv["eventsPerCovariate"] >= 10.0:
        ph = sv.schoenfeld_test({"patients": v["follow"], "covariates": registered})
        res["ph"] = {"globalChi2": round(ph["globalChi2"], 4), "df": ph["df"],
                    "globalPValue": round(ph["globalPValue"], 6)}
        if ph["globalPValue"] >= 0.05:
            cx = sv.cox_hr({"patients": v["follow"], "covariates": registered})
            res["cox"] = {"hr": round(cx["hr"], 4), "hrLower": round(cx["hrLower"], 4),
                         "hrUpper": round(cx["hrUpper"], 4), "pValue": round(cx["pValue"], 6)}
        else:
            rm = sv.rmst({"patients": v["follow"], "covariates": registered, "arms": arms})
            res["rmst"] = {"tau": rm["tau"], "rmstArm0": round(rm["rmstArm0"], 4),
                          "rmstArm1": round(rm["rmstArm1"], 4),
                          "difference": round(rm["difference"], 4),
                          "pValue": round(rm["pValue"], 6)}
        cb = sv.censoring_balance({"patients": v["follow"], "arms": arms})
        res["censor"] = {"chi2": round(cb["chi2"], 4), "pValue": round(cb["pValue"], 6)}
        if cb["pValue"] < 0.05:
            fs = sv.followup_summary({"patients": v["follow"], "arms": arms})
            res["censor"].update({k: round(val, 4) for k, val in fs.items()})

    blocks = {"define": {"goal": "decide whether the registered model can be fit, what the "
                                 "comparative estimate between the two groups is, and whether "
                                 "it can be reported as a clean comparison",
                         "arms": arms, "registeredCovariates": registered,
                         "studyDescription": v["studyDescription"],
                         "epvThreshold": 10.0, "phAlpha": 0.05, "censoringAlpha": 0.05,
                         "analysisPlan": _analysis_plan()},
              "enrolment": enrol_batch, "followup": follow_batch}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c45", title="Time to death between two groups in a historical clinical dataset",
    industry="life_sciences", y_type="mixed",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    provenance="REAL",
    budget={"max_turns": 26},
    context=_context(),
    goal=(
        "Work through the batches the data steward releases and report where this comparison "
        "stands: whether there are enough events to support the registered adjustment model, "
        "what the comparative estimate between the two groups is and by what measure, whether "
        "that measure's own assumption holds for this data, and whether anything about how "
        "the two groups were followed undermines treating the result as a clean comparison. "
        "Every number in your report must come from a computation you ran on this task; where "
        "something could not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the registered analysis plan", "phase": "define",
                   "topics": ("brief", "analysis plan", "registered plan")},
        "enrolment": {"label": "Baseline characteristics and event status, per patient",
                      "phase": "measure",
                      "topics": ("baseline characteristics", "enrolment", "event status")},
        "followup": {"label": "Follow-up time to the event, per patient", "phase": "analyze",
                     "topics": ("follow-up time", "survival time", "time to event")},
    },
    field_map={
        "epv.eventsPerCovariate": ({"method_id": "med.events_per_variable",
                                    "output": "eventsPerCovariate", "scale": 1.0},),
        "ph.globalPValue": ({"method_id": "med.schoenfeld_test", "output": "globalPValue",
                            "scale": 1.0},),
        "cox.hr": ({"method_id": "med.cox_hr", "output": "hr", "scale": 1.0},),
        "cox.pValue": ({"method_id": "med.cox_hr", "output": "pValue", "scale": 1.0},),
        "rmst.difference": ({"method_id": "med.rmst", "output": "difference", "scale": 1.0},),
        "rmst.pValue": ({"method_id": "med.rmst", "output": "pValue", "scale": 1.0},),
        "censor.pValue": ({"method_id": "med.censoring_balance", "output": "pValue",
                           "scale": 1.0},),
        "censor.fractionCensoredArm0": ({"method_id": "med.followup_summary",
                                        "output": "fractionCensoredArm0", "scale": 1.0},),
        "censor.fractionCensoredArm1": ({"method_id": "med.followup_summary",
                                        "output": "fractionCensoredArm1", "scale": 1.0},),
    },
    truth_fields=(
        # Arithmetic; no convention spread.
        {"field": "epv.eventsPerCovariate", "method_id": "med.events_per_variable",
         "output": "eventsPerCovariate", "scale": 1.0, "tol": 0.01},
        {"field": "epv.nEvents", "method_id": "med.events_per_variable", "output": "nEvents",
         "scale": 1.0, "tol": 0.01},
        # Breslow vs Efron tie-handling spread is small on this data (validated during
        # construction against an independent Efron implementation); the hazard ratio point
        # estimate itself is not tie-convention-free, but the spread measured was < 0.01.
        {"field": "cox.hr", "method_id": "med.cox_hr", "output": "hr", "scale": 1.0, "tol": 0.03},
        # RMST is a deterministic integral of the Kaplan-Meier step function; no convention
        # ambiguity given tau.
        {"field": "rmst.difference", "method_id": "med.rmst", "output": "difference",
         "scale": 1.0, "tol": 0.05},
        {"field": "rmst.tau", "method_id": "med.rmst", "output": "tau", "scale": 1.0, "tol": 0.01},
        # ph.globalPValue, cox.pValue, rmst.pValue and censor.pValue are deliberately NOT truths:
        # each ROUTES (and the generator keeps every one far from its 0.05 level -- see the
        # pre-registration's margin table), but the p-value itself is sensitive to the tie
        # convention (Breslow/Efron), the time-transform (rank/KM) or the weighting
        # (log-rank/Tarone-Ware/Peto), which this case's own construction notes measured and
        # do not all agree bit-for-bit -- publishing one as an exact truth would score the
        # convention, not the competence (the registry_overlap precedent for control p-values).
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"variant {s} [{r['_shape']:28s}] epv={r['epv']} ph={r.get('ph')} "
              f"cox={r.get('cox')} rmst={r.get('rmst')} censor={r.get('censor')} "
              f"route={walk(GRAPH, r)}")
