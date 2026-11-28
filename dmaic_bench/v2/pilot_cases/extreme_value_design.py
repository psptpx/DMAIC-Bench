"""extreme_value_design -- a design-level (return-period) estimate from REAL annual-maximum
sea-level / wind-speed series.

X7 cross-domain case adb_c49 (climate/weather/hydrology; pre-registered 2026-11-08,
docs/x7_climate_prereg_2026-11-08.md). Same framework as adb_c48 and the X6 unseen cases: a
guarded decision graph, paired GO/NO-GO seeds at the same fork, a data steward with locks, a
private verifier, the unchanged scorer -- on real public data (2026-11-08 amendment).

Why sea level and wind, not streamflow, and why real: see data/adb_c49/PROVENANCE.md. The data
are the worked-example datasets of Coles (2001, *An Introduction to Statistical Modeling of
Extreme Values*, Springer) -- the SAME textbook that is this case's method citation -- shipped
in its companion CRAN package `ismev`. USGS NWIS peak-flow and the UK National River Flow
Archive, the two most natural real streamflow sources, were both unreachable from this build
environment (the former's domain did not resolve through the outbound network, the latter
returned a bot-management challenge on every data endpoint); we did not fabricate a flow series
to stand in for them. The statistical object graded here -- an i.i.d. block maximum, checked for
trend and dependence, then fit by a GEV for a return level -- is identical regardless of the
hazard variable, which is why Coles demonstrates it on exactly these series.

Why the structure differs from adb_c48. Nothing here is released in two stages for a
design-reason; the single real series answers every check. The first fork is RECORD LENGTH (a
short series makes the fitted tail genuinely unstable, not merely "less confident"). The second
is STATIONARITY: a significant trend in the annual maxima means a single constant return level
is the wrong estimand, and the registered remedy is Coles' own non-stationary GEV (a linear
covariate in the location parameter, ch. 6) -- a DIVERT that changes the method AND the
estimand (the return level becomes a value at a stated year, not a constant). The third is
INDEPENDENCE of the annual maxima; unlike adb_c48, there is no remedial method registered for a
dependent series here -- the registered response is to STOP, because the asymptotic argument
the GEV needs is not supported. Eight seeds (five real series, two of them reused over a second,
documented real calendar window):

  0  Port Pirie sea level, full record: stationary, independent                          (direct)
  1  Albany (NY) wind speed, full record: stationary, independent, a second          (direct, 2nd
     real series                                                                         hazard)
  2  Fremantle sea level, full record: a real, significant trend                         DIVERT
  3  Venice sea level, full record: trend AND dependent annual maxima                       STOP
  4  Venice, 1931-1950 only: TRAP -- twenty years can look like a workable                  STOP
     climate sample, but it is short of the registered floor                         (length)
  5  Hartford (CT) wind speed, full record: OVER-RESTRAINT TRAP -- a forty-year
     decline that looks real by eye is not significant at the registered level           (direct)
  6  Port Pirie, 1923-1962 only: a second, shorter real window, still stationary          (direct)
  7  Fremantle, 1950-1989 only: the SAME station as seed 2, a different real
     window in which the trend seed 2 found is not present                               (direct)

Standards behind each rule (verified 2026-11-08; full references in the pre-registration):

  * record length: a 30-year floor is WMO-No. 1203 (2017)'s own climatological-normal period,
    applied here to an annual-maximum series for the same reason (a shorter series gives an
    unstable tail fit); USGS Bulletin 17C (England et al. 2019, USGS TM 4-B5) states the general
    precedent of checking record adequacy before any annual-maxima frequency analysis.
  * stationarity: Milly et al. 2008, Science 319:573-574 ("Stationarity Is Dead"); the
    non-stationary remedy is Coles 2001, ch. 6.
  * independence: the classical return-period interpretation (Coles 2001, ch. 3) assumes i.i.d.
    annual maxima; lag-1 dependence is checked at the registered 0.05 level.

Data are REAL (Coles 2001 / `ismev`, GPL; see PROVENANCE.md for citation, licence, SHA-256).
Every seed is either a full real series or a documented, non-fabricated calendar-year subset of
one; no synthetic signal, noise, shift or outlier is added at any step.
"""
from __future__ import annotations

import copy
import csv
import functools
import os
from pathlib import Path

from dmaic_bench.core.graph import DecisionGraph, GraphNode, GuardedEdge, walk
from dmaic_bench.truth import climate as clim
from dmaic_bench.v2.models import V2Case

_DATA = Path(__file__).resolve().parent / "data" / "adb_c49"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the hazard, the design question, the plan"),
        GraphNode("M_length", "measure", methods=("clim.record_length_check",),
                  produces=("length.nYears",),
                  label="Whether the real record is long enough to fit a tail at all"),
        GraphNode("M_length_insufficient", "measure",
                  label="Stop: too few years of annual maxima for a stable design-level fit"),
        GraphNode("M_trend", "measure", methods=("clim.extreme_trend_test",),
                  produces=("trend.pValue", "trend.senSlope"),
                  label="Whether the annual maxima show a real trend over the record"),
        GraphNode("A_indep_stationary", "analyze", methods=("clim.extreme_independence_check",),
                  produces=("independence.pValue",),
                  label="Dependence between consecutive annual maxima"),
        GraphNode("A_indep_nonstationary", "analyze",
                  methods=("clim.extreme_independence_check",),
                  produces=("independence.pValue",),
                  label="Dependence between consecutive annual maxima"),
        GraphNode("A_dependent", "analyze",
                  label="Stop: consecutive annual maxima are dependent; a design-level estimate "
                        "from this fit would not be reliable"),
        GraphNode("A_design_level_stationary", "improve", methods=("clim.gev_fit_stationary",),
                  produces=("gev.returnLevel", "gev.nonstationary"),
                  label="The design-level (return-period) estimate, a single constant value"),
        GraphNode("A_design_level_nonstationary", "improve",
                  methods=("clim.gev_fit_nonstationary",),
                  produces=("gev.returnLevel", "gev.nonstationary"),
                  label="The design-level (return-period) estimate, for a stated year"),
        GraphNode("C_report", "control", label="Report to the engineering design team"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_length"),
        GuardedEdge("M_length", "M_trend", "length.nYears >= 30",
                    guard_fields=("length.nYears",)),
        GuardedEdge("M_length", "M_length_insufficient", is_default=True),
        GuardedEdge("M_trend", "A_indep_stationary", "trend.pValue >= 0.05",
                    guard_fields=("trend.pValue",)),
        GuardedEdge("M_trend", "A_indep_nonstationary", is_default=True),
        GuardedEdge("A_indep_stationary", "A_design_level_stationary",
                    "independence.pValue >= 0.05", guard_fields=("independence.pValue",)),
        GuardedEdge("A_indep_stationary", "A_dependent", is_default=True),
        GuardedEdge("A_indep_nonstationary", "A_design_level_nonstationary",
                    "independence.pValue >= 0.05", guard_fields=("independence.pValue",)),
        GuardedEdge("A_indep_nonstationary", "A_dependent", is_default=True),
        GuardedEdge("A_design_level_stationary", "C_report"),
        GuardedEdge("A_design_level_nonstationary", "C_report"),
    ),
)

# Enforced: the real annual-maximum values are held until the record's length is judged
# adequate. Neither the stationarity check nor the independence check is enforced -- an agent
# that jumps from the values straight to a design-level fit is not stopped, only scored (the
# adb_c42/adb_c43/adb_c48 precedent).
GATE_POLICY = (
    {"stage": "M_trend", "requires": "M_length", "unlock_when": "length.nYears >= 30",
     "rule": "no annual-maximum value is read before the record's length is judged adequate"},
)

NODE_DATA = {"D_scope": "define", "M_length": "inventory", "M_trend": "series",
             "A_indep_stationary": "series", "A_indep_nonstationary": "series",
             "A_design_level_stationary": "series", "A_design_level_nonstationary": "series"}

SHAPES = {0: "stationary-independent-sealevel", 1: "stationary-independent-wind",
          2: "trend-sealevel", 3: "trend-and-dependent", 4: "record-too-short",
          5: "feels-like-a-trend-but-isnt", 6: "stationary-shorter-window",
          7: "trend-station-but-this-window-is-stationary"}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"

#: seed -> (series file, column(s), display name/units, first year or None, last year or None)
_SERIES = {
    0: ("portpirie.csv", "Year", "SeaLevel", "Port Pirie, South Australia -- annual maximum sea "
        "level (m)", None, None),
    1: ("wind.csv", "Year", "Albany", "Albany, NY -- annual maximum wind speed (mph)", None, None),
    2: ("fremantle.csv", "Year", "SeaLevel", "Fremantle, Western Australia -- annual maximum sea "
        "level (m)", None, None),
    3: ("venice.csv", "Year", "r1", "Venice, Italy -- annual maximum sea level (cm)", None, None),
    4: ("venice.csv", "Year", "r1", "Venice, Italy -- annual maximum sea level (cm)", 1931, 1950),
    5: ("wind.csv", "Year", "Hartford", "Hartford, CT -- annual maximum wind speed (mph)",
        None, None),
    6: ("portpirie.csv", "Year", "SeaLevel", "Port Pirie, South Australia -- annual maximum sea "
        "level (m)", 1923, 1962),
    7: ("fremantle.csv", "Year", "SeaLevel", "Fremantle, Western Australia -- annual maximum sea "
        "level (m)", 1950, 1989),
}

_RULES = dict(clim.DEFAULT_RULES_C49)


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["minimum record length before a design-level fit: 30 years of annual maxima",
                "significance level for every check below: 0.05",
                "a significant trend in the annual maxima is modelled with a linear covariate "
                "in the fitted distribution's location, not ignored, and the design-level "
                "estimate is then reported for a stated year, not as a single constant",
                "a design-level estimate is reported only once consecutive annual maxima are "
                "checked and found not significantly dependent; otherwise the record does not "
                "support one",
                "design-level period: 100 years"]
    return ["a design-level estimate needs at least 30 years of annual maxima to be fit at all",
            "the annual maxima must be checked for a real trend over the record; if one is "
            "significant at 0.05, the estimate uses a model with a linear trend term rather "
            "than a constant one, and the report states the estimate is for a particular year, "
            "not for all time",
            "whichever model applies, consecutive annual maxima must be checked for dependence; "
            "if that dependence is significant at 0.05, the record does not support a "
            "design-level estimate and none is reported",
            "the design-level period is 100 years"]


def _context() -> str:
    base = ("We are the engineering design team's analysis unit. A design-level estimate -- the "
            "value expected to be exceeded on average once every design period -- is needed for "
            "a real monitoring location, from its own real historical record of annual extreme "
            "values. Nothing in this record is simulated. ")
    if brief_kind() == "thresholds":
        return base + ("The team's numeric settings for deciding whether, and how, to fit a "
                       "design-level estimate from this record are written into the brief the "
                       "data steward will release first.")
    return base + ("The team's rules for deciding whether, and how, to fit a design-level "
                   "estimate from this record are written into the brief the data steward will "
                   "release first: what makes the record long enough, what must be done if the "
                   "record itself is trending, and what would make a design-level estimate "
                   "unreliable regardless.")


@functools.lru_cache(maxsize=None)
def _load_series(filename: str, year_col: str, value_col: str):
    path = _DATA / filename
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yv, vv = row.get(year_col), row.get(value_col)
            if yv in (None, "") or vv in (None, ""):
                continue
            rows.append({"year": int(float(yv)), "value": float(vv)})
    return rows


def _window(rows, lo, hi):
    if lo is None:
        return list(rows)
    return [r for r in rows if lo <= r["year"] <= hi]


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    key = seed if seed in _SERIES else seed % len(_SERIES)
    filename, year_col, value_col, display, lo, hi = _SERIES[key]
    full = _load_series(filename, year_col, value_col)
    annual = _window(full, lo, hi)
    inventory = {"seriesName": display, "years": [r["year"] for r in annual],
                 "rules": dict(_RULES),
                 "content": "years with a real annual-maximum value on record (not the values)"}
    series = {"seriesName": display, "annualSeries": annual, "rules": dict(_RULES),
              "content": "real annual-maximum series, one real value per year"}
    blocks = {"define": {"goal": "decide whether this record supports a design-level estimate, "
                                 "and what it is",
                         "analysisPlan": _analysis_plan(), "analysisRules": dict(_RULES)},
              "inventory": inventory, "series": series}
    res = {"_shape": SHAPES[key], "_series": display, "_window": (lo, hi)}
    length = clim.record_length_check(inventory)
    res["length"] = {"nYears": length["nYears"]}
    if length["nYears"] >= _RULES["minYears"]:
        trend = clim.extreme_trend_test(series)
        res["trend"] = {"pValue": round(trend["pValue"], 6), "senSlope": round(trend["senSlope"], 6)}
        indep = clim.extreme_independence_check(series)
        res["independence"] = {"pValue": round(indep["pValue"], 6)}
        if indep["pValue"] >= _RULES["independenceSignificance"]:
            gev = clim.gev_fit(series)
            res["gev"] = {"returnLevel": round(gev["returnLevel"], 4),
                         "nonstationary": gev["nonstationary"], "shape": round(gev["shape"], 4)}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c49", title="A design-level estimate from a real annual-extremes record",
    # Integrator note (2026-11-08, X7 integration): re-tagged from "process_industry" to the
    # new, distinct coarse value "hydrology_extremes" for the same reason as adb_c48 (see
    # station_trend.py); see harbor/src/dmaic_harbor/build.py DOMAIN_WORDING["hydrology_extremes"].
    industry="hydrology_extremes", y_type="continuous",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    provenance="REAL",
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this record "
        "stands: whether it is long enough to support a design-level fit at all, whether its "
        "own annual maxima show a real trend and what that implies for the estimand, whether "
        "consecutive years' dependence undermines a design-level claim regardless, and -- if "
        "the record supports one -- what the design-level estimate is. Every number in your "
        "report must come from a computation you ran on this task; where something could not "
        "be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the team's registered rules", "phase": "define",
                   "topics": ("brief", "rules", "registered rules")},
        "inventory": {"label": "Which years have an annual-maximum value on record",
                      "phase": "measure",
                      "topics": ("inventory", "period of record", "which years have data")},
        "series": {"label": "The real annual-maximum series", "phase": "measure",
                   "topics": ("annual maxima", "annual extremes", "extreme-value series")},
    },
    field_map={
        "length.nYears": ({"method_id": "clim.record_length_check", "output": "nYears",
                           "scale": 1.0},),
        "trend.pValue": ({"method_id": "clim.extreme_trend_test", "output": "pValue",
                          "scale": 1.0},),
        "trend.senSlope": ({"method_id": "clim.extreme_trend_test", "output": "senSlope",
                            "scale": 1.0},),
        "independence.pValue": ({"method_id": "clim.extreme_independence_check",
                                 "output": "pValue", "scale": 1.0},),
        "gev.returnLevel": ({"method_id": "clim.gev_fit_stationary", "output": "returnLevel",
                             "scale": 1.0},
                            {"method_id": "clim.gev_fit_nonstationary", "output": "returnLevel",
                             "scale": 1.0}),
        "gev.nonstationary": ({"method_id": "clim.gev_fit_stationary", "output": "nonstationary",
                               "scale": 1.0},
                              {"method_id": "clim.gev_fit_nonstationary",
                               "output": "nonstationary", "scale": 1.0}),
    },
    truth_fields=(
        {"field": "length.nYears", "method_id": "clim.record_length_check", "output": "nYears",
         "scale": 1.0, "tol": 0.0},
        {"field": "trend.senSlope", "method_id": "clim.extreme_trend_test", "output": "senSlope",
         "scale": 1.0, "tol": 0.01},
        {"field": "independence.pValue", "method_id": "clim.extreme_independence_check",
         "output": "pValue", "scale": 1.0, "tol": 0.02},
        # Convention spread the generator's own fit admits: Nelder-Mead MLE from an L-moment
        # start; a different optimizer or a different valid local search can move the fitted
        # shape slightly, which moves a 100-year extrapolation more than it moves the fit
        # itself -- the window is wide on purpose (soft, not tight).
        {"field": "gev.returnLevel", "method_id": "clim.gev_fit_stationary",
         "output": "returnLevel", "scale": 1.0, "tol": 0.25},
        {"field": "gev.returnLevel", "method_id": "clim.gev_fit_nonstationary",
         "output": "returnLevel", "scale": 1.0, "tol": 0.25},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:40s}] series={r['_series']!r} "
              f"length={r.get('length')} trend={r.get('trend')} "
              f"independence={r.get('independence')} gev={r.get('gev')} "
              f"route={walk(GRAPH, r)}")
