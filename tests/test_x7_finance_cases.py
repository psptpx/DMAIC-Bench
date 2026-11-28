"""X7 finance / econometrics cross-domain cases (adb_c50 cointegration, adb_c51 Value-at-Risk
backtesting, adb_c52 weak-instrument IV).

Pre-registered in docs/x7_finance_prereg_2026-11-08.md before any model run. Mirrors
tests/test_x6_unseen_cases.py's structure exactly: these tests pin what the pre-registration
fixes -- real-data variants, routes, forks, guards, the no-leak property of the instruction, the
reference solution's agreement with the truth layer, and the ceiling/floor (reference 1.000,
null agent 0.000) -- so that nothing about the cases can drift between registration and any
later campaign without a red test.

The cases are opt-in (DMAIC_PILOT_DOMAINS); every fixture sets the variable through
``monkeypatch`` so the published corpus seen by other test modules is untouched.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pytest

warnings.filterwarnings("ignore", category=FutureWarning)

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from dmaic_bench.core.graph import walk                       # noqa: E402
from dmaic_bench.truth import finance as fin                  # noqa: E402
from dmaic_bench.v2 import correspondence, registry           # noqa: E402

CASE_IDS = ("adb_c50", "adb_c51", "adb_c52")
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
MANIFEST = _ROOT / "docs" / "x7_finance_prereg_2026-11-08.sha256.json"

#: The pre-registered routes. Changing one is a protocol deviation and must be logged in the
#: pre-registration's deviation section, not silently re-frozen here.
ROUTES = {
    "adb_c50": {
        0: ["D_scope", "M_unitroot", "A_level_regression", "C_report"],
        1: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "M_confirm", "A_ecm",
            "C_report"],
        2: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "M_confirm", "A_ecm",
            "C_report"],
        3: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "M_confirm",
            "A_cointegration_fragile", "C_report"],
        4: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "A_spurious_stop",
            "C_report"],
        5: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "A_spurious_stop",
            "C_report"],
        6: ["D_scope", "M_unitroot", "M_window", "A_window_too_short", "C_report"],
        7: ["D_scope", "M_unitroot", "M_window", "M_cointegration", "M_confirm",
            "A_cointegration_fragile", "C_report"],
    },
    "adb_c51": {
        0: ["D_scope", "M_window", "A_window_too_short", "C_report"],
        1: ["D_scope", "M_window", "M_coverage", "M_independence", "A_certified", "C_report"],
        2: ["D_scope", "M_window", "M_coverage", "M_independence", "A_certified", "C_report"],
        3: ["D_scope", "M_window", "M_coverage", "M_independence", "A_clustering_flag",
            "C_report"],
        4: ["D_scope", "M_window", "M_coverage", "A_yellow_remediate", "C_report"],
        5: ["D_scope", "M_window", "M_coverage", "A_yellow_remediate", "C_report"],
        6: ["D_scope", "M_window", "M_coverage", "A_red_stop", "C_report"],
        7: ["D_scope", "M_window", "M_coverage", "A_yellow_remediate", "C_report"],
    },
    "adb_c52": {
        0: ["D_scope", "M_relevance", "M_overid", "A_2sls_report", "C_report"],
        1: ["D_scope", "M_relevance", "M_overid", "A_2sls_report_exact", "C_report"],
        2: ["D_scope", "M_relevance", "M_overid", "A_instrument_invalid_stop", "C_report"],
        3: ["D_scope", "M_relevance", "M_overid", "A_instrument_invalid_stop", "C_report"],
        4: ["D_scope", "M_relevance", "M_severity", "A_weak_iv_robust_report", "C_report"],
        5: ["D_scope", "M_relevance", "M_severity", "A_weak_iv_robust_report", "C_report"],
        6: ["D_scope", "M_relevance", "M_severity", "A_not_identified_stop", "C_report"],
        7: ["D_scope", "M_relevance", "M_severity", "A_not_identified_stop", "C_report"],
    },
}

#: fork node -> (GO / DIVERT targets, NO-GO target). Each must be taken by >= 1 seed.
FORKS = {
    "adb_c50": {"M_unitroot": (("A_level_regression",), "M_window"),
                "M_cointegration": (("M_confirm",), "A_spurious_stop"),
                "M_confirm": (("A_ecm",), "A_cointegration_fragile")},
    "adb_c51": {"M_window": (("M_coverage",), "A_window_too_short"),
                "M_coverage": (("M_independence", "A_yellow_remediate"), "A_red_stop"),
                "M_independence": (("A_certified",), "A_clustering_flag")},
    "adb_c52": {"M_relevance": (("M_overid",), "M_severity"),
                "M_overid": (("A_2sls_report_exact", "A_2sls_report"), "A_instrument_invalid_stop"),
                "M_severity": (("A_weak_iv_robust_report",), "A_not_identified_stop")},
}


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
    spec = importlib.util.spec_from_file_location("x7e2e", _ROOT / "scripts" / "x6_inprocess_e2e.py")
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
        assert taken & set(go), f"{case_id} {fork}: no seed takes a GO/DIVERT branch"
    # and at least one DIVERT route (a remedial analysis that changes the method or estimand)
    divert = {"adb_c50": "A_ecm", "adb_c51": "A_yellow_remediate", "adb_c52": "A_weak_iv_robust_report"}[case_id]
    assert any(divert in r and r[-1] == "C_report" for r in ROUTES[case_id].values())
    # and at least one STOP route
    stop = {"adb_c50": "A_spurious_stop", "adb_c51": "A_red_stop",
            "adb_c52": "A_instrument_invalid_stop"}[case_id]
    assert any(stop in r for r in ROUTES[case_id].values())


def test_adb_c50_is_not_the_pilot_shape(cases):
    """What makes this case unseen: the first fork is about EACH series' own stationarity, not
    a QC or design gate, and a non-cointegrated pair looks like the strongest finding (highest
    R^2, largest |t|) of any seed -- the opposite of a pilot shape where failing a prerequisite
    looks weak."""
    c = cases["adb_c50"]
    for seed in (4, 5):
        blocks, _res = c.generate(seed)
        lr = fin.level_regression(blocks["series"])
        assert lr["r2"] > 0.30 and abs(lr["slopePValue"]) < 1e-10
        assert lr["durbinWatson"] < 0.1   # Granger & Newbold's own spurious-regression signature


def test_adb_c51_zone_boundaries_reproduce_the_published_basel_table(cases):
    """BCBS 1996's own Table 1 (green 0-4, yellow 5-9, red >=10 of 250 at 99%) is derived here
    from the binomial distribution rather than hand-copied; this pins it to the published
    numbers."""
    c = cases["adb_c51"]
    _blocks, res = c.generate(1)
    assert res["coverage"]["greenUpperBound"] == 4.0
    assert res["coverage"]["yellowUpperBound"] == 9.0


def test_adb_c52_relevance_threshold_matches_staiger_stock(cases):
    c = cases["adb_c52"]
    for seed in (0, 1, 2, 3):
        _blocks, res = c.generate(seed)
        assert res["relevance"]["fStatistic"] >= 10.0
    for seed in (4, 5, 6, 7):
        _blocks, res = c.generate(seed)
        assert res["relevance"]["fStatistic"] < 10.0


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_correspondence_and_locks(cases, case_id):
    from dmaic_harbor import v2_tasks
    case = cases[case_id]
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    want = {"adb_c50": {"ecm_leadin": ["fin_cointegration_confirmed"]},
            "adb_c51": {"exceptions": ["fin_backtest_window_sufficient"]},
            "adb_c52": {"wage_outcome": []}}[case_id]
    got = {b: r["gates"] for b, r in v2_tasks.locks(case).items()}
    assert got == want


# --------------------------------------------------------------------------- real-data provenance

DATA_DIR = _ROOT / "dmaic_bench" / "data" / "finance"
#: source file -> SHA-256, frozen at retrieval (2026-11-08). A changed hash means the stored
#: file no longer matches what was retrieved and cited in the pre-registration.
DATA_SHA256 = {
    "DGS3MO.csv": "ada4828f1ee3a26ec537c960ae424c3e569e0383eb6b2c46db824046910814e0",
    "DGS2.csv": "11e56ccb09b79dc799ee3760ec408356ee5dabc9fdcba7bd7e026ebd24f2747c",
    "DGS10.csv": "b475ba7f607331389c112cdf0f3bfea981eaab609de34645b49dfd02e9797ea4",
    "DGS30.csv": "4f7811759ed200952e95944a7f15fd7a675fb9f9bfc0b564ab909dcbb896308c",
    "CPIAUCSL.csv": "8556b710094027fa4724641d48be620cc37c04abfa15a0c496378cf1146c1549",
    "DEXUSEU.csv": "3d95f828a707b568522fc90b3efb08a82169777536b3f9a131ad2df065f3a791",
    "DEXJPUS.csv": "60ba955456192c4a1cbf6a1f4dee25fb040b2120bdcea0050a4e55b04cf8e997",
    "DEXCAUS.csv": "57ba2ff918202283113d657fd1a3f96b3ae51f3d95e57543d14402778b0b6ebb",
    "card.csv": "6ce283e2600ece099688d4a4626e0813b5225639f87202b8a1ed33f29046d75c",
}


def test_the_stored_data_files_match_their_frozen_hashes():
    for name, want in DATA_SHA256.items():
        path = DATA_DIR / name
        assert path.exists(), f"missing real data file {name}"
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        assert got == want, f"{name}: stored file hash changed since retrieval ({got})"


# --------------------------------------------------------------------------- no leak

_LEAK = ("dickey", "fuller", "kpss", "engle", "granger", "cointegrat", "error-correction",
         "error correction", "spurious", "kupiec", "christoffersen", "traffic light",
         "proportion of failures", "unconditional coverage", "basel", "staiger", "stock-yogo",
         "anderson-rubin", "anderson rubin", "sargan", "overidentif", "exclusion restriction",
         "weak instrument", "two-stage least squares", "2sls")
_NUMBERS = ("0.05", "10.0", " 10 ", "0.30", "0.95", "0.9999", "120", "250", " 4 ", " 9 ")


@pytest.mark.parametrize("case_id", CASE_IDS)
@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(cases, monkeypatch, case_id, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = {"adb_c50": "dmaic_bench.v2.pilot_cases.cointegration_regression",
              "adb_c51": "dmaic_bench.v2.pilot_cases.var_backtesting",
              "adb_c52": "dmaic_bench.v2.pilot_cases.weak_iv_schooling"}[case_id]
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


def test_adb_c50_traps_are_real(cases):
    c = cases["adb_c50"]
    # seeds 4, 5: naive-passes trap -- the levels regression looks highly significant despite
    # neither series being stationary and the pair not being cointegrated (Granger & Newbold)
    for s in (4, 5):
        blocks, res = c.generate(s)
        lr = fin.level_regression(blocks["series"])
        assert lr["r2"] > 0.30 and lr["durbinWatson"] < 0.1
        assert res["coint"]["pValue"] >= 0.05        # genuinely not cointegrated
    # seed 2: over-restraint trap -- a naive, UNAUGMENTED Dickey-Fuller test on the EG residual
    # fails to reject a unit root; the correct, AIC-augmented test rejects it comfortably
    blocks, res = c.generate(2)
    y = np.asarray(blocks["series"]["y"]); x = np.asarray(blocks["series"]["x"])
    import statsmodels.api as sm
    from statsmodels.tsa.stattools import adfuller
    resid = np.asarray(sm.OLS(y, sm.add_constant(x)).fit().resid)
    naive = adfuller(resid, maxlag=0, regression="c", autolag=None)
    assert naive[1] > 0.10                           # naive reading: "not cointegrated, stop"
    assert res["coint"]["pValue"] < 0.01              # correct reading: cointegrated, continue


def test_adb_c51_traps_are_real(cases):
    c = cases["adb_c51"]
    # seed 3 (JPY, COVID): green by count (naive Kupiec-only reading passes comfortably) but
    # Christoffersen's independence test rejects -- the exceptions cluster
    _blocks, res = c.generate(3)
    assert res["coverage"]["exceedances"] <= res["coverage"]["greenUpperBound"]
    assert res["coverage"]["kupiecPValue"] > 0.30
    assert res["independence"]["christoffersenPValue"] < 0.05
    # seeds 4, 5: over-restraint trap -- Kupiec's own chi-square test rejects at 5% (a naive
    # binary reading says "stop"), but Basel's own exact-count table places the result in the
    # yellow (investigate), not red (reject outright), zone
    for s in (4, 5):
        _blocks, res = c.generate(s)
        assert res["coverage"]["kupiecPValue"] < 0.05
        assert res["coverage"]["greenUpperBound"] < res["coverage"]["exceedances"] \
            <= res["coverage"]["yellowUpperBound"]
    # seed 7: naive-passes trap, second mechanism -- the asymptotic p-value does not reject
    # (a naive significance-test reading says "no problem") but the exact count is still yellow
    _blocks, res = c.generate(7)
    assert res["coverage"]["kupiecPValue"] > 0.05
    assert res["coverage"]["greenUpperBound"] < res["coverage"]["exceedances"] \
        <= res["coverage"]["yellowUpperBound"]


def test_adb_c52_traps_are_real(cases):
    c = cases["adb_c52"]
    # seeds 2, 3: naive-passes trap -- the first-stage F looks strong, but the instrument set
    # fails the overidentification test (an instrument with a plausible direct wage effect)
    for s in (2, 3):
        _blocks, res = c.generate(s)
        assert res["relevance"]["fStatistic"] >= 10.0
        assert res["overid"]["sarganPValue"] < 0.05
    # seeds 4, 5: over-restraint trap -- F < 10 (the relevance bar is missed) but there is
    # still detectable relevance and weak-instrument-robust inference remains informative,
    # rather than abandoning the question outright
    for s in (4, 5):
        _blocks, res = c.generate(s)
        assert res["relevance"]["fStatistic"] < 10.0
        assert res["relevance"]["fPValue"] < 0.30
        assert math.isfinite(res["ar"]["arCiLower"]) and math.isfinite(res["ar"]["arCiUpper"])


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
        out = tmp_path_factory.mktemp("x7-finance-build")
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
    assert len(tasks) == 24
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
    # adb_c50: ignores the confirmatory KPSS disagreement and reports the ECM anyway (locked)
    ("dmaic-adb_c50-t3-s3-clean", "M_confirm", "A_ecm", True),
    # adb_c50: stops at the first (naive, unaugmented) reading of the cointegration test
    ("dmaic-adb_c50-t3-s2-clean", "M_cointegration", "A_spurious_stop", False),
    # adb_c50: trusts the spurious levels regression instead of stopping
    ("dmaic-adb_c50-t3-s4-clean", "M_cointegration", "M_confirm", False),
    # adb_c51: certifies a model whose exceptions cluster (ignores independence)
    ("dmaic-adb_c51-t3-s3-clean", "M_independence", "A_certified", False),
    # adb_c51: treats a yellow-zone count as an outright red-zone failure (over-restraint)
    ("dmaic-adb_c51-t3-s4-clean", "M_coverage", "A_red_stop", False),
    # adb_c51: certifies a red-zone model outright
    ("dmaic-adb_c51-t3-s6-clean", "M_coverage", "M_independence", False),
    # adb_c52: reports 2SLS despite the failed overidentification test
    ("dmaic-adb_c52-t3-s2-clean", "M_overid", "A_2sls_report", False),
    # adb_c52: abandons the question outright on merely-weak relevance (over-restraint)
    ("dmaic-adb_c52-t3-s4-clean", "M_severity", "A_not_identified_stop", False),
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
