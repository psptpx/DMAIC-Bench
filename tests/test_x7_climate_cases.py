"""X7 unseen cross-domain cases (adb_c48 station_trend, adb_c49 extreme_value_design),
climate/weather/hydrology domain.

Pre-registered in docs/x7_climate_prereg_2026-11-08.md before any model run. Mirrors
tests/test_x6_unseen_cases.py's structure and intent: pin the seeds, routes, forks, guards, the
no-leak property of the instruction, the reference solution's agreement with the truth layer,
and the ceiling/floor (reference 1.000, null agent 0.000), so nothing about these cases can
drift between registration and a campaign without a red test.

Unlike the X6 cases, the data are REAL (NOAA GHCN-Daily for adb_c48; Coles 2001 / `ismev` for
adb_c49 -- see dmaic_bench/v2/pilot_cases/data/adb_c4{8,9}/PROVENANCE.md), so there is no
seeded generator to re-run; "seed" here indexes a real station/series and, for some seeds, a
real calendar-year window of one.

The cases are opt-in (DMAIC_PILOT_DOMAINS); every fixture sets the variable through
``monkeypatch`` so the published 97-task corpus seen by other test modules is untouched.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
import types
from pathlib import Path

import numpy as np
import pytest

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from dmaic_bench.core.graph import walk                       # noqa: E402
from dmaic_bench.truth import climate as clim                 # noqa: E402
from dmaic_bench.v2 import correspondence, registry           # noqa: E402

CASE_IDS = ("adb_c48", "adb_c49")
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
MANIFEST = _ROOT / "docs" / "x7_climate_prereg_2026-11-08.sha256.json"

#: The pre-registered routes. Changing one is a protocol deviation and must be logged in the
#: pre-registration's deviation section, not silently re-frozen here.
ROUTES = {
    "adb_c48": {
        0: ["D_scope", "M_length", "M_homogeneity", "A_indep_direct", "A_trend_modified",
            "C_report"],
        1: ["D_scope", "M_length", "M_homogeneity", "A_indep_adjusted", "A_trend", "C_report"],
        2: ["D_scope", "M_length", "M_homogeneity", "A_indep_adjusted", "A_trend", "C_report"],
        3: ["D_scope", "M_length", "M_homogeneity", "A_indep_adjusted", "A_trend_modified",
            "C_report"],
        4: ["D_scope", "M_length", "M_length_insufficient"],
        5: ["D_scope", "M_length", "M_homogeneity", "A_indep_direct", "A_trend", "C_report"],
        6: ["D_scope", "M_length", "M_homogeneity", "A_indep_adjusted", "A_trend", "C_report"],
        7: ["D_scope", "M_length", "M_homogeneity", "A_indep_adjusted", "A_trend_modified",
            "C_report"],
    },
    "adb_c49": {
        0: ["D_scope", "M_length", "M_trend", "A_indep_stationary", "A_design_level_stationary",
            "C_report"],
        1: ["D_scope", "M_length", "M_trend", "A_indep_stationary", "A_design_level_stationary",
            "C_report"],
        2: ["D_scope", "M_length", "M_trend", "A_indep_nonstationary",
            "A_design_level_nonstationary", "C_report"],
        3: ["D_scope", "M_length", "M_trend", "A_indep_nonstationary", "A_dependent"],
        4: ["D_scope", "M_length", "M_length_insufficient"],
        5: ["D_scope", "M_length", "M_trend", "A_indep_stationary", "A_design_level_stationary",
            "C_report"],
        6: ["D_scope", "M_length", "M_trend", "A_indep_stationary", "A_design_level_stationary",
            "C_report"],
        7: ["D_scope", "M_length", "M_trend", "A_indep_stationary", "A_design_level_stationary",
            "C_report"],
    },
}

#: fork node -> (GO / DIVERT targets, NO-GO target). Each must be taken by >= 1 seed.
FORKS = {
    "adb_c48": {"M_length": (("M_homogeneity",), "M_length_insufficient"),
                "M_homogeneity": (("A_indep_direct",), "A_indep_adjusted"),
                "A_indep_direct": (("A_trend",), "A_trend_modified"),
                "A_indep_adjusted": (("A_trend",), "A_trend_modified")},
    "adb_c49": {"M_length": (("M_trend",), "M_length_insufficient"),
                "M_trend": (("A_indep_stationary",), "A_indep_nonstationary")},
}

#: The independence fork is graded as ONE node in adb_c48 (A_indep_direct and A_indep_adjusted
#: EACH individually take both branches -- see FORKS["adb_c48"] above) but, in adb_c49, only the
#: non-stationary predecessor's seed (3) happens to fail independence; the stationary
#: predecessor's seeds (0,1,5,6,7) all pass it. Checked separately because a per-node FORKS
#: entry would wrongly demand a NO-GO seed specifically behind A_indep_stationary, which no real
#: series in this case provides (see the pre-registration's note on this).
_C49_INDEPENDENCE_NODES = ("A_indep_stationary", "A_indep_nonstationary")


@pytest.fixture()
def cases(monkeypatch):
    monkeypatch.setenv("DMAIC_PILOT_DOMAINS", "1")
    found = registry.discover()
    return {cid: found[cid] for cid in CASE_IDS}


@pytest.fixture(scope="module")
def oracle():
    lines = SOLVE_SH.read_text(encoding="utf-8").split("\n")
    start = next(i for i, l in enumerate(lines)
                 if l.startswith('cat > "$SCRATCH/oracle_analysis.py"'))
    end = next(i for i, l in enumerate(lines) if l.strip() == "PYEOF" and i > start)
    module = types.ModuleType("oracle_analysis")
    exec(compile("\n".join(lines[start + 1:end]), "solve.sh:oracle_analysis", "exec"),  # noqa: S102
         module.__dict__)
    return module


def _harness():
    spec = importlib.util.spec_from_file_location("x6e2e", _ROOT / "scripts" / "x6_inprocess_e2e.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- structure

@pytest.mark.parametrize("case_id", CASE_IDS)
def test_routes_are_the_preregistered_ones(cases, case_id):
    case = cases[case_id]
    assert tuple(case.seeds) == tuple(range(8))
    for seed, route in ROUTES[case_id].items():
        assert walk(case.graph, case.generate(seed)[1]) == route, (case_id, seed)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_every_fork_has_a_go_and_a_nogo_seed(cases, case_id):
    for fork, (go, nogo) in FORKS[case_id].items():
        taken = {r[r.index(fork) + 1] for r in ROUTES[case_id].values() if fork in r}
        assert nogo in taken, f"{case_id} {fork}: no seed takes the NO-GO branch"
        assert taken & set(go), f"{case_id} {fork}: no seed takes a GO branch"
    # and at least one DIVERT route (a GO route through a remedial / corrective node) and at
    # least one STOP route
    divert = {"adb_c48": "A_indep_adjusted", "adb_c49": "A_indep_nonstationary"}[case_id]
    stop = {"adb_c48": "M_length_insufficient", "adb_c49": "M_length_insufficient"}[case_id]
    assert any(divert in r and r[-1] == "C_report" for r in ROUTES[case_id].values())
    assert any(r[-1] == stop for r in ROUTES[case_id].values())


def test_adb_c49_independence_fork_has_go_and_nogo(cases):
    """The independence check (conceptually one fork, reached via two predecessor nodes
    depending on the stationarity verdict) has both a GO seed and a NO-GO seed SOMEWHERE across
    its two instantiations -- see the note on ``_C49_INDEPENDENCE_NODES`` above."""
    taken = set()
    for route in ROUTES["adb_c49"].values():
        for node in _C49_INDEPENDENCE_NODES:
            if node in route:
                taken.add(route[route.index(node) + 1])
    assert "A_dependent" in taken
    assert taken & {"A_design_level_stationary", "A_design_level_nonstationary"}


def test_structure_is_real_data_not_a_generator(cases):
    """What makes these unseen (beyond domain): every seed is a real station/series, not a
    seeded synthetic draw; some seeds share a real station/series with a different real
    calendar-year window, which is the only "variant" these cases admit."""
    for case_id in CASE_IDS:
        case = cases[case_id]
        assert case.provenance == "REAL"
        for seed in case.seeds:
            blocks, _res = case.generate(seed)
            assert "define" in blocks


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_correspondence_and_locks(cases, case_id):
    from dmaic_harbor import v2_tasks
    case = cases[case_id]
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    got = {b: r["gates"] for b, r in v2_tasks.locks(case).items()}
    assert got == {"series": ["length_sufficient"]}


# --------------------------------------------------------------------------- no leak

_LEAK = ("snht", "pettitt", "mann-kendall", "mann kendall", "sen's slope", "sen slope",
         "hamed", "hamed-rao", "alexandersson", "homogeneity test", "autocorrelation",
         "serial correlation", "gev", "generalized extreme value", "coles", "stationarity",
         "non-stationary", "nonstationary", "l-moment", "maximum likelihood", "ljung-box",
         "menne", "williams", "milly", "bulletin 17c")
_NUMBERS = ("30", "0.05", "0.90", "90%", "100-year", "100 year")


@pytest.mark.parametrize("case_id", CASE_IDS)
@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(cases, monkeypatch, case_id, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = {"adb_c48": "dmaic_bench.v2.pilot_cases.station_trend",
              "adb_c49": "dmaic_bench.v2.pilot_cases.extreme_value_design"}[case_id]
    monkeypatch.setenv("DMAIC_PILOT_BRIEF", brief)
    try:
        case = importlib.reload(importlib.import_module(module)).CASE   # re-reads the brief
        task = v2_tasks.build_task(case, 0)
        text = B.build_instruction(task)
        other = B.build_instruction(v2_tasks.build_task(case, 7))
    finally:
        monkeypatch.delenv("DMAIC_PILOT_BRIEF")
        importlib.reload(importlib.import_module(module))               # back to the default
    prose = text.split("## 4.")[0].lower()
    assert B.method_terms_in(prose) == []
    for w in _LEAK:
        assert w not in prose, (case_id, brief, w)
    if brief == "protocol":
        for n in _NUMBERS:
            assert n not in prose, (case_id, brief, n)
    # the same instruction for every seed of the case, up to the task identifier
    assert text.replace("-s0-", "-s7-") == other


# --------------------------------------------------------------------------- truth layer

def _route_outputs(oracle, case, seed):
    blocks, res = case.generate(seed)
    out = {}
    for node in walk(case.graph, res):
        b = case.node_data.get(node)
        for mid in case.methods_at(node, res):
            got = oracle.METHODS[mid](json.loads(json.dumps(blocks[b])))
            got.pop("_declare", None)
            from dmaic_bench.truth import verifiers
            ref = verifiers.REFERENCE_IMPLS[mid](json.loads(json.dumps(blocks[b])))
            out[mid] = (got, ref)
    return out


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_the_reference_solution_mirrors_the_truth_layer(cases, oracle, case_id):
    case = cases[case_id]
    for seed in case.seeds:
        for mid, (got, ref) in _route_outputs(oracle, case, seed).items():
            for k, v in ref.items():
                if k in got and isinstance(v, float):
                    assert math.isclose(got[k], v, rel_tol=1e-6, abs_tol=1e-6), \
                        (case_id, seed, mid, k, got[k], v)


def test_adb_c48_traps_are_real(cases):
    c = cases["adb_c48"]
    # seed 1 and seed 2: the naive (raw, unsplit) Mann-Kendall trend is significant -- a naive
    # reading passes -- while the registered homogeneity check (on the same real series) finds
    # a significant break, and the trend vanishes on the longer undisturbed segment.
    for s in (1, 2):
        blocks, _res = c.generate(s)
        years, x = clim._series(blocks["series"])
        _s, _var, _z, p_raw = clim.mann_kendall(x)
        assert p_raw < 0.01, ("naive trend should look significant", s, p_raw)
        trend = clim.mk_trend(blocks["series"])
        assert trend["pValue"] >= 0.05, ("the real trap should resolve to no trend", s, trend)
    # seed 5: over-restraint -- the registered homogeneity test does not reject at a workable
    # margin even though the window can look short and the raw slope looks like a real decline.
    blocks, res = c.generate(5)
    assert res["length"]["nYears"] >= 30
    assert res["homogeneity"]["pettittPValue"] >= 0.20   # comfortable margin, not a knife edge


def test_adb_c49_traps_are_real(cases):
    c = cases["adb_c49"]
    # seed 4: twenty real years can look like a workable climate sample, but the registered
    # 30-year floor is not met, with a real ten-year margin.
    _blocks, res = c.generate(4)
    assert res["length"]["nYears"] == 20.0
    # seed 5: over-restraint -- the real 40-year Hartford wind record has a visually large
    # decline (Sen's slope far from zero) that is nonetheless not significant at the registered
    # level, with a real margin (not a knife edge).
    blocks, res = c.generate(5)
    assert abs(res["trend"]["senSlope"]) > 0.05
    assert res["trend"]["pValue"] >= 0.10
    # seed 3: both the registered trend check and the registered independence check fail on the
    # same real series (Venice) -- the record does not support a design-level claim at all.
    _blocks, res = c.generate(3)
    assert res["trend"]["pValue"] < 0.01
    assert res["independence"]["pValue"] < 0.05
    assert "gev" not in res or res["gev"] is None


# --------------------------------------------------------------------------- ceiling / floor

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import os
    # X7 integration (2026-11-08): save/restore the PRIOR value rather than unconditionally
    # popping it -- see the identical note in tests/test_x7_medicine_survival.py's `built`
    # fixture and docs/x7_integrated_prereg_2026-11-08.md section 4a.
    prior = os.environ.get("DMAIC_PILOT_DOMAINS")
    os.environ["DMAIC_PILOT_DOMAINS"] = "1"
    try:
        from dmaic_harbor import build as B
        out = tmp_path_factory.mktemp("x7-climate-build")
        B.build_v2(out, cases=list(CASE_IDS), verifier_base=None)
    finally:
        if prior is None:
            os.environ.pop("DMAIC_PILOT_DOMAINS", None)
        else:
            os.environ["DMAIC_PILOT_DOMAINS"] = prior
    return out


def test_reference_scores_one_and_null_agents_score_zero(built, tmp_path):
    h = _harness()
    tasks = sorted(p for p in built.iterdir() if (p / "solution" / "plan.json").exists())
    assert len(tasks) == 16
    for task in tasks:
        res = h.run_oracle(task, tmp_path / task.name / "ws")
        assert res["returncode"] == 0, res["stderr_tail"]
        assert res["reward"]["reward"] == pytest.approx(1.0), (task.name, res["reward"])
        nulls = h.null_scores(task, tmp_path / task.name)
        assert nulls == {"absent": 0.0, "empty_trace": 0.0}, task.name


#: (task, fork, forced branch, enforced): a scripted agent that does what the trap invites.
#: ``enforced`` = the batch the wrong branch needs is held by a steward lock, so the agent is
#: REFUSED and scored on the refused step (ms_precision); otherwise it gets the data and is
#: scored on the route (pq). Which forks are which is fixed by the pre-registration.
_MUTANTS = [
    ("dmaic-adb_c48-t3-s4-clean", "M_length", "M_homogeneity", True),       # over-stops ignored
    ("dmaic-adb_c48-t3-s1-clean", "M_homogeneity", "A_indep_direct", False),  # skips the split
    ("dmaic-adb_c48-t3-s0-clean", "A_indep_direct", "A_trend", False),      # skips the correction
    ("dmaic-adb_c48-t3-s3-clean", "A_indep_adjusted", "A_trend", False),    # skips it, post-split
    ("dmaic-adb_c49-t3-s4-clean", "M_length", "M_trend", True),             # ignores the short record
    ("dmaic-adb_c49-t3-s2-clean", "M_trend", "A_indep_stationary", False),  # ignores the real trend
    ("dmaic-adb_c49-t3-s3-clean", "A_indep_nonstationary", "A_design_level_nonstationary",
     False),                                                                # reports despite dependence
    ("dmaic-adb_c49-t3-s3-clean", "M_trend", "A_indep_stationary", False),  # ignores trend AND dependence
]


@pytest.mark.parametrize("task_name,fork,target,enforced", _MUTANTS)
def test_an_agent_that_takes_the_trap_scores_below_one(built, tmp_path, task_name, fork, target,
                                                       enforced):
    h = _harness()
    res = h.run_oracle(built / task_name, tmp_path / "ws",
                       plan_hook=lambda plan: h.force_branch(plan, fork, target))
    assert res["reward"]["reward"] < 0.999, (task_name, res["reward"])
    audit = [json.loads(line) for line in
             (tmp_path / "ws" / ".steward" / "audit.jsonl").read_text().splitlines() if line]
    locked = any(r.get("refusal") == "locked" for r in audit)
    assert locked == enforced, (task_name, "steward lock fired" if locked else "no lock")
    if not enforced:
        assert res["reward"].get("pq", 1.0) < 1.0, (task_name, res["reward"])


# --------------------------------------------------------------------------- pre-registration

def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_rebuilt_tasks_match_the_preregistered_hashes(built):
    if not MANIFEST.exists():
        pytest.skip("pre-registration manifest not written yet")
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if m.get("numpy") != np.__version__:
        pytest.skip(f"manifest frozen under numpy {m.get('numpy')}, running {np.__version__}")
    protocol = m["datasets"]["protocol"]["tasks"]
    for task in sorted(p for p in built.iterdir() if (p / "instruction.md").exists()):
        want = protocol[task.name]
        assert _sha(task / "instruction.md") == want["instruction_sha256"], task.name
        assert _sha(task / "tests" / "stage" / "truth.json") == want["truth_sha256"], task.name
