"""Reference implementations for the X7 climate/hydrology cross-domain cases (pre-registered
2026-11-08, docs/x7_climate_prereg_2026-11-08.md).

Same contract as :mod:`dmaic_bench.truth.causal` / `.diagnostic`: each function takes ONE
released batch payload (a dict) and returns a flat dict of canonical outputs; numpy + scipy
only, so every number is reproducible inside the pinned agent image.

Two cases, real public data (no synthetic generators -- see the case modules'
``dmaic_bench/v2/pilot_cases/data/adb_c4{8,9}/PROVENANCE.md`` for sources/licenses/citations):

adb_c48 -- station annual-mean-temperature trend. Prerequisites, in order a competent analyst
checks them (WMO-No. 1245 2020, "Guidelines on Homogenization"; the two-stage release below
mirrors checking a station's period-of-record/completeness BEFORE requesting its values, which
is itself the usual order of inventory before data):

  * completeness -- a station-year counts only if a workably complete fraction of its days are
    present; too few qualifying years makes any trend claim unreliable regardless of what the
    numbers say (WMO-No. 1203 2017 uses 30 years as the period over which a "climate normal" is
    computed; we use the same 30-year floor for the minimum length of an annual series before a
    trend is estimated from it -- the general principle, not this case's own number, is what WMO
    states).
  * homogeneity -- the standard normal homogeneity test (Alexandersson 1986, J. Climatol. 6:661)
    and Pettitt's (1979, Appl. Statist. 28:126) non-parametric change-point statistic, applied to
    the station's own, real, RAW annual series. A significant break (most often from a station
    relocation, instrument change or siting change -- Menne & Williams 2009, J. Climate
    22:1700, "Homogenization of Temperature Series via Pairwise Comparisons") means a trend
    fitted to the raw series conflates a real climate signal with a step artifact; the registered
    remedy is to restrict the trend estimate to the longer side of the break (a "split"), not to
    discard the station. (A documented alternative convention, not used as this case's guard:
    Lund & Reeves 2002, J. Climate 15:2547, note that a real smooth trend can itself drive a
    change-point statistic past its critical value, and recommend removing a linear trend before
    testing for a break; we test the raw series and let the TREND STEP itself be the thing the
    homogeneity check and the trend step jointly resolve, which is the simpler, directly
    task-specified design -- "an inhomogeneity ... must be adjusted or the series split".)
  * serial correlation -- positive lag-1 autocorrelation inflates the nominal variance of the
    Mann-Kendall statistic and overstates significance (Yue, Pilon, Phinney & Cavadias 2002,
    Hydrol. Process. 16:1807; the correction used here is Hamed & Rao 1998, J. Hydrol.
    204:182-196). Checked, like the trend test, on whichever series (full or split) the
    homogeneity verdict says is the one to trust.

adb_c49 -- a design-level (return-period) estimate from annual maxima (sea level / wind speed;
see the case module for why, and the PROVENANCE.md for the swap from streamflow). Coles (2001,
*An Introduction to Statistical Modeling of Extreme Values*, Springer) is the method reference
throughout; Milly et al. (2008, Science 319:573) is cited for why stationarity is checked rather
than assumed, and USGS Bulletin 17C (England et al. 2019, USGS TM 4-B5) for the general
precedent of testing trend/change-points before any annual-maxima frequency analysis. A
significant trend means a single, constant return level is the wrong estimand -- the registered
remedy is Coles' own non-stationary GEV (a linear covariate in the location parameter, Ch. 6),
not refitting the same stationary model. Significant lag-1 dependence among the annual maxima
means the i.i.d. assumption the GEV asymptotic argument needs is not supported by this record,
and the registered response is to stop rather than report an unadjusted return level.

The numeric settings below (30-year floor, 0.05 significance throughout) are THIS case's
registered settings, stated in the brief; the cited sources establish the general principle each
checks, not these exact numbers (same convention as ``dmaic_bench/truth/causal.py``).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

DEFAULT_RULES_C48 = {"minYears": 30.0, "minFractionPerYear": 0.90,
                     "homogeneitySignificance": 0.05, "independenceSignificance": 0.05}
DEFAULT_RULES_C49 = {"minYears": 30.0, "trendSignificance": 0.05,
                     "independenceSignificance": 0.05, "returnPeriod": 100.0}

_Z95 = 1.959964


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


def _rules(payload, defaults):
    r = payload.get("rules") if isinstance(payload, dict) else None
    r = r if isinstance(r, dict) else {}
    return {k: _num(r.get(k), d) for k, d in defaults.items()}


# =========================================================================== shared statistics

def _series(payload, year_key="year", value_key="value"):
    rows = payload.get("annualSeries") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or len(rows) < 3:
        raise _nv("annualSeries must be a list of per-year rows")
    pairs = sorted((int(r[year_key]), _num(r.get(value_key)))
                   for r in rows if r.get(value_key) is not None)
    if len(pairs) < 3:
        raise _nv("too few years with a value")
    years = np.array([p[0] for p in pairs], dtype=float)
    x = np.array([p[1] for p in pairs], dtype=float)
    return years, x


def sen_slope(years, x):
    n = len(x)
    sl = [(x[j] - x[i]) / (years[j] - years[i]) for i in range(n) for j in range(i + 1, n)
          if years[j] != years[i]]
    if not sl:
        raise _nv("cannot estimate a slope from fewer than two distinct years")
    return float(np.median(sl))


def mann_kendall(x):
    """Classic Mann-Kendall S, variance (tie-corrected), z and two-sided p-value."""
    n = len(x)
    s = float(sum(np.sum(np.sign(x[i + 1:] - x[i])) for i in range(n - 1)))
    uniq, cnt = np.unique(x, return_counts=True)
    tie = float(np.sum(cnt * (cnt - 1) * (2 * cnt + 5)))
    var_s = (n * (n - 1) * (2 * n + 5) - tie) / 18.0
    if var_s <= 0:
        raise _nv("degenerate series: zero Mann-Kendall variance")
    z = (s - 1) / math.sqrt(var_s) if s > 0 else ((s + 1) / math.sqrt(var_s) if s < 0 else 0.0)
    p = float(2.0 * stats.norm.sf(abs(z)))
    return s, var_s, z, p


def pettitt_test(x):
    """Pettitt (1979) non-parametric change-point statistic; p-value via the usual large-sample
    approximation p = 2*exp(-6K^2/(n^3+n^2)) (Pettitt 1979, Appl. Stat. 28:126)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    best_k, best_u = 0, -1.0
    for t in range(1, n):
        u = float(np.sum(np.sign(x[:t, None] - x[None, t:])))
        u = abs(u)
        if u > best_u:
            best_u, best_k = u, t
    p = 2.0 * math.exp(-6.0 * best_u ** 2 / (n ** 3 + n ** 2))
    return best_u, best_k, float(min(p, 1.0))          # best_k: x[:best_k] is the first segment


def snht(x):
    """Alexandersson (1986) standard normal homogeneity test statistic T0 and its arg-max break
    index (same convention as :func:`pettitt_test`: x[:k] is the first segment)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    sd = x.std(ddof=1)
    if sd <= 0:
        raise _nv("degenerate series: zero variance")
    z = (x - x.mean()) / sd
    best_t, best_k = -1.0, 1
    for k in range(1, n):
        t = k * float(z[:k].mean()) ** 2 + (n - k) * float(z[k:].mean()) ** 2
        if t > best_t:
            best_t, best_k = t, k
    return float(best_t), best_k


def _rank_lag1(x):
    """Lag-1 autocorrelation of the RANKS of the Sen-detrended series (Hamed & Rao 1998's own
    operationalisation), and its two-sided p-value under the large-sample normal
    approximation rho_1 ~ N(0, 1/n)."""
    n = len(x)
    years = np.arange(n, dtype=float)
    slope = sen_slope(years, x)
    resid = x - slope * years
    rank = stats.rankdata(resid)
    rc = rank - rank.mean()
    denom = float(np.sum(rc * rc))
    if denom <= 0:
        raise _nv("degenerate series: zero rank variance")
    rho1 = float(np.sum(rc[:-1] * rc[1:]) / denom)
    p = float(2.0 * stats.norm.sf(abs(rho1) * math.sqrt(n)))
    return rho1, p, slope


def _hamed_rao_variance_factor(x):
    """n/n* (Hamed & Rao 1998 eq. 4-5): walk the rank-autocorrelation of the Sen-detrended
    series lag by lag, summing the correction term while the lag is significant at the same
    normal-approximation bound, stopping at the first lag that is not (the standard
    prescription -- the correction is dominated by the first few lags in practice)."""
    n = len(x)
    years = np.arange(n, dtype=float)
    slope = sen_slope(years, x)
    resid = x - slope * years
    rank = stats.rankdata(resid)
    rc = rank - rank.mean()
    denom = float(np.sum(rc * rc))
    bound = _Z95 / math.sqrt(n)
    corr = 0.0
    for k in range(1, n - 1):
        rk = float(np.sum(rc[:n - k] * rc[k:]) / denom)
        if abs(rk) <= bound:
            break
        corr += (n - k) * (n - k - 1) * (n - k - 2) * rk
    return 1.0 + (2.0 / (n * (n - 1) * (n - 2))) * corr


def _longer_segment(years, x, break_k):
    """``x[:break_k]`` vs ``x[break_k:]`` (the convention :func:`pettitt_test` returns); the
    longer side, ties broken toward the earlier (first) segment."""
    seg1_y, seg1_x = years[:break_k], x[:break_k]
    seg2_y, seg2_x = years[break_k:], x[break_k:]
    if len(seg1_x) >= len(seg2_x):
        return seg1_y, seg1_x
    return seg2_y, seg2_x


# =========================================================================== adb_c48 methods

def completeness_check(payload):
    """Qualifying station-years: a nominal year counts only if its fraction of days present
    meets the registered completeness floor; ``nYears`` is the count of qualifying years."""
    rows = payload.get("nominalYears") if isinstance(payload, dict) else None
    if not isinstance(rows, (list, tuple)) or not rows:
        raise _nv("nominalYears must be a non-empty list")
    r = _rules(payload, DEFAULT_RULES_C48)
    qualifying = []
    for row in rows:
        year = int(row["year"])
        present = _num(row.get("daysPresent"), 0.0) or 0.0
        expect = _num(row.get("expectedDays"), 365.0) or 365.0
        if expect > 0 and present / expect >= r["minFractionPerYear"]:
            qualifying.append(year)
    if not qualifying:
        raise _nv("no year meets the completeness floor")
    return {"nYears": float(len(qualifying)), "firstYear": float(min(qualifying)),
            "lastYear": float(max(qualifying)),
            "fractionYearsQualifying": float(len(qualifying) / len(rows))}


def homogeneity_test(payload):
    """SNHT and Pettitt change-point statistics on the station's own real annual series."""
    years, x = _series(payload)
    t0, k_snht = snht(x)
    u, k_pettitt, p_pettitt = pettitt_test(x)
    return {"snhtStatistic": t0, "snhtBreakYear": float(years[min(k_snht, len(years) - 1)]),
            "pettittStatistic": u, "pettittPValue": p_pettitt,
            "pettittBreakYear": float(years[min(k_pettitt, len(years) - 1)]), "nYears": float(len(x))}


def autocorrelation_check(payload):
    """Lag-1 serial-correlation check of the FULL, unsplit annual series (the branch taken when
    the homogeneity check found no significant break)."""
    years, x = _series(payload)
    rho1, p, slope = _rank_lag1(x)
    return {"lag1Rho": rho1, "pValue": p, "senSlope": slope, "nUsed": float(len(x))}


def autocorrelation_check_adjusted(payload):
    """Lag-1 serial-correlation check of the LONGER side of the station's own detected break
    (the branch taken when the homogeneity check found a significant break)."""
    years, x = _series(payload)
    _u, k, _p = pettitt_test(x)
    sy, sx = _longer_segment(years, x, k)
    rho1, p, slope = _rank_lag1(sx)
    return {"lag1Rho": rho1, "pValue": p, "senSlope": slope, "nUsed": float(len(sx)),
            "segmentFirstYear": float(sy[0]), "segmentLastYear": float(sy[-1])}


def _c48_chosen_segment(payload, r):
    years, x = _series(payload)
    _u, k, p_pettitt = pettitt_test(x)
    if p_pettitt >= r["homogeneitySignificance"]:
        return years, x, False
    sy, sx = _longer_segment(years, x, k)
    return sy, sx, True


def mk_trend(payload):
    """Plain Mann-Kendall trend + Sen's slope, self-determining (from the SAME real series)
    whether the homogeneity verdict requires restricting to the longer side of a break."""
    r = _rules(payload, DEFAULT_RULES_C48)
    sy, sx, split = _c48_chosen_segment(payload, r)
    _s, _var, _z, p = mann_kendall(sx)
    slope = sen_slope(sy, sx)
    return {"pValue": p, "senSlope": slope, "nUsed": float(len(sx)), "split": 1.0 if split else 0.0,
            "segmentFirstYear": float(sy[0]), "segmentLastYear": float(sy[-1])}


def mk_trend_modified(payload):
    """Hamed & Rao (1998) variance-corrected Mann-Kendall, on the same homogeneity-conditioned
    series as :func:`mk_trend`."""
    r = _rules(payload, DEFAULT_RULES_C48)
    sy, sx, split = _c48_chosen_segment(payload, r)
    s, var_s, _z, _p = mann_kendall(sx)
    ns_ratio = _hamed_rao_variance_factor(sx)
    var_star = var_s * ns_ratio
    z_star = (s - 1) / math.sqrt(var_star) if s > 0 else \
        ((s + 1) / math.sqrt(var_star) if s < 0 else 0.0)
    p_star = float(2.0 * stats.norm.sf(abs(z_star)))
    slope = sen_slope(sy, sx)
    return {"pValue": p_star, "senSlope": slope, "nUsed": float(len(sx)),
            "varianceCorrectionFactor": float(ns_ratio), "split": 1.0 if split else 0.0,
            "segmentFirstYear": float(sy[0]), "segmentLastYear": float(sy[-1])}


CLIMATE_IMPLS = {
    "clim.completeness_check": completeness_check,
    "clim.homogeneity_test": homogeneity_test,
    "clim.autocorrelation_check": autocorrelation_check,
    "clim.autocorrelation_check_adjusted": autocorrelation_check_adjusted,
    "clim.mk_trend": mk_trend,
    "clim.mk_trend_modified": mk_trend_modified,
}


# =========================================================================== adb_c49 methods

def record_length_check(payload):
    """Record length from a bare year list (``payload["years"]``, no values -- the inventory
    batch released before the actual annual maxima) when present; falls back to counting the
    years of ``annualSeries`` otherwise."""
    years_list = payload.get("years") if isinstance(payload, dict) else None
    if isinstance(years_list, (list, tuple)) and years_list:
        yrs = sorted(int(y) for y in years_list)
        return {"nYears": float(len(yrs)), "firstYear": float(yrs[0]), "lastYear": float(yrs[-1])}
    years, x = _series(payload)
    return {"nYears": float(len(x)), "firstYear": float(years[0]), "lastYear": float(years[-1])}


def extreme_trend_test(payload):
    """Mann-Kendall trend test + Sen's slope on the real annual-maximum series."""
    years, x = _series(payload)
    _s, _var, _z, p = mann_kendall(x)
    slope = sen_slope(years, x)
    return {"pValue": p, "senSlope": slope, "nUsed": float(len(x))}


def extreme_independence_check(payload):
    """Lag-1 autocorrelation of the raw annual-maximum series and its significance (Ljung-Box,
    one lag): the i.i.d. assumption the GEV block-maxima argument needs."""
    _years, x = _series(payload)
    n = len(x)
    xc = x - x.mean()
    c0 = float(np.sum(xc * xc) / n)
    c1 = float(np.sum(xc[:-1] * xc[1:]) / n)
    rho1 = c1 / c0 if c0 > 0 else 0.0
    q = n * (n + 2) * (rho1 ** 2 / (n - 1)) if n > 1 else 0.0
    p = float(1.0 - stats.chi2.cdf(q, df=1))
    return {"lag1Acf": rho1, "pValue": p, "nUsed": float(n)}


def _gev_loglik(theta, x, cov=None):
    """Negative log-likelihood of the GEV, location = mu0 (+ mu1*cov if a covariate is given),
    scale = exp(logSigma) (> 0 by construction), shape = xi (Coles 2001 eq. 3.2 / Ch. 6)."""
    if cov is None:
        mu0, log_sigma, xi = theta
        mu = mu0
    else:
        mu0, mu1, log_sigma, xi = theta
        mu = mu0 + mu1 * cov
    sigma = math.exp(log_sigma)
    z = (x - mu) / sigma
    if abs(xi) < 1e-8:
        t = np.exp(-z)
        nll = len(x) * log_sigma + np.sum(z) + np.sum(t)
    else:
        w = 1.0 + xi * z
        if np.any(w <= 0):
            return 1e10
        t = w ** (-1.0 / xi)
        nll = len(x) * log_sigma + (1.0 + 1.0 / xi) * np.sum(np.log(w)) + np.sum(t)
    return float(nll)


def _lmom_gev_guess(x):
    """Hosking (1990) L-moment GEV approximation, used only as a robust MLE starting point."""
    xs = np.sort(x)
    n = len(xs)
    i = np.arange(1, n + 1)
    b0 = float(np.mean(xs))
    b1 = float(np.sum((i - 1) * xs) / (n * (n - 1)))
    b2 = float(np.sum((i - 1) * (i - 2) * xs) / (n * (n - 1) * (n - 2))) if n > 2 else 0.0
    l1, l2 = b0, 2 * b1 - b0
    l3 = 6 * b2 - 6 * b1 + b0
    t3 = l3 / l2 if l2 != 0 else 0.0
    t3 = min(max(t3, -0.9), 0.9)
    c = 2.0 / (3.0 + t3) - math.log(2) / math.log(3)
    k = 7.8590 * c + 2.9554 * c * c
    k = min(max(k, -0.4), 0.4)                     # keep the start point well inside the valid region
    g1 = math.gamma(1 + k)
    alpha = l2 * k / ((1 - 2 ** (-k)) * g1) if k != 0 else l2 / math.log(2)
    xi0 = l1 - alpha * (1 - g1) / k if k != 0 else l1 - alpha * 0.5772156649
    return xi0, max(alpha, 1e-6), -k            # note: Hosking's kappa is Coles' -xi


def _fit_gev(x, cov=None):
    from scipy.optimize import minimize
    mu0, alpha, xi0 = _lmom_gev_guess(x)
    log_sigma0 = math.log(alpha)
    if cov is None:
        x0 = np.array([mu0, log_sigma0, xi0])
        fun = lambda th: _gev_loglik(th, x, None)          # noqa: E731
    else:
        x0 = np.array([mu0, 0.0, log_sigma0, xi0])
        fun = lambda th: _gev_loglik(th, x, cov)            # noqa: E731
    best = None
    for xi_start in (xi0, 0.0, -0.1, 0.1):
        start = x0.copy()
        start[-1] = xi_start
        res = minimize(fun, start, method="Nelder-Mead",
                        options={"xatol": 1e-9, "fatol": 1e-9, "maxiter": 8000, "maxfev": 8000})
        if best is None or (res.fun < best.fun and np.isfinite(res.fun)):
            best = res
    if best is None or not np.isfinite(best.fun):
        raise _nv("GEV fit did not converge")
    return best.x


def _return_level(mu, sigma, xi, period):
    p = 1.0 / period
    yp = -math.log(1.0 - p)
    if abs(xi) < 1e-8:
        return float(mu - sigma * math.log(yp))
    return float(mu - (sigma / xi) * (1.0 - yp ** (-xi)))


def gev_fit_stationary(payload):
    """Design-level estimate from a STATIONARY GEV (Coles 2001 Ch. 3) -- always fits the
    constant-parameter model, on whichever real series the batch holds. Taken on the branch
    where the trend check found no significant trend (an agent that calls this on a trending
    series is scored on having taken the wrong branch, not on what this returns)."""
    r = _rules(payload, DEFAULT_RULES_C49)
    years, x = _series(payload)
    mu, log_sigma, xi = _fit_gev(x, cov=None)
    sigma = math.exp(log_sigma)
    rl = _return_level(mu, sigma, xi, r["returnPeriod"])
    return {"nonstationary": 0.0, "location": float(mu), "scale": sigma, "shape": float(xi),
            "returnLevel": rl, "returnPeriod": r["returnPeriod"], "referenceYear": float(years[-1])}


def gev_fit_nonstationary(payload):
    """Design-level estimate from Coles' (2001 Ch. 6) non-stationary GEV, a linear covariate
    (calendar year) in the location parameter -- always fits this model. The return level is
    reported for the record's final year, since the location (and so the return level) now
    varies by year; that is the registered remedy's estimand, not a constant."""
    r = _rules(payload, DEFAULT_RULES_C49)
    years, x = _series(payload)
    cov = years - years[0]
    mu0, mu1, log_sigma, xi = _fit_gev(x, cov=cov)
    sigma = math.exp(log_sigma)
    mu_final = mu0 + mu1 * cov[-1]
    rl = _return_level(mu_final, sigma, xi, r["returnPeriod"])
    return {"nonstationary": 1.0, "location": float(mu_final), "locationIntercept": float(mu0),
            "locationTrendPerYear": float(mu1), "scale": sigma, "shape": float(xi),
            "returnLevel": rl, "returnPeriod": r["returnPeriod"], "referenceYear": float(years[-1])}


def gev_fit(payload):
    """Self-determining convenience wrapper (used by the case generator to compute the oracle
    result, and by tests): re-derives the trend verdict from the SAME real series and dispatches
    to :func:`gev_fit_stationary` or :func:`gev_fit_nonstationary` exactly as the registered plan
    requires. Not itself a graded method_id -- the graph grades the two hard-wired forms, each
    on its own branch, the same way ``causal.iptw_balance``/``causal.trimmed_balance`` are
    hard-wired per branch while ``causal.weighted_effect`` self-determines downstream of both."""
    r = _rules(payload, DEFAULT_RULES_C49)
    _s, _var, _z, p_trend = mann_kendall(_series(payload)[1])
    if p_trend >= r["trendSignificance"]:
        return gev_fit_stationary(payload)
    return gev_fit_nonstationary(payload)


CLIMATE_IMPLS.update({
    "clim.record_length_check": record_length_check,
    "clim.extreme_trend_test": extreme_trend_test,
    "clim.extreme_independence_check": extreme_independence_check,
    "clim.gev_fit_stationary": gev_fit_stationary,
    "clim.gev_fit_nonstationary": gev_fit_nonstationary,
})
