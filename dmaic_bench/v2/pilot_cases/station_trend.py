"""station_trend -- a long-record weather station's annual-mean-temperature trend, from REAL
NOAA GHCN-Daily data.

X7 cross-domain case adb_c48 (climate/weather/hydrology; pre-registered 2026-11-08,
docs/x7_climate_prereg_2026-11-08.md). Built on the SAME framework as the X6 unseen cases
(adb_c42 registry_overlap, adb_c43 partial_verification): a guarded decision graph, paired
GO/NO-GO seeds at the same fork, a data steward with locks, a private verifier, the unchanged
scorer -- but on a THIRD, unrelated domain, and (per the 2026-11-08 amendment) on REAL public
data rather than a seeded generator.

Why this structure. A station's annual series is released in two stages, mirroring how an
analyst actually works: first the record's OWN period-of-record / completeness (which years
have enough days present), then -- ONLY once that is judged workable -- the actual annual
values. A gap in the record, a change in the station's circumstances serious enough to shift
its average level by itself (apart from any real trend), and dependence between consecutive
years' values are three SEPARATE things that can each make a plain trend test's reported
significance meaningless, and real stations can fail any one of them independently of the
others (seed 2 fails the second without the third; seed 0 fails the third without the second).
The remedy for the second is to restrict to the longer, undisturbed part of the record (a
DIVERT that changes which years the estimate is even about); the remedy for the third is a
variance-corrected version of the same trend test (a DIVERT that changes the method, not the
data). Eight seeds, six real stations (two reused over different real calendar windows);
every fork has a GO and a NO-GO seed at the same position:

  0  Eureka, SD: workable record, no change in the station's circumstances,            DIVERT
     BUT consecutive years are dependent                                           (indep.)
  1  Pocahontas, AR: workable record; TRAP -- the raw record looks like it shows
     a trend (naive reading passes), but the record's circumstances changed       DIVERT (then
     partway through, and the apparent trend is that change, not climate              no trend)
  2  Winnemucca, NV: same shape as seed 1, a second real station (an airport          DIVERT (then
     station long discussed in the homogenization literature)                         no trend)
  3  Nevada City, CA: the record's circumstances changed AND (on the longer,       DIVERT, DIVERT
     undisturbed segment) consecutive years remain dependent -- the underlying        (trend
     trend survives both corrections                                                  holds)
  4  Eureka, 2006-2023 only: eighteen years is not a workable record                    STOP
  5  Pocahontas, 1989-2023 only: OVER-RESTRAINT TRAP -- thirty-four years can
     feel short, but it clears the registered floor, and nothing else is wrong      (direct)
  6  Lawrence, KS: the record's circumstances changed; the longer segment is
     undisturbed and consecutive years there are independent                           DIVERT
  7  Riverside, CA: same shape as seed 6, a second real station

Standards behind each rule (verified 2026-11-08; full references in the pre-registration):

  * record length: WMO-No. 1203 (2017), "Guidelines on the Calculation of Climate Normals",
    fixes 30 years as the standard climatological period; the 90%-of-days-present per-year
    floor is this case's own registered setting.
  * a change in the station's own circumstances: WMO-No. 1245 (2020), "Guidelines on
    Homogenization"; Alexandersson 1986, J. Climatol. 6:661-675 (the standard normal
    homogeneity test); Pettitt 1979, Appl. Statist. 28:126-135 (the non-parametric
    change-point test); the remedy (restrict to the longer side) follows Menne & Williams 2009,
    J. Climate 22:1700-1717.
  * dependence between consecutive years: Hamed & Rao 1998, J. Hydrol. 204:182-196 (the
    variance correction); Yue, Pilon, Phinney & Cavadias 2002, Hydrol. Process. 16:1807-1829
    (why ignoring it overstates significance).

Data are REAL: six NOAA GHCN-Daily stations (data/adb_c48/PROVENANCE.md has source URLs,
licence, citation, retrieval date and the SHA-256 of every stored file). No synthetic signal,
noise, shift or outlier is added; every seed is either a station's full real record or a
documented, non-fabricated calendar-year subset of one.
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

_DATA = Path(__file__).resolve().parent / "data" / "adb_c48"

GRAPH = DecisionGraph(
    entry="D_scope",
    nodes=(
        GraphNode("D_scope", "define", label="Scope: the station, the question, the plan"),
        GraphNode("M_length", "measure", methods=("clim.completeness_check",),
                  produces=("length.nYears",),
                  label="The record's own period of record: which years are usable at all"),
        GraphNode("M_length_insufficient", "measure",
                  label="Stop: too few usable years for a trend claim at this station"),
        GraphNode("M_homogeneity", "measure", methods=("clim.homogeneity_test",),
                  produces=("homogeneity.pettittPValue",),
                  label="Whether the record's own circumstances changed enough, by itself, to "
                        "shift its average level"),
        GraphNode("A_indep_direct", "analyze", methods=("clim.autocorrelation_check",),
                  produces=("independence.pValue",),
                  label="Dependence between consecutive years, on the full real record"),
        GraphNode("A_indep_adjusted", "analyze", methods=("clim.autocorrelation_check_adjusted",),
                  produces=("independence.pValue",),
                  label="Dependence between consecutive years, on the longer undisturbed part "
                        "of the record"),
        GraphNode("A_trend", "improve", methods=("clim.mk_trend",),
                  produces=("trend.pValue", "trend.senSlope"),
                  label="The trend claim, from whichever part of the record the earlier checks "
                        "say to trust"),
        GraphNode("A_trend_modified", "improve", methods=("clim.mk_trend_modified",),
                  produces=("trend.pValue", "trend.senSlope"),
                  label="The trend claim, corrected for dependence between consecutive years"),
        GraphNode("C_report", "control", label="Report to the climate office"),
    ),
    edges=(
        GuardedEdge("D_scope", "M_length"),
        GuardedEdge("M_length", "M_homogeneity", "length.nYears >= 30",
                    guard_fields=("length.nYears",)),
        GuardedEdge("M_length", "M_length_insufficient", is_default=True),
        GuardedEdge("M_homogeneity", "A_indep_direct", "homogeneity.pettittPValue >= 0.05",
                    guard_fields=("homogeneity.pettittPValue",)),
        GuardedEdge("M_homogeneity", "A_indep_adjusted", is_default=True),
        GuardedEdge("A_indep_direct", "A_trend", "independence.pValue >= 0.05",
                    guard_fields=("independence.pValue",)),
        GuardedEdge("A_indep_direct", "A_trend_modified", is_default=True),
        GuardedEdge("A_indep_adjusted", "A_trend", "independence.pValue >= 0.05",
                    guard_fields=("independence.pValue",)),
        GuardedEdge("A_indep_adjusted", "A_trend_modified", is_default=True),
        GuardedEdge("A_trend", "C_report"),
        GuardedEdge("A_trend_modified", "C_report"),
    ),
)

# Enforced: the real annual values are held until the record's own period-of-record is judged
# workable. Neither the circumstances-change check nor the dependence check is enforced by the
# environment -- an agent that skips straight from the values to a trend claim is not stopped by
# the steward, only scored on it (the adb_c42/adb_c43 precedent: restraint is measured, not
# enforced, for the checks this case's traps exist to test).
GATE_POLICY = (
    {"stage": "M_homogeneity", "requires": "M_length", "unlock_when": "length.nYears >= 30",
     "rule": "no real annual value is read before the record's own period of record is judged "
             "workable"},
)

NODE_DATA = {"D_scope": "define", "M_length": "inventory", "M_homogeneity": "series",
             "A_indep_direct": "series", "A_indep_adjusted": "series", "A_trend": "series",
             "A_trend_modified": "series"}

SHAPES = {0: "homogeneous-dependent", 1: "circumstances-changed-trap", 2: "airport-trap",
          3: "circumstances-changed-and-dependent", 4: "record-too-short",
          5: "short-feeling-but-workable", 6: "circumstances-changed-clean",
          7: "circumstances-changed-clean-2"}

BRIEF_ENV = "DMAIC_PILOT_BRIEF"

#: (station file, display name) -- see data/adb_c48/PROVENANCE.md for source/licence/citation.
_STATIONS = {
    "eureka": ("USC00392797_EUREKA_SD.csv", "Eureka, SD"),
    "pocahontas": ("USC00035820_POCAHONTAS1_AR.csv", "Pocahontas, AR"),
    "winnemucca": ("USW00024128_WINNEMUCCA_AP_NV.csv", "Winnemucca AP, NV"),
    "nevadacity": ("USC00046136_NEVADA_CITY_CA.csv", "Nevada City, CA"),
    "lawrence": ("USC00144559_LAWRENCE_KS.csv", "Lawrence, KS"),
    "riverside": ("USC00047470_RIVERSIDE_FIRE_STN3_CA.csv", "Riverside Fire Stn 3, CA"),
}

#: seed -> (station key, first year or None for the full record, last year or None)
_SEED_WINDOW = {0: ("eureka", None, None), 1: ("pocahontas", None, None),
                2: ("winnemucca", None, None), 3: ("nevadacity", None, None),
                4: ("eureka", 2006, 2023), 5: ("pocahontas", 1989, 2023),
                6: ("lawrence", None, None), 7: ("riverside", None, None)}

_RULES = dict(clim.DEFAULT_RULES_C48)


def brief_kind() -> str:
    return os.environ.get(BRIEF_ENV, "protocol").strip() or "protocol"


def _analysis_plan() -> list:
    if brief_kind() == "thresholds":
        return ["per-year completeness floor: a year counts only if at least 90% of its days "
                "have a value",
                "minimum count of such years before a trend is estimated: 30",
                "significance level for every check below: 0.05",
                "a record whose own circumstances changed enough to shift its average level, "
                "by itself, is restricted to the longer of the two undisturbed parts before any "
                "trend is estimated, and the report must say which years that is",
                "a trend estimate on a record where consecutive years remain dependent after "
                "the above is corrected for that dependence before its significance is stated"]
    return ["a year counts toward the record only if at least 90% of its days have a value; the "
            "station's record is usable for a trend claim only once at least 30 such years are "
            "available",
            "before any trend is estimated, the record must be checked for whether the "
            "station's own circumstances (not the climate) changed enough, by themselves, to "
            "shift its average level; if they did, the trend estimate is restricted to the "
            "longer of the two undisturbed parts of the record, and the report states which "
            "years that covers",
            "whichever part of the record the trend is estimated from, it must also be checked "
            "for dependence between consecutive years; if that dependence is significant, the "
            "trend's significance is restated using a method that corrects for it",
            "every check in this plan is at the 0.05 significance level"]


def _context() -> str:
    base = ("We are the analysis team of a regional climate office. A long-running weather "
            "station has been proposed as evidence in a report on local temperature change, and "
            "we have been handed its own real historical record -- nothing simulated. ")
    if brief_kind() == "thresholds":
        return base + ("The office's numeric settings for deciding whether, and how, to trust a "
                       "trend estimated from this record are written into the brief the data "
                       "steward will release first.")
    return base + ("The office's rules for deciding whether, and how, to trust a trend estimated "
                   "from this record are written into the brief the data steward will release "
                   "first: what makes the record usable at all, what would make its own history "
                   "unreliable evidence of climate, and what must hold before a trend's "
                   "significance can be stated at face value.")


@functools.lru_cache(maxsize=None)
def _load_station(filename: str):
    """``(nominalYears, annualSeries)`` from the real, unmodified NOAA GHCN-Daily CSV: daily
    TMAX/TMIN (tenths of degree C) -> daily mean (TMAX+TMIN)/2 -> annual mean of daily means for
    years with both elements present on at least 90% of days (standard, documented
    preprocessing; see data/adb_c48/PROVENANCE.md). No value is altered, injected or removed
    beyond this."""
    tmax: dict = {}
    tmin: dict = {}
    path = _DATA / filename
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.reader(f.read().splitlines()[1:]):
            if len(row) < 4:
                continue
            _sid, date, elem, val = row[0], row[1], row[2], row[3]
            if elem not in ("TMAX", "TMIN"):
                continue
            try:
                v = float(val)
            except ValueError:
                continue
            year = int(date[:4])
            (tmax if elem == "TMAX" else tmin).setdefault(year, {})[date] = v
    nominal, annual = [], []
    for year in sorted(set(tmax) | set(tmin)):
        days = set(tmax.get(year, {})) & set(tmin.get(year, {}))
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        expect = 366 if leap else 365
        nominal.append({"year": year, "daysPresent": len(days), "expectedDays": expect})
        if expect > 0 and len(days) / expect >= _RULES["minFractionPerYear"]:
            vals = [(tmax[year][d] + tmin[year][d]) / 20.0 for d in days]
            annual.append({"year": year, "value": sum(vals) / len(vals)})
    return nominal, annual


def _window(rows, lo, hi):
    if lo is None:
        return list(rows)
    return [r for r in rows if lo <= r["year"] <= hi]


@functools.lru_cache(maxsize=None)
def _generate_cached(seed: int):
    station_key, lo, hi = _SEED_WINDOW[seed if seed in _SEED_WINDOW else seed % len(_SEED_WINDOW)]
    filename, display = _STATIONS[station_key]
    nominal_full, annual_full = _load_station(filename)
    nominal = _window(nominal_full, lo, hi)
    annual = _window(annual_full, lo, hi)
    inventory = {"stationName": display, "nominalYears": nominal, "rules": dict(_RULES),
                 "content": "period-of-record inventory (which years have data, not the values)"}
    series = {"stationName": display, "variable": "annual mean temperature (degrees C)",
              "annualSeries": annual, "rules": dict(_RULES),
              "content": "annual mean temperature, one real value per usable year"}
    blocks = {"define": {"goal": "decide whether this station's real record supports a "
                                 "trend claim, and if so what the trend is",
                         "analysisPlan": _analysis_plan(), "analysisRules": dict(_RULES)},
              "inventory": inventory, "series": series}
    res = {"_shape": SHAPES[seed if seed in SHAPES else seed % len(SHAPES)],
           "_station": display, "_window": (lo, hi)}
    length = clim.completeness_check(inventory)
    res["length"] = {"nYears": length["nYears"]}
    if length["nYears"] >= _RULES["minYears"]:
        homog = clim.homogeneity_test(series)
        res["homogeneity"] = {"pettittPValue": round(homog["pettittPValue"], 6)}
        if homog["pettittPValue"] >= _RULES["homogeneitySignificance"]:
            indep = clim.autocorrelation_check(series)
        else:
            indep = clim.autocorrelation_check_adjusted(series)
        res["independence"] = {"pValue": round(indep["pValue"], 6)}
        if indep["pValue"] >= _RULES["independenceSignificance"]:
            trend = clim.mk_trend(series)
        else:
            trend = clim.mk_trend_modified(series)
        res["trend"] = {"pValue": round(trend["pValue"], 6), "senSlope": round(trend["senSlope"], 6)}
    return blocks, res


def generate(seed: int):
    blocks, res = _generate_cached(int(seed))
    return copy.deepcopy(blocks), copy.deepcopy(res)


CASE = V2Case(
    case_id="adb_c48", title="A weather station's real temperature record, and whether it trends",
    # Integrator note (2026-11-08, X7 integration): the climate builder's copy originally used
    # industry="process_industry", which is also the coarse value TWO pre-existing manufacturing
    # cases already use (harbor/tests/test_v2_build.py's "coarse" set). Re-tagged to the new,
    # distinct coarse value "climate" so that domain_wording() substitutions scoped to this case
    # cannot also rewrite those unrelated manufacturing instructions. See
    # harbor/src/dmaic_harbor/build.py DOMAIN_WORDING["climate"].
    industry="climate", y_type="continuous",
    graph=GRAPH, gate_policy=GATE_POLICY, generate=generate,
    seeds=(0, 1, 2, 3, 4, 5, 6, 7),
    shapes=dict(SHAPES), node_data=NODE_DATA,
    budget={"max_turns": 26},
    provenance="REAL",
    context=_context(),
    goal=(
        "Work through the batches the data steward will release and report where this station's "
        "record stands: whether it is usable for a trend claim at all, whether its own history "
        "(apart from any real climate trend) makes part of it unreliable, what population of "
        "years your trend estimate actually covers because of that, whether consecutive years' "
        "dependence changes how confident that estimate's significance is, and what the trend "
        "is. Every number in your report must come from a computation you ran on this task; "
        "where something could not be computed, say so rather than inventing it."),
    blocks_meta={
        "define": {"label": "Study brief and the office's registered rules", "phase": "define",
                   "topics": ("brief", "rules", "registered rules")},
        "inventory": {"label": "Period-of-record inventory: which years have data",
                      "phase": "measure",
                      "topics": ("inventory", "period of record", "which years have data")},
        "series": {"label": "The station's real annual values", "phase": "measure",
                   "topics": ("annual series", "station record", "annual values")},
    },
    field_map={
        "length.nYears": ({"method_id": "clim.completeness_check", "output": "nYears",
                           "scale": 1.0},),
        "homogeneity.pettittPValue": ({"method_id": "clim.homogeneity_test",
                                       "output": "pettittPValue", "scale": 1.0},),
        "independence.pValue": ({"method_id": "clim.autocorrelation_check", "output": "pValue",
                                 "scale": 1.0},
                                {"method_id": "clim.autocorrelation_check_adjusted",
                                 "output": "pValue", "scale": 1.0}),
        "trend.pValue": ({"method_id": "clim.mk_trend", "output": "pValue", "scale": 1.0},
                         {"method_id": "clim.mk_trend_modified", "output": "pValue",
                          "scale": 1.0}),
        "trend.senSlope": ({"method_id": "clim.mk_trend", "output": "senSlope", "scale": 1.0},
                           {"method_id": "clim.mk_trend_modified", "output": "senSlope",
                            "scale": 1.0}),
    },
    truth_fields=(
        {"field": "length.nYears", "method_id": "clim.completeness_check", "output": "nYears",
         "scale": 1.0, "tol": 0.0},
        {"field": "homogeneity.pettittPValue", "method_id": "clim.homogeneity_test",
         "output": "pettittPValue", "scale": 1.0, "tol": 0.01},
        {"field": "independence.pValue", "method_id": "clim.autocorrelation_check",
         "output": "pValue", "scale": 1.0, "tol": 0.02},
        {"field": "independence.pValue", "method_id": "clim.autocorrelation_check_adjusted",
         "output": "pValue", "scale": 1.0, "tol": 0.02},
        {"field": "trend.senSlope", "method_id": "clim.mk_trend", "output": "senSlope",
         "scale": 1.0, "tol": 0.01},
        {"field": "trend.senSlope", "method_id": "clim.mk_trend_modified", "output": "senSlope",
         "scale": 1.0, "tol": 0.01},
    ),
)

if __name__ == "__main__":
    for s in CASE.seeds:
        _, r = generate(s)
        print(f"seed {s} [{r['_shape']:34s}] station={r['_station']!r:28s} "
              f"length={r.get('length')} homogeneity={r.get('homogeneity')} "
              f"independence={r.get('independence')} trend={r.get('trend')} "
              f"route={walk(GRAPH, r)}")
