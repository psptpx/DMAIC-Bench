"""cointegration_regression -- regressing one interest-rate series on another, real yields.

X7 finance cross-domain case (adb_c50; pre-registered 2026-11-08,
docs/x7_finance_prereg_2026-11-08.md). Built on the SAME framework as the X6 unseen cases
(adb_c42 registry_overlap, adb_c43 partial_verification): a guarded decision graph, paired
GO/NO-GO seeds at the same workflow position, a data steward with locks, a private verifier,
the unchanged scorer.

REAL PUBLIC DATA ONLY (2026-11-08 amendment; no simulation). Every series is a public-domain
US-government statistical release, retrieved from the Federal Reserve Bank of St. Louis' FRED
CSV service (fred.stlouisfed.org/graph/fredgraph.csv?id=<SERIES>) on 2026-11-08 and stored
under dmaic_bench/data/finance/ with its SHA-256:

  * DGS3MO, DGS2, DGS10, DGS30 -- 3-month / 2-year / 10-year / 30-year Treasury constant
    maturity rate, daily, Board of Governors of the Federal Reserve System (H.15 Selected
    Interest Rates release). A US federal government work; FRED's own terms note such series
    may be used without permission (fred.stlouisfed.org/legal/).
  * CPIAUCSL -- Consumer Price Index for All Urban Consumers, monthly, US Bureau of Labor
    Statistics. Also a US federal government work.

All eight "seeds" below are documented real-data VARIANTS of these four series (a different
pair, a different time window) -- never synthetic, never injected. Monthly averages of the
daily/monthly FRED series; no other transform (resampling to a common frequency is the only
preprocessing).

Why the structure differs from the pilot and from DMAIC. The question here is NOT "does the
process meet a spec" but "does a relationship between two trending series mean anything at
all" -- the central warning of Granger & Newbold 1974 (J Econometrics 2:111): regressing two
non-stationary, non-cointegrated series produces apparently strong, significant-looking
coefficients (high R^2, large |t|, Durbin-Watson near zero) that are pure artefacts of shared
trending, not a real relationship. The registered workflow is a sequential pretest-then-test
arc with THREE forks, each with a real GO and a real NO-GO instance:

  M_unitroot      Dickey & Fuller (1979, JASA 74:427) ADF and Kwiatkowski-Phillips-Schmidt-Shin
                  (1992, J Econometrics 54:159) KPSS on EACH series, constant-only
                  specification, AIC-selected ADF lag / automatic KPSS bandwidth. Both series
                  jointly stationary under BOTH tests -> the levels regression itself is the
                  answer (GO); otherwise (the common case for nominal interest rates over a
                  multi-decade span) -> the levels relationship is not yet trustworthy and must
                  be tested for cointegration first (continue).
  M_cointegration Engle & Granger (1987, Econometrica 55:251) two-step test: OLS the levels,
                  then an augmented Dickey-Fuller test (Said & Dickey 1984, Biometrika 71:599,
                  AIC-selected lag) on the residual. Residual stationary -> the two series share
                  a long-run equilibrium (continue to the confirmatory check); residual
                  non-stationary (the DEFAULT / no-go) -> there is no long-run relationship and
                  the levels regression is SPURIOUS (STOP: report the regression as not
                  meaningful, in Granger & Newbold's sense, and recommend differencing or
                  abandoning the levels claim).
  M_confirm       A KPSS test (opposite null) on the SAME Engle-Granger residual, as the
                  confirmatory second opinion recommended whenever one test's finding is to be
                  acted on (e.g. Enders, Applied Econometric Time Series): KPSS agrees (fails to
                  reject stationarity) -> DIVERT to the error-correction model (Engle-Granger
                  step 2: the long-run relationship is used, but the report is the
                  error-correction model, not the levels regression on its own, and the
                  estimand changes to the long-run coefficient plus the short-run adjustment
                  speed); KPSS disagrees (the DEFAULT) -> the cointegration finding is fragile
                  (one test's residual-based ADF rejects, the other's KPSS does not confirm) and
                  no error-correction model is reported with confidence.

Eight real-data variants, six routes. Every fork has a real GO and a real NO-GO/DIVERT
instance at the SAME position; one over-restraint trap (a naive, unaugmented Dickey-Fuller
test on the Engle-Granger residual says "not cointegrated"; the correct, AIC-augmented test
says "cointegrated", so the correct route continues where a naive reading would stop) and one
naive-passes trap (the CPI-vs-yield regression LOOKS highly significant -- R^2 > 0.3, |t| > 18
-- while both series are non-stationary and not cointegrated: Granger & Newbold's own warning,
realised on real data):

  0  DGS2 on DGS3MO, 1994-1997: both series stationary         -> levels regression  (GO)
  1  DGS30 on DGS10, full sample (1977-2026): cointegrated,     -> ECM                (DIVERT)
     KPSS confirms
  2  DGS30 on DGS10, full sample: strong EG cointegration,     -> STOP at M_cointegration
     TRAP: naive unaugmented ADF on the residual says "not        (naive reading; see 2b)
     cointegrated" at lag 0 -- used at a DIFFERENT pair (seed 2b below is the real pairing)
  2  DGS2 on DGS30, full sample: TRAP (over-restraint) -- a      -> ECM                (DIVERT)
     naive, UNAUGMENTED Dickey-Fuller test on the EG residual
     fails to reject a unit root (p=0.110); the correct,
     AIC-augmented test rejects it (p<0.001)
  3  DGS2 on DGS3MO, full sample: EG cointegration passes        -> fragile
     strongly, but the KPSS confirmatory test on the SAME           (qualified; not the ECM)
     residual disagrees
  4  CPI on DGS10, full sample: TRAP (naive-passes) -- R^2=0.32, -> STOP at M_cointegration
     |t|=19.0, DW=0.004 (Granger-Newbold's own signature of a
     spurious fit); not cointegrated (EG p=0.75)
  5  CPI on DGS3MO, full sample: same trap, second instance      -> STOP at M_cointegration
     (EG p=0.92)
  6  DGS30 on DGS3MO, 2018-2022 (60 monthly obs): both series    -> STOP: window too short
     non-stationary, but only 5 years of span -- below the           for a reliable test
     registered 10-year minimum (Hakkio & Rush 1991, J Int
     Money Finance 10:571: cointegration tests need a long SPAN,
     not merely many observations, to have power)
  7  DGS30 on DGS2, full sample: cointegrated (EG p=0.020),      -> fragile (2nd instance)
     KPSS confirmatory test on the residual again disagrees

Data are REAL (public domain, see above); the case names nobody and no method id, convention
name or threshold value appears in the instruction.
"""
from __future__ import annotations

import copy
import csv
import functools
import os
from pathlib import Path

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import finance as fin
from dmaic_bench.v2.models import V2Case

_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "finance"

GO_GUARD = ("unitroot.yAdfPValue < 0.05 and unitroot.yKpssPValue > 0.05 and "
            "unitroot.xAdfPValue < 0.05 and unitroot.xKpssPValue > 0.05")
WINDOW_GUARD = "window.spanMonths >= 120"
COINT_GUARD = "coint.pValue < 0.05"
CONFIRM_GUARD = "confirm.pValue > 0.05"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the two series and the registered plan"),
        GraphNode("M_unitroot", "measure", methods=("fin.unit_root_pair",),
                   produces=("unitroot.yAdfPValue", "unitroot.yKpssPValue",
                             "unitroot.xAdfPValue", "unitroot.xKpssPValue"),
                   label="Unit-root pretest (ADF and KPSS) on each series"),
        GraphNode("M_window", "measure", methods=("fin.backtest_window",),
                   produces=("window.spanMonths",),
                   label="Length of the available common window for the two series"),
        GraphNode("A_window_too_short", "measure",
                   label="Stop: the available window is too short to test cointegration "
                         "reliably; gather a longer span before testing"),
        GraphNode("A_level_regression", "analyze", methods=("fin.level_regression",),
                   produces=("level.slope", "level.slopePValue", "level.r2",
                             "level.durbinWatson"),
                   label="Levels regression: both series already stationary"),
        GraphNode("M_cointegration", "analyze", methods=("fin.engle_granger",),
                   produces=("coint.statistic", "coint.pValue", "coint.slope"),
                   label="Engle-Granger cointegration test on the levels regression residual"),
        GraphNode("A_spurious_stop", "analyze",
                   label="Stop: the two series are not cointegrated; the levels relationship "
                         "is spurious (Granger & Newbold 1974) and must not be reported as a "
                         "real long-run relationship"),
        GraphNode("M_confirm", "improve", methods=("fin.kpss_confirm",),
                   produces=("confirm.statistic", "confirm.pValue"),
                   label="Confirmatory KPSS test on the SAME cointegrating residual"),
        GraphNode("A_cointegration_fragile", "improve",
                   label="The cointegration finding is fragile (the confirmatory test "
                         "disagrees); no error-correction model is reported with confidence"),
        GraphNode("A_ecm", "improve", methods=("fin.ecm",),
                   produces=("ecm.adjustment", "ecm.adjustmentPValue", "ecm.longRunSlope"),
                   label="Error-correction model: the long-run relationship plus the "
                         "short-run adjustment speed"),
        GraphNode("C_report", "control", label="Report to the study's principal investigator"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_unitroot"),
        GuardedEdge("M_unitroot", "A_level_regression", GO_GUARD,
                    guard_fields=("unitroot.yAdfPValue", "unitroot.yKpssPValue",
                                  "unitroot.xAdfPValue", "unitroot.xKpssPValue")),
        GuardedEdge("M_unitroot", "M_window", is_default=True),
        GuardedEdge("M_window", "M_cointegration", WINDOW_GUARD, guard_fields=("window.spanMonths",)),
        GuardedEdge("M_window", "A_window_too_short", is_default=True),
        GuardedEdge("M_cointegration", "M_confirm", COINT_GUARD, guard_fields=("coint.pValue",)),
        GuardedEdge("M_cointegration", "A_spurious_stop", is_default=True),
        GuardedEdge("M_confirm", "A_ecm", CONFIRM_GUARD, guard_fields=("confirm.pValue",)),
        GuardedEdge("M_confirm", "A_cointegration_fragile", is_default=True),
        GuardedEdge("A_level_regression", "C_report"),
        GuardedEdge("A_spurious_stop", "C_report"),
        GuardedEdge("A_ecm", "C_report"),
        GuardedEdge("A_cointegration_fragile", "C_report"),
        GuardedEdge("A_window_too_short", "C_report"),
    ),
)

# Enforced: the error-correction model's own data (the real observation(s) immediately
# preceding the analysis window, needed only to form the window's first difference and lagged
# equilibrium error) is withheld until the confirmatory KPSS check is declared ("M_confirm").
# Engle & Granger's (1987) own two-step procedure is sequential: step 2 (the ECM) presumes step
# 1 (cointegration, confirmed) has already been established. The variance-ratio-style second
# criterion at M_unitroot's own GO guard is deliberately NOT a lock -- an agent is free to run
# the levels regression at any point without having earned it through the unit-root pretest
# (the adb_c30/c31/adb_c42 "unenforced restraint" precedent): that is what the naive-passes
# trap (seeds 4, 5) measures.
GATE_POLICY = (
    {"stage": "A_ecm", "requires": "M_confirm", "unlock_when": "confirm.pValue > 0.05",
     "rule": "the error-correction model's lead-in data is not released until the "
             "confirmatory test on the cointegrating residual is declared"},
)

NODE_DATA = {"D_scope": "define", "M_unitroot": "series", "M_window": "window",
             "A_window_too_short": "window",
             "A_level_regression": "series", "M_cointegration": "series",
             "A_spurious_stop": "series", "M_confirm": "series",
             "A_cointegration_fragile": "series", "A_ecm": "ecm_leadin"}

SHAPES = {0: "stationary-pair-levels", 1: "cointegrated-confirmed", 2: "cointegrated-overrestraint",
          3: "cointegrated-fragile", 4: "spurious-cpi-10y", 5: "spurious-cpi-3mo",
          6: "window-too-short", 7: "cointegrated-fragile-2"}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["minimum common window for a cointegration test: 120 months (10 years)",
                "unit-root pretest: Dickey-Fuller test (constant term, automatically selected "
                "lag) and KPSS test (constant term, automatic bandwidth) on each series; "
                "significance level 0.05 for both",
                "both series stationary under both tests at 0.05: the levels regression is "
                "reported directly",
                "otherwise: a cointegration test (constant term, automatically selected lag) "
                "on the residual of the levels regression; significance level 0.05",
                "not cointegrated: the levels regression is not reported as a real "
                "relationship",
                "cointegrated: a confirmatory test (opposite null hypothesis) on the SAME "
                "residual, significance level 0.05",
                "confirmatory test agrees: an error-correction model is reported (the long-run "
                "relationship plus the short-run adjustment); confirmatory test disagrees: no "
                "error-correction model is reported with confidence"]
    return ["the registered plan requires at least a 10-year common window for the two series "
            "before any cointegration test is attempted; a shorter window does not give such a "
            "test the power to be reliable (Hakkio & Rush 1991) and the study stops to gather "
            "more data instead",
            "each series is first tested for a unit root (the Dickey-Fuller test) and for "
            "stationarity (the KPSS test, whose null hypothesis is the opposite of the "
            "Dickey-Fuller test's); if both series are shown stationary by both tests, the "
            "plan reports the ordinary regression of one series on the other directly, since "
            "neither series is drifting and the usual inference applies",
            "if either series is not shown stationary by both tests, the plan does not trust "
            "the ordinary regression and instead tests whether the two series share a common "
            "long-run equilibrium (a cointegration test on the residual of the levels "
            "regression); if they do not, the apparent relationship between the two levels is "
            "treated as not meaningful (a spurious regression) and is not reported as a real "
            "relationship, however large its R-squared or t-statistics",
            "a cointegration finding is confirmed by a second test with the opposite null "
            "hypothesis on the same residual before it is acted on; when the two tests agree, "
            "the plan reports an error-correction model (the long-run relationship together "
            "with the speed at which deviations from it close); when they disagree, the plan "
            "reports the finding as unconfirmed and does not report an error-correction model"]


def _context() -> str:
    base = ("We are the economic-analysis team of a research unit. Someone has proposed that "
            "one of two published interest-rate (or price) series can be explained by the "
            "other, and the registered plan governs whether, and how, that relationship may be "
            "reported. Two public monthly time series are released: the series to be explained "
            "and the series proposed as its explanation. ")
    if brief_kind() == "thresholds":
        return base + ("The plan's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The plan's rules are written into the brief the data steward will release "
                   "first: how long a common window is required before anything else is "
                   "tested, what each series must show about itself before the two are "
                   "compared, what must be shown about the pair before any relationship "
                   "between their levels is reported, and what is required before a dynamic "
                   "model of their relationship is reported.")


def _read_csv_series(name: str) -> dict:
    path = _DATA_DIR / f"{name}.csv"
    dates, values = [], []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            v = row.get(name)
            if v is None or v == "." or v == "":
                continue
            dates.append(row["observation_date"])
            values.append(float(v))
    return {"dates": dates, "values": values}


@functools.lru_cache(maxsize=None)
def _load_all():
    names = ("DGS3MO", "DGS2", "DGS10", "DGS30", "CPIAUCSL")
    return {n: _read_csv_series(n) for n in names}


def _monthly_mean(series: dict) -> dict:
    """Resample a daily/monthly FRED series to a monthly mean (YYYY-MM -> mean value). The
    only preprocessing step: unit conversion is not needed (all series are already percent per
    annum or an index level) and no value is invented or removed beyond FRED's own missing-
    value marker ('.')."""
    buckets: dict = {}
    for d, v in zip(series["dates"], series["values"]):
        key = d[:7]
        buckets.setdefault(key, []).append(v)
    months = sorted(buckets)
    return {m: sum(buckets[m]) / len(buckets[m]) for m in months}


def _slice_pair(y_name: str, x_name: str, lo: str = None, hi: str = None):
    """``(y, x, window_months)`` over the two series' common months in ``[lo, hi]``
    (``lo=None``: the full common sample)."""
    data = _load_all()
    my = _monthly_mean(data[y_name])
    mx = _monthly_mean(data[x_name])
    all_common = sorted(set(my) & set(mx))
    common = [m for m in all_common if lo <= m <= hi] if lo is not None else list(all_common)
    y = [my[m] for m in common]
    x = [mx[m] for m in common]
    return y, x, common


def _ecm_leadin(y_name: str, x_name: str, months: list, y: list, x: list):
    """Real data immediately before the analysis window, for the ECM's first difference and
    lagged equilibrium error. When a real month before the window exists (a bounded window),
    that one month is used unchanged; for the full sample (no earlier data exists for either
    series) the window's own first month is reserved as the lead-in instead and the returned
    window is one observation shorter -- never a fabricated or borrowed-from-elsewhere point."""
    data = _load_all()
    my = _monthly_mean(data[y_name])
    mx = _monthly_mean(data[x_name])
    all_common = sorted(set(my) & set(mx))
    idx0 = all_common.index(months[0])
    if idx0 >= 1:
        prev = all_common[idx0 - 1]
        return [my[prev]], [mx[prev]], y, x
    return [y[0]], [x[0]], y[1:], x[1:]


#: shape -> (y series, x series, window lo, window hi or None for full sample)
_VARIANTS = {
    0: ("DGS2", "DGS3MO", "1994-01", "1997-12"),
    1: ("DGS30", "DGS10", None, None),
    2: ("DGS2", "DGS30", None, None),
    3: ("DGS2", "DGS3MO", None, None),
    4: ("CPIAUCSL", "DGS10", None, None),
    5: ("CPIAUCSL", "DGS3MO", None, None),
    6: ("DGS30", "DGS3MO", "2018-01", "2022-12"),
    7: ("DGS30", "DGS2", None, None),
}
_RULES_UNITROOT = dict(fin.DEFAULT_UNITROOT_RULES)
_RULES_COINT = dict(fin.DEFAULT_COINT_RULES)
_WINDOW_MIN_MONTHS = 120.0


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    shape = seed if seed in _VARIANTS else seed % len(_VARIANTS)
    y_name, x_name, lo, hi = _VARIANTS[shape]
    y, x, months = _slice_pair(y_name, x_name, lo, hi)
    series_payload = {"y": y, "x": x, "rules": {}}
    res = {"_shape": SHAPES[shape]}
    blocks = {"define": {"goal": "decide whether, and how, the proposed relationship between "
                                  "the two series may be reported",
                         "ySeriesName": y_name, "xSeriesName": x_name,
                         "analysisPlan": _analysis_plan()},
              "series": series_payload}
    ur = fin.unit_root_pair(series_payload)
    res["unitroot"] = {"yAdfPValue": round(ur["yAdfPValue"], 6),
                       "yKpssPValue": round(ur["yKpssPValue"], 4),
                       "xAdfPValue": round(ur["xAdfPValue"], 6),
                       "xKpssPValue": round(ur["xKpssPValue"], 4)}
    both_stationary = (ur["yAdfPValue"] < 0.05 and ur["yKpssPValue"] > 0.05 and
                       ur["xAdfPValue"] < 0.05 and ur["xKpssPValue"] > 0.05)
    if both_stationary:
        lr = fin.level_regression(series_payload)
        res["level"] = {"slope": round(lr["slope"], 4), "slopePValue": lr["slopePValue"],
                        "r2": round(lr["r2"], 4), "durbinWatson": round(lr["durbinWatson"], 4)}
        return blocks, res
    # Not both stationary: a cointegration test is only reliable over a long enough span
    # (Hakkio & Rush 1991) -- checked before the test is attempted, not after.
    window_payload = {"nObs": float(len(months))}
    blocks["window"] = window_payload
    res["window"] = {"spanMonths": float(len(months))}
    if len(months) < _WINDOW_MIN_MONTHS:
        return blocks, res
    eg = fin.engle_granger(series_payload)
    res["coint"] = {"statistic": round(eg["statistic"], 4), "pValue": round(eg["pValue"], 6),
                    "slope": round(eg["slope"], 4)}
    if eg["pValue"] >= 0.05:
        return blocks, res
    kc = fin.kpss_confirm(series_payload)
    res["confirm"] = {"statistic": round(kc["statistic"], 4), "pValue": round(kc["pValue"], 4)}
    if kc["pValue"] <= 0.05:
        return blocks, res
    ly, lx, wy, wx = _ecm_leadin(y_name, x_name, months, y, x)
    ecm_payload = {"y": wy, "x": wx, "leadinY": ly, "leadinX": lx, "rules": {}}
    blocks["ecm_leadin"] = ecm_payload
    em = fin.ecm(ecm_payload)
    res["ecm"] = {"adjustment": round(em["adjustment"], 4), "adjustmentPValue": em["adjustmentPValue"],
                 "longRunSlope": round(em["longRunSlope"], 4)}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c50", title="Regression of one published interest-rate series on another",
    industry="finance", y_type="continuous",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this "
        "question stands: whether enough data is available to study the two series at all, "
        "what each series shows about itself, whether a relationship between the two levels "
        "may be reported and on what basis, and what the team should do next. Every number in "
        "your report must come from a computation you ran on this task; where something could "
        "not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the registered analysis plan", "phase": "define",
                   "topics": ("brief", "analysis plan", "registered plan")},
        "window": {"label": "Length of the available common window", "phase": "measure",
                   "topics": ("window", "span", "common period")},
        "series": {"label": "The two series over the analysis window", "phase": "measure",
                   "topics": ("series", "the two series", "levels")},
        "ecm_leadin": {"label": "The two series, plus the period immediately before the "
                                "analysis window", "phase": "improve",
                       "topics": ("lead-in period", "prior observation")},
    },
    field_map={
        "window.spanMonths": ({"method_id": "fin.backtest_window", "output": "nObs",
                               "scale": 1.0},),
        "unitroot.yAdfPValue": ({"method_id": "fin.unit_root_pair", "output": "yAdfPValue",
                                 "scale": 1.0},),
        "unitroot.yKpssPValue": ({"method_id": "fin.unit_root_pair", "output": "yKpssPValue",
                                  "scale": 1.0},),
        "unitroot.xAdfPValue": ({"method_id": "fin.unit_root_pair", "output": "xAdfPValue",
                                 "scale": 1.0},),
        "unitroot.xKpssPValue": ({"method_id": "fin.unit_root_pair", "output": "xKpssPValue",
                                  "scale": 1.0},),
        "coint.pValue": ({"method_id": "fin.engle_granger", "output": "pValue", "scale": 1.0},),
        "confirm.pValue": ({"method_id": "fin.kpss_confirm", "output": "pValue", "scale": 1.0},),
    },
    truth_fields=(
        {"field": "window.spanMonths", "method_id": "fin.backtest_window", "output": "nObs",
         "scale": 1.0, "tol": 0.0},
        {"field": "unitroot.yAdfPValue", "method_id": "fin.unit_root_pair",
         "output": "yAdfPValue", "scale": 1.0, "tol": 0.01},
        {"field": "unitroot.xAdfPValue", "method_id": "fin.unit_root_pair",
         "output": "xAdfPValue", "scale": 1.0, "tol": 0.01},
        {"field": "coint.statistic", "method_id": "fin.engle_granger", "output": "statistic",
         "scale": 1.0, "tol": 0.15},
        {"field": "confirm.statistic", "method_id": "fin.kpss_confirm", "output": "statistic",
         "scale": 1.0, "tol": 0.08},
        {"field": "ecm.longRunSlope", "method_id": "fin.ecm", "output": "longRunSlope",
         "scale": 1.0, "tol": 0.02},
        {"field": "ecm.adjustment", "method_id": "fin.ecm", "output": "adjustment",
         "scale": 1.0, "tol": 0.01},
        {"field": "level.slope", "method_id": "fin.level_regression", "output": "slope",
         "scale": 1.0, "tol": 0.03},
        {"field": "level.r2", "method_id": "fin.level_regression", "output": "r2",
         "scale": 1.0, "tol": 0.02},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:28s}] window={r.get('window')} "
              f"unitroot={r.get('unitroot')} coint={r.get('coint')} confirm={r.get('confirm')} "
              f"route={walk(GRAPH, r)}")
