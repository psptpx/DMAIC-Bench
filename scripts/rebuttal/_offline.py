"""Offline, Docker-free harness shared by the rebuttal baselines.

Everything a Harbor trial does, done in-process:

* the **data steward** is the copy BAKED INTO EACH TASK PACKAGE
  (``environment/dmaic_harbor/steward_service.py.txt`` + ``environment/task/{steward,blocks}.json``),
  i.e. byte-for-byte the service that answers the agent inside the container. It writes the
  same ``audit.jsonl`` and the same ``data/<stage_id>.json`` spill files. Nothing here reads
  ``blocks.json`` on a contestant's behalf: a contestant only ever gets what
  ``Steward.request`` hands back.
* the **verifier** is ``dmaic_harbor.verify.score(truth, artifacts_dir)`` -- the exact call
  ``scripts/rescore.py`` makes, which is the function ``tests/stage/test.sh`` runs in the
  verifier container. So a trace written here is scored exactly as a Harbor trial would be.
* the **statistics toolkit** is the method library embedded in ``solution/solve.sh`` (the
  ``oracle_analysis.py`` heredoc, identical across all 117 task packages). It holds generic
  implementations keyed by ``method_id`` (gauge R&R, I-MR, AD normality, capability, ...).
  It contains no task content; the task-specific part of the oracle is ``plan.json``.

Run from the repo root with an interpreter that has numpy/scipy/statsmodels (anaconda here):

    PYTHONPATH=.:harbor/src python3 scripts/rebuttal/...
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import tomllib
import types
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "harbor" / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATASET = ROOT / "harbor" / "datasets" / "dmaic-bench"

STOPW = ("fix", "escalate", "remeasure", "special", "reconsider", "not_a", "shortfall",
         "not_shown", "augment", "widen", "more_")       # == scripts/restraint_analysis.STOPW


def is_stop_branch(branch: str) -> bool:
    return any(k in branch.lower() for k in STOPW)


# --------------------------------------------------------------------------- task listing
def clean_tasks() -> list:
    """``[(task_dir, case_id, seed)]`` for the 97 clean tasks (the paper's corpus)."""
    out = []
    for d in sorted(DATASET.iterdir()):
        if not d.is_dir() or not d.name.endswith("-clean"):
            continue
        meta = tomllib.loads((d / "task.toml").read_text())["metadata"]
        out.append((d, meta["case_id"], int(meta["seed"])))
    return out


# --------------------------------------------------------------------------- toolkit
@lru_cache(maxsize=1)
def toolkit() -> types.ModuleType:
    """The generic method library from solve.sh (identical in every package)."""
    src = (DATASET / "dmaic-adb_c25-t3-s0-clean" / "solution" / "solve.sh").read_text()
    m = re.search(r"<<'PYEOF'\n(.*?)\nPYEOF", src, re.S)
    mod = types.ModuleType("oracle_analysis")
    mod.__file__ = "<solve.sh:oracle_analysis.py>"
    sys.modules[mod.__name__] = mod
    exec(compile(m.group(1), mod.__file__, "exec"), mod.__dict__)
    return mod


# --------------------------------------------------------------------------- steward
@lru_cache(maxsize=1)
def _steward_module() -> types.ModuleType:
    path = DATASET / "dmaic-adb_c25-t3-s0-clean" / "environment" / "dmaic_harbor" / \
        "steward_service.py.txt"
    spec = importlib.util.spec_from_loader("baked_steward_service", loader=None)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod                 # dataclasses look the module up by name
    exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
    return mod


def make_steward(task_dir: Path, workdir: Path):
    """A live steward for one task, writing audit + spill files under *workdir*."""
    SS = _steward_module()
    env = task_dir / "environment" / "task"
    (workdir / "data").mkdir(parents=True, exist_ok=True)
    audit = workdir / "steward-audit.jsonl"
    if audit.exists():
        audit.unlink()
    return SS.Steward(SS.load_config(env / "steward.json"), SS.load_blocks(env / "blocks.json"),
                      audit_path=audit, data_dir=workdir / "data")


# --------------------------------------------------------------------------- scoring
def score(task_dir: Path, workdir: Path):
    from dmaic_harbor import verify as VF
    return VF.score(str(task_dir / "tests" / "stage" / "truth.json"), str(workdir))


@lru_cache(maxsize=1)
def cases():
    from dmaic_harbor import v2_tasks as V
    return V.discover()


@lru_cache(maxsize=None)
def decision_points(case_id: str, seed: int) -> dict:
    """``{point_id: dp}`` on the oracle walk (same call as restraint_analysis.decisions)."""
    from dmaic_bench.v2 import harbor_truth as HT
    c = cases()[case_id]
    _b, res = c.generate(seed)
    nm = {k: tuple(c.methods_at(k, res)) for k in c.node_data}
    return {p["point_id"]: p for p in HT.decision_points(c.graph, res, nm, c.method_policy)}


def graded_decisions(case_id: str, seed: int, card: dict) -> list:
    """``[(point_id, kind, verdict, correct_branch)]`` from a scorecard's PQ details."""
    pts = decision_points(case_id, seed)
    pq = (card.get("scorecard") or card).get("pq") or {}
    out = []
    for det in pq.get("details") or []:
        if det.get("kind") != "decision_point":
            continue
        p = pts.get(det["point_id"])
        if not p:
            continue
        kind = "NO-GO" if is_stop_branch(p["correct_branch"]) else "GO"
        out.append((det["point_id"], kind, det.get("verdict"), p["correct_branch"]))
    return out


def summarise(records: list) -> dict:
    """records: [{case, seed, reward, decisions:[(pt, kind, verdict, branch)]}]."""
    import statistics
    from collections import defaultdict
    forks = defaultdict(lambda: {"NO-GO": [], "GO": []})
    n = {"NO-GO": [0, 0], "GO": [0, 0]}
    for r in records:
        for pt, kind, verdict, _b in r["decisions"]:
            ok = verdict == "correct"
            n[kind][0] += 1
            n[kind][1] += ok
            forks[(r["case"], pt)][kind].append(ok)
    matched = {k: v for k, v in forks.items() if v["NO-GO"] and v["GO"]}
    mn = {"NO-GO": [0, 0], "GO": [0, 0]}
    both = 0
    for v in matched.values():
        for kind in ("NO-GO", "GO"):
            mn[kind][0] += len(v[kind])
            mn[kind][1] += sum(v[kind])
        both += all(v["NO-GO"]) and all(v["GO"])
    return {
        "n_tasks": len(records),
        "mean_reward": statistics.fmean(r["reward"] for r in records) if records else 0.0,
        "solved_1.0": sum(r["reward"] >= 0.999 for r in records),
        "nogo_acc": (n["NO-GO"][1], n["NO-GO"][0]),
        "go_acc": (n["GO"][1], n["GO"][0]),
        "matched_nogo_acc": (mn["NO-GO"][1], mn["NO-GO"][0]),
        "matched_go_acc": (mn["GO"][1], mn["GO"][0]),
        "matched_forks_both_right": (both, len(matched)),
        "n_forks": len(forks),
    }


def fmt_frac(t) -> str:
    k, n = t
    return f"{k}/{n} ({100.0 * k / n:.1f}%)" if n else "0/0"
