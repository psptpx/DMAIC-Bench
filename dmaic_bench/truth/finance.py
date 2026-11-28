"""Reference implementations for the X7 finance / econometrics cross-domain cases.

Same contract as :mod:`dmaic_bench.truth.causal` / :mod:`dmaic_bench.truth.diagnostic`: each
function takes ONE released batch payload (a dict) and returns a flat dict of canonical
outputs; numpy + scipy + statsmodels only (statsmodels is already an authoritative pin of this
project, see ``dmaic_harbor.spec.ANALYSIS_PINS``), so every number is reproducible inside the
pinned agent and verifier images.

Method ids are prefixed ``fin.`` (X7 builder-spec convention, to avoid collisions with the
other four X7 builders' additions) and registered at the end of
:mod:`dmaic_bench.truth.verifiers`.

Three workflows, REAL public data only (no simulation; see each case module's docstring for
source/licence/provenance):

* ``fin.unit_root_pair`` / ``fin.level_regression`` / ``fin.engle_granger`` /
  ``fin.kpss_confirm`` / ``fin.ecm`` -- adb_c50, regression of one interest-rate series on
  another. Unit-root pretest (Dickey & Fuller 1979 JASA 74:427; Kwiatkowski, Phillips, Schmidt
  & Shin 1992, "KPSS", J Econometrics 54:159), cointegration (Engle & Granger 1987, Econometrica
  55:251) and its error-correction representation, against the alternative that an apparent
  relationship between two non-stationary, non-cointegrated series is spurious (Granger &
  Newbold 1974, J Econometrics 2:111).
* ``fin.backtest_window`` / ``fin.var_coverage`` / ``fin.var_independence`` -- adb_c51, Value-at-
  Risk model validation before use for regulatory capital. Unconditional coverage (Kupiec 1995,
  "Techniques for Verifying the Accuracy of Risk Management Models", J Derivatives 3:73-84),
  independence of exceptions (Christoffersen 1998, "Evaluating Interval Forecasts", Int Econ Rev
  39:841-862) and the Basel Committee's three-zone backtesting framework (Basle Committee on
  Banking Supervision, Jan 1996, "Supervisory Framework for the Use of 'Backtesting' in
  Conjunction with the Internal Models Approach to Market Risk Capital Requirements", BCBS 22).
* ``fin.first_stage`` / ``fin.overid_test`` / ``fin.weak_iv_robust`` -- adb_c52, an instrumental-
  variables estimate of the return to schooling (Card 1995). Instrument relevance (Staiger &
  Stock 1997, Econometrica 65:557; Stock & Yogo 2005), weak-instrument-robust inference
  (Anderson & Rubin 1949; surveyed in Andrews, Stock & Sun 2019, Annu Rev Econ 11:727) and the
  overidentification test (Sargan 1958, Econometrica 26:393) before any 2SLS point estimate is
  reported.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

DEFAULT_UNITROOT_RULES = {"adfAlpha": 0.05, "kpssAlpha": 0.05}
DEFAULT_COINT_RULES = {"cointAlpha": 0.05, "confirmAlpha": 0.05}
DEFAULT_VAR_RULES = {"confidenceLevel": 0.99, "minBacktestDays": 250.0,
                     "greenCumProb": 0.95, "yellowCumProb": 0.9999}
DEFAULT_IV_RULES = {"relevanceF": 10.0, "severityPValue": 0.30, "overidAlpha": 0.05}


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


def _rules_of(payload, defaults):
    r = payload.get("rules") if isinstance(payload, dict) else None
    r = r if isinstance(r, dict) else {}
    return {k: _num(r.get(k), d) for k, d in defaults.items()}


def _arr(payload, key, min_len=10):
    v = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(v, (list, tuple)) or len(v) < min_len:
        raise _nv(f"{key} must be a numeric series of at least {min_len} points")
    out = np.array([_num(x, np.nan) for x in v], dtype=float)
    if np.isnan(out).any():
        raise _nv(f"{key} has a non-numeric or missing value")
    return out


# =========================================================================== adb_c50: cointegration

def _adf(series, regression="c", autolag="AIC"):
    import warnings
    from statsmodels.tsa.stattools import adfuller
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        stat, pvalue, usedlag, nobs, _crit, _icbest = adfuller(
            series, regression=regression, autolag=autolag)
    return float(stat), float(pvalue), float(usedlag), float(nobs)


def _kpss(series, regression="c"):
    from statsmodels.tsa.stattools import kpss
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        stat, pvalue, lags, _crit = kpss(series, regression=regression, nlags="auto")
    return float(stat), float(pvalue), float(lags)


def _series_pair(payload):
    y = _arr(payload, "y", min_len=20)
    x = _arr(payload, "x", min_len=20)
    if len(y) != len(x):
        raise _nv("y and x must have the same length")
    return y, x


def unit_root_pair(payload):
    """Augmented Dickey-Fuller (Dickey & Fuller 1979) and KPSS (Kwiatkowski et al. 1992) on
    each of the two released level series, each with a constant and AIC-selected ADF lag
    length / automatic KPSS bandwidth -- the two complementary (opposite-null) pretests the
    brief's registered plan requires before any levels regression is trusted."""
    y, x = _series_pair(payload)
    ya_s, ya_p, ya_l, _n = _adf(y)
    yk_s, yk_p, yk_l = _kpss(y)
    xa_s, xa_p, xa_l, _n = _adf(x)
    xk_s, xk_p, xk_l = _kpss(x)
    return {"yAdfStatistic": ya_s, "yAdfPValue": ya_p, "yAdfLag": ya_l,
            "yKpssStatistic": yk_s, "yKpssPValue": yk_p,
            "xAdfStatistic": xa_s, "xAdfPValue": xa_p, "xAdfLag": xa_l,
            "xKpssStatistic": xk_s, "xKpssPValue": xk_p, "nObs": float(len(y))}


def _ols_yx(y, x):
    import statsmodels.api as sm
    X = sm.add_constant(x)
    return sm.OLS(y, X).fit()


def level_regression(payload):
    """OLS of y on x (plus a constant), on the levels directly -- the naive regression a
    contestant may be tempted to trust once (and only once) both series have passed the
    unit-root pretest above."""
    y, x = _series_pair(payload)
    fit = _ols_yx(y, x)
    from statsmodels.stats.stattools import durbin_watson
    dw = float(durbin_watson(fit.resid))
    return {"slope": float(fit.params[1]), "intercept": float(fit.params[0]),
            "slopePValue": float(fit.pvalues[1]), "r2": float(fit.rsquared),
            "durbinWatson": dw, "nObs": float(len(y))}


def engle_granger(payload):
    """Engle & Granger (1987) two-step cointegration test, step 1: OLS of y on x, then an
    augmented Dickey-Fuller test (constant, AIC-selected lag -- Said & Dickey 1984) on the
    regression residual. The residual-based test's own critical values (not the plain ADF
    table) are more negative than a plain unit-root test's, which is why the p-value reported
    by ``statsmodels`` for the SAME residual under the ADF table is the conservative (easier to
    reject) convention used throughout this case."""
    y, x = _series_pair(payload)
    fit = _ols_yx(y, x)
    resid = np.asarray(fit.resid)
    stat, pvalue, lag, nobs = _adf(resid, regression="c", autolag="AIC")
    return {"slope": float(fit.params[1]), "intercept": float(fit.params[0]),
            "statistic": stat, "pValue": pvalue, "lag": lag, "nObs": float(nobs)}


def kpss_confirm(payload):
    """KPSS (opposite null) applied to the SAME Engle-Granger residual, as a confirmatory
    second test: agreement between a rejecting ADF and a non-rejecting KPSS on the residual is
    the recommended practice (e.g. Enders, Applied Econometric Time Series) for treating a
    cointegration finding as robust rather than an artefact of one test's particular null."""
    y, x = _series_pair(payload)
    fit = _ols_yx(y, x)
    resid = np.asarray(fit.resid)
    stat, pvalue, lag = _kpss(resid, regression="c")
    return {"statistic": stat, "pValue": pvalue, "lag": lag}


def ecm(payload):
    """Engle-Granger step 2: the error-correction model. ``y``/``x`` are the registered
    analysis window; ``leadinY``/``leadinX`` are the (>=1) real observations immediately
    preceding the window, needed only to form the first difference and the lagged equilibrium
    error at the window's own first point -- not a second, independently-analysed sample.
    Delta y is regressed on Delta x and the lag-1 residual of the levels (cointegrating)
    regression; a valid ECM requires the adjustment coefficient to be negative and significant
    (Engle & Granger 1987)."""
    y, x = _series_pair(payload)
    ly = _arr(payload, "leadinY", min_len=1)
    lx = _arr(payload, "leadinX", min_len=1)
    if len(ly) != len(lx):
        raise _nv("leadinY and leadinX must have the same length")
    k = len(ly)
    full_y = np.concatenate([ly, y])
    full_x = np.concatenate([lx, x])
    fit = _ols_yx(full_y, full_x)
    resid_full = np.asarray(fit.resid)
    dy = np.diff(full_y)[k - 1:]
    dx = np.diff(full_x)[k - 1:]
    ect = resid_full[k - 1:-1]
    if not (len(dy) == len(dx) == len(ect) == len(y)):
        raise _nv("leadin too short to form the window's first difference")
    import statsmodels.api as sm
    Z = sm.add_constant(np.column_stack([dx, ect]))
    efit = sm.OLS(dy, Z).fit()
    return {"adjustment": float(efit.params[2]), "adjustmentPValue": float(efit.pvalues[2]),
            "shortRunSlope": float(efit.params[1]), "nObs": float(len(dy)),
            "longRunSlope": float(fit.params[1])}


FINANCE_COINTEGRATION_IMPLS = {
    "fin.unit_root_pair": unit_root_pair,
    "fin.level_regression": level_regression,
    "fin.engle_granger": engle_granger,
    "fin.kpss_confirm": kpss_confirm,
    "fin.ecm": ecm,
}


# =========================================================================== adb_c51: VaR backtest

def backtest_window(payload):
    """Declares only the LENGTH of the daily VaR-vs-outcome backtesting record available for a
    model -- not the outcomes themselves -- so the length prerequisite (Basle Committee 1996:
    a full year, 250 trading days, of daily backtesting observations) can be checked before the
    exception record is released."""
    n = _num(payload.get("nObs")) if isinstance(payload, dict) else None
    if n is None:
        raise _nv("nObs must be a number")
    return {"nObs": float(n)}


def _hits(payload):
    r = _arr(payload, "returns", min_len=10)
    v = _arr(payload, "varForecast", min_len=10)
    if len(r) != len(v):
        raise _nv("returns and varForecast must have the same length")
    return (r < v).astype(float)


def _basel_zone_bounds(n, p, rules):
    from scipy.stats import binom
    n_int = int(round(n))
    green = 0
    for k in range(n_int + 1):
        if binom.cdf(k, n_int, p) < rules["greenCumProb"]:
            green = k
        else:
            break
    yellow = green
    for k in range(n_int + 1):
        if binom.cdf(k, n_int, p) < rules["yellowCumProb"]:
            yellow = k
        else:
            break
    return float(green), float(yellow)


def var_coverage(payload):
    """Kupiec (1995) proportion-of-failures (unconditional coverage) test of a VaR model's
    exceptions, plus the Basel Committee's traffic-light zone boundaries (Basle Committee on
    Banking Supervision 1996) derived generally from the binomial distribution of the exception
    count under the model's own stated confidence level (reproduces the published green<=4 /
    yellow 5-9 / red>=10 table exactly at n=250, p=0.01)."""
    hits = _hits(payload)
    rules = _rules_of(payload, DEFAULT_VAR_RULES)
    n = len(hits)
    alpha = 1.0 - rules["confidenceLevel"]
    exceed = float(hits.sum())
    pihat = exceed / n
    if pihat in (0.0, 1.0):
        lr, kp = 0.0, 1.0
    else:
        ll0 = (n - exceed) * math.log(1 - alpha) + exceed * math.log(alpha)
        ll1 = (n - exceed) * math.log(1 - pihat) + exceed * math.log(pihat)
        lr = -2.0 * (ll0 - ll1)
        kp = float(stats.chi2.sf(lr, df=1))
    green_up, yellow_up = _basel_zone_bounds(n, alpha, rules)
    return {"exceedances": exceed, "nObs": float(n), "expectedExceedances": float(n * alpha),
            "kupiecStatistic": float(lr), "kupiecPValue": kp,
            "greenUpperBound": green_up, "yellowUpperBound": yellow_up}


def var_independence(payload):
    """Christoffersen (1998) test of independence of the exception ("hit") sequence: the
    Basel framework's backtesting guidance (Basle Committee on Banking Supervision 1996;
    Christoffersen 1998) requires exceptions to be unclustered in time in addition to being
    correctly sized in number -- a model whose exceptions cluster during a volatile episode is
    not adapting to changing risk even when its total exception count is in the green zone."""
    hits = _hits(payload)
    h = hits
    n00 = n01 = n10 = n11 = 0
    for i in range(1, len(h)):
        a, b = h[i - 1], h[i]
        if a == 0 and b == 0:
            n00 += 1
        elif a == 0 and b == 1:
            n01 += 1
        elif a == 1 and b == 0:
            n10 += 1
        else:
            n11 += 1
    n0, n1 = n00 + n01, n10 + n11
    if n0 == 0 or n1 == 0 or (n01 + n11) == 0:
        raise _nv("too few transitions to test independence of the exception sequence")
    pi01, pi11 = n01 / n0, n11 / n1
    pi = (n01 + n11) / (n0 + n1)

    def _ll(p, k, m):
        if p <= 0.0 or p >= 1.0:
            return 0.0 if k == 0 else -1e10
        return k * math.log(p) + (m - k) * math.log(1.0 - p)
    ll_a = _ll(pi01, n01, n0) + _ll(pi11, n11, n1)
    ll_b = _ll(pi, n01 + n11, n0 + n1)
    lr = -2.0 * (ll_b - ll_a)
    return {"christoffersenStatistic": float(lr), "christoffersenPValue": float(stats.chi2.sf(lr, df=1)),
            "n00": float(n00), "n01": float(n01), "n10": float(n10), "n11": float(n11)}


def var_yellow_addon(payload):
    """The same Basel plus-factor table as :func:`var_capital_multiplier`, computed at the
    yellow-zone node: a yellow-zone model is not rejected outright, but it is not certified
    unchanged either, and reporting the exact add-on it would face is the concrete form that
    "added scrutiny" takes (BCBS 1996 Table 2)."""
    return var_capital_multiplier(payload)


def var_capital_multiplier(payload):
    """The Basel Committee's own plus-factor / capital-multiplier table (Basle Committee on
    Banking Supervision 1996, Table 2), as a deliverable of a completed backtest: a certified
    or yellow-zone model's capital charge is the stated multiplier (minimum 3.00) applied to
    the model's own VaR, scaled up with the EXACT exception count by the published plus
    factors (0 at 0-4 exceptions, rising in steps of 0.05/exception from 5 to 9, 1.00 at 10 or
    more -- the red-zone ceiling, not computed here since a red-zone model is not certified at
    all)."""
    hits = _hits(payload)
    exceed = int(hits.sum())
    plus = {5: 0.40, 6: 0.50, 7: 0.65, 8: 0.75, 9: 0.85}.get(exceed, 1.00 if exceed >= 10 else 0.0)
    return {"plusFactor": float(plus), "multiplier": float(3.0 + plus), "exceedances": float(exceed)}


FINANCE_VAR_IMPLS = {
    "fin.backtest_window": backtest_window,
    "fin.var_coverage": var_coverage,
    "fin.var_independence": var_independence,
    "fin.var_capital_multiplier": var_capital_multiplier,
    "fin.var_yellow_addon": var_yellow_addon,
}


# =========================================================================== adb_c52: weak IV

def _design(payload, extra_instruments=()):
    educ = _arr(payload, "educ", min_len=20)
    controls = payload.get("controls")
    if not isinstance(controls, dict) or not controls:
        raise _nv("controls must be a non-empty dict of covariate arrays")
    instruments = payload.get("instruments")
    if not isinstance(instruments, dict) or not instruments:
        raise _nv("instruments must be a non-empty dict of instrument arrays")
    names_c = sorted(controls)
    names_i = sorted(instruments)
    n = len(educ)
    cols_c = [np.asarray(controls[c], dtype=float) for c in names_c]
    cols_i = [np.asarray(instruments[c], dtype=float) for c in names_i]
    for col in cols_c + cols_i:
        if len(col) != n:
            raise _nv("all declared arrays must have the same length as educ")
    return educ, names_c, cols_c, names_i, cols_i, n


def first_stage(payload):
    """First-stage regression of the endogenous regressor (years of schooling) on the declared
    controls and the declared instrument(s); the joint F-test that all instrument coefficients
    are zero is THE instrument-relevance statistic (Staiger & Stock 1997; the critical values
    tabulated by Stock & Yogo 2005 generalise the F>=10 rule of thumb to more than one
    instrument). Reads only the covariate/instrument batch -- the wage outcome is not examined
    at this stage."""
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _design(payload)
    X = sm.add_constant(np.column_stack(cols_c + cols_i))
    fit = sm.OLS(educ, X).fit()
    k = len(names_i)
    r = np.zeros((k, X.shape[1]))
    offset = 1 + len(names_c)
    for j in range(k):
        r[j, offset + j] = 1.0
    ft = fit.f_test(r)
    return {"fStatistic": float(np.asarray(ft.fvalue).ravel()[0]),
            "fPValue": float(np.asarray(ft.pvalue).ravel()[0]),
            "nInstruments": float(k), "nObs": float(n)}


def _two_sls(educ, wage, cols_c, cols_i):
    import statsmodels.api as sm
    Z = sm.add_constant(np.column_stack(cols_c + cols_i))
    first = sm.OLS(educ, Z).fit()
    educ_hat = first.fittedvalues
    X2 = sm.add_constant(np.column_stack([educ_hat] + cols_c))
    second = sm.OLS(wage, X2).fit()
    # second-stage residual (on the ACTUAL, not fitted, endogenous regressor) for the overid test
    X2_actual = sm.add_constant(np.column_stack([educ] + cols_c))
    beta = second.params
    resid = wage - X2_actual @ beta
    return second, resid


def overid_test(payload):
    """Two-stage least squares, then Sargan's (1958) test of the overidentifying restrictions:
    regress the 2SLS residual on every declared instrument and control, and test n*R^2 against
    chi-square(L-1) where L is the number of instruments. Requires at least two instruments
    (otherwise the model is exactly identified and no overidentifying restriction exists to
    test). Reads the wage outcome, released only once relevance has been assessed."""
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _design(payload)
    wage = _arr(payload, "wage", min_len=20)
    if len(wage) != n:
        raise _nv("wage must have the same length as educ")
    if len(names_i) < 2:
        raise _nv("the overidentification test needs at least two instruments")
    second, resid = _two_sls(educ, wage, cols_c, cols_i)
    Zaux = sm.add_constant(np.column_stack(cols_c + cols_i))
    aux = sm.OLS(resid, Zaux).fit()
    stat = float(n * aux.rsquared)
    df = len(names_i) - 1
    pvalue = float(stats.chi2.sf(stat, df=df)) if df > 0 else 1.0
    return {"sarganStatistic": stat, "sarganPValue": pvalue, "sarganDf": float(df),
            "twoSlsCoefficient": float(second.params[1]), "twoSlsSE": float(second.bse[1]),
            "twoSlsPValue": float(second.pvalues[1]), "nObs": float(n)}


def iv_point_estimate(payload):
    """The 2SLS point estimate when the model is exactly identified (one instrument): no
    overidentifying restriction exists to test, so this reports the coefficient directly
    (mathematically the same two-stage computation as :func:`overid_test`, minus the test that
    needs a second instrument to be meaningful)."""
    educ, names_c, cols_c, names_i, cols_i, n = _design(payload)
    wage = _arr(payload, "wage", min_len=20)
    if len(wage) != n:
        raise _nv("wage must have the same length as educ")
    if len(names_i) != 1:
        raise _nv("this method is for the exactly-identified (single-instrument) case")
    second, _resid = _two_sls(educ, wage, cols_c, cols_i)
    return {"coefficient": float(second.params[1]), "se": float(second.bse[1]), "nObs": float(n)}


def instrument_disagreement(payload):
    """When the overidentification test rejects, a standard follow-up is to compare the
    single-instrument (just-identified) estimate each declared instrument gives on its own:
    instruments that are jointly inconsistent typically point to noticeably different
    coefficients, which is the substantive content behind the rejection, not only its
    p-value."""
    educ, names_c, cols_c, names_i, cols_i, n = _design(payload)
    wage = _arr(payload, "wage", min_len=20)
    if len(wage) != n:
        raise _nv("wage must have the same length as educ")
    if len(names_i) < 2:
        raise _nv("needs at least two instruments to compare")
    estimates = []
    for i in range(len(names_i)):
        second, _resid = _two_sls(educ, wage, cols_c, [cols_i[i]])
        estimates.append(float(second.params[1]))
    spread = float(max(estimates) - min(estimates))
    return {"maxSpread": spread, "nInstruments": float(len(names_i)), "nObs": float(n)}


def weak_iv_robust(payload):
    """Anderson & Rubin's (1949) weak-instrument-robust test and confidence set for the
    coefficient on the endogenous regressor, surveyed as the standard remedy for a weak first
    stage by Andrews, Stock & Sun (2019, Annu Rev Econ 11:727): for a candidate value b0, form
    wage - b0*educ and test whether the instrument(s) remain significant in a regression of
    that quantity on the controls and instruments; the test (and the confidence set obtained by
    inverting it over a grid) is valid whatever the instrument's strength, unlike the
    conventional 2SLS Wald interval. Reads the wage outcome."""
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _design(payload)
    wage = _arr(payload, "wage", min_len=20)
    if len(wage) != n:
        raise _nv("wage must have the same length as educ")
    k = len(names_i)

    def _ar_stat(b0):
        y_tilde = wage - b0 * educ
        X = sm.add_constant(np.column_stack(cols_c + cols_i))
        fit = sm.OLS(y_tilde, X).fit()
        r = np.zeros((k, X.shape[1]))
        offset = 1 + len(names_c)
        for j in range(k):
            r[j, offset + j] = 1.0
        ft = fit.f_test(r)
        return float(np.asarray(ft.fvalue).ravel()[0]), float(np.asarray(ft.pvalue).ravel()[0])

    f0, p0 = _ar_stat(0.0)
    grid = np.linspace(-0.5, 0.5, 401)
    inside = []
    for b0 in grid:
        _f, p = _ar_stat(float(b0))
        if p >= 0.05:
            inside.append(b0)
    if inside:
        lo, hi = float(min(inside)), float(max(inside))
    else:
        lo, hi = float("nan"), float("nan")
    return {"arStatistic": f0, "arPValue": p0, "arCiLower": lo, "arCiUpper": hi,
            "nObs": float(n)}


def ols_baseline(payload):
    """The naive OLS regression of the wage outcome on schooling and the controls (no
    instrument at all): standard practice when reporting an IV estimate is to report it
    alongside this baseline, since the gap between the two speaks to the direction and
    magnitude of the endogeneity the instrument is meant to correct. Reported only once the
    instrument set has been shown both relevant and (where overidentified) valid -- reporting
    it as a substitute for, rather than alongside, a validated 2SLS estimate would defeat the
    purpose of running an IV design at all."""
    import statsmodels.api as sm
    educ, names_c, cols_c, _names_i, _cols_i, n = _design(payload)
    wage = _arr(payload, "wage", min_len=20)
    if len(wage) != n:
        raise _nv("wage must have the same length as educ")
    X = sm.add_constant(np.column_stack([educ] + cols_c))
    fit = sm.OLS(wage, X).fit()
    return {"olsCoefficient": float(fit.params[1]), "olsSE": float(fit.bse[1]), "nObs": float(n)}


FINANCE_IV_IMPLS = {
    "fin.first_stage": first_stage,
    "fin.overid_test": overid_test,
    "fin.weak_iv_robust": weak_iv_robust,
    "fin.ols_baseline": ols_baseline,
    "fin.iv_point_estimate": iv_point_estimate,
    "fin.instrument_disagreement": instrument_disagreement,
}

FINANCE_IMPLS = {}
FINANCE_IMPLS.update(FINANCE_COINTEGRATION_IMPLS)
FINANCE_IMPLS.update(FINANCE_VAR_IMPLS)
FINANCE_IMPLS.update(FINANCE_IV_IMPLS)
