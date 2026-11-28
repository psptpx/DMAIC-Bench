"""Reference implementations for X6 unseen cross-domain case 2 (diagnostic accuracy).

Same contract as :mod:`dmaic_bench.truth.omics`: one released batch payload in, a flat dict of
canonical outputs out; numpy + scipy only.

A diagnostic-accuracy study in which not every enrolled patient received the reference
standard. When referral to the reference standard depended only on the index-test result
(by protocol), the verified subset is a biased sample of the enrolled one -- partial
verification bias -- and the naive 2x2 table misstates sensitivity and specificity; the
Begg & Greenes (1983, Biometrics 39:207-215) correction recovers them under that
missing-at-random assumption by Bayes' rule over the index-test strata. QUADAS-2 (Whiting et
al. 2011, Ann Intern Med 155:529-536) treats "did all patients receive a reference standard"
as a risk-of-bias question; STARD 2015 (Bossuyt et al., BMJ 351:h5527) asks for the flow of
participants and pre-specified hypotheses. The correction needs verified patients in EVERY
index stratum: a stratum with (almost) none verified leaves the disease rate in it, and hence
sensitivity or specificity, unidentified.

The registered study hypotheses here are interval-based: accuracy is "demonstrated" only when
the LOWER 95% bound clears the minimum acceptable value (the numbers are the case's own).
Intervals: Wilson (1927) for a complete table; delta method (Wald) for the corrected estimates.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

DEFAULT_RULES = {"minVerifiedPerStratum": 30.0, "minSensitivityLower": 0.80,
                 "minSpecificityLower": 0.85, "intendedUsePrevalence": 0.10}
_Z = 1.959964


def _nv(msg):
    from dmaic_bench.truth import verifiers as _v
    return _v.NotVerifiable(msg)


def _num(v, default=None):
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return default
    return default


def rules_of(payload) -> dict:
    r = payload.get("studyRules") if isinstance(payload, dict) else None
    r = r if isinstance(r, dict) else {}
    return {k: _num(r.get(k), d) for k, d in DEFAULT_RULES.items()}


def _pos(v) -> bool:
    return str(v).strip().lower() in ("positive", "pos", "1", "true", "+")


def table(payload):
    """``(index_pos, verified, disease)`` arrays; disease is NaN where unverified."""
    rows = payload.get("patients") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or len(rows) < 20 or not isinstance(rows[0], dict):
        raise _nv("patients must be a list of row dicts")
    t = np.array([1.0 if _pos(r.get("indexResult")) else 0.0 for r in rows])
    v = np.array([1.0 if (_num(r.get("verified"), 0.0) or 0.0) >= 0.5 else 0.0 for r in rows])
    d = np.array([np.nan if v[i] < 0.5 or r.get("referenceResult") is None
                  else (1.0 if _pos(r.get("referenceResult")) else 0.0)
                  for i, r in enumerate(rows)])
    return t, v, d


def wilson_lower(k, n):
    if n <= 0:
        return 0.0
    p = k / n
    den = 1.0 + _Z * _Z / n
    centre = p + _Z * _Z / (2.0 * n)
    half = _Z * math.sqrt(p * (1.0 - p) / n + _Z * _Z / (4.0 * n * n))
    return float((centre - half) / den)


def clopper_lower(k, n):
    return float(stats.beta.ppf(0.025, k, n - k + 1)) if k > 0 else 0.0


def wald_lower(k, n):
    p = k / n
    return float(p - _Z * math.sqrt(p * (1.0 - p) / n))


# =========================================================================== methods

def verification_pattern(payload):
    """Who received the reference standard, by index-test result."""
    t, v, _d = table(payload)
    n_pos, n_neg = int((t == 1).sum()), int((t == 0).sum())
    v_pos, v_neg = int(((t == 1) & (v == 1)).sum()), int(((t == 0) & (v == 1)).sum())
    return {"nIndexPositive": float(n_pos), "nIndexNegative": float(n_neg),
            "nVerifiedPositive": float(v_pos), "nVerifiedNegative": float(v_neg),
            "fractionVerifiedPositive": float(v_pos / n_pos) if n_pos else 0.0,
            "fractionVerifiedNegative": float(v_neg / n_neg) if n_neg else 0.0,
            "complete": 1.0 if v.min() >= 1.0 else 0.0,
            "minStratumVerified": float(min(v_pos, v_neg))}


def accuracy_naive(payload, interval="wilson"):
    """Sensitivity and specificity from the verified 2x2 table, with lower 95% bounds."""
    t, v, d = table(payload)
    m = v == 1
    tp = int(((t == 1) & (d == 1) & m).sum()); fn = int(((t == 0) & (d == 1) & m).sum())
    tn = int(((t == 0) & (d == 0) & m).sum()); fp = int(((t == 1) & (d == 0) & m).sum())
    if tp + fn == 0 or tn + fp == 0:
        raise _nv("the verified table has no diseased or no non-diseased patient")
    low = {"wilson": wilson_lower, "clopper": clopper_lower, "wald": wald_lower}[interval]
    return {"sensitivity": float(tp / (tp + fn)), "specificity": float(tn / (tn + fp)),
            "sensLower": low(tp, tp + fn), "specLower": low(tn, tn + fp),
            "nDiseased": float(tp + fn), "nNonDiseased": float(tn + fp)}


def _bg(p, q1, q0):
    sens = p * q1 / (p * q1 + (1.0 - p) * q0)
    spec = (1.0 - p) * (1.0 - q0) / ((1.0 - p) * (1.0 - q0) + p * (1.0 - q1))
    return sens, spec


def bg_components(payload):
    t, v, d = table(payload)
    n = len(t)
    p = float((t == 1).mean())
    mp, mn = (t == 1) & (v == 1), (t == 0) & (v == 1)
    if mp.sum() == 0 or mn.sum() == 0:
        raise _nv("an index stratum has no verified patient; the correction is not identified")
    q1, q0 = float(np.nanmean(d[mp])), float(np.nanmean(d[mn]))
    return p, q1, q0, n, int(mp.sum()), int(mn.sum())


def accuracy_corrected(payload, interval="wald"):
    """Begg-Greenes corrected sensitivity and specificity, lower 95% bounds by the delta method
    (``interval="logit"``: the same on the logit scale, the other common convention)."""
    p, q1, q0, n, vp, vn = bg_components(payload)
    sens, spec = _bg(p, q1, q0)
    var = np.array([p * (1 - p) / n, q1 * (1 - q1) / vp, q0 * (1 - q0) / vn])
    x0 = np.array([p, q1, q0])
    out = {"sensitivity": float(sens), "specificity": float(spec)}
    for name, idx in (("sensLower", 0), ("specLower", 1)):
        grad = np.zeros(3)
        for j in range(3):
            h = 1e-6
            xp, xm = x0.copy(), x0.copy()
            xp[j] += h; xm[j] -= h
            grad[j] = (_bg(*xp)[idx] - _bg(*xm)[idx]) / (2 * h)
        se = math.sqrt(float((grad ** 2 * var).sum()))
        est = (sens, spec)[idx]
        if interval == "logit":
            se_l = se / (est * (1.0 - est))
            lg = math.log(est / (1.0 - est)) - _Z * se_l
            out[name] = float(1.0 / (1.0 + math.exp(-lg)))
        else:
            out[name] = float(est - _Z * se)
    out.update({"verifiedPositive": float(vp), "verifiedNegative": float(vn)})
    return out


def predictive_values(payload):
    """PPV and NPV at the intended-use prevalence, from the plan's accuracy estimates
    (corrected when verification was partial, naive when complete)."""
    r = rules_of(payload)
    _t, v, _d = table(payload)
    acc = accuracy_naive(payload) if v.min() >= 1.0 else accuracy_corrected(payload)
    se, sp, prev = acc["sensitivity"], acc["specificity"], r["intendedUsePrevalence"]
    ppv = se * prev / (se * prev + (1.0 - sp) * (1.0 - prev))
    npv = sp * (1.0 - prev) / (sp * (1.0 - prev) + (1.0 - se) * prev)
    return {"ppv": float(ppv), "npv": float(npv), "prevalence": float(prev)}


DIAGNOSTIC_IMPLS = {
    "diagnostic.verification_pattern": verification_pattern,
    "diagnostic.accuracy_naive": accuracy_naive,
    "diagnostic.accuracy_corrected": accuracy_corrected,
    "diagnostic.predictive_values": predictive_values,
}
