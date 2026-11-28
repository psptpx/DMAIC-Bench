"""Reference implementations for the X7 cross-domain case adb_c54 (online experiments and
measurement: comparing two groups on a multi-item psychological scale).

Same contract as :mod:`dmaic_bench.truth.diagnostic`: one released batch payload in, a flat
dict of canonical outputs out; numpy + scipy only.

The workflow is a group comparison on a multi-item self-report scale, and its prerequisites are
the published measurement chain that must hold before a mean difference on the scale is
meaningful at all:

* **internal-consistency reliability.** A scale too unreliable to trust is not rescued by a
  larger sample; Cronbach's alpha below the conventional 0.70 (Nunnally 1978, "Psychometric
  Theory", 2nd ed., McGraw-Hill; the 0.70 convention for early-stage research is restated in
  Vandenberg & Lance 2000, Organ Res Methods 3:4-70, as a precondition the invariance literature
  assumes rather than re-derives) means the summed/averaged items are not measuring one thing
  precisely enough to interpret a group difference in them.
* **measurement-model fit (CFA).** A single-factor model must actually fit the items before a
  "scale score" is a defensible summary of them; Hu & Bentler (1999, Struct Equ Modeling 6:1-55)
  propose CFI >= .95 combined with SRMR <= .08 as a combinatorial rule for close approximate
  fit under maximum likelihood.
* **measurement invariance across the groups being compared** (configural -> metric -> scalar;
  Vandenberg & Lance 2000, Organ Res Methods 3:4-70; Putnick & Bornstein 2016, Dev Rev 41:71-90).
  Metric invariance (equal loadings) licenses comparing relationships; SCALAR invariance (equal
  loadings AND intercepts) is the precondition for comparing MEANS -- without it, a group
  difference in the observed items can reflect response-scale/intercept bias rather than a true
  difference in the underlying trait (Chen 2007, Struct Equ Modeling 14:464-504, gives the
  Delta-CFI / Delta-RMSEA cutoffs this case's guard uses: a drop in CFI of >= .010 together with
  a rise in RMSEA of >= .015, relative to the less-constrained model, flags noninvariance for
  the per-group sample sizes here). When scalar invariance fails, Vandenberg & Lance (2000) and
  Putnick & Bornstein (2016) point to PARTIAL invariance (freeing the one item whose intercept
  differs) as the remedial analysis, not abandoning the comparison outright.

Single-factor ML fit (covariance structure for the CFA-fit check; joint mean+covariance
structure, multi-group, for invariance) is by direct numerical maximum likelihood
(``scipy.optimize``) on the sufficient statistics (per-group mean vector and covariance
matrix) -- the standard multi-group SEM discrepancy function (e.g. Sorbom 1974, Psychometrika
39:229-239): F_ML = log|Sigma| + tr(S Sigma^-1) - log|S| - p + (xbar - mu)' Sigma^-1 (xbar - mu),
summed over groups and weighted by each group's n. The independence/baseline model used for
CFI/TLI has a closed form (zero covariances, variances and means at their sample values) and
needs no optimizer.

The numeric settings here (0.70 / .95+.08 / .010+.015) are stated in the brief the steward
releases; the cited sources give the conventions.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats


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


DEFAULT_RULES = {"minAlpha": 0.70, "minCfi": 0.95, "maxSrmr": 0.08,
                 "deltaCfiFlag": 0.010, "deltaRmseaFlag": 0.015}


def rules_of(payload) -> dict:
    r = payload.get("studyRules") if isinstance(payload, dict) else None
    r = r if isinstance(r, dict) else {}
    return {k: _num(r.get(k), d) for k, d in DEFAULT_RULES.items()}


def _items_matrix(payload):
    rows = payload.get("respondents") if isinstance(payload, dict) else None
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or len(rows) < 20 or not isinstance(rows[0], dict):
        raise _nv("respondents must be a list of row dicts")
    if not isinstance(items, (list, tuple)) or len(items) < 3:
        raise _nv("items must name >= 3 scale items")
    x = np.array([[_num(r.get(c), np.nan) for c in items] for r in rows], dtype=float)
    if np.isnan(x).any():
        raise _nv("missing item values")
    return x, list(items)


def _groups_matrix(payload):
    x, items = _items_matrix(payload)
    rows = payload.get("respondents")
    g = [str(r.get("group")) for r in rows]
    labels = sorted(set(g), key=g.index)
    if len(labels) != 2:
        raise _nv("group must name exactly two levels")
    mask1 = np.array([v == labels[1] for v in g])
    return x, items, mask1, labels


# =========================================================================== reliability

def cronbach_alpha(x: np.ndarray) -> float:
    k = x.shape[1]
    item_var = x.var(axis=0, ddof=1)
    total_var = x.sum(axis=1).var(ddof=1)
    if total_var <= 0:
        raise _nv("zero total-score variance")
    return float(k / (k - 1.0) * (1.0 - item_var.sum() / total_var))


def mcdonald_omega(loadings: np.ndarray, psi: np.ndarray) -> float:
    s = float(loadings.sum())
    denom = s * s + float(psi.sum())
    return float(s * s / denom) if denom > 0 else 0.0


def scale_reliability(payload):
    """Cronbach's alpha (gating) and McDonald's omega (supplementary) for the declared scale."""
    x, items = _items_matrix(payload)
    r = rules_of(payload)
    alpha = cronbach_alpha(x)
    fit = fit_single_factor(np.cov(x, rowvar=False, ddof=1), x.shape[0])
    omega = mcdonald_omega(fit["loadings"], fit["psi"])
    return {"alpha": alpha, "omega": omega, "nItems": float(len(items)), "n": float(x.shape[0]),
            "adequate": 1.0 if alpha >= r["minAlpha"] else 0.0}


# =========================================================================== single-group CFA

def fit_single_factor(S: np.ndarray, n: int) -> dict:
    """ML single-factor CFA on a covariance matrix (factor variance fixed = 1).

    Returns loadings, uniquenesses and the chi-square/df of the fitted model; the caller adds
    the baseline model and derives CFI/TLI/RMSEA/SRMR (see :func:`_fit_indices_single`).
    """
    p = S.shape[0]
    sd = np.sqrt(np.diag(S))
    lam0 = 0.6 * sd
    psi0 = np.maximum(np.diag(S) - lam0 ** 2, 1e-4)
    x0 = np.concatenate([lam0, psi0])

    def unpack(x):
        return x[:p], np.maximum(x[p:], 1e-8)

    def negloglik(x):
        lam, psi = unpack(x)
        Sigma = np.outer(lam, lam) + np.diag(psi)
        sign, logdet = np.linalg.slogdet(Sigma)
        if sign <= 0:
            return 1e10
        return float(logdet + np.trace(S @ np.linalg.inv(Sigma)))

    bounds = [(-10.0, 10.0)] * p + [(1e-6, None)] * p
    res = optimize.minimize(negloglik, x0, method="L-BFGS-B", bounds=bounds,
                             options={"maxiter": 4000, "ftol": 1e-14, "gtol": 1e-12})
    lam, psi = unpack(res.x)
    Sigma = np.outer(lam, lam) + np.diag(psi)
    _s, logdet = np.linalg.slogdet(Sigma)
    _s2, logdetS = np.linalg.slogdet(S)
    F = float(logdet + np.trace(S @ np.linalg.inv(Sigma)) - logdetS - p)
    chisq = max(n * F, 0.0)
    df = p * (p + 1) // 2 - 2 * p
    return {"chisq": chisq, "df": df, "loadings": lam, "psi": psi, "S": S, "n": n}


def _fit_indices_single(fitted: dict) -> dict:
    S, n, p, df, chisq = fitted["S"], fitted["n"], fitted["S"].shape[0], fitted["df"], \
        fitted["chisq"]
    D = np.diag(np.diag(S))
    _s, logdetD = np.linalg.slogdet(D)
    _s2, logdetS = np.linalg.slogdet(S)
    chisq0 = max(n * (logdetD - logdetS), 0.0)
    df0 = p * (p - 1) // 2
    cfi = 1.0 - max(chisq - df, 0.0) / max(chisq0 - df0, chisq - df, 1e-12)
    tli = ((chisq0 / df0) - (chisq / df)) / ((chisq0 / df0) - 1.0) if df > 0 else 1.0
    rmsea = float(np.sqrt(max((chisq - df) / (df * n), 0.0))) if df > 0 else 0.0
    sd = np.sqrt(np.diag(S))
    Dh = np.diag(1.0 / sd)
    R = Dh @ S @ Dh
    lam_std = fitted["loadings"] / sd
    Rhat = np.outer(lam_std, lam_std) + np.diag(fitted["psi"] / (sd ** 2))
    iu = np.triu_indices(p)
    srmr = float(np.sqrt(np.mean((R - Rhat)[iu] ** 2)))
    return {"chisq": float(chisq), "df": int(df), "cfi": float(cfi), "tli": float(tli),
            "rmsea": rmsea, "srmr": srmr}


def cfa_fit_single_group(payload):
    """Single-factor ML CFA fit of the declared scale (pooled sample, no grouping)."""
    x, items = _items_matrix(payload)
    r = rules_of(payload)
    S = np.cov(x, rowvar=False, ddof=1)
    fitted = fit_single_factor(S, x.shape[0])
    idx = _fit_indices_single(fitted)
    idx["fitAdequate"] = 1.0 if (idx["cfi"] >= r["minCfi"] and idx["srmr"] <= r["maxSrmr"]) \
        else 0.0
    idx["nItems"] = float(len(items))
    return idx


# =========================================================================== multi-group (MI)

def _group_stats(x, mask1):
    g0, g1 = x[~mask1], x[mask1]
    return [{"m": g0.mean(axis=0), "S": np.cov(g0, rowvar=False, ddof=1), "n": g0.shape[0]},
            {"m": g1.mean(axis=0), "S": np.cov(g1, rowvar=False, ddof=1), "n": g1.shape[0]}]


def _pack_mg(groups, tie_loadings, tie_intercepts, free_item=None):
    G, p = len(groups), len(groups[0]["m"])
    sd = np.sqrt(np.array([np.diag(g["S"]) for g in groups]).mean(axis=0))
    lam0 = 0.6 * sd
    tau0 = np.mean([g["m"] for g in groups], axis=0)
    psi0 = np.maximum(np.mean([np.diag(g["S"]) for g in groups], axis=0) - lam0 ** 2, 1e-4)

    def unpack(x):
        i = 0
        if tie_loadings:
            lams = [x[i:i + p]] * G; i += p
        else:
            lams = [x[i + j * p:i + (j + 1) * p] for j in range(G)]; i += G * p
        if tie_intercepts:
            tau_shared = x[i:i + p]; i += p
            taus = [tau_shared.copy() for _ in range(G)]
            if free_item is not None:
                for g in range(1, G):
                    taus[g] = taus[g].copy(); taus[g][free_item] = x[i]; i += 1
        else:
            taus = [x[i + j * p:i + (j + 1) * p] for j in range(G)]; i += G * p
        psis = [np.maximum(x[i + j * p:i + (j + 1) * p], 1e-8) for j in range(G)]; i += G * p
        phis, kappas = [1.0], [0.0]
        for _g in range(1, G):
            if tie_loadings:
                phis.append(max(x[i], 1e-6)); i += 1
            else:
                phis.append(1.0)
            if tie_intercepts:
                kappas.append(x[i]); i += 1
            else:
                kappas.append(0.0)
        return lams, taus, psis, phis, kappas

    x0 = []
    x0 += (list(lam0) if tie_loadings else list(lam0) * G)
    if tie_intercepts:
        x0 += list(tau0)
        if free_item is not None:
            x0 += [tau0[free_item]] * (G - 1)
    else:
        x0 += list(tau0) * G
    x0 += list(psi0) * G
    for _g in range(1, G):
        if tie_loadings:
            x0 += [1.0]
        if tie_intercepts:
            x0 += [0.0]
    return np.array(x0, dtype=float), unpack


def fit_multigroup(groups, tie_loadings: bool, tie_intercepts: bool, free_item=None) -> dict:
    """ML fit of the 2-group single-factor mean+covariance model under the given constraints.

    Reference group (index 0) fixes factor mean = 0 and factor variance = 1; group 1's factor
    variance is free once loadings are tied (metric+), and its factor mean is free once
    intercepts are tied (scalar/partial) -- the standard multi-group CFA identification
    (Sorbom 1974)."""
    p = len(groups[0]["m"])
    x0, unpack = _pack_mg(groups, tie_loadings, tie_intercepts, free_item)

    def negloglik(x):
        lams, taus, psis, phis, kappas = unpack(x)
        total = 0.0
        for gi, g in enumerate(groups):
            lam, tau, psi, phi, kappa = lams[gi], taus[gi], psis[gi], phis[gi], kappas[gi]
            Sigma = phi * np.outer(lam, lam) + np.diag(psi)
            mu = tau + lam * kappa
            sign, logdet = np.linalg.slogdet(Sigma)
            if sign <= 0:
                return 1e10
            Sinv = np.linalg.inv(Sigma)
            d = g["m"] - mu
            total += g["n"] * (logdet + np.trace(g["S"] @ Sinv) + d @ Sinv @ d)
        return float(total)

    res = optimize.minimize(negloglik, x0, method="L-BFGS-B",
                             options={"maxiter": 6000, "ftol": 1e-14, "gtol": 1e-12})
    lams, taus, psis, phis, kappas = unpack(res.x)
    total = 0.0
    for gi, g in enumerate(groups):
        lam, tau, psi, phi, kappa = lams[gi], taus[gi], psis[gi], phis[gi], kappas[gi]
        Sigma = phi * np.outer(lam, lam) + np.diag(psi)
        mu = tau + lam * kappa
        _s, logdet = np.linalg.slogdet(Sigma)
        Sinv = np.linalg.inv(Sigma)
        d = g["m"] - mu
        _s2, logdetS = np.linalg.slogdet(g["S"])
        total += g["n"] * (logdet + np.trace(g["S"] @ Sinv) + d @ Sinv @ d - logdetS - p)
    chisq = max(total, 0.0)
    moments = p * (p + 3) // 2
    df = len(groups) * moments - len(x0)
    return {"chisq": float(chisq), "df": int(df), "lams": lams, "taus": taus, "psis": psis,
            "phis": phis, "kappas": kappas}


def _baseline_multigroup(groups) -> tuple:
    p = len(groups[0]["m"])
    total = 0.0
    for g in groups:
        D = np.diag(np.diag(g["S"]))
        _s, logdetD = np.linalg.slogdet(D)
        _s2, logdetS = np.linalg.slogdet(g["S"])
        total += g["n"] * (logdetD - logdetS)
    df0 = len(groups) * p * (p - 1) // 2
    return max(total, 0.0), df0


def _fit_indices_mg(chisq, df, chisq0, df0, n_total) -> tuple:
    cfi = 1.0 - max(chisq - df, 0.0) / max(chisq0 - df0, chisq - df, 1e-12)
    rmsea = float(np.sqrt(max((chisq - df) / (df * n_total), 0.0))) if df > 0 else 0.0
    return float(cfi), rmsea


def _invariance_chain(payload) -> dict:
    """Configural / metric / scalar fit, the Chen (2007) deltas, the noninvariant item (by the
    largest group difference in the freely-estimated metric-model intercept) and the fitted
    scalar and partial-scalar models -- the one place this logic lives; both
    ``measurement_invariance`` and ``partial_invariance_compare`` call it."""
    x, items, mask1, labels = _groups_matrix(payload)
    groups = _group_stats(x, mask1)
    n_total = sum(g["n"] for g in groups)
    chisq0, df0 = _baseline_multigroup(groups)
    cfg = fit_multigroup(groups, False, False)
    met = fit_multigroup(groups, True, False)
    sca = fit_multigroup(groups, True, True)
    cfi_c, _ = _fit_indices_mg(cfg["chisq"], cfg["df"], chisq0, df0, n_total)
    cfi_m, rmsea_m = _fit_indices_mg(met["chisq"], met["df"], chisq0, df0, n_total)
    cfi_s, rmsea_s = _fit_indices_mg(sca["chisq"], sca["df"], chisq0, df0, n_total)
    # the noninvariant item: largest |group1 - group0| intercept in the metric model, where
    # intercepts are free (loadings already tied) -- Byrne, Shavelson & Muthen 1989's anchor
    # selection, the standard first step toward a partial-invariance model.
    tau0, tau1 = met["taus"][0], met["taus"][1]
    free_item = int(np.argmax(np.abs(tau1 - tau0)))
    par = fit_multigroup(groups, True, True, free_item=free_item)
    cfi_p, rmsea_p = _fit_indices_mg(par["chisq"], par["df"], chisq0, df0, n_total)
    return {"items": items, "labels": labels, "groups": groups, "n_total": n_total,
            "configCfi": cfi_c, "metricCfi": cfi_m, "metricRmsea": rmsea_m,
            "scalarCfi": cfi_s, "scalarRmsea": rmsea_s,
            "deltaCfiMetric": cfi_c - cfi_m, "deltaCfiScalar": cfi_m - cfi_s,
            "deltaRmseaScalar": rmsea_s - rmsea_m,
            "noninvariantItem": items[free_item], "noninvariantIndex": free_item,
            "scalar": sca, "partial": par, "partialCfi": cfi_p, "partialRmsea": rmsea_p}


def measurement_invariance(payload):
    """Configural -> metric -> scalar invariance across the two groups (Chen 2007 deltas)."""
    r = rules_of(payload)
    c = _invariance_chain(payload)
    noninvariant = (c["deltaCfiScalar"] >= r["deltaCfiFlag"] and
                    c["deltaRmseaScalar"] >= r["deltaRmseaFlag"])
    return {"configCfi": c["configCfi"], "metricCfi": c["metricCfi"], "scalarCfi": c["scalarCfi"],
            "deltaCfiMetric": c["deltaCfiMetric"], "deltaCfiScalar": c["deltaCfiScalar"],
            "deltaRmseaScalar": c["deltaRmseaScalar"], "noninvariantItem": c["noninvariantItem"],
            "scalarInvariant": 0.0 if noninvariant else 1.0}


def _composite_ttest(x, mask1):
    comp = x.mean(axis=1)
    a, b = comp[~mask1], comp[mask1]
    t = stats.ttest_ind(b, a, equal_var=False)
    sd_pooled = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    diff = float(b.mean() - a.mean())
    return {"compositeMeanDifference": diff, "compositeSE": float(sd_pooled),
            "compositeCiLower": float(diff - 1.959964 * sd_pooled),
            "compositeCiUpper": float(diff + 1.959964 * sd_pooled),
            "compositeP": float(t.pvalue)}


def compare_group_means(payload):
    """Group comparison under the FULL scalar-invariant model: the latent mean difference
    (the fitted scalar model's kappa for the non-reference group) alongside the manifest
    composite-score difference they should agree with once scalar invariance holds."""
    x, items, mask1, labels = _groups_matrix(payload)
    c = _invariance_chain(payload)
    out = {"latentMeanDifference": float(c["scalar"]["kappas"][1]),
           "referenceGroup": labels[0], "comparisonGroup": labels[1]}
    out.update(_composite_ttest(x, mask1))
    return out


def partial_invariance_compare(payload):
    """DIVERT: when scalar invariance fails, free the one noninvariant item's intercept and
    compare group means under the resulting partial-invariance model (Vandenberg & Lance 2000;
    Putnick & Bornstein 2016; Byrne, Shavelson & Muthen 1989)."""
    x, items, mask1, labels = _groups_matrix(payload)
    c = _invariance_chain(payload)
    out = {"latentMeanDifference": float(c["partial"]["kappas"][1]),
           "noninvariantItem": c["noninvariantItem"], "partialCfi": c["partialCfi"],
           "partialRmsea": c["partialRmsea"], "referenceGroup": labels[0],
           "comparisonGroup": labels[1]}
    out.update(_composite_ttest(x, mask1))
    return out


MEASUREMENT_IMPLS = {
    "tech.scale_reliability": scale_reliability,
    "tech.cfa_fit_single_group": cfa_fit_single_group,
    "tech.measurement_invariance": measurement_invariance,
    "tech.compare_group_means": compare_group_means,
    "tech.partial_invariance_compare": partial_invariance_compare,
}
