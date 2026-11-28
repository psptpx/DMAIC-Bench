"""Reference implementations for X7 case adb_c47 (evidence synthesis: meta-analysis of trials).

Same contract as :mod:`dmaic_bench.truth.causal` / :mod:`dmaic_bench.truth.diagnostic`: one
released batch payload in, a flat dict of canonical outputs out; numpy + scipy only, so every
number is reproducible inside the pinned agent image.

The workflow is a standard aggregate-data meta-analysis of a per-study effect-size table
(``yi``, the study's own effect estimate on an additive scale -- a log odds ratio or a mean
difference -- and ``vi``, its sampling variance), exactly the table every meta-analysis package
(RevMan, metafor, R's ``meta``) expects as input. Three prerequisites are checked, in order,
before a pooled estimate is reported at face value:

* **heterogeneity.** Cochran's Q (DerSimonian & Laird 1986) and Higgins & Thompson's I^2 (2002,
  Statistics in Medicine 21:1539-1558, doi:10.1002/sim.1186) summarise how much of the
  variation across studies is beyond chance. The I^2 band 0-40%/30-60%/50-90%/75-100% ("might
  not be important" / moderate / substantial / considerable) is the Cochrane Handbook's own
  rough guide (Handbook for Systematic Reviews of Interventions, chapter 10, "Analysing data
  and undertaking meta-analyses"; the same chapter recommends reporting a 95% PREDICTION
  interval -- not just a confidence interval -- once a random-effects model is used, following
  Higgins, Thompson & Spiegelhalter 2009, J R Stat Soc A 172:137-159). Cochran's Q has LOW POWER
  to detect heterogeneity when few studies are pooled, so a non-significant Q does not certify
  homogeneity on its own -- this is why the route below forks on I^2, not on Q's p-value, and a
  reader who forks on the p-value alone is the trap adb_c47 seed 6 exists to catch.
* **small-study effects / funnel-plot asymmetry**, Egger's regression test (Egger, Davey Smith,
  Schneider & Minder 1997, BMJ 315:629-634, doi:10.1136/bmj.315.7109.629): a weighted regression
  of each study's effect estimate on its standard error, with a multiplicative dispersion term
  (the classic "model=lm" variant, as opposed to later mixed-effects extensions of the same
  idea); a significant intercept/slope indicates the funnel plot is asymmetric, which MAY
  reflect publication bias but may also reflect genuine heterogeneity or chance (Sterne et al.
  2011, BMJ 343:d4002, doi:10.1136/bmj.d4002).
* **statistical power of that test.** The Cochrane Handbook (chapter 10) recommends the three
  regression/rank tests for small-study effects only when at least 10 studies are pooled, "since
  power is usually too low to distinguish chance from real asymmetry" with fewer (consistent
  with Sterne et al. 2011). Below 10 studies the test is not interpreted at all, whatever p-value
  it produces.

Every numeric rule above comes from the four sources named in the X7 pre-registration
(docs/x7_pharma_prereg_2026-11-08.md); none is invented. The 50%/10-study thresholds are the
case's own OPERATIONALISATION of a "rough guide" and a "usually too low" the sources state
qualitatively, exactly as earlier cases in this corpus declare their own registered settings on
top of a cited qualitative rule (see e.g. causal.py's 0.05/0.40 positivity fractions).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

_Z = 1.959964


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


def frame(payload):
    """``(yi, vi, labels)`` -- the per-study effect estimate and its sampling variance.

    A released batch is a list of study rows under ``"studies"``, each already carrying its own
    effect size ``yi`` (natural-log scale for a ratio measure, raw scale for a mean difference --
    the batch's ``effectMeasure`` names which) and sampling variance ``vi``; this is exactly the
    two-column table ``escalc()``/``rma()`` expect in metafor, and the unit every systematic
    review's "data and analyses" table publishes once effect sizes have been extracted.
    """
    rows = payload.get("studies") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or len(rows) < 3 or not isinstance(rows[0], dict):
        raise _nv("studies must be a list of per-study {yi, vi} row dicts")
    yi, vi, labels = [], [], []
    for r in rows:
        y, v = _num(r.get("yi")), _num(r.get("vi"))
        if y is None or v is None or not (v > 0) or not math.isfinite(y):
            raise _nv("every study row needs a finite yi and a positive vi")
        yi.append(y)
        vi.append(v)
        labels.append(str(r.get("study", "")))
    return np.asarray(yi, dtype=float), np.asarray(vi, dtype=float), labels


# =========================================================================== methods

def heterogeneity(payload):
    """Cochran's Q, Higgins & Thompson's I^2 and tau^2 (DerSimonian-Laird), from the
    fixed-effect (inverse-variance) fit. ``nStudies`` is simply the row count of the released
    table -- a structural fact, not a separate measurement."""
    yi, vi, _labels = frame(payload)
    k = len(yi)
    w = 1.0 / vi
    theta_fe = float((w * yi).sum() / w.sum())
    q = float((w * (yi - theta_fe) ** 2).sum())
    df = k - 1
    q_p = float(stats.chi2.sf(q, df)) if df > 0 else float("nan")
    i2 = max(0.0, (q - df) / q) * 100.0 if q > 0 else 0.0
    c = float(w.sum() - (w ** 2).sum() / w.sum())
    tau2 = max(0.0, (q - df) / c) if c > 0 else 0.0
    return {"q": q, "qPValue": q_p, "i2": i2, "tau2": tau2, "nStudies": float(k),
            "degreesOfFreedom": float(df)}


def pool_common(payload):
    """Fixed-effect (common-effect) inverse-variance pooled estimate and its 95% CI.

    A single true effect is assumed shared by every study, so the pooled variance is just the
    reciprocal of the summed precisions -- the textbook inverse-variance estimator.
    """
    yi, vi, _labels = frame(payload)
    w = 1.0 / vi
    est = float((w * yi).sum() / w.sum())
    se = math.sqrt(float(1.0 / w.sum()))
    return {"estimate": est, "standardError": se, "ciLower": est - _Z * se,
            "ciUpper": est + _Z * se, "nStudies": float(len(yi))}


def pool_random(payload):
    """DerSimonian-Laird random-effects pooled estimate, its 95% CI, and the 95% PREDICTION
    interval for the effect in a new study (Higgins, Thompson & Spiegelhalter 2009), using the
    SAME tau^2 that :func:`heterogeneity` reports -- the Cochrane Handbook's recommendation to
    report the prediction interval once a random-effects model is used, not only a CI for the
    mean."""
    yi, vi, _labels = frame(payload)
    k = len(yi)
    het = heterogeneity(payload)
    tau2 = het["tau2"]
    wstar = 1.0 / (vi + tau2)
    est = float((wstar * yi).sum() / wstar.sum())
    var_re = float(1.0 / wstar.sum())
    se = math.sqrt(var_re)
    out = {"estimate": est, "standardError": se, "ciLower": est - _Z * se,
           "ciUpper": est + _Z * se, "tau2": tau2, "nStudies": float(k)}
    if k > 2:
        tcrit = float(stats.t.ppf(0.975, k - 2))
        half = tcrit * math.sqrt(tau2 + var_re)
        out["predLower"], out["predUpper"] = est - half, est + half
    return out


def egger_test(payload):
    """Egger's regression test for funnel-plot asymmetry (Egger et al. 1997): a weighted
    least-squares regression of ``yi`` on its own standard error, weighted by ``1/vi``, with a
    multiplicative (estimated, not fixed-at-1) dispersion term -- the classic test, as opposed
    to later mixed-effects extensions of the same idea. The coefficient on the standard error is
    tested against zero with a t distribution on ``k - 2`` degrees of freedom; this is
    algebraically the same test as the textbook formulation (regressing the standardized effect
    ``yi/se_i`` on the precision ``1/se_i``) -- see the module docstring."""
    yi, vi, _labels = frame(payload)
    k = len(yi)
    if k < 4:
        raise _nv("Egger's regression test needs at least 4 studies to have 2 residual df")
    sei = np.sqrt(vi)
    x = np.column_stack([np.ones(k), sei])
    w = 1.0 / vi
    xtwx = (x.T * w) @ x
    xtwx_inv = np.linalg.inv(xtwx)
    beta = xtwx_inv @ (x.T * w) @ yi
    resid = yi - x @ beta
    wrss = float((resid ** 2 * w).sum())
    dof = k - 2
    disp = wrss / dof
    se_beta = np.sqrt(disp * np.diag(xtwx_inv))
    t_val = float(beta[1] / se_beta[1])
    p_val = float(2.0 * stats.t.sf(abs(t_val), dof))
    return {"intercept": float(beta[0]), "slopeOnSe": float(beta[1]), "tValue": t_val,
            "pValue": p_val, "degreesOfFreedom": float(dof), "nStudies": float(k)}


PHARMA_META_IMPLS = {
    "pharma.meta_heterogeneity": heterogeneity,
    "pharma.meta_pool_common": pool_common,
    "pharma.meta_pool_random": pool_random,
    "pharma.meta_egger": egger_test,
}
