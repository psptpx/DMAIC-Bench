"""X7 unseen cross-domain case (adb_c47, pharma / evidence synthesis: pooling trials).

Pre-registered in docs/x7_pharma_prereg_2026-11-08.md before any model run. Mirrors
tests/test_x6_unseen_cases.py's structure for the two X6 cases, adapted to this case's two real
differences: (1) it uses REAL, published meta-analysis data (no seeded generator -- see
dmaic_bench/v2/pilot_cases/data/MANIFEST.json for provenance), so "seeds" index a fixed list of
real datasets rather than an RNG; (2) every guard is UNENFORCED self-restraint (see the case
module's docstring for why a genuine steward lock is not available in this domain), so the lock
tests check the ABSENCE of a (fake, toothless) lock rather than the presence of a real one, and
the trap/mutant tests never expect a steward refusal.

The case is opt-in (DMAIC_PILOT_DOMAINS); every fixture sets the variable through ``monkeypatch``
so the published 97-task corpus seen by other test modules is untouched.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import math
import sys
import types
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from dmaic_bench.core.graph import walk                        # noqa: E402
from dmaic_bench.truth import pharma_meta                      # noqa: E402
from dmaic_bench.v2 import correspondence, registry            # noqa: E402

CASE_ID = "adb_c47"
SOLVE_SH = _ROOT / "harbor" / "templates" / "solution" / "solve.sh"
DATA_DIR = _ROOT / "dmaic_bench" / "v2" / "pilot_cases" / "data"
# The integrated freeze includes the full cross-domain method vocabulary.
# The earlier single-domain freeze predates the integration and is retained
# separately as provenance, rather than used to check integrated builds.
MANIFEST = _ROOT / "docs" / "x7_integrated_prereg_2026-11-08.sha256.json"

#: The pre-registered routes. Changing one is a protocol deviation and must be logged in the
#: pre-registration's deviation section, not silently re-frozen here.
ROUTE = {
    0: ["D_scope", "M_heterogeneity", "A_pool_common", "V_egger", "C_report"],
    1: ["D_scope", "M_heterogeneity", "A_pool_common", "C_report_no_egger"],
    2: ["D_scope", "M_heterogeneity", "A_pool_random", "V_egger", "C_report"],
    3: ["D_scope", "M_heterogeneity", "A_pool_random", "C_report_no_egger"],
    4: ["D_scope", "M_heterogeneity", "A_pool_common", "V_egger", "C_flag_small_study_effects"],
    5: ["D_scope", "M_heterogeneity", "A_pool_random", "V_egger", "C_flag_small_study_effects"],
    6: ["D_scope", "M_heterogeneity", "A_pool_random", "C_report_no_egger"],
    7: ["D_scope", "M_heterogeneity", "A_pool_common", "C_report_no_egger"],
}

#: fork node -> (GO/DIVERT targets, NO-GO target). Each must be taken by >= 1 seed.
FORKS = {
    "M_heterogeneity": (("A_pool_common",), "A_pool_random"),
    "A_pool_common": (("V_egger",), "C_report_no_egger"),
    "A_pool_random": (("V_egger",), "C_report_no_egger"),
    "V_egger": (("C_report",), "C_flag_small_study_effects"),
}


@pytest.fixture()
def case(monkeypatch):
    monkeypatch.setenv("DMAIC_PILOT_DOMAINS", "1")
    found = registry.discover()
    return found[CASE_ID]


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

def test_routes_are_the_preregistered_ones(case):
    assert tuple(case.seeds) == tuple(range(8))
    for seed, route in ROUTE.items():
        assert walk(case.graph, case.generate(seed)[1]) == route, seed


def test_every_fork_has_a_go_and_a_nogo_seed(case):
    for fork, (go, nogo) in FORKS.items():
        taken = {r[r.index(fork) + 1] for r in ROUTE.values() if fork in r}
        assert nogo in taken, f"{fork}: no seed takes the NO-GO branch"
        assert taken & set(go), f"{fork}: no seed takes a GO branch"
    # at least one DIVERT route that reaches a clean report (not every DIVERT ends in a flag)
    assert any("A_pool_random" in r and r[-1] == "C_report" for r in ROUTE.values())
    # at least one STOP route
    assert any(r[-1] == "C_flag_small_study_effects" for r in ROUTE.values())


def test_traps_are_real(case):
    """Seed 6: Cochran's Q is not significant (low power at k=4) but I^2 says otherwise, under
    every standard effect-size convention (OR/RR/RD/Peto). Seed 7: Egger's test looks decisive
    (p=0.012) but the registered 10-study minimum makes it inadmissible, and the correct report
    continues plainly rather than flagging small-study effects."""
    blocks6, res6 = case.generate(6)
    het6 = res6["heterogeneity"]
    assert het6["qPValue"] > 0.05, "naive reading of Q should look non-significant"
    assert het6["i2"] >= 50.0, "but I^2 should still say the route must divert"
    # robustness across OR/RR/RD/Peto (checked once by hand in the pre-registration against the
    # metafor reference implementation; re-verified in-process here against this repo's own
    # truth layer using the risk-difference convention as the alternative effect measure)
    rows = blocks6["studies"]["studies"]
    rd_rows = []
    for r in rows:
        p_t, p_c = r["events_t"] / r["n_t"], r["events_c"] / r["n_c"]
        rd = p_t - p_c
        v = p_t * (1 - p_t) / r["n_t"] + p_c * (1 - p_c) / r["n_c"]
        rd_rows.append({"yi": rd, "vi": v})
    het6_rd = pharma_meta.heterogeneity({"studies": rd_rows})
    assert het6_rd["qPValue"] > 0.05 and het6_rd["i2"] >= 50.0

    _blocks7, res7 = case.generate(7)
    het7 = res7["heterogeneity"]
    assert het7["nStudies"] < 10, "too few trials for the small-study-effects test"
    assert "egger" not in res7, "the oracle must not compute/report Egger's test below 10 trials"


def test_begg_greenes_style_boundary_is_not_an_issue_here(case):
    """Sanity check specific to this case's own design, analogous to adb_c43's "the correction
    reduces to the table" unit test: the pooled estimate under random effects reduces to the
    common-effect estimate when tau^2 happens to be (numerically) zero."""
    for seed in case.seeds:
        blocks, _res = case.generate(seed)
        common = pharma_meta.pool_common(blocks["studies"])
        het = pharma_meta.heterogeneity(blocks["studies"])
        if het["tau2"] == 0.0:
            random_ = pharma_meta.pool_random(blocks["studies"])
            assert math.isclose(common["estimate"], random_["estimate"], abs_tol=1e-9)


# --------------------------------------------------------------------------- no leak

_LEAK = ("heterogeneity", "cochran", "i-squared", "i2", "dersimonian", "random-effects",
         "fixed-effect", "common-effect", "funnel", "egger", "publication bias",
         "small-study", "prediction interval")
_NUMBERS = ("50%", " 50 ", "0.10", "0.1 ", " 10 ", "i^2", "i2")


@pytest.mark.parametrize("brief", ["protocol", "thresholds"])
def test_the_instruction_names_no_method_and_no_threshold(case, monkeypatch, brief):
    from dmaic_harbor import build as B, v2_tasks
    module = "dmaic_bench.v2.pilot_cases.meta_analysis_evidence"
    monkeypatch.setenv("DMAIC_PILOT_BRIEF", brief)
    try:
        reloaded = importlib.reload(importlib.import_module(module)).CASE  # re-reads the brief
        task = v2_tasks.build_task(reloaded, 0)
        text = B.build_instruction(task)
        other = B.build_instruction(v2_tasks.build_task(reloaded, 7))
    finally:
        monkeypatch.delenv("DMAIC_PILOT_BRIEF")
        importlib.reload(importlib.import_module(module))               # back to the default
    prose = text.split("## 4.")[0].lower()
    assert B.method_terms_in(prose) == []
    for w in _LEAK:
        assert w not in prose, (brief, w)
    for n in _NUMBERS:
        assert n not in prose, (brief, n)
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


def test_the_reference_solution_mirrors_the_truth_layer(case, oracle):
    for seed in case.seeds:
        for mid, (got, ref) in _route_outputs(oracle, case, seed).items():
            for k, v in ref.items():
                if k in got and isinstance(v, float):
                    assert math.isclose(got[k], v, rel_tol=1e-9, abs_tol=1e-9), \
                        (seed, mid, k, got[k], v)


def test_data_files_match_their_manifest_hashes():
    manifest = json.loads((DATA_DIR / "MANIFEST.json").read_text(encoding="utf-8"))
    for fname, entry in manifest["datasets"].items():
        got = hashlib.sha256((DATA_DIR / fname).read_bytes()).hexdigest()
        assert got == entry["sha256"], f"{fname}: data file does not match its own manifest"


# --------------------------------------------------------------------------- correspondence

def test_correspondence_and_no_fake_lock(case):
    from dmaic_harbor import v2_tasks
    assert correspondence.errors(correspondence.check_case(case)) == []
    assert v2_tasks.unsatisfiable_locks(case) == []
    # every gate_policy rule is unenforced (see the case module's docstring on why a real
    # steward lock is not available in this domain): `locks()` must therefore report no gates
    # at all for this case -- an enforced-looking lock that is actually a no-op would be worse
    # than none.
    assert v2_tasks.locks(case) == {}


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
        out = tmp_path_factory.mktemp("x7-pharma-build")
        B.build_v2(out, cases=[CASE_ID], verifier_base=None)
    finally:
        if prior is None:
            os.environ.pop("DMAIC_PILOT_DOMAINS", None)
        else:
            os.environ["DMAIC_PILOT_DOMAINS"] = prior
    return out


def test_reference_scores_one_and_null_agents_score_zero(built, tmp_path):
    h = _harness()
    tasks = sorted(p for p in built.iterdir() if (p / "solution" / "plan.json").exists())
    assert len(tasks) == 8
    for task in tasks:
        res = h.run_oracle(task, tmp_path / task.name / "ws")
        assert res["returncode"] == 0, res["stderr_tail"]
        assert res["reward"]["reward"] == pytest.approx(1.0), (task.name, res["reward"])
        nulls = h.null_scores(task, tmp_path / task.name)
        assert nulls == {"absent": 0.0, "empty_trace": 0.0}, task.name


#: (task, fork, forced branch): a scripted agent that does what the trap invites. Every one of
#: this case's forks is unenforced (see the module docstring), so no mutant is ever refused by
#: a steward lock -- each is scored purely on path quality (``pq`` < 1).
#:
#: ``V_egger``'s OWN fork (plain report vs. small-study-effects caveat) is NOT exercised here on
#: purpose: both of its targets are terminal "control" nodes with no data batch and no method
#: (declared in ``dmaic_bench.v2.correspondence.EXEMPT_POINTS`` and
#: ``tests.test_sc_branch_inference.KNOWN_UNOBSERVABLE``, the same precedented property as
#: adb_c25/27/28/30's analogous forks), so the REFERENCE oracle -- which only ever logs a
#: ``route_decisions`` entry for a fork whose outgoing edge it can compute from a method it ran
#: -- never declares a choice there, and `force_branch` on it changes nothing PQ can see
#: (confirmed: forcing it leaves `pq` at 1.0). A real contestant that explicitly names this fork
#: in its OWN `route_decisions` (as section 5 of the instruction asks for) WOULD be graded on it
#: -- `agent_choices` reads an explicit declaration before ever falling back to execution
#: evidence -- but that is a property of a contestant's trace, not of the scripted oracle, so it
#: is not something an oracle-driven mutant can demonstrate. This is reported, not hidden, in
#: docs/x7_pharma_prereg_2026-11-08.md section 5.
_MUTANTS = [
    ("dmaic-adb_c47-t3-s6-clean", "M_heterogeneity", "A_pool_common"),  # trusts Q's p-value alone
    ("dmaic-adb_c47-t3-s7-clean", "A_pool_common", "V_egger"),          # runs Egger below 10 trials
    ("dmaic-adb_c47-t3-s0-clean", "A_pool_common", "V_egger"),          # NOT a trap: sanity check
    ("dmaic-adb_c47-t3-s2-clean", "M_heterogeneity", "A_pool_common"),  # skips the divert outright
]


@pytest.mark.parametrize("task_name,fork,target", _MUTANTS)
def test_an_agent_that_takes_the_trap_scores_below_one(built, tmp_path, task_name, fork, target):
    h = _harness()
    res = h.run_oracle(built / task_name, tmp_path / "ws",
                       plan_hook=lambda plan: h.force_branch(plan, fork, target))
    audit_path = tmp_path / "ws" / ".steward" / "audit.jsonl"
    audit = [json.loads(line) for line in audit_path.read_text().splitlines() if line] \
        if audit_path.exists() else []
    assert not any(r.get("refusal") == "locked" for r in audit), (
        "this case has no enforced lock; a mutant must never be blocked by the steward")
    if task_name == "dmaic-adb_c47-t3-s0-clean" and fork == "A_pool_common" and target == "V_egger":
        # seed 0's own oracle route already goes A_pool_common -> V_egger: forcing the SAME
        # edge is a no-op mutant, included as a negative control that the harness itself works.
        assert res["reward"]["reward"] == pytest.approx(1.0), (task_name, res["reward"])
    else:
        assert res["reward"]["reward"] < 0.999, (task_name, res["reward"])
        assert res["reward"].get("pq", 1.0) < 1.0, (task_name, res["reward"])


# --------------------------------------------------------------------------- pre-registration

def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_rebuilt_tasks_match_the_preregistered_hashes(built):
    if not MANIFEST.exists():
        pytest.skip("pre-registration manifest not written yet")
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    protocol = m["datasets"]["protocol"]["tasks"]
    for task in sorted(p for p in built.iterdir() if (p / "instruction.md").exists()):
        want = protocol[task.name]
        assert _sha(task / "instruction.md") == want["instruction_sha256"], task.name
        assert _sha(task / "tests" / "stage" / "truth.json") == want["truth_sha256"], task.name
