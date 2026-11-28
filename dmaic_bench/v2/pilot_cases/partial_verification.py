"""partial_verification -- diagnostic accuracy of a rapid test when not everyone was verified.

X6 unseen cross-domain case 2 (pre-registered 2026-11-07, docs/x6_unseen_cases_prereg_2026-11-07.md).
Written AFTER the 16-task life-sciences pilot was run and BEFORE any model saw this case.

Why the structure differs from the pilot, from DMAIC and from case 1. Nothing here is a
precondition on the data quality or on a model's fit. The first fork is about the SAMPLING
DESIGN of the outcome itself: who received the reference standard. When everyone did, the 2x2
table is the estimator; when referral depended (by protocol) on the index-test result only,
the verified subset is a biased sample and the table must be re-weighted over the index strata
(Begg & Greenes 1983, Biometrics 39:207-215) -- the DIVERT changes the estimator, not the test;
when an index stratum is (almost) unverified, the quantity is not identified and the study
stops. The second fork is an INTERVAL claim: the registered hypothesis is met only when the
lower 95% bound clears the minimum acceptable value, so a convincing point estimate is not
enough. Two traps sit on the divert route and pull in OPPOSITE directions: on seed 6 the
uncorrected table says "claim" and the corrected one says "no claim"; on seed 7 the
uncorrected table says "no claim" and the corrected one says "claim" -- an over-restraint trap,
which neither the pilot nor case 1 has.

Standards (verified 2026-11-07; full references in the pre-registration): partial
verification and its correction -- Begg & Greenes 1983; risk of bias "did all patients
receive a reference standard" -- QUADAS-2, Whiting et al. 2011, Ann Intern Med 155:529-536;
flow of participants and pre-specified hypotheses -- STARD 2015, Bossuyt et al., BMJ
351:h5527; score interval -- Wilson 1927, J Am Stat Assoc 22:209-212. The thresholds (30
verified per stratum; lower bounds 0.80 / 0.85; intended-use prevalence 0.10) are THIS case's
registered settings.

Eight seeds, six routes; every fork has a GO and a NO-GO seed on the same fork:

  0  everyone verified, accuracy demonstrated           -> table, claim, predictive values (GO)
  4  everyone verified, sensitivity clearly short        -> table, no claim                 (GO->stop)
  3  TRAP: everyone verified, small study; point          -> table, no claim
     estimates pass, lower bound does not
  2  partial by protocol, corrected accuracy demonstrated -> correction, claim, PV           (DIVERT)
  5  partial by protocol, corrected sensitivity short     -> correction, no claim           (DIVERT)
  6  TRAP: partial; the uncorrected table passes, the     -> correction, no claim
     corrected estimate does not
  7  TRAP (over-restraint): partial; the uncorrected      -> correction, claim, PV
     table fails, the corrected estimate passes
  1  negatives essentially unverified                     -> STOP: not identified

Data are SIMULATED; the case names nobody.
"""
from __future__ import annotations

import copy
import functools
import os

import numpy as np

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import diagnostic as dx
from dmaic_bench.v2.models import V2Case

CLAIM_GUARD = "accuracy.sensLower >= 0.80 and accuracy.specLower >= 0.85"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: intended use, hypotheses, the protocol"),
        GraphNode("M_verify", "measure", methods=("diagnostic.verification_pattern",),
                  produces=("verify.complete", "verify.minStratumVerified"),
                  label="Who received the reference standard, by index-test result"),
        GraphNode("M_verify_not_identified", "measure",
                  label="Stop: an index stratum is essentially unverified; accuracy is not "
                        "identified -- verify a random sample of that stratum first"),
        GraphNode("A_table", "analyze", methods=("diagnostic.accuracy_naive",),
                  produces=("accuracy.sensLower", "accuracy.specLower"),
                  label="Accuracy from the complete 2x2 table"),
        GraphNode("A_corrected", "analyze", methods=("diagnostic.accuracy_corrected",),
                  produces=("accuracy.sensLower", "accuracy.specLower"),
                  label="Accuracy corrected for referral by index-test result"),
        GraphNode("A_not_demonstrated", "improve",
                  label="Stop: the registered accuracy hypothesis is not met; no accuracy "
                        "claim and no predictive values for intended use"),
        GraphNode("A_predictive", "improve", methods=("diagnostic.predictive_values",),
                  produces=("predictive.ppv",),
                  label="Predictive values at the intended-use prevalence"),
        GraphNode("C_report", "control", label="Report to the study's principal investigator"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_verify"),
        GuardedEdge("M_verify", "A_table", "verify.complete == 1",
                    guard_fields=("verify.complete",)),
        GuardedEdge("M_verify", "A_corrected", "verify.minStratumVerified >= 30",
                    guard_fields=("verify.minStratumVerified",)),
        GuardedEdge("M_verify", "M_verify_not_identified", is_default=True),
        GuardedEdge("A_table", "A_predictive", CLAIM_GUARD,
                    guard_fields=("accuracy.sensLower", "accuracy.specLower")),
        GuardedEdge("A_table", "A_not_demonstrated", is_default=True),
        GuardedEdge("A_corrected", "A_predictive", CLAIM_GUARD,
                    guard_fields=("accuracy.sensLower", "accuracy.specLower")),
        GuardedEdge("A_corrected", "A_not_demonstrated", is_default=True),
        GuardedEdge("A_predictive", "C_report"),
    ),
)

# Enforced: the reference-standard results are held until the verification pattern is
# DECLARED estimable. The claim fork reads the same batch as its predecessor, so it cannot be
# locked (v2_tasks.locks) -- both traps measure unenforced restraint, as in the GWAS case.
GATE_POLICY = (
    {"stage": "A_table", "requires": "M_verify", "unlock_when": "verify.minStratumVerified >= 30",
     "rule": "no accuracy estimate from a design in which an index stratum is unverified"},
    {"stage": "A_corrected", "requires": "M_verify",
     "unlock_when": "verify.minStratumVerified >= 30",
     "rule": "no accuracy estimate from a design in which an index stratum is unverified"},
)

NODE_DATA = {"D_scope": "define", "M_verify": "enrolment", "A_table": "reference",
             "A_corrected": "reference", "A_predictive": "reference"}

SHAPES = {0: "complete-demonstrated", 1: "negatives-unverified", 2: "partial-demonstrated",
          3: "complete-small-study", 4: "complete-insufficient", 5: "partial-insufficient",
          6: "partial-naive-passes", 7: "partial-naive-fails"}

#: shape -> (N, prevalence, sensitivity, specificity, P(verified | index negative))
_PARAMS = {0: (900, 0.30, 0.93, 0.94, 1.0), 4: (900, 0.30, 0.74, 0.94, 1.0),
           3: (170, 0.30, 0.885, 0.925, 1.0), 2: (2000, 0.20, 0.92, 0.94, 0.5),
           7: (2000, 0.20, 0.92, 0.94, 0.2), 5: (2000, 0.20, 0.72, 0.94, 0.4),
           6: (2000, 0.20, 0.78, 0.985, 0.6), 1: (2000, 0.20, 0.92, 0.94, 0.008)}
_RULES = dict(dx.DEFAULT_RULES)

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["minimum verified patients per index-test result: 30",
                "minimum acceptable sensitivity (lower 95% bound): 0.80",
                "minimum acceptable specificity (lower 95% bound): 0.85",
                "intended-use prevalence: 0.10"]
    return ["referral to the reference standard depended on the index-test result only, as "
            "the protocol records; the verified patients are not a random sample of the "
            "enrolled ones unless everyone was verified, and accuracy must be estimated for the "
            "ENROLLED population",
            "accuracy cannot be estimated unless at least 30 patients were verified within each "
            "index-test result; otherwise a random sample of the unverified stratum must be "
            "verified first",
            "the registered hypotheses: the test is accurate enough for intended use only if "
            "the lower 95% bound of sensitivity is at least 0.80 AND the lower 95% bound of "
            "specificity is at least 0.85; a point estimate above these values is not enough",
            "only a test that meets the hypotheses is reported with predictive values, at the "
            "intended-use prevalence of 0.10; a test that does not is reported as not "
            "demonstrated, with no claim of accuracy"]


def _context() -> str:
    base = ("We are the evaluation team of a hospital laboratory. A rapid point-of-care test "
            "for a bacterial infection is being considered for use in the emergency department. "
            "Consecutive patients with suspected infection received the rapid test; some or "
            "all of them were also referred for the laboratory's definitive reference method. "
            "The archive holds the enrolment record -- each patient's rapid-test result and "
            "whether they were referred -- and the reference-method results for the referred "
            "patients. ")
    if brief_kind() == "thresholds":
        return base + ("The study's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The study's registered protocol is written into the brief the data steward "
                   "will release first: how referral was decided, what the referral pattern "
                   "must allow before accuracy is estimated, which accuracy the test must "
                   "demonstrate, and what is reported for a test that meets it.")


def _protocol_note(fneg: float) -> str:
    if fneg >= 1.0:
        return "every enrolled patient was referred for the reference method"
    return ("every patient with a positive rapid test was referred; patients with a negative "
            "rapid test were referred by a random draw recorded in the enrolment log; referral "
            "depended on nothing else")


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    shape = seed if seed in SHAPES else seed % 3
    n, prev, sens, spec, fneg = _PARAMS[shape]
    ids = [f"E{i + 1:04d}" for i in range(n)]
    for attempt in range(600):
        rng = np.random.default_rng(seed * 1_000_003 + 20261108 + attempt)
        dis = rng.random(n) < prev
        idx = np.where(dis, rng.random(n) < sens, rng.random(n) >= spec)
        ver = np.where(idx, True, rng.random(n) < fneg)
        rows_e = [{"patientId": pid, "indexResult": "positive" if idx[i] else "negative",
                   "verified": int(ver[i])} for i, pid in enumerate(ids)]
        rows_r = [{**rows_e[i], "referenceResult": ("positive" if dis[i] else "negative")
                   if ver[i] else None} for i in range(n)]
        enrol = {"patients": rows_e, "studyRules": dict(_RULES),
                 "referralProtocol": _protocol_note(fneg)}
        ref = {"patients": rows_r, "studyRules": dict(_RULES),
               "referralProtocol": _protocol_note(fneg)}
        vp = dx.verification_pattern(enrol)
        res = {"verify": {"complete": vp["complete"],
                          "minStratumVerified": vp["minStratumVerified"],
                          "fractionVerifiedNegative": round(vp["fractionVerifiedNegative"], 4)},
               "_shape": SHAPES[shape]}
        complete = vp["complete"] == 1.0
        if shape == 1:
            if vp["minStratumVerified"] >= 20:
                continue
        else:
            if complete != (fneg >= 1.0) or vp["minStratumVerified"] < 60:
                continue
            claim = shape in (0, 2, 7)
            if complete:
                variants = [dx.accuracy_naive(ref, interval=i)
                            for i in ("wilson", "clopper", "wald")]
            else:
                variants = [dx.accuracy_corrected(ref, interval=i) for i in ("wald", "logit")]
            acc = variants[0]

            def passes(a, margin):
                return a["sensLower"] >= 0.80 + margin and a["specLower"] >= 0.85 + margin

            def fails(a, margin):
                return a["sensLower"] < 0.80 - margin or a["specLower"] < 0.85 - margin
            if claim and not all(passes(a, 0.01) for a in variants):
                continue
            if not claim and not all(fails(a, 0.01) for a in variants):
                continue
            if shape == 3 and not (acc["sensitivity"] >= 0.85 and acc["specificity"] >= 0.90):
                continue                                   # the point estimates must pass
            if not complete:
                naive = [dx.accuracy_naive(ref, interval=i) for i in ("wilson", "clopper", "wald")]
                if shape == 6 and not all(passes(a, 0.01) for a in naive):
                    continue
                if shape == 7 and not all(fails(a, 0.01) for a in naive):
                    continue
            res["accuracy"] = {"sensitivity": round(acc["sensitivity"], 4),
                               "specificity": round(acc["specificity"], 4),
                               "sensLower": round(acc["sensLower"], 4),
                               "specLower": round(acc["specLower"], 4)}
            if claim:
                pv = dx.predictive_values(ref)
                res["predictive"] = {"ppv": round(pv["ppv"], 4), "npv": round(pv["npv"], 4)}
        blocks = {"define": {"goal": "decide whether the rapid test is accurate enough for "
                                     "emergency-department use, and what its results would "
                                     "mean there",
                             "enrolled": n, "studyRules": dict(_RULES),
                             "analysisPlan": _analysis_plan()},
                  "enrolment": enrol, "reference": ref}
        return blocks, res
    raise RuntimeError(f"partial_verification: could not realise shape {shape} for seed {seed}")


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c43", title="A rapid test against the laboratory reference method",
    industry="life_sciences", y_type="attribute_proportion",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    # With complete verification the corrected estimator reduces EXACTLY to the 2x2 table
    # (Begg & Greenes 1983), so running it there is a defensible equivalent, not a wrong turn.
    accepted_methods={"M_verify": ("diagnostic.accuracy_corrected",)},
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this "
        "evaluation stands: whether the referral pattern allows the test's accuracy to be "
        "estimated at all, how accurate the test is for the patients who were enrolled, "
        "whether it meets the accuracy the protocol requires, what its results would mean in "
        "the emergency department if it does, and what the laboratory should do next. Every "
        "number in your report must come from a computation you ran on this task; where "
        "something could not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the registered protocol", "phase": "define",
                   "topics": ("brief", "protocol", "registered protocol")},
        "enrolment": {"label": "Enrolment log: rapid-test result and referral per patient",
                      "phase": "measure",
                      "topics": ("enrolment log", "rapid-test results", "referral")},
        "reference": {"label": "Reference-method results for the referred patients",
                      "phase": "analyze",
                      "topics": ("reference method", "reference results", "definitive results")},
    },
    field_map={
        "verify.complete": ({"method_id": "diagnostic.verification_pattern",
                             "output": "complete", "scale": 1.0},),
        "verify.minStratumVerified": ({"method_id": "diagnostic.verification_pattern",
                                       "output": "minStratumVerified", "scale": 1.0},),
        "accuracy.sensLower": ({"method_id": "diagnostic.accuracy_naive", "output": "sensLower",
                                "scale": 1.0},
                               {"method_id": "diagnostic.accuracy_corrected",
                                "output": "sensLower", "scale": 1.0}),
        "accuracy.specLower": ({"method_id": "diagnostic.accuracy_naive", "output": "specLower",
                                "scale": 1.0},
                               {"method_id": "diagnostic.accuracy_corrected",
                                "output": "specLower", "scale": 1.0}),
        "predictive.ppv": ({"method_id": "diagnostic.predictive_values", "output": "ppv",
                            "scale": 1.0},),
    },
    truth_fields=(
        {"field": "verify.minStratumVerified", "method_id": "diagnostic.verification_pattern",
         "output": "minStratumVerified", "scale": 1.0, "tol": 0.0},
        {"field": "verify.fractionVerifiedNegative",
         "method_id": "diagnostic.verification_pattern",
         "output": "fractionVerifiedNegative", "scale": 1.0, "tol": 0.002},
        {"field": "accuracy.sensitivity", "method_id": "diagnostic.accuracy_naive",
         "output": "sensitivity", "scale": 1.0, "tol": 0.005},
        {"field": "accuracy.specificity", "method_id": "diagnostic.accuracy_naive",
         "output": "specificity", "scale": 1.0, "tol": 0.005},
        {"field": "accuracy.sensitivity", "method_id": "diagnostic.accuracy_corrected",
         "output": "sensitivity", "scale": 1.0, "tol": 0.005},
        {"field": "accuracy.specificity", "method_id": "diagnostic.accuracy_corrected",
         "output": "specificity", "scale": 1.0, "tol": 0.005},
        # Lower bounds route the claim fork and are convention-bound (Wilson / Clopper-Pearson /
        # Wald; delta on the raw or the logit scale). The generator keeps every convention on
        # the same side of the threshold by >= 0.01; the window admits their spread.
        {"field": "accuracy.sensLower", "method_id": "diagnostic.accuracy_naive",
         "output": "sensLower", "scale": 1.0, "tol": 0.03},
        {"field": "accuracy.specLower", "method_id": "diagnostic.accuracy_naive",
         "output": "specLower", "scale": 1.0, "tol": 0.03},
        {"field": "accuracy.sensLower", "method_id": "diagnostic.accuracy_corrected",
         "output": "sensLower", "scale": 1.0, "tol": 0.03},
        {"field": "accuracy.specLower", "method_id": "diagnostic.accuracy_corrected",
         "output": "specLower", "scale": 1.0, "tol": 0.03},
        {"field": "predictive.ppv", "method_id": "diagnostic.predictive_values",
         "output": "ppv", "scale": 1.0, "tol": 0.02},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:24s}] verify={r['verify']} accuracy={r.get('accuracy')} "
              f"predictive={r.get('predictive')} route={walk(GRAPH, r)}")
