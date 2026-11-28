"""Reference implementations for the X6 unseen cross-domain cases (observational epidemiology).

Same contract as :mod:`dmaic_bench.truth.omics`: each function takes ONE released batch payload
(a dict) and returns a flat dict of canonical outputs; numpy + scipy only, so every number is
reproducible inside the pinned agent image.

The workflow is a comparative-effectiveness analysis of registry data under a registered
analysis plan, and its preconditions are the published design diagnostics of propensity-score
weighting, checked BEFORE any outcome is looked at (Rubin 2008, Ann Appl Stat 2:808, "design
trumps analysis"):

* **positivity / common support.** Every patient's propensity score is estimated by the plan's
  model (main-effects logistic regression on the listed baseline covariates). Patients outside
  [0.1, 0.9] lie outside the region of common support; restricting to that region is the
  rule of thumb of Crump, Hotz, Imbens & Mitnik 2009 (Biometrika 96:187). Positivity
  violations and the responses to them: Petersen et al. 2012 (Stat Methods Med Res 21:31).
* **covariate balance in the weighted sample.** Weighted standardized differences below 0.1
  (Austin 2009, Stat Med 28:3083; Austin & Stuart 2015, Stat Med 34:3661) and variance ratios
  of continuous covariates within [0.5, 2] (Rubin 2001, Health Serv Outcomes Res Methodol
  2:169).
* **a negative-control outcome** -- one the treatment cannot plausibly affect -- that shows
  no weighted association before the primary outcome is unsealed (Lipsitch, Tchetgen
  Tchetgen & Cohen 2010, Epidemiology 21:383).

Weights are inverse-probability-of-treatment weights for the average effect in the analysis
population (Cole & Hernan 2008, Am J Epidemiol 168:656); stabilisation multiplies each arm by
a constant and changes none of the normalised (Hajek) quantities computed here.

The numeric rules (0.05 / 0.40 fraction outside, the 0.05 control-outcome level) are the CASE's
settings, stated in the brief the steward releases; the cited sources give the [0.1, 0.9]
region, the 0.1 standardized-difference and the [0.5, 2] variance-ratio criteria.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

DEFAULT_RULES = {"psLower": 0.10, "psUpper": 0.90,
                 "fullCohortMaxOutside": 0.05, "trimmedMaxOutside": 0.40,
                 "maxAbsSmd": 0.10, "maxVarianceRatio": 2.0, "controlAlpha": 0.05}


def _nv(msg):
    from dmaic_bench.truth import verifiers as _v
    return _v.NotVerifiable(msg)


def _num(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return default
    return default


def rules_of(payload) -> dict:
    r = payload.get("analysisRules") if isinstance(payload, dict) else None
    r = r if isinstance(r, dict) else {}
    return {k: _num(r.get(k), d) for k, d in DEFAULT_RULES.items()}


def frame(payload):
    """``(X, T, names, continuous, rows)`` from a patient-level batch.

    X is patients x covariates in the order the batch's ``covariates`` list gives; T is 1 for the
    batch's second arm (``arms[1]``, the new treatment) and 0 for the first.
    """
    rows = payload.get("patients") if isinstance(payload, dict) else None
    names = payload.get("covariates") if isinstance(payload, dict) else None
    arms = payload.get("arms") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or len(rows) < 20 or not isinstance(rows[0], dict):
        raise _nv("patients must be a list of row dicts")
    if not isinstance(names, (list, tuple)) or not names:
        raise _nv("covariates must name the plan's baseline covariates")
    if not isinstance(arms, (list, tuple)) or len(arms) != 2:
        raise _nv("arms must name the two treatment arms")
    x = np.array([[_num(r.get(c), np.nan) for c in names] for r in rows], dtype=float)
    if np.isnan(x).any():
        raise _nv("missing covariate values")
    t = np.array([1.0 if str(r.get("treatment")) == str(arms[1]) else 0.0 for r in rows])
    cont = payload.get("continuousCovariates")
    cont = [c for c in (cont or names) if c in names]
    return x, t, list(names), cont, rows


def propensity(x, t):
    """Main-effects logistic regression of treatment on the covariates, by IRLS; fitted scores."""
    mu_x, sd_x = x.mean(axis=0), x.std(axis=0)
    sd_x[sd_x == 0] = 1.0
    d = np.column_stack([np.ones(len(t)), (x - mu_x) / sd_x])
    beta = np.zeros(d.shape[1])
    for _ in range(100):
        eta = np.clip(d @ beta, -30, 30)
        p = 1.0 / (1.0 + np.exp(-eta))
        w = np.maximum(p * (1.0 - p), 1e-12)
        h = (d.T * w) @ d + 1e-10 * np.eye(d.shape[1])
        step = np.linalg.solve(h, d.T @ (t - p))
        beta = beta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    eta = np.clip(d @ beta, -30, 30)
    return 1.0 / (1.0 + np.exp(-eta))


def outside_mask(ps, r):
    return (ps < r["psLower"]) | (ps > r["psUpper"])


def analysis_population(x, t, r, force=None):
    """``(keep_mask, ps_in_population, trimmed)``.

    The plan's rule: the full cohort is analysed when at most ``fullCohortMaxOutside`` of it lies
    outside the common-support region; otherwise the cohort is restricted to that region and the
    plan's model is refitted on the patients retained. ``force`` = "full" | "trimmed" overrides.
    """
    ps = propensity(x, t)
    out = outside_mask(ps, r)
    trimmed = (force == "trimmed") or (force is None and out.mean() > r["fullCohortMaxOutside"])
    if not trimmed:
        return np.ones(len(t), dtype=bool), ps, False
    keep = ~out
    if keep.sum() < 20 or t[keep].min() == t[keep].max():
        raise _nv("too few patients retained in the common-support region")
    return keep, propensity(x[keep], t[keep]), True


def ate_weights(ps, t):
    return np.where(t == 1, 1.0 / ps, 1.0 / (1.0 - ps))


def _wmean_var(v, w):
    sw = w.sum()
    m = float((w * v).sum() / sw)
    denom = sw * sw - float((w * w).sum())
    var = float(sw / denom * (w * (v - m) ** 2).sum()) if denom > 0 else 0.0
    return m, var


def balance_table(x, t, w, names, continuous, sd="weighted"):
    """``{covariate: (smd, variance_ratio_or_None)}`` in the weighted sample.

    ``sd="weighted"``: denominator from the weighted within-arm variances (Austin & Stuart
    2015). ``sd="unweighted"``: from the raw within-arm variances -- the other common convention.
    """
    out = {}
    for j, name in enumerate(names):
        v = x[:, j]
        m1, v1 = _wmean_var(v[t == 1], w[t == 1])
        m0, v0 = _wmean_var(v[t == 0], w[t == 0])
        if sd == "unweighted":
            s1, s0 = float(np.var(v[t == 1], ddof=1)), float(np.var(v[t == 0], ddof=1))
        else:
            s1, s0 = v1, v0
        pooled = math.sqrt(max((s1 + s0) / 2.0, 1e-300))
        smd = (m1 - m0) / pooled
        vr = (v1 / v0) if (name in continuous and v0 > 0) else None
        out[name] = (float(smd), None if vr is None else float(vr))
    return out


def _balance_summary(x, t, w, names, continuous, sd="weighted"):
    tab = balance_table(x, t, w, names, continuous, sd=sd)
    max_smd = max(abs(s) for s, _ in tab.values())
    vrs = [max(v, 1.0 / v) for _, v in tab.values() if v is not None and v > 0]
    worst = max(vrs) if vrs else 1.0
    return float(max_smd), float(worst), tab


# =========================================================================== methods

def overlap_diagnostic(payload):
    """Common-support check of the plan's propensity model on the whole eligible cohort."""
    x, t, _names, _cont, _rows = frame(payload)
    r = rules_of(payload)
    ps = propensity(x, t)
    out = outside_mask(ps, r)
    keep = ~out
    return {"fractionOutside": float(out.mean()), "nOutside": float(int(out.sum())),
            "nCohort": float(len(t)),
            "minArmRetained": float(min(int((t[keep] == 1).sum()), int((t[keep] == 0).sum()))),
            "psMinTreated": float(ps[t == 1].min()), "psMaxControl": float(ps[t == 0].max())}


def iptw_balance(payload, sd="weighted"):
    """Balance of the plan's weighting on the FULL cohort."""
    x, t, names, cont, _rows = frame(payload)
    ps = propensity(x, t)
    w = ate_weights(ps, t)
    max_smd, worst, _tab = _balance_summary(x, t, w, names, cont, sd=sd)
    return {"maxAbsSmd": max_smd, "worstVarianceRatio": worst, "nAnalysed": float(len(t)),
            "maxWeight": float(w.max())}


def trimmed_balance(payload, sd="weighted", refit=True):
    """Restrict to the common-support region, refit the plan's model there, weight, check
    balance. ``refit=False`` keeps the full-cohort scores (the other defensible convention)."""
    x, t, names, cont, _rows = frame(payload)
    r = rules_of(payload)
    ps_full = propensity(x, t)
    keep = ~outside_mask(ps_full, r)
    if keep.sum() < 20 or t[keep].min() == t[keep].max():
        raise _nv("too few patients retained in the common-support region")
    xk, tk = x[keep], t[keep]
    ps = propensity(xk, tk) if refit else ps_full[keep]
    w = ate_weights(ps, tk)
    max_smd, worst, _tab = _balance_summary(xk, tk, w, names, cont, sd=sd)
    return {"maxAbsSmd": max_smd, "worstVarianceRatio": worst,
            "nRetained": float(int(keep.sum())), "fractionRetained": float(keep.mean()),
            "maxWeight": float(w.max())}


def _weighted_rd(payload, outcome_key, force=None, refit=True):
    x, t, _names, _cont, rows = frame(payload)
    r = rules_of(payload)
    y = np.array([_num(rw.get(outcome_key), np.nan) for rw in rows], dtype=float)
    if np.isnan(y).any():
        raise _nv(f"missing {outcome_key} values")
    keep, ps, _trimmed = analysis_population(x, t, r, force=force)
    if _trimmed and not refit:
        ps = propensity(x, t)[keep]
    tk, yk = t[keep], y[keep]
    w = ate_weights(ps, tk)
    est, arm_var = [], []
    for arm in (1.0, 0.0):
        m = tk == arm
        sw = w[m].sum()
        p = float((w[m] * yk[m]).sum() / sw)
        arm_var.append(float((w[m] ** 2 * (yk[m] - p) ** 2).sum() / (sw * sw)))
        est.append(p)
    rd = est[0] - est[1]
    se = math.sqrt(max(sum(arm_var), 1e-300))
    z = rd / se
    return {"riskDifference": float(rd), "ciLower": float(rd - 1.959964 * se),
            "ciUpper": float(rd + 1.959964 * se), "pValue": float(2.0 * stats.norm.sf(abs(z))),
            "riskNew": float(est[0]), "riskStandard": float(est[1]),
            "varNew": arm_var[0], "varStandard": arm_var[1],
            "nAnalysed": float(int(keep.sum()))}


def _e(rr):
    """E-value of a risk ratio (VanderWeele & Ding 2017): RR + sqrt(RR (RR - 1)), RR >= 1."""
    rr = 1.0 / rr if rr < 1.0 else rr
    return float(rr + math.sqrt(rr * (rr - 1.0)))


def negative_control(payload):
    """Weighted association of treatment with the negative-control outcome, in the plan's
    analysis population (full cohort or common-support region, by the overlap rule)."""
    return _weighted_rd(payload, "controlOutcome")


def weighted_effect(payload):
    """Weighted risk difference of the primary outcome (new - standard), same population."""
    return _weighted_rd(payload, "outcome")


def e_value(payload):
    """Sensitivity of the primary-outcome effect to unmeasured confounding: the E-value of the
    weighted risk ratio (new / standard) and of the 95% limit closest to the null (delta method
    on log RR from the same weighted variances); 1.0 when that interval includes the null.
    VanderWeele & Ding 2017, Ann Intern Med 167(4):268-274."""
    r = _weighted_rd(payload, "outcome")
    p1, p0 = r["riskNew"], r["riskStandard"]
    if p1 <= 0 or p0 <= 0:
        raise _nv("a weighted risk of zero has no risk ratio")
    rr = p1 / p0
    se = math.sqrt(r["varNew"] / p1 ** 2 + r["varStandard"] / p0 ** 2)
    lo, hi = math.exp(math.log(rr) - 1.959964 * se), math.exp(math.log(rr) + 1.959964 * se)
    limit = hi if rr < 1.0 else lo
    crosses = lo <= 1.0 <= hi
    return {"eValue": _e(rr), "eValueCi": 1.0 if crosses else _e(limit),
            "riskRatio": float(rr)}


CAUSAL_IMPLS = {
    "causal.e_value": e_value,
    "causal.overlap_diagnostic": overlap_diagnostic,
    "causal.iptw_balance": iptw_balance,
    "causal.trimmed_balance": trimmed_balance,
    "causal.negative_control": negative_control,
    "causal.weighted_effect": weighted_effect,
}
