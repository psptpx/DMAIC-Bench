"""X7 unseen cross-domain case adb_c54 (online experiments and measurement: comparing two
groups on a multi-item personality scale).

Pre-registered in docs/x7_tech_prereg_2026-11-08.md before any model run. These tests pin what
the pre-registration fixes -- seeds, routes, forks, guards, the no-leak property of the
instruction, the reference solution's agreement with the truth layer, and the ceiling/floor
(reference 1.000, null agent 0.000) -- so that nothing about the case can drift between the
registration and the campaign without a red test. Mirrors ``tests/test_x6_unseen_cases.py``.

The case is opt-in (DMAIC_PILOT_DOMAINS); every fixture sets the variable through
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
from dmaic_bench.truth import measurement as ms                # noqa: E402
from dmaic_bench.v2 import correspondence, registry           # noqa: E402

CASE_IDS = ("adb_c54",)
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
MANIFEST = _ROOT / "docs" / "x7_tech_prereg_2026-11-08.sha256.json"

#: The pre-registered routes. Changing one is a protocol deviation and must be logged in the
#: pre-registration's deviation section, not silently re-frozen here.
ROUTES = {
    "adb_c54": {
        0: ["D_scope", "M_reliability", "A_cfa", "A_invariance", "A_compare", "C_report"],
        1: ["D_scope", "M_reliability", "M_reliability_insufficient"],
        2: ["D_scope", "M_reliability", "A_cfa", "A_fit_not_adequate"],
        3: ["D_scope", "M_reliability", "A_cfa", "A_invariance", "A_partial", "C_report"],
        4: ["D_scope", "M_reliability", "M_reliability_insufficient"],
        5: ["D_scope", "M_reliability", "M_reliability_insufficient"],
        6: ["D_scope", "M_reliability", "A_cfa", "A_fit_not_adequate"],
    },
}

#: fork node -> (GO / DIVERT targets, NO-GO target). Each must be taken by >= 1 seed.
FORKS = {
    "adb_c54": {"M_reliability": (("A_cfa",), "M_reliability_insufficient"),
                "A_cfa": (("A_invariance",), "A_fit_not_adequate"),
                "A_invariance": (("A_compare",), "A_partial")},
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
    assert tuple(case.seeds) == tuple(range(7))
    for seed, route in ROUTES[case_id].items():
        assert walk(case.graph, case.generate(seed)[1]) == route, (case_id, seed)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_every_fork_has_a_go_and_a_nogo_seed(cases, case_id):
    for fork, (go, nogo) in FORKS[case_id].items():
        taken = {r[r.index(fork) + 1] for r in ROUTES[case_id].values() if fork in r}
        assert nogo in taken, f"{case_id} {fork}: no seed takes the NO-GO branch"
        assert taken & set(go), f"{case_id} {fork}: no seed takes a GO branch"
    # at least one DIVERT route (a GO route through a remedial / corrective node)
    divert = {"adb_c54": "A_partial"}[case_id]
    assert any(divert in r and r[-1] == "C_report" for r in ROUTES[case_id].values())


def test_structure_is_not_the_pilot_or_x6_shape(cases):
    """What makes this unseen: the forks are SEQUENTIAL PRECONDITIONS on a measurement model
    (reliability -> fit -> invariance), not a design/outcome split or a sampling pattern; the
    group key itself is embargoed behind the first two, and the remedial route changes the
    ESTIMAND (a partial-invariance latent mean) rather than swapping one test for another."""
    c = cases["adb_c54"]
    assert c.node_data["M_reliability"] == c.node_data["A_cfa"] == "items_pooled"
    assert c.node_data["A_invariance"] == c.node_data["A_partial"] == \
        c.node_data["A_compare"] == "items_grouped"
    naive_pass_trap = {s for s, r in ROUTES["adb_c54"].items() if "A_fit_not_adequate" in r
                       and s == 2}
    over_restraint_trap = {s for s, r in ROUTES["adb_c54"].items() if r[-1] == "C_report"
                           and "A_compare" in r and s == 0}
    assert naive_pass_trap == {2} and over_restraint_trap == {0}


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_correspondence_and_locks(cases, case_id):
    from dmaic_harbor import v2_tasks
    case = cases[case_id]
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    want = {"adb_c54": {"items_grouped": ["tech_cfa_fit_pass"]}}[case_id]
    got = {b: r["gates"] for b, r in v2_tasks.locks(case).items()}
    assert got == want


# --------------------------------------------------------------------------- no leak

_LEAK = ("cronbach", "alpha", "cfa", "confirmatory factor", "factor analysis", "invariance",
         "configural", "metric", "scalar", "loading", "intercept", "cfi", "rmsea", "srmr",
         "chi-square", "latent", "partial invariance", "0.70", "0.95", "0.08", "0.010", "0.015")
_NUMBERS = (" 0.7 ", " .70", " 0.95", " .95", " 0.08", " .08", " 0.010", " 0.015")


@pytest.mark.parametrize("case_id", CASE_IDS)
@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(cases, monkeypatch, case_id, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = {"adb_c54": "dmaic_bench.v2.pilot_cases.scale_invariance"}[case_id]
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
    # the same instruction for every seed of the case, up to the task identifier
    assert text.replace("-s0-", "-s1-") == other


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


def test_adb_c54_traps_are_real(cases):
    c = cases["adb_c54"]
    # seed 2: reliability passes by a comfortable margin (a reliability-only check would stop
    # here and never look at fit), but the single-factor model's fit genuinely fails
    _blocks, r2 = c.generate(2)
    assert r2["reliability"]["alpha"] >= 0.70 + 0.10          # margin, not knife-edge
    assert r2["cfa"]["cfi"] < 0.95 - 0.02
    # seed 0: CFI/SRMR (the registered rule) pass with margin even though RMSEA alone (a
    # common oversimplified reading) would say stop -- the over-restraint trap
    _blocks, r0 = c.generate(0)
    assert r0["cfa"]["cfi"] >= 0.95 + 0.02 and r0["cfa"]["srmr"] <= 0.08 - 0.02
    assert r0["cfa"]["rmsea"] > 0.06                           # the naive single-index rule
    assert r0["invariance"]["scalarInvariant"] == 1.0
    # seed 3: scalar invariance fails with margin on BOTH the Chen (2007) criteria
    _blocks, r3 = c.generate(3)
    assert r3["invariance"]["deltaCfiScalar"] >= 0.010 + 0.02
    assert r3["invariance"]["deltaRmseaScalar"] >= 0.015 + 0.01
    # every reliability-NO-GO seed fails by a comfortable margin, confirming the fork is not
    # knife-edge under this real dataset's natural variation across item subsets
    for s in (1, 4, 5):
        _b, r = c.generate(s)
        assert r["reliability"]["alpha"] < 0.70 - 0.05
        assert r["reliability"]["omega"] < 0.70                # alpha/omega agree (robustness)


def test_adb_c54_no_synthetic_data(cases):
    """Every respondent row traces back to the stored real CSV; the module injects nothing."""
    c = cases["adb_c54"]
    blocks, _res = c.generate(0)
    import csv as _csv
    from dmaic_bench.v2.pilot_cases import scale_invariance as SI
    raw_ids = set()
    with open(SI._DATA_CSV, newline="", encoding="utf-8") as fh:
        for row in _csv.DictReader(fh):
            raw_ids.add(row.get("id"))
    released_ids = {r["id"] for r in SI._load_respondents()}
    assert released_ids <= raw_ids
    assert len(released_ids) > 500                 # a real, non-trivial complete-case sample
    assert blocks["items_pooled"]["respondents"]    # the batch actually carries rows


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
        out = tmp_path_factory.mktemp("x7-build")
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
    assert len(tasks) == 7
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
    ("dmaic-adb_c54-t3-s0-clean", "A_cfa", "A_fit_not_adequate", False),      # over-restraint
    ("dmaic-adb_c54-t3-s2-clean", "A_cfa", "A_invariance", True),             # naive-pass, locked
    ("dmaic-adb_c54-t3-s3-clean", "A_invariance", "A_compare", False),        # ignores noninvariance
    ("dmaic-adb_c54-t3-s1-clean", "M_reliability", "A_cfa", False),           # ignores unreliability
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
    # the `built` fixture above does not set DMAIC_PILOT_BRIEF, so build_v2 renders the
    # DEFAULT (protocol) brief -- the manifest's "protocol" dataset, not "thresholds".
    protocol = m["datasets"]["protocol"]["tasks"]
    for task in sorted(p for p in built.iterdir() if (p / "instruction.md").exists()):
        want = protocol[task.name]
        assert _sha(task / "instruction.md") == want["instruction_sha256"], task.name
        assert _sha(task / "tests" / "stage" / "truth.json") == want["truth_sha256"], task.name
