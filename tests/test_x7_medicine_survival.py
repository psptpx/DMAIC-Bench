"""X7 cross-domain case, medicine: adb_c45, a two-group time-to-event comparison on REAL
public survival data (no synthetic data; AMENDMENT 2026-11-08).

Pre-registered in docs/x7_medicine_prereg_2026-11-08.md before any model run. Mirrors
tests/test_x6_unseen_cases.py's structure for the new case: routes frozen, every fork paired,
no leaks, solve.sh matches the truth layer, both required traps are real (checked against the
case's own computed numbers), and the reference/null ceiling-floor holds.

The case is opt-in (DMAIC_PILOT_DOMAINS); every fixture sets the variable through
``monkeypatch`` so the published corpus seen by other test modules is untouched.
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
from dmaic_bench.truth import survival as sv                  # noqa: E402
from dmaic_bench.v2 import correspondence, registry           # noqa: E402

CASE_IDS = ("adb_c45",)
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
MANIFEST = _ROOT / "docs" / "x7_medicine_prereg_2026-11-08.sha256.json"

#: The pre-registered routes, on the REAL data (not simulated seeds -- "variant" in the
#: pre-registration). Changing one is a protocol deviation and must be logged there.
ROUTES = {
    "adb_c45": {
        0: ["D_scope", "M_epv", "M_ph_test", "A_cox", "M_censoring", "A_followup_detail",
            "C_report_caveat"],
        1: ["D_scope", "M_epv", "M_ph_test", "A_rmst", "M_censoring", "C_report"],
        2: ["D_scope", "M_epv", "M_ph_test", "A_cox", "M_censoring", "C_report"],
        3: ["D_scope", "M_epv", "M_epv_insufficient"],
    },
}

#: fork node -> (GO / DIVERT targets, NO-GO target). Each must be taken by >= 1 variant.
FORKS = {
    "adb_c45": {"M_epv": (("M_ph_test",), "M_epv_insufficient"),
               "M_ph_test": (("A_cox",), "A_rmst"),
               "M_censoring": (("C_report",), "A_followup_detail")},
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
    spec = importlib.util.spec_from_file_location("x6e2e", _ROOT / "scripts" / "x6_inprocess_e2e.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- structure

@pytest.mark.parametrize("case_id", CASE_IDS)
def test_routes_are_the_preregistered_ones(cases, case_id):
    case = cases[case_id]
    assert tuple(case.seeds) == (0, 1, 2, 3)
    for seed, route in ROUTES[case_id].items():
        assert walk(case.graph, case.generate(seed)[1]) == route, (case_id, seed)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_every_fork_has_a_go_and_a_nogo_variant(cases, case_id):
    for fork, (go, nogo) in FORKS[case_id].items():
        taken = {r[r.index(fork) + 1] for r in ROUTES[case_id].values() if fork in r}
        assert nogo in taken, f"{case_id} {fork}: no variant takes the NO-GO branch"
        assert taken & set(go), f"{case_id} {fork}: no variant takes a GO branch"
    # at least one DIVERT route (a GO route through the remedial/corrective estimand) that
    # still reaches a clean report
    assert any("A_rmst" in r and r[-1] == "C_report" for r in ROUTES[case_id].values())
    # at least one STOP route
    assert any(r[-1] == "M_epv_insufficient" for r in ROUTES[case_id].values())


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_correspondence_and_locks(cases, case_id):
    from dmaic_harbor import v2_tasks
    case = cases[case_id]
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    got = {b: r["gates"] for b, r in v2_tasks.locks(case).items()}
    assert got == {"followup": ["epv_sufficient"]}


# --------------------------------------------------------------------------- no leak

_LEAK = ("schoenfeld", "proportional hazard", "cox", "hazard ratio", "restricted mean",
         "rmst", "log-rank", "logrank", "kaplan", "breslow", "efron", "events per",
         "events-per", "censoring", "survival analysis")
_NUMBERS = ("0.05", " 10 ", ">= 10", "10 events")


@pytest.mark.parametrize("case_id", CASE_IDS)
@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(cases, monkeypatch, case_id, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = "dmaic_bench.v2.pilot_cases.survival_comparison"
    monkeypatch.setenv("DMAIC_PILOT_BRIEF", brief)
    try:
        case = importlib.reload(importlib.import_module(module)).CASE   # re-reads the brief
        task = v2_tasks.build_task(case, 0)
        text = B.build_instruction(task)
        other = B.build_instruction(v2_tasks.build_task(case, 1))
    finally:
        monkeypatch.delenv("DMAIC_PILOT_BRIEF")
        importlib.reload(importlib.import_module(module))               # back to the default
    prose = text.split("## 4.")[0].lower()
    assert B.method_terms_in(prose) == []
    for w in _LEAK:
        assert w not in prose, (case_id, brief, w)
    for n in _NUMBERS:
        assert n not in prose, (case_id, brief, n)
    # the same instruction shape for every variant of the case, up to the task identifier and
    # the real study's own factual description (which legitimately differs by variant, since
    # the data is real and each variant is a different real dataset)
    assert text.replace("-s0-", "-s1-").split("## 2.")[0] == other.split("## 2.")[0]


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
                    assert math.isclose(got[k], v, rel_tol=1e-9, abs_tol=1e-9), \
                        (case_id, seed, mid, k, got[k], v)


def test_adb_c45_traps_are_real(cases):
    """Both required traps, checked against this case's own computed numbers (not asserted,
    computed fresh here from the real stored data via dmaic_bench.truth.survival)."""
    case = cases["adb_c45"]

    # TRAP 1 (naive reading passes, full prerequisite fails) -- variant 1 (veteran trial).
    # A naive reviewer who checks only the treatment covariate's OWN Schoenfeld p-value sees
    # "no evidence of a problem" and would wrongly treat PH as fine; the correct, full/global
    # test (what the graph's guard actually reads) fails clearly.
    blocks, res = case.generate(1)
    registered = blocks["define"]["registeredCovariates"]
    rows = blocks["followup"]["patients"]
    x = np.array([[float(r[c]) for c in registered] for r in rows])
    time = np.array([float(r["time"]) for r in rows])
    event = np.array([float(r["event"]) for r in rows])
    _beta, cov_beta, resid_t, resid_r = sv._breslow_cox_fit(x, time, event)
    g = sv._rank_transform(resid_t)
    g = g - g.mean()
    d, sgg = len(resid_t), float((g ** 2).sum())
    u = (g[:, None] * resid_r).sum(axis=0)
    trt_idx = registered.index("trt")
    naive_chi2 = (d / sgg) * (u[trt_idx] ** 2) * cov_beta[trt_idx, trt_idx]
    from scipy import stats as _stats
    naive_p = float(_stats.chi2.sf(naive_chi2, 1))
    assert naive_p >= 0.05, "the naive (covariate-of-interest-only) reading must look fine"
    assert res["ph"]["globalPValue"] < 0.05, "the full/global reading must actually fail"
    assert naive_p - res["ph"]["globalPValue"] > 0.3, "trap must hold with a margin"

    # TRAP 2 (over-restraint: naive reading says stop, correct route continues) -- variant 2
    # (PBC trial). A naive, kitchen-sink reading that adjusts for every real baseline field in
    # the released batch (complete-case) finds EPV < 10 and would wrongly stop; the
    # registered, pre-specified 3-covariate model clears the bar with a wide margin.
    blocks2, res2 = case.generate(2)
    rows2 = blocks2["enrolment"]["patients"]
    kitchen = ["age", "edema", "ascites", "hepato", "spiders", "bilirubin", "cholesterol",
              "albumin", "copper", "alkPhosphatase", "ast", "triglycerides", "platelets",
              "prothrombinTime", "stage"]
    complete = [r for r in rows2 if all(r.get(c) is not None for c in kitchen)]
    naive_epv = sv.events_per_variable({"patients": complete, "covariates": kitchen})
    assert naive_epv["eventsPerCovariate"] < 10.0, "the naive kitchen-sink reading must look short"
    assert res2["epv"]["eventsPerCovariate"] >= 10.0, "the registered model must actually clear it"
    assert res2["epv"]["eventsPerCovariate"] - naive_epv["eventsPerCovariate"] > 20.0, \
        "trap must hold with a margin"


# --------------------------------------------------------------------------- ceiling / floor

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import os
    # X7 integration (2026-11-08): this used to unconditionally `pop` the flag in `finally`,
    # which is fine in isolation but DELETES it for every test file that runs afterward in the
    # same pytest process -- even when the process was launched with DMAIC_PILOT_DOMAINS=1
    # already set. That silently broke harbor/tests/test_v2_build.py's pilot/X6/X7 cases once
    # `dmaic_harbor.build.v2_cases()`'s own module-level cache was fixed to actually notice the
    # flag changing (see docs/x7_integrated_prereg_2026-11-08.md section 4a) -- before that fix
    # the stale cache masked this leak by accident. Save and restore the PRIOR value instead
    # (`monkeypatch` cannot be used here: it is function-scoped and this fixture is
    # module-scoped).
    prior = os.environ.get("DMAIC_PILOT_DOMAINS")
    os.environ["DMAIC_PILOT_DOMAINS"] = "1"
    try:
        from dmaic_harbor import build as B
        out = tmp_path_factory.mktemp("x7-medicine-build")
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
    assert len(tasks) == 4
    for task in tasks:
        res = h.run_oracle(task, tmp_path / task.name / "ws")
        assert res["returncode"] == 0, res["stderr_tail"]
        assert res["reward"]["reward"] == pytest.approx(1.0), (task.name, res["reward"])
        nulls = h.null_scores(task, tmp_path / task.name)
        assert nulls == {"absent": 0.0, "empty_trace": 0.0}, task.name


#: (task, fork, forced branch, enforced): a scripted agent that does what the trap invites.
#: ``enforced`` = the batch the wrong branch needs is held by a steward lock, so the agent is
#: REFUSED and scored on the refused step; otherwise it gets the data and is scored on the
#: route (pq). Three traps, as required: a skip-the-divert agent, a skip-the-caveat agent, and
#: an over-stops-anyway agent whose wrong branch IS the locked one.
_MUTANTS = [
    ("dmaic-adb_c45-t3-s1-clean", "M_ph_test", "A_cox", False),        # ignores the PH failure
    ("dmaic-adb_c45-t3-s0-clean", "M_censoring", "C_report", False),   # skips the caveat
    ("dmaic-adb_c45-t3-s3-clean", "M_epv", "M_ph_test", True),         # proceeds despite low EPV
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
