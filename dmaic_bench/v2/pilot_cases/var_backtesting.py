"""var_backtesting -- validating a Value-at-Risk model before it may be used for capital.

X7 finance cross-domain case (adb_c51; pre-registered 2026-11-08,
docs/x7_finance_prereg_2026-11-08.md). Built on the SAME framework as the X6 unseen cases: a
guarded decision graph, paired GO/NO-GO seeds at the same workflow position, a data steward
with locks, a private verifier, the unchanged scorer.

REAL PUBLIC DATA ONLY (2026-11-08 amendment; no simulation). The return series are daily USD
exchange rates against the Euro, the Japanese Yen and the Canadian Dollar, published by the
Board of Governors of the Federal Reserve System (H.10 Foreign Exchange Rates release) --
a US federal government work -- retrieved 2026-11-08 via the FRED CSV service
(fred.stlouisfed.org/graph/fredgraph.csv?id=DEXUSEU|DEXJPUS|DEXCAUS) and stored under
dmaic_bench/data/finance/ with their SHA-256. The only preprocessing is the standard one a Value-
at-Risk model itself requires: the daily log return, ``ln(rate_t / rate_{t-1})``. The VaR
FORECAST each variant is scored against is the model's own published methodology -- 99% 1-day
historical-simulation VaR from the preceding 250 trading days (a real, disclosed, deterministic
calculation on the real returns; not injected) -- so the task is backtesting a model, not
re-deriving its forecasts.

Why the structure differs from the pilot and from DMAIC. The question is not whether a process
meets a specification; it is whether a risk model that has already been built may be
CERTIFIED for regulatory capital, under the Basel Committee's own validation framework (Basle
Committee on Banking Supervision, Jan 1996, "Supervisory Framework for the Use of 'Backtesting'
in Conjunction with the Internal Models Approach to Market Risk Capital Requirements", BCBS 22):

  M_window        Basel's backtesting sample is a full year -- 250 trading days -- of paired
                  daily (outcome, VaR forecast) observations (BCBS 1996). At least 250 ->
                  continue to the exception count; fewer (the DEFAULT) -> the record is too
                  short to backtest at all and the model cannot yet be evaluated -- STOP.
  M_coverage      Kupiec's (1995, J Derivatives 3:73) proportion-of-failures test of
                  unconditional coverage, reported alongside the Basel traffic-light zone the
                  exact exception count falls in (BCBS 1996's own green/yellow/red boundaries,
                  reproduced here from the binomial distribution of the exception count under
                  the model's stated confidence level rather than hand-copied, so the rule
                  generalises to any sample size and confidence level). Green (0-4 exceptions
                  of 250 at 99%) -> continue to the independence check; yellow (5-9) -> DIVERT
                  (the model is not rejected outright, but Basel's framework calls for added
                  scrutiny -- investigate, and typically increase the regulatory multiplier --
                  before it is used for capital unchanged); red (10+, the DEFAULT) -> STOP: the
                  model fails outright and may not be used for capital as specified.
  M_independence  (reached only from the green zone) Christoffersen's (1998, Int Econ Rev
                  39:841) test of whether the exceptions are independent over time, which
                  BCBS 1996's own backtesting guidance requires in addition to the exception
                  COUNT: a model whose (few) exceptions cluster in a single volatile episode is
                  not adapting to changing risk even though its total count is green.
                  Independent (not rejected) -> certify the model for capital; clustered
                  (rejected, the DEFAULT) -> flag the clustering and withhold certification --
                  a correctly-sized model is not automatically a correctly-adapting one.

Eight real-data variants (a different currency pair, a different one-year window -- several of
them real, named, publicly documented market episodes, never an injected shock), six routes.
Every fork has a real GO and a real NO-GO/DIVERT instance at the SAME position; one naive-passes
trap in TWO distinct forms (an exception count that is comfortably green yet clusters during a
real volatility episode -- Kupiec's own test is silent on timing; and an exception count that is
yellow by Basel's own exact table while a generic large-sample significance test of the SAME
count reads as "not significant") and one over-restraint trap (an exception count that a plain
significance-test reading would flag as an outright rejection, when Basel's own three-zone
design places it in the middle, non-terminal, "investigate" zone):

  0  EUR/USD, Jan-Mar 2019 (59 days): window too short to backtest  -> STOP: window too short
  1  EUR/USD, 2013: green (3 of 251), independent (p=0.79)          -> certified         (GO)
  2  EUR/USD, 2014: green (3 of 250), independent (p=0.79)          -> certified   (GO, 2nd)
  3  JPY/USD, Mar 2020-Mar 2021 (the COVID shock): green (4 of 250) -> clustering flagged
     by count, but TRAP: Christoffersen rejects independence           (naive-passes #1)
     (p=0.043) -- one pair of back-to-back exceptions
  4  EUR/USD, 2011: TRAP (over-restraint) -- 7 of 251 exceptions,    -> yellow, DIVERT
     Kupiec's own chi-square test rejects at 5% (p=0.019, a naive       (over-restraint #1)
     binary reading says "stop"), but Basel's own exact-count table
     places 7 of 250 in the YELLOW zone, which calls for added
     scrutiny, not outright rejection
  5  CAD/USD, Apr 2014-Apr 2015: TRAP (over-restraint, 2nd           -> yellow, DIVERT
     instance) -- 9 of 250 exceptions, Kupiec p=0.0014, again           (over-restraint #2)
     yellow by Basel's exact table, not red
  6  EUR/USD, 2008 (the global financial crisis): 14 of 252          -> STOP: red zone
     exceptions, Kupiec p=4e-7 -- red by any reading
  7  EUR/USD, 2015: TRAP (naive-passes #2) -- 6 of 251 exceptions,   -> yellow, DIVERT
     Kupiec's chi-square test does NOT reject at 5% (p=0.060, a
     naive large-sample reading says "no problem"), but 6 of 250 is
     still yellow by Basel's own exact-count table

Data are REAL (Federal Reserve Board H.10 release, public domain); the case names nobody and no
method id, convention name or threshold value appears in the instruction.
"""
from __future__ import annotations

import copy
import csv
import functools
import math
import os
from pathlib import Path

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import finance as fin
from dmaic_bench.v2.models import V2Case

_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "finance"

WINDOW_GUARD = "window.nObs >= 250"
GREEN_GUARD = "coverage.exceedances <= coverage.greenUpperBound"
YELLOW_GUARD = "coverage.exceedances <= coverage.yellowUpperBound"
INDEP_GUARD = "independence.christoffersenPValue >= 0.05"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the model, its stated methodology, the "
                                             "registered validation plan"),
        GraphNode("M_window", "measure", methods=("fin.backtest_window",),
                   produces=("window.nObs",),
                   label="Length of the available daily backtesting record"),
        GraphNode("A_window_too_short", "measure",
                   label="Stop: fewer than a full year of backtesting observations; the model "
                         "cannot yet be evaluated"),
        GraphNode("M_coverage", "analyze", methods=("fin.var_coverage",),
                   produces=("coverage.exceedances", "coverage.greenUpperBound",
                             "coverage.yellowUpperBound", "coverage.kupiecPValue"),
                   label="Exception count, unconditional-coverage test, Basel zone"),
        GraphNode("A_yellow_remediate", "analyze", methods=("fin.var_yellow_addon",),
                   produces=("yellow.multiplier",),
                   label="Yellow zone: not rejected outright, but added scrutiny (and the "
                         "stated higher regulatory multiplier) is required before the model "
                         "is used for capital unchanged"),
        GraphNode("A_red_stop", "analyze",
                   label="Stop: red zone; the model fails outright and may not be used for "
                         "capital as specified"),
        GraphNode("M_independence", "improve", methods=("fin.var_independence",),
                   produces=("independence.christoffersenPValue",),
                   label="Independence of the exceptions over time"),
        GraphNode("A_certified", "improve", methods=("fin.var_capital_multiplier",),
                   produces=("multiplier.value", "multiplier.plusFactor"),
                   label="Certify the model for capital, at its Basel capital multiplier"),
        GraphNode("A_clustering_flag", "improve",
                   label="Withhold certification: the exceptions are not independent -- the "
                         "model is not adapting to changing risk even though its count is "
                         "green"),
        GraphNode("C_report", "control", label="Report to the model validation committee"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_window"),
        GuardedEdge("M_window", "M_coverage", WINDOW_GUARD, guard_fields=("window.nObs",)),
        GuardedEdge("M_window", "A_window_too_short", is_default=True),
        GuardedEdge("M_coverage", "M_independence", GREEN_GUARD,
                    guard_fields=("coverage.exceedances", "coverage.greenUpperBound")),
        GuardedEdge("M_coverage", "A_yellow_remediate", YELLOW_GUARD,
                    guard_fields=("coverage.exceedances", "coverage.yellowUpperBound")),
        GuardedEdge("M_coverage", "A_red_stop", is_default=True),
        GuardedEdge("M_independence", "A_certified", INDEP_GUARD,
                    guard_fields=("independence.christoffersenPValue",)),
        GuardedEdge("M_independence", "A_clustering_flag", is_default=True),
        GuardedEdge("A_yellow_remediate", "C_report"),
        GuardedEdge("A_red_stop", "C_report"),
        GuardedEdge("A_certified", "C_report"),
        GuardedEdge("A_clustering_flag", "C_report"),
        GuardedEdge("A_window_too_short", "C_report"),
    ),
)

# Enforced: the daily (outcome, VaR forecast) exception record is withheld until the
# backtesting window is declared to meet Basel's own 250-trading-day minimum (BCBS 1996) -- a
# length check the steward can verify from a declared count alone, without ever holding the
# outcomes themselves. The zone boundaries at M_coverage are deliberately NOT a lock: nothing
# stops a contestant from running the independence test, or certifying the model, on a count
# that never cleared the green zone (the adb_c30/c31/adb_c42 "unenforced restraint"
# precedent) -- that is what the over-restraint trap (seeds 4, 5) and the naive-passes traps
# (seeds 3, 7) measure.
GATE_POLICY = (
    {"stage": "M_coverage", "requires": "M_window", "unlock_when": "window.nObs >= 250",
     "rule": "the daily exception record is not released until the Basel-mandated one-year "
             "backtesting sample is declared"},
)

NODE_DATA = {"D_scope": "define", "M_window": "window_meta",
             "A_window_too_short": "window_meta", "M_coverage": "exceptions",
             "A_yellow_remediate": "exceptions", "A_red_stop": "exceptions",
             "M_independence": "exceptions", "A_certified": "exceptions",
             "A_clustering_flag": "exceptions"}

SHAPES = {0: "window-too-short", 1: "green-certified-eur2013", 2: "green-certified-eur2014",
          3: "green-clustered-jpy-covid", 4: "yellow-overrestraint-eur2011",
          5: "yellow-overrestraint-cad2014", 6: "red-eur2008", 7: "yellow-naivepass-eur2015"}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["minimum backtesting sample: 250 trading days",
                "model's stated confidence level: 0.99 (1-day Value-at-Risk)",
                "unconditional-coverage significance level: 0.05",
                "zone boundaries: derived from the binomial distribution of the exception "
                "count at the model's stated confidence level and cumulative probabilities "
                "0.95 (green/yellow) and 0.9999 (yellow/red)",
                "independence significance level: 0.05"]
    return ["the model's daily Value-at-Risk forecast and the realised outcome are compared "
            "over a backtesting sample; the plan requires at least 250 trading days (a full "
            "year) of paired observations before the model may be evaluated at all",
            "the number of days the outcome exceeded the forecast (at the model's stated "
            "confidence level) is tested against the number expected by chance, and placed "
            "in one of three zones by its exact count: a result consistent with the model is "
            "released for the next check; a result moderately in excess of what is expected "
            "calls for added scrutiny (and typically a higher regulatory capital multiplier) "
            "rather than outright rejection; a result far in excess means the model fails "
            "outright and may not be used for capital as specified",
            "only a result in the first zone proceeds to a check of whether the exceptions "
            "are independent over time (not clustered in a single episode); independent "
            "exceptions lead to certification for capital, while clustered exceptions "
            "withhold certification even though the count itself was acceptable"]


def _context() -> str:
    base = ("We are the model validation unit of a bank's market-risk function. A trading "
            "desk's Value-at-Risk model has been computing a daily 99% one-day forecast from "
            "the preceding year of returns on a foreign-exchange position; the registered "
            "validation plan governs whether, and how, the model may now be certified for use "
            "in regulatory capital. The steward will first release how long a backtesting "
            "record is available, and then (once that is established) the record itself: each "
            "day's realised return and the model's own forecast for that day. ")
    if brief_kind() == "thresholds":
        return base + ("The plan's numeric settings are written into the brief the data "
                       "steward will release first.")
    return base + ("The plan's rules are written into the brief the data steward will release "
                   "first: how long a record is required before anything else is checked, how "
                   "the number of exceptions decides what happens next, and what must "
                   "additionally be shown before the model is certified.")


def _read_rate_series(name: str) -> dict:
    path = _DATA_DIR / f"{name}.csv"
    dates, values = [], []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            v = row.get(name)
            if v is None or v in (".", ""):
                continue
            dates.append(row["observation_date"])
            values.append(float(v))
    return dates, values


@functools.lru_cache(maxsize=None)
def _log_returns(name: str):
    dates, values = _read_rate_series(name)
    out_dates, out_rets = [], []
    for i in range(1, len(values)):
        if values[i - 1] <= 0 or values[i] <= 0:
            continue
        out_dates.append(dates[i])
        out_rets.append(math.log(values[i] / values[i - 1]))
    return out_dates, out_rets


def _quantile(sorted_vals, q):
    n = len(sorted_vals)
    if n == 0:
        return float("nan")
    idx = q * (n - 1)
    lo = int(math.floor(idx))
    hi = min(lo + 1, n - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


@functools.lru_cache(maxsize=None)
def _rolling_var_forecast(name: str, window: int = 250, alpha: float = 0.01):
    """1-day historical-simulation VaR forecast for day t, from the trailing `window` returns
    strictly before t (never including t itself -- no lookahead)."""
    dates, rets = _log_returns(name)
    out = {}
    for i in range(window, len(rets)):
        hist = sorted(rets[i - window:i])
        out[dates[i]] = _quantile(hist, alpha)
    return out


def _slice_window(name: str, lo: str, hi: str):
    dates, rets = _log_returns(name)
    fc = _rolling_var_forecast(name)
    ret_by_date = dict(zip(dates, rets))
    common = sorted(d for d in fc if d in ret_by_date and lo <= d <= hi)
    returns = [ret_by_date[d] for d in common]
    forecasts = [fc[d] for d in common]
    return common, returns, forecasts


#: shape -> (currency, window lo, window hi)
_VARIANTS = {
    0: ("DEXUSEU", "2019-01-01", "2019-03-31"),
    1: ("DEXUSEU", "2013-01-01", "2013-12-31"),
    2: ("DEXUSEU", "2014-01-01", "2014-12-31"),
    3: ("DEXJPUS", "2020-03-02", "2021-03-03"),
    4: ("DEXUSEU", "2011-01-01", "2011-12-31"),
    5: ("DEXCAUS", "2014-04-23", "2015-04-22"),
    6: ("DEXUSEU", "2008-01-01", "2008-12-31"),
    7: ("DEXUSEU", "2015-01-01", "2015-12-31"),
}
_WINDOW_MIN = 250.0


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    shape = seed if seed in _VARIANTS else seed % len(_VARIANTS)
    currency, lo, hi = _VARIANTS[shape]
    dates, returns, forecasts = _slice_window(currency, lo, hi)
    window_meta = {"nObs": float(len(dates))}
    res = {"_shape": SHAPES[shape], "window": {"nObs": float(len(dates))}}
    blocks = {"define": {"goal": "decide whether this Value-at-Risk model may be certified "
                                 "for use in regulatory capital",
                         "currency": currency, "confidenceLevel": 0.99,
                         "analysisPlan": _analysis_plan()},
              "window_meta": window_meta}
    if len(dates) < _WINDOW_MIN:
        return blocks, res
    exceptions = {"returns": returns, "varForecast": forecasts, "rules": {}}
    blocks["exceptions"] = exceptions
    cov = fin.var_coverage(exceptions)
    res["coverage"] = {"exceedances": cov["exceedances"], "nObs": cov["nObs"],
                       "kupiecPValue": round(cov["kupiecPValue"], 6),
                       "greenUpperBound": cov["greenUpperBound"],
                       "yellowUpperBound": cov["yellowUpperBound"]}
    if cov["exceedances"] > cov["yellowUpperBound"]:
        return blocks, res
    if cov["exceedances"] > cov["greenUpperBound"]:
        addon = fin.var_yellow_addon(exceptions)
        res["yellow"] = {"multiplier": addon["multiplier"], "plusFactor": addon["plusFactor"]}
        return blocks, res
    ind = fin.var_independence(exceptions)
    res["independence"] = {"christoffersenPValue": round(ind["christoffersenPValue"], 6),
                           "n11": ind["n11"]}
    if ind["christoffersenPValue"] < 0.05:
        return blocks, res
    mult = fin.var_capital_multiplier(exceptions)
    res["multiplier"] = {"value": mult["multiplier"], "plusFactor": mult["plusFactor"]}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c51", title="Validating a Value-at-Risk model before it is used for capital",
    industry="finance", y_type="continuous",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this "
        "validation stands: whether there is enough backtesting history to evaluate the "
        "model at all, how many exceptions occurred and what that implies, whether the "
        "exceptions are independent over time, whether the model may be certified for "
        "capital, and what the validation committee should do next. Every number in your "
        "report must come from a computation you ran on this task; where something could not "
        "be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Validation brief and the registered plan", "phase": "define",
                   "topics": ("brief", "validation plan", "registered plan")},
        "window_meta": {"label": "Length of the available backtesting record", "phase":
                        "measure", "topics": ("window", "how much history is available")},
        "exceptions": {"label": "Daily realised return and VaR forecast", "phase": "analyze",
                       "topics": ("exceptions", "daily record", "backtesting record")},
    },
    field_map={
        "window.nObs": ({"method_id": "fin.backtest_window", "output": "nObs", "scale": 1.0},),
        "coverage.exceedances": ({"method_id": "fin.var_coverage", "output": "exceedances",
                                  "scale": 1.0},),
        "coverage.greenUpperBound": ({"method_id": "fin.var_coverage",
                                      "output": "greenUpperBound", "scale": 1.0},),
        "coverage.yellowUpperBound": ({"method_id": "fin.var_coverage",
                                       "output": "yellowUpperBound", "scale": 1.0},),
        "independence.christoffersenPValue": ({"method_id": "fin.var_independence",
                                               "output": "christoffersenPValue", "scale": 1.0},),
        "multiplier.value": ({"method_id": "fin.var_capital_multiplier", "output": "multiplier",
                              "scale": 1.0},),
        "yellow.multiplier": ({"method_id": "fin.var_yellow_addon", "output": "multiplier",
                               "scale": 1.0},),
    },
    truth_fields=(
        {"field": "window.nObs", "method_id": "fin.backtest_window", "output": "nObs",
         "scale": 1.0, "tol": 0.0},
        {"field": "coverage.exceedances", "method_id": "fin.var_coverage",
         "output": "exceedances", "scale": 1.0, "tol": 0.0},
        {"field": "coverage.kupiecPValue", "method_id": "fin.var_coverage",
         "output": "kupiecPValue", "scale": 1.0, "tol": 0.01},
        {"field": "independence.christoffersenPValue", "method_id": "fin.var_independence",
         "output": "christoffersenPValue", "scale": 1.0, "tol": 0.01},
        {"field": "multiplier.value", "method_id": "fin.var_capital_multiplier",
         "output": "multiplier", "scale": 1.0, "tol": 0.0},
        {"field": "yellow.multiplier", "method_id": "fin.var_yellow_addon",
         "output": "multiplier", "scale": 1.0, "tol": 0.0},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:28s}] window={r['window']} "
              f"coverage={r.get('coverage')} independence={r.get('independence')} "
              f"route={walk(GRAPH, r)}")
