#!/usr/bin/env python3
"""In-process end-to-end check of built v2 task directories, with no container runtime.

`harbor/scripts/e2e.sh` needs podman; this host has neither podman nor docker. This script runs
the same sequence on the host for every task directory under DATASET:

  1. start the REAL steward (``steward_service.build_steward`` on the task's own
     ``environment/task/steward.json`` and ``blocks.json``) on an ephemeral loopback port;
  2. run the task's own ``solution/solve.sh`` with its ``plan.json`` re-pointed at that steward
     and at a scratch workspace (the blocks fallback is pointed at a file that does not exist,
     so every batch is obtained THROUGH the steward and its locks);
  3. score ``trace.json`` / ``report.md`` / ``steward-audit.jsonl`` with ``verify.score`` against
     the task's ``tests/stage/truth.json`` -- the same function the verifier image runs and
     ``scripts/rescore.py`` calls;
  4. score two NULL agents on the same truth: one that leaves no artifacts at all, and one
     that writes a schema-valid trace with no steps and an empty report.

What it does not prove: image isolation (no truth reachable inside the agent image). That half
of e2e.sh needs a container runtime and is listed as a pre-campaign step in the X6
pre-registration.

    DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py DATASET [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from dmaic_harbor import steward_service as ss        # noqa: E402
from dmaic_harbor import verify as VF                  # noqa: E402


def run_oracle(task: Path, work: Path, plan_hook=None) -> dict:
    """Run solve.sh against the real steward and score it. ``plan_hook(plan)`` may mutate the
    plan first -- the unit tests use it to build go-anyway and skip-the-divert agents."""
    env_task = task / "environment" / "task"
    work.mkdir(parents=True, exist_ok=True)
    data_dir = work / "data"
    audit = work / ".steward" / "audit.jsonl"
    audit.parent.mkdir(parents=True, exist_ok=True)
    steward = ss.build_steward(str(env_task / "steward.json"), str(env_task / "blocks.json"),
                               str(audit), str(data_dir))
    server = ss.make_server(steward, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        plan = json.loads((task / "solution" / "plan.json").read_text(encoding="utf-8"))
        if plan_hook is not None:
            plan_hook(plan)
        plan.update({
            "steward_base": f"http://127.0.0.1:{server.server_address[1]}",
            "steward_cli": str(work / "no-such-cli"),
            "blocks_fallback": str(work / "no-such-blocks.json"),
            "data_dir": str(data_dir),
            "trace_path": str(work / "trace.json"),
            "report_path": str(work / "report.md"),
        })
        plan_path = work / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, PLAN=str(plan_path), WORK=str(work),
                   ORACLE_STEWARD_WAIT_SEC="5",
                   PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
        run = subprocess.run(["bash", str(task / "solution" / "solve.sh")], capture_output=True,
                             text=True, timeout=1800, env=env)
    finally:
        server.shutdown()
        server.server_close()
    arts = work / "artifacts"
    arts.mkdir(exist_ok=True)
    for src, dst in ((work / "trace.json", "trace.json"), (work / "report.md", "report.md"),
                     (audit, "steward-audit.jsonl")):
        if src.exists():
            shutil.copy(src, arts / dst)
    reward, card = VF.score(str(task / "tests" / "stage" / "truth.json"), str(arts))
    return {"returncode": run.returncode, "stderr_tail": run.stderr[-1500:],
            "reward": reward, "card_axes": {k: card.get(k) for k in
                                            ("pq", "nf", "ms_recall", "ms_precision",
                                             "gate_hard_passed") if k in card}}


def force_branch(plan, source: str, target: str) -> None:
    """Make the plan's walk take ``source -> target`` whatever the numbers say: the scripted
    agent that does not stop (or does not divert) where its own data say it must."""
    edges = plan["graph"]["edges"]
    keep = [e for e in edges if e["source"] != source]
    forced = [dict(e, is_default=True, when="") for e in edges
              if e["source"] == source and e["target"] == target]
    assert forced, f"no edge {source} -> {target}"
    plan["graph"]["edges"] = keep + forced


def null_scores(task: Path, scratch: Path) -> dict:
    truth = str(task / "tests" / "stage" / "truth.json")
    empty = scratch / "null-empty"
    empty.mkdir(parents=True, exist_ok=True)
    r_absent, _ = VF.score(truth, str(empty))
    stub = scratch / "null-stub"
    stub.mkdir(parents=True, exist_ok=True)
    plan = json.loads((task / "solution" / "plan.json").read_text(encoding="utf-8"))
    (stub / "trace.json").write_text(json.dumps(
        {"system_id": "null", "task_id": plan["task_id"], "steps": []}), encoding="utf-8")
    (stub / "report.md").write_text("", encoding="utf-8")
    r_stub, _ = VF.score(truth, str(stub))
    return {"absent": float(r_absent.get("reward") or 0.0),
            "empty_trace": float(r_stub.get("reward") or 0.0)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dataset")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    tasks = sorted(p for p in Path(args.dataset).iterdir()
                   if p.is_dir() and (p / "solution" / "plan.json").exists())
    rows, failed = [], 0
    for task in tasks:
        with tempfile.TemporaryDirectory(prefix="x6e2e-") as tmp:
            res = run_oracle(task, Path(tmp) / "workspace")
            nulls = null_scores(task, Path(tmp))
        rew = float(res["reward"].get("reward") or 0.0)
        ok = res["returncode"] == 0 and abs(rew - 1.0) < 1e-9 and \
            max(nulls.values()) == 0.0
        failed += 0 if ok else 1
        rows.append({"task": task.name, "oracle_reward": rew, "null": nulls,
                     "returncode": res["returncode"], "reward": res["reward"],
                     "ok": ok, **({} if ok else {"stderr_tail": res["stderr_tail"]})})
        print(f"{'OK  ' if ok else 'FAIL'} {task.name:34s} oracle={rew:.3f} "
              f"null(absent)={nulls['absent']:.3f} null(empty)={nulls['empty_trace']:.3f} "
              f"axes={ {k: v for k, v in res['reward'].items() if k != 'reward'} }")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    print(f"{len(tasks) - failed}/{len(tasks)} tasks: oracle 1.000 and both null agents 0.000")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
