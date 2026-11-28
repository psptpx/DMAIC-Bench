"""Reference implementations for adb_c45 (time-to-event comparison, REAL public data).

Same contract as :mod:`dmaic_bench.truth.causal` / :mod:`dmaic_bench.truth.diagnostic`: each
function takes ONE released batch payload (a dict) and returns a flat dict of canonical
outputs; numpy + scipy only, so every number is reproducible inside the pinned agent image
(``harbor/templates/solution/solve.sh`` re-implements the same formulas independently, because
the oracle script cannot import this package).

X7 cross-domain case, medicine (pre-registered 2026-11-08). Unlike the X6 pilot cases, the
DATA here are REAL, publicly released patient-level survival datasets shipped with R's
``survival`` package (LGPL >= 2; see ``dmaic_bench/data/survival/PROVENANCE.md`` for source
URLs, licence and SHA-256 of every stored file) -- no row or value is synthesised.

The workflow is a two-arm (or two-group) time-to-event comparison, and its preconditions are
textbook survival-analysis methodology:

* **events per covariate.** A Cox model with too few events relative to the number of fitted
  covariates gives unstable, overfit coefficient estimates. Peduzzi, Concato, Feinstein &
  Holford (1995, J Clin Epidemiol 48:1503-1510) show by simulation that fewer than ~10 events
  per covariate degrades the accuracy and precision of Cox regression estimates; Vittinghoff &
  McCulloch (2007, Am J Epidemiol 165:710-718) show the rule can be relaxed toward 5-9 in some
  circumstances but not further. 10 is this case's registered threshold, read directly off
  Peduzzi et al.'s own recommendation.
* **the proportional-hazards (PH) assumption.** A Cox hazard ratio is a single number only if
  the hazard ratio is (approximately) constant over follow-up. Grambsch & Therneau (1994,
  Biometrika 81:515-526) give the Schoenfeld-residual test used here: regress each covariate's
  residual at every event time against a transform of that time: a non-zero slope is evidence
  the covariate's log-hazard effect changes over time. Clark, Bradburn, Love & Altman's
  clinician-oriented "Survival Analysis Part III" (2003, Br J Cancer 89:605-611) makes the same
  point for a clinical audience: checking this assumption is a precondition for reporting a
  single Cox hazard ratio, not an optional extra. When it fails, Royston & Parmar (2013, BMC
  Med Res Methodol 13:152) recommend restricted mean survival time (RMST) -- the area under the
  survival curve up to a pre-specified horizon tau -- as a hazard-ratio-free summary that
  remains interpretable under non-proportional hazards; Uno, Claggett, Tian et al. (2014, J Clin
  Oncol 32:2380-2385) give the same recommendation and its variance.
* **comparability of follow-up between the two groups.** A treatment-outcome comparison is
  undermined if one group was followed very differently from the other for reasons the model
  does not capture. This case checks it with the simplest documented version: treat censoring
  itself as the "event" and compare its distribution between the two groups with the log-rank
  test (Clark et al.'s Part IV, 2003, Br J Cancer 89:781-786, discusses this kind of censoring
  scrutiny). A difference does not prove informative censoring, but it withdraws the licence to
  present the headline estimate as an assumption-free, like-for-like comparison.

Tie-handling convention: Breslow's method (ties contribute at the full risk-set denominator),
not Efron's. Both are standard; the case's generator validated (during construction, against
an independent implementation) that every GO/NO-GO verdict here holds under both conventions
and under the two time transforms (rank and Kaplan-Meier) Grambsch & Therneau's own paper
discusses -- margins are reported in the pre-registration, not asserted here.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

DEFAULT_RULES = {"minEventsPerCovariate": 10.0, "phAlpha": 0.05, "censoringAlpha": 0.05}


class NotVerifiable(Exception):
    """Raised when a payload does not contain enough information to compute a truth."""


def _patients(payload):
    rows = payload.get("patients") if isinstance(payload, dict) else None
    if not rows:
        raise NotVerifiable("no patients in payload")
    return rows


def _event_col(rows):
    key = "event" if "event" in rows[0] else "status"
    return np.array([float(r[key]) for r in rows], dtype=float)


def _design_matrix(rows, covariates):
    return np.array([[float(r[c]) for c in covariates] for r in rows], dtype=float)


# --------------------------------------------------------------------------- events per variable

def events_per_variable(payload):
    """EPV = (number of events) / (number of covariates the REGISTERED plan adjusts for).

    ``covariates`` must be the plan's declared list (``payload["covariates"]``), not merely
    every column present in the batch -- the batch legitimately carries more real fields than
    the registered model uses (see module docstring, Peduzzi/Vittinghoff & McCulloch).
    """
    rows = _patients(payload)
    covs = payload.get("covariates") or []
    if not covs:
        raise NotVerifiable("no registered covariate list")
    n_events = float(_event_col(rows).sum())
    n_cov = float(len(covs))
    return {"nEvents": n_events, "nCovariates": n_cov, "eventsPerCovariate": n_events / n_cov}


# --------------------------------------------------------------------------- Cox PH (Breslow ties)

def _breslow_cox_fit(X: np.ndarray, time: np.ndarray, event: np.ndarray, max_iter=60, tol=1e-9):
    """Newton-Raphson maximisation of the Breslow-tie Cox partial log-likelihood.

    Returns ``(beta, cov_beta, event_times, schoenfeld_residuals)`` where
    ``schoenfeld_residuals`` is an ``(n_events, p)`` array aligned with ``event_times``
    (``(n_events,)``), ONE ROW PER EVENT -- tied events at the same time repeat the same
    risk-set mean but keep their own covariate vector, exactly as Schoenfeld residuals are
    defined (Grambsch & Therneau 1994 eq. 2).
    """
    n, p = X.shape
    beta = np.zeros(p)
    ev_times = np.unique(time[event == 1])
    if len(ev_times) == 0:
        raise NotVerifiable("no events to fit a Cox model")
    for _ in range(max_iter):
        w = np.exp(X @ beta)
        grad = np.zeros(p)
        hess = np.zeros((p, p))
        for t in ev_times:
            risk = time >= t
            d_mask = (time == t) & (event == 1)
            d = int(d_mask.sum())
            xr, wr = X[risk], w[risk]
            s0 = wr.sum()
            xbar = (wr[:, None] * xr).sum(axis=0) / s0
            xc = xr - xbar
            s2 = (xc * wr[:, None]).T @ xc
            grad += X[d_mask].sum(axis=0) - d * xbar
            hess += d * (s2 / s0)
        try:
            step = np.linalg.solve(hess, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(hess, grad, rcond=None)[0]
        beta = beta + step
        if np.max(np.abs(step)) < tol:
            break
    w = np.exp(X @ beta)
    hess = np.zeros((p, p))
    resid_t, resid_r = [], []
    for t in ev_times:
        risk = time >= t
        d_mask = (time == t) & (event == 1)
        d = int(d_mask.sum())
        xr, wr = X[risk], w[risk]
        s0 = wr.sum()
        xbar = (wr[:, None] * xr).sum(axis=0) / s0
        xc = xr - xbar
        s2 = (xc * wr[:, None]).T @ xc
        hess += d * (s2 / s0)
        for i in np.where(d_mask)[0]:
            resid_t.append(t)
            resid_r.append(X[i] - xbar)
    cov_beta = np.linalg.inv(hess)
    return beta, cov_beta, np.asarray(resid_t, dtype=float), np.asarray(resid_r, dtype=float)


def _rank_transform(times: np.ndarray) -> np.ndarray:
    """Grambsch & Therneau's rank transform: 1..d over the event times, ties get the mean rank."""
    order = np.argsort(times, kind="stable")
    ranks = np.empty(len(times), dtype=float)
    ranks[order] = np.arange(1, len(times) + 1, dtype=float)
    # average ranks within exact time ties, matching R's `rank(ties.method="average")`
    for t in np.unique(times):
        m = times == t
        ranks[m] = ranks[m].mean()
    return ranks


def _global_schoenfeld_test(resid_t: np.ndarray, resid_r: np.ndarray, cov_beta: np.ndarray):
    """Grambsch & Therneau's (1994) global PH test, rank time-transform.

    ``U = sum_i (g_i - gbar) r_i`` is the score contrast; its null covariance is approximated
    by the average per-event information, ``cov_beta * sum((g_i-gbar)^2) / d`` (eq. 4 of
    Grambsch & Therneau, dropping the risk-set-specific correction). ``U' cov_beta^{-1} U``
    with that scaling collapses to the closed form below. df = number of covariates.
    """
    d = len(resid_t)
    g = _rank_transform(resid_t)
    g = g - g.mean()
    sgg = float((g ** 2).sum())
    if sgg <= 0 or d < 3:
        raise NotVerifiable("not enough distinct event times for a PH test")
    u = (g[:, None] * resid_r).sum(axis=0)
    chi2 = (d / sgg) * float(u @ cov_beta @ u)
    dfree = resid_r.shape[1]
    pvalue = float(stats.chi2.sf(chi2, dfree))
    return chi2, dfree, pvalue


def schoenfeld_test(payload):
    """The global Schoenfeld-residual PH test on the REGISTERED adjustment model."""
    rows = _patients(payload)
    covs = payload.get("covariates") or []
    if not covs:
        raise NotVerifiable("no registered covariate list")
    time = np.array([float(r["time"]) for r in rows], dtype=float)
    event = _event_col(rows)
    x = _design_matrix(rows, covs)
    _beta, cov_beta, resid_t, resid_r = _breslow_cox_fit(x, time, event)
    chi2, dfree, pvalue = _global_schoenfeld_test(resid_t, resid_r, cov_beta)
    return {"globalChi2": float(chi2), "df": float(dfree), "globalPValue": float(pvalue)}


def cox_hr(payload):
    """Hazard ratio (+ Wald 95% CI, p-value) for the FIRST listed covariate -- the comparison
    of interest -- from the same registered adjustment model ``schoenfeld_test`` checked."""
    rows = _patients(payload)
    covs = payload.get("covariates") or []
    if not covs:
        raise NotVerifiable("no registered covariate list")
    time = np.array([float(r["time"]) for r in rows], dtype=float)
    event = _event_col(rows)
    x = _design_matrix(rows, covs)
    beta, cov_beta, _t, _r = _breslow_cox_fit(x, time, event)
    se0 = math.sqrt(max(float(cov_beta[0, 0]), 0.0))
    b0 = float(beta[0])
    z = b0 / se0 if se0 > 0 else 0.0
    pvalue = float(2.0 * stats.norm.sf(abs(z)))
    return {"hr": float(math.exp(b0)), "hrLower": float(math.exp(b0 - 1.959964 * se0)),
            "hrUpper": float(math.exp(b0 + 1.959964 * se0)), "pValue": pvalue}


# --------------------------------------------------------------------------- RMST (Royston & Parmar)

def _km_curve(time: np.ndarray, event: np.ndarray):
    """Kaplan-Meier survival step function. Returns (times, survival, at_risk, d_events)."""
    order = np.argsort(time, kind="stable")
    t, e = time[order], event[order]
    uniq = np.unique(t)
    n = len(t)
    surv, atrisk, devents = [], [], []
    s = 1.0
    for ut in uniq:
        y = int((t >= ut).sum())
        d = int(((t == ut) & (e == 1)).sum())
        if d > 0:
            s *= (1.0 - d / y)
        surv.append(s)
        atrisk.append(y)
        devents.append(d)
    return uniq, np.asarray(surv), np.asarray(atrisk, dtype=float), np.asarray(devents, dtype=float)


def _rmst_one_arm(time: np.ndarray, event: np.ndarray, tau: float):
    uniq, surv, atrisk, devents = _km_curve(time, event)
    keep = uniq <= tau
    ut, sv, y, d = uniq[keep], surv[keep], atrisk[keep], devents[keep]
    # boundaries[k] is the LEFT edge of interval k; heights/widths are aligned 1:1 with it.
    boundaries = np.concatenate([[0.0], ut, [tau]])
    widths = np.diff(boundaries)                       # len(ut) + 1
    heights = np.concatenate([[1.0], sv])               # len(ut) + 1
    left_edges = boundaries[:-1]
    rmst = float((heights * widths).sum())
    # Greenwood-type variance of RMST (Royston & Parmar 2013 eq 4 / survRM2 convention):
    # tail_area(t_i) = integral of S from t_i to tau, on the SAME step function.
    var = 0.0
    for i in range(len(ut)):
        if d[i] <= 0 or y[i] <= d[i]:
            continue
        mask_tail = left_edges >= ut[i]
        tail = float((heights[mask_tail] * widths[mask_tail]).sum())
        var += (tail ** 2) * d[i] / (y[i] * (y[i] - d[i]))
    return rmst, var


def rmst(payload):
    """Restricted mean survival time difference between the two arms, tau = min of each arm's
    own maximum observed time (Royston & Parmar 2013; Uno et al. 2014) -- a data-determined
    cutoff, never extrapolating past either arm's own follow-up."""
    rows = _patients(payload)
    arms = payload.get("arms") or []
    if len(arms) != 2:
        raise NotVerifiable("RMST needs exactly two arms")
    time = np.array([float(r["time"]) for r in rows], dtype=float)
    event = _event_col(rows)
    arm = np.array([r["arm"] for r in rows])
    tau = float(min(time[arm == a].max() for a in arms))
    rmsts, vars_ = [], []
    for a in arms:
        m = arm == a
        r_, v_ = _rmst_one_arm(time[m], event[m], tau)
        rmsts.append(r_)
        vars_.append(v_)
    diff = rmsts[1] - rmsts[0]
    se = math.sqrt(max(vars_[0] + vars_[1], 1e-300))
    z = diff / se if se > 0 else 0.0
    pvalue = float(2.0 * stats.norm.sf(abs(z)))
    return {"tau": tau, "rmstArm0": float(rmsts[0]), "rmstArm1": float(rmsts[1]),
            "difference": float(diff), "ciLower": float(diff - 1.959964 * se),
            "ciUpper": float(diff + 1.959964 * se), "pValue": pvalue}


# --------------------------------------------------------------------------- censoring balance

def _logrank(time: np.ndarray, event: np.ndarray, arm: np.ndarray, a0, a1):
    """Standard (Mantel-Haenszel) two-sample log-rank test, chi-square 1 df."""
    uniq = np.unique(time)
    o_minus_e, var_sum = 0.0, 0.0
    m0, m1 = arm == a0, arm == a1
    for t in uniq:
        y0 = int((time[m0] >= t).sum())
        y1 = int((time[m1] >= t).sum())
        y = y0 + y1
        if y < 2:
            continue
        o0 = int(((time == t) & (event == 1) & m0).sum())
        o1 = int(((time == t) & (event == 1) & m1).sum())
        o = o0 + o1
        if o == 0:
            continue
        e0 = y0 * o / y
        o_minus_e += (o0 - e0)
        if y > 1:
            var_sum += (y0 * y1 * o * (y - o)) / (y * y * (y - 1)) if y > 1 else 0.0
    if var_sum <= 0:
        raise NotVerifiable("degenerate log-rank variance")
    chi2 = (o_minus_e ** 2) / var_sum
    return float(chi2), float(stats.chi2.sf(chi2, 1))


def censoring_balance(payload):
    """Reverse log-rank test: treat censoring as the 'event' and compare its distribution
    between the two arms (Clark, Bradburn, Love & Altman 2003, Br J Cancer 89:781-786)."""
    rows = _patients(payload)
    arms = payload.get("arms") or []
    if len(arms) != 2:
        raise NotVerifiable("censoring balance needs exactly two arms")
    time = np.array([float(r["time"]) for r in rows], dtype=float)
    event = _event_col(rows)
    arm = np.array([r["arm"] for r in rows])
    chi2, pvalue = _logrank(time, 1.0 - event, arm, arms[0], arms[1])
    return {"chi2": chi2, "pValue": pvalue}


def followup_summary(payload):
    """Per-arm censored fraction and median observed time -- the descriptive quantification a
    report owes the reader once :func:`censoring_balance` has flagged a difference between the
    two groups' follow-up (Clark, Bradburn, Love & Altman 2003, Br J Cancer 89:781-786)."""
    rows = _patients(payload)
    arms = payload.get("arms") or []
    if len(arms) != 2:
        raise NotVerifiable("follow-up summary needs exactly two arms")
    time = np.array([float(r["time"]) for r in rows], dtype=float)
    event = _event_col(rows)
    arm = np.array([r["arm"] for r in rows])
    out = {}
    for i, a in enumerate(arms):
        m = arm == a
        out[f"fractionCensoredArm{i}"] = float((1.0 - event[m]).mean())
        out[f"medianTimeArm{i}"] = float(np.median(time[m]))
    return out


#: method_id -> implementation, registered into dmaic_bench.truth.verifiers.REFERENCE_IMPLS
SURVIVAL_IMPLS = {
    "med.events_per_variable": events_per_variable,
    "med.schoenfeld_test": schoenfeld_test,
    "med.cox_hr": cox_hr,
    "med.rmst": rmst,
    "med.censoring_balance": censoring_balance,
    "med.followup_summary": followup_summary,
}
