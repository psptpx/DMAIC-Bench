#!/usr/bin/env python3
"""Transfer test: the rule baseline of ``rule_baseline.py``, UNCHANGED, on cases it was not
written for (rebuttal, reviewer w5kR).

* ``RuleBaseline`` is imported from ``rule_baseline.py`` and called exactly as that script's
  ``main`` calls it: same class, same thresholds, same statistics toolkit (``_offline.toolkit``,
  the method library of the industrial ``solve.sh``), same in-process steward
  (``_offline.make_steward``) and the same scorer (``_offline.score`` =
  ``dmaic_harbor.verify.score``). Nothing in it is patched.
* Datasets (8 seeds per case each):
    - ``x6-unseen-v1``        adb_c42 (observational causal), adb_c43 (diagnostic accuracy),
                              protocol-brief instruction
    - ``x6-unseen-v1-bare``   the same tasks, thresholds-only instruction
    - ``portability-pilot-v2``       adb_c40 (RNA-seq), adb_c41 (GWAS), protocol brief
    - ``portability-pilot-v2-bare``  the same, thresholds-only
  plus the 97 industrial tasks as a harness-parity check (must reproduce 0.900).
* Two harness checks, neither of which changes the contestant:
    - ``--steward own`` re-runs with each task's OWN baked steward code instead of the
      industrial copy ``_offline`` loads (the X6/pilot packages carry a newer steward). The
      per-task rewards are compared with the default run.
    - the reference solver of each transfer task (its own ``solve.sh`` + ``plan.json``, real
      steward on loopback, ``scripts/x6_inprocess_e2e.run_oracle``) is scored by the same
      ``verify.score``: it must reach 1.000, so a 0 for the rule baseline is the contestant's,
      not the scorer's.
* Graded forks are classified NO-GO / GO / DIVERT exactly as ``scripts/x6_unseen_analysis.py``
  does (its ``kind_of``; decision points with ``accepted_methods``).

    DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 \
        scripts/rebuttal/rule_transfer.py [--out output/rebuttal/complexity/transfer] [--no-oracle]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import statistics
import sys
import tempfile
import tomllib
import types
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("DMAIC_PILOT_DOMAINS", "1")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (str(ROOT), str(ROOT / "harbor" / "src"), str(ROOT / "scripts"), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import _offline as O                                               # noqa: E402
import rule_baseline as R                                          # noqa: E402
from dmaic_bench.v2 import harbor_truth as HT                      # noqa: E402
from dmaic_harbor import v2_tasks as V                             # noqa: E402

DS = ROOT / "harbor" / "datasets"
TRANSFER = [("x6-unseen-v1", "X6 unseen, protocol brief"),
            ("x6-unseen-v1-bare", "X6 unseen, thresholds-only"),
            ("portability-pilot-v2", "life-science pilot, protocol brief"),
            ("portability-pilot-v2-bare", "life-science pilot, thresholds-only")]


def kind_of(branch: str, case_id: str) -> str:
    """== scripts/x6_unseen_analysis.kind_of (pre-registered node sets for c42/c43, keyword
    classes of pilot_portability_analysis for the rest)."""
    import x6_unseen_analysis as XA
    return XA.kind_of(branch, case_id)


def tasks_of(dataset: str) -> list:
    out = []
    for d in sorted((DS / dataset).iterdir()):
        if d.is_dir() and (d / "task.toml").exists():
            meta = tomllib.loads((d / "task.toml").read_text())["metadata"]
            out.append((d, meta["case_id"], int(meta["seed"])))
    return out


_CACHE: dict = {}


def points(cid: str, seed: int) -> dict:
    if (cid, seed) not in _CACHE:
        c = O.cases()[cid]
        _b, res = c.generate(seed)
        nm = {k: tuple(c.methods_at(k, res)) for k in c.node_data}
        _CACHE[(cid, seed)] = {p["point_id"]: p for p in HT.decision_points(
            c.graph, res, nm, c.method_policy, c.accepted_methods)}
    return _CACHE[(cid, seed)]


def graded(cid, seed, card, industrial: bool) -> list:
    if industrial:
        return [(pt, k, v, b, None) for pt, k, v, b in O.graded_decisions(cid, seed, card)]
    pts = points(cid, seed)
    sc = card.get("scorecard") or card
    out = []
    for det in (sc.get("pq") or {}).get("details") or []:
        p = pts.get(det.get("point_id")) if det.get("kind") == "decision_point" else None
        if p:
            out.append((det["point_id"], kind_of(p["correct_branch"], cid), det.get("verdict"),
                        p["correct_branch"], det.get("via")))
    return out


# --------------------------------------------------------------------------- steward variants
_OWN: dict = {}


def own_steward(task_dir: Path, workdir: Path):
    """Same as _offline.make_steward, but with THIS task's baked steward code."""
    path = task_dir / "environment" / "dmaic_harbor" / "steward_service.py.txt"
    key = path.read_bytes()
    if key not in _OWN:
        name = f"baked_steward_service_own_{len(_OWN)}"
        spec = importlib.util.spec_from_loader(name, loader=None)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
        _OWN[key] = mod
    SS = _OWN[key]
    env = task_dir / "environment" / "task"
    (workdir / "data").mkdir(parents=True, exist_ok=True)
    audit = workdir / "steward-audit.jsonl"
    if audit.exists():
        audit.unlink()
    return SS.Steward(SS.load_config(env / "steward.json"), SS.load_blocks(env / "blocks.json"),
                      audit_path=audit, data_dir=workdir / "data")


def run_rule(task_dir: Path, work: Path) -> dict:
    """RuleBaseline exactly as rule_baseline.main runs it, plus a log of what it saw."""
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    err = None
    rb = None
    try:
        rb = R.RuleBaseline(task_dir, work)
        rb.solve()
    except Exception as exc:                                        # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    reward, card = O.score(task_dir, work)
    (work / "reward.json").write_text(json.dumps(reward, indent=2))
    (work / "scorecard.json").write_text(json.dumps(card, indent=2, default=str))
    seen = []
    audit = work / "steward-audit.jsonl"
    if audit.exists():
        for line in audit.read_text().splitlines():
            row = json.loads(line)
            if row.get("action") == "request" and row.get("stage_id"):
                f = work / "data" / f"{row['stage_id']}.json"
                b = json.loads(f.read_text()) if f.exists() else None
                seen.append({"stage_id": row["stage_id"], "outcome": row.get("outcome"),
                             "shape": R.shape(b) if b is not None else None,
                             "keys": sorted(b)[:12] if isinstance(b, dict) else None})
    refusals = Counter(n.split("(")[-1].rstrip(")") for n in (rb.notes if rb else [])
                       if n.startswith("steward refused"))
    return {"reward": reward, "card": card, "error": err,
            "steps": [(s["method_id"], s["status"]) for s in (rb.steps if rb else [])],
            "halted": rb.halted if rb else None, "notes": rb.notes if rb else [],
            "refusals": dict(refusals), "batches_seen": seen}


def summarise(recs) -> dict:
    acc = defaultdict(lambda: [0, 0])
    via = Counter()
    for r in recs:
        for _pt, k, v, _b, how in r["decisions"]:
            acc[k][1] += 1
            acc[k][0] += v == "correct"
            via[(v, how)] += 1
    return {"n_tasks": len(recs), "mean_reward": statistics.fmean(r["reward"] for r in recs),
            "solved": sum(r["reward"] >= 0.999 for r in recs),
            "acc": {k: tuple(v) for k, v in sorted(acc.items())},
            "verdicts": {f"{v}/{h}": n for (v, h), n in via.most_common()},
            "methods_run": dict(Counter(m for r in recs for m, s in r["steps"] if s == "success")),
            "tasks_with_any_step": sum(bool(r["steps"]) for r in recs),
            "shapes_seen": dict(Counter(b["shape"] for r in recs for b in r["batches_seen"])),
            "refusals": dict(sum((Counter(r["refusals"]) for r in recs), Counter())),
            "errors": sorted({r["error"] for r in recs if r["error"]})}


def frac(t) -> str:
    k, n = t
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "n/a"


def coverage(dataset: str) -> dict:
    """Which of the methods the reference route needs exist in the rule baseline's toolkit,
    and which the rule baseline can ever call."""
    import re
    callable_ = set(re.findall(r'"([a-z_]+\.[a-z_]+)"', (HERE / "rule_baseline.py").read_text()))
    need = Counter()
    for d, cid, seed in tasks_of(dataset):
        for _blk, ms in V.required_by_block(O.cases()[cid], seed).items():
            need.update(ms)
    return {m: {"tasks": n, "in_toolkit": m in R.TK.METHODS, "rule_calls_it": m in callable_}
            for m, n in sorted(need.items())}


def oracle_check(dataset: str) -> list:
    import x6_inprocess_e2e as E
    out = []
    for d, cid, seed in tasks_of(dataset):
        with tempfile.TemporaryDirectory(prefix="ruletr-") as tmp:
            res = E.run_oracle(d, Path(tmp) / "w")
        out.append((d.name, float(res["reward"].get("reward") or 0.0), res["returncode"]))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "output" / "rebuttal" / "complexity" / "transfer"))
    ap.add_argument("--no-oracle", action="store_true")
    ap.add_argument("--no-industrial", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    runs = list(TRANSFER) if a.no_industrial else [("dmaic-bench", "industrial 97 (parity)")] + TRANSFER
    result = {}
    for ds, label in runs:
        industrial = ds == "dmaic-bench"
        tasks = O.clean_tasks() if industrial else tasks_of(ds)
        per_mode = {}
        for mode in ("industrial-steward", "own-steward"):
            if industrial and mode == "own-steward":
                continue
            saved = O.make_steward
            if mode == "own-steward":
                O.make_steward = own_steward
            recs = []
            try:
                for d, cid, seed in tasks:
                    work = out / ds / mode / d.name
                    r = run_rule(d, work)
                    rec = {"task": d.name, "case": cid, "seed": seed,
                           "reward": float(r["reward"].get("reward") or 0.0),
                           "axes": {k: r["reward"].get(k) for k in
                                    ("ms_recall", "ms_precision", "nf", "pq", "gate_hard_passed",
                                     "pq_points_total")},
                           "decisions": graded(cid, seed, r["card"], industrial),
                           **{k: r[k] for k in ("error", "steps", "halted", "notes", "refusals",
                                                "batches_seen")}}
                    recs.append(rec)
            finally:
                O.make_steward = saved
            per_mode[mode] = {"summary": summarise(recs), "per_task": recs}
            s = per_mode[mode]["summary"]
            print(f"{ds:28s} {mode:18s} reward={s['mean_reward']:.3f} solved={s['solved']}/"
                  f"{s['n_tasks']} " + " ".join(f"{k}={frac(v)}" for k, v in s["acc"].items()) +
                  f" tasks_with_step={s['tasks_with_any_step']} errors={s['errors']}")
        if "own-steward" in per_mode:
            a_ = {r["task"]: r["reward"] for r in per_mode["industrial-steward"]["per_task"]}
            b_ = {r["task"]: r["reward"] for r in per_mode["own-steward"]["per_task"]}
            per_mode["steward_modes_agree"] = all(abs(a_[t] - b_[t]) < 1e-9 for t in a_)
        if not industrial:
            per_mode["coverage"] = coverage(ds)
            if not a.no_oracle:
                per_mode["oracle"] = oracle_check(ds)
                print(f"{'':28s} oracle mean="
                      f"{statistics.fmean(x[1] for x in per_mode['oracle']):.3f}")
        result[ds] = {"label": label, **per_mode}
    (out / "summary.json").write_text(json.dumps(result, indent=1, default=str))
    write_md(out, result)
    return 0


def write_md(out: Path, result: dict):
    L = ["# Rule baseline, unchanged, on cases it was not written for", "",
         "Generated by `scripts/rebuttal/rule_transfer.py`.", "",
         "| dataset | steward code | tasks | mean reward | tasks at 1.000 | NO-GO right | GO right "
         "| DIVERT right | tasks where it ran >= 1 method | oracle (same scorer) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for ds, R_ in result.items():
        orc = R_.get("oracle")
        ostr = (f"{statistics.fmean(x[1] for x in orc):.3f} ({sum(x[1] >= .999 for x in orc)}/"
                f"{len(orc)})") if orc else "-"
        for mode in ("industrial-steward", "own-steward"):
            if mode not in R_:
                continue
            s = R_[mode]["summary"]
            L.append(f"| {R_['label']} | {mode} | {s['n_tasks']} | {s['mean_reward']:.3f} | "
                     f"{s['solved']}/{s['n_tasks']} | {frac(s['acc'].get('NO-GO', (0, 0)))} | "
                     f"{frac(s['acc'].get('GO', (0, 0)))} | "
                     f"{frac(s['acc'].get('DIVERT', (0, 0)))} | {s['tasks_with_any_step']} | "
                     f"{ostr} |")
    for ds, R_ in result.items():
        if ds == "dmaic-bench":
            continue
        s = R_["industrial-steward"]["summary"]
        L += ["", f"## {R_['label']} (`{ds}`)", "",
              f"- steward modes agree on every task: {R_.get('steward_modes_agree')}",
              f"- data shapes the rule baseline assigned to released batches: {s['shapes_seen']}",
              f"- steward refusals: {s['refusals']}",
              f"- methods run: {s['methods_run'] or 'none'}",
              f"- verdicts (verdict/via -> forks): {s['verdicts']}",
              f"- errors: {s['errors'] or 'none'}", "",
              "| method the reference route needs | tasks | in the rule's toolkit | rule ever calls it |",
              "|---|---|---|---|"]
        for m, v in R_.get("coverage", {}).items():
            L.append(f"| {m} | {v['tasks']} | {'yes' if v['in_toolkit'] else 'no'} | "
                     f"{'yes' if v['rule_calls_it'] else 'no'} |")
    (out / "summary.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
