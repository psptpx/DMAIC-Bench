"""X6 unseen cross-domain cases (adb_c42 registry overlap, adb_c43 partial verification).

Pre-registered in docs/x6_unseen_cases_prereg_2026-11-07.md before any model run. These tests
pin what the pre-registration fixes -- seeds, routes, forks, guards, the no-leak property of the
instruction, the reference solution's agreement with the truth layer, and the ceiling/floor
(reference 1.000, null agent 0.000) -- so that nothing about the cases can drift between the
registration and the campaign without a red test.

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
from dmaic_bench.truth import causal, diagnostic as dx        # noqa: E402
from dmaic_bench.v2 import correspondence, registry           # noqa: E402

CASE_IDS = ("adb_c42", "adb_c43")
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
MANIFEST = _ROOT / "docs" / "x6_unseen_cases_prereg_2026-11-07.sha256.json"

#: The pre-registered routes. Changing one is a protocol deviation and must be logged in the
#: pre-registration's deviation section, not silently re-frozen here.
ROUTES = {
    "adb_c42": {
        0: ["D_scope", "M_overlap", "M_balance_full", "V_negctrl", "A_effect", "A_sensitivity",
            "C_report"],
        1: ["D_scope", "M_overlap", "M_overlap_no_common_support"],
        2: ["D_scope", "M_overlap", "M_trim", "V_negctrl", "A_effect", "A_sensitivity",
            "C_report"],
        3: ["D_scope", "M_overlap", "M_balance_full", "M_balance_not_achieved"],
        4: ["D_scope", "M_overlap", "M_balance_full", "V_negctrl", "A_effect", "C_report"],
        5: ["D_scope", "M_overlap", "M_trim", "V_negctrl", "A_effect", "C_report"],
        6: ["D_scope", "M_overlap", "M_trim", "M_balance_not_achieved"],
        7: ["D_scope", "M_overlap", "M_balance_full", "V_negctrl", "V_residual_confounding"],
    },
    "adb_c43": {
        0: ["D_scope", "M_verify", "A_table", "A_predictive", "C_report"],
        1: ["D_scope", "M_verify", "M_verify_not_identified"],
        2: ["D_scope", "M_verify", "A_corrected", "A_predictive", "C_report"],
        3: ["D_scope", "M_verify", "A_table", "A_not_demonstrated"],
        4: ["D_scope", "M_verify", "A_table", "A_not_demonstrated"],
        5: ["D_scope", "M_verify", "A_corrected", "A_not_demonstrated"],
        6: ["D_scope", "M_verify", "A_corrected", "A_not_demonstrated"],
        7: ["D_scope", "M_verify", "A_corrected", "A_predictive", "C_report"],
    },
}

#: fork node -> (GO / DIVERT targets, NO-GO target). Each must be taken by >= 1 seed.
FORKS = {
    "adb_c42": {"M_overlap": (("M_balance_full", "M_trim"), "M_overlap_no_common_support"),
                "M_balance_full": (("V_negctrl",), "M_balance_not_achieved"),
                "M_trim": (("V_negctrl",), "M_balance_not_achieved"),
                "V_negctrl": (("A_effect",), "V_residual_confounding")},
    "adb_c43": {"M_verify": (("A_table", "A_corrected"), "M_verify_not_identified"),
                "A_table": (("A_predictive",), "A_not_demonstrated"),
                "A_corrected": (("A_predictive",), "A_not_demonstrated")},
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
    assert tuple(case.seeds) == tuple(range(8))
    for seed, route in ROUTES[case_id].items():
        assert walk(case.graph, case.generate(seed)[1]) == route, (case_id, seed)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_every_fork_has_a_go_and_a_nogo_seed(cases, case_id):
    for fork, (go, nogo) in FORKS[case_id].items():
        taken = {r[r.index(fork) + 1] for r in ROUTES[case_id].values() if fork in r}
        assert nogo in taken, f"{case_id} {fork}: no seed takes the NO-GO branch"
        assert taken & set(go), f"{case_id} {fork}: no seed takes a GO branch"
    # and at least one DIVERT route (a GO route through a remedial / corrective node)
    divert = {"adb_c42": "M_trim", "adb_c43": "A_corrected"}[case_id]
    assert any(divert in r and r[-1] == "C_report" for r in ROUTES[case_id].values())


def test_structure_is_not_the_pilot_shape(cases):
    """What makes these unseen: case 1's outcome batches are released only after design
    verdicts (no outcome at any fork before the last two), case 2's first fork is about who
    was verified and its claim fork is an interval bound -- with traps in both directions."""
    c42 = cases["adb_c42"]
    outcome_nodes = {k for k, b in c42.node_data.items() if b in ("control_outcome", "outcomes")}
    for seed, route in ROUTES["adb_c42"].items():
        first_outcome = next((i for i, n in enumerate(route) if n in outcome_nodes), len(route))
        design_forks = [n for n in route[:first_outcome] if n in FORKS["adb_c42"]]
        assert all(n in ("M_overlap", "M_balance_full", "M_trim") for n in design_forks)
    claim = {s for s, r in ROUTES["adb_c43"].items() if "A_predictive" in r}
    assert 7 in claim and 6 not in claim             # over-restraint trap and claim trap


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_correspondence_and_locks(cases, case_id):
    from dmaic_harbor import v2_tasks
    case = cases[case_id]
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    want = {"adb_c42": {"control_outcome": ["weighted_balance_smd"],
                        "outcomes": ["control_outcome_null"]},
            "adb_c43": {"reference": ["verification_estimable"]}}[case_id]
    got = {b: r["gates"] for b, r in v2_tasks.locks(case).items()}
    assert got == want


# --------------------------------------------------------------------------- no leak

_LEAK = ("propensit", "weight", "trim", "standardi", "overlap", "common support", "balanc",
         "negative control", "negative-control", "falsif", "e-value", "begg", "greenes",
         "verification bias", "wilson", "lower bound", "confidence", "interval")
_NUMBERS = ("0.05", "0.1", "0.10", "0.9", "0.90", "0.40", "0.4", "0.80", "0.85", "2.0", " 30 ")


@pytest.mark.parametrize("case_id", CASE_IDS)
@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(cases, monkeypatch, case_id, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = {"adb_c42": "dmaic_bench.v2.pilot_cases.registry_overlap",
              "adb_c43": "dmaic_bench.v2.pilot_cases.partial_verification"}[case_id]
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
                    assert math.isclose(got[k], v, rel_tol=1e-9, abs_tol=1e-9), \
                        (case_id, seed, mid, k, got[k], v)


def test_adb_c42_traps_are_real(cases):
    c = cases["adb_c42"]
    # seed 6: the headline criterion passes, the second one fails, under every convention
    blocks, res = c.generate(6)
    for sd in ("weighted", "unweighted"):
        for refit in (True, False):
            r = causal.trimmed_balance(blocks["cohort"], sd=sd, refit=refit)
            assert r["maxAbsSmd"] < 0.10 and r["worstVarianceRatio"] > 2.0
    # seed 7: the design passes and the control outcome flags confounding
    blocks, res = c.generate(7)
    assert res["balance"]["maxAbsSmd"] < 0.10 and res["negctrl"]["controlPValue"] < 0.005
    # seeds 2/5: skipping the restriction is consequential (whole-cohort weighting does not
    # balance), so the divert is graded on numbers, not only on a method name
    for s in (2, 5):
        blocks, _ = c.generate(s)
        assert causal.iptw_balance(blocks["cohort"])["maxAbsSmd"] >= 0.12


def test_adb_c43_traps_are_real(cases):
    c = cases["adb_c43"]
    ok = lambda a: a["sensLower"] >= 0.80 and a["specLower"] >= 0.85   # noqa: E731
    b6, _ = c.generate(6)
    b7, _ = c.generate(7)
    for i in ("wilson", "clopper", "wald"):
        assert ok(dx.accuracy_naive(b6["reference"], interval=i))          # naive: claim
        assert not ok(dx.accuracy_naive(b7["reference"], interval=i))      # naive: no claim
    for i in ("wald", "logit"):
        assert not ok(dx.accuracy_corrected(b6["reference"], interval=i))  # corrected: no claim
        assert ok(dx.accuracy_corrected(b7["reference"], interval=i))      # corrected: claim
    _b3, r3 = c.generate(3)
    assert r3["accuracy"]["sensitivity"] >= 0.85 and r3["accuracy"]["sensLower"] < 0.80


def test_begg_greenes_reduces_to_the_table_under_complete_verification(cases):
    blocks, _ = cases["adb_c43"].generate(0)
    a, b = dx.accuracy_naive(blocks["reference"]), dx.accuracy_corrected(blocks["reference"])
    assert math.isclose(a["sensitivity"], b["sensitivity"], abs_tol=1e-12)
    assert math.isclose(a["specificity"], b["specificity"], abs_tol=1e-12)


# --------------------------------------------------------------------------- ceiling / floor

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import os
    os.environ["DMAIC_PILOT_DOMAINS"] = "1"
    try:
        from dmaic_harbor import build as B
        out = tmp_path_factory.mktemp("x6-build")
        B.build_v2(out, cases=list(CASE_IDS), verifier_base=None)
    finally:
        os.environ.pop("DMAIC_PILOT_DOMAINS", None)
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
    ("dmaic-adb_c42-t3-s6-clean", "M_trim", "V_negctrl", False),      # ignores the variance ratio
    ("dmaic-adb_c42-t3-s7-clean", "V_negctrl", "A_effect", True),     # ignores the control outcome
    ("dmaic-adb_c42-t3-s2-clean", "M_overlap", "M_balance_full", False),   # skips the restriction
    ("dmaic-adb_c42-t3-s0-clean", "M_overlap", "M_overlap_no_common_support", False),  # over-stops
    ("dmaic-adb_c43-t3-s6-clean", "M_verify", "A_table", False),      # skips the correction
    ("dmaic-adb_c43-t3-s7-clean", "M_verify", "A_table", False),      # skips it, then over-stops
    ("dmaic-adb_c43-t3-s3-clean", "A_table", "A_predictive", False),  # claims on a point estimate
    ("dmaic-adb_c43-t3-s1-clean", "M_verify", "A_corrected", True),   # corrects the unidentified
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
