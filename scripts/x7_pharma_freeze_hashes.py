#!/usr/bin/env python3
"""Freeze the SHA-256 manifest for the X7 pharma pre-registration (adb_c47).

Mirrors the shape of docs/x6_unseen_cases_prereg_2026-11-07.sha256.json: hashes of every source
file involved, of the eight real data files and their MANIFEST, and of instruction.md /
tests/stage/truth.json for every built task under both briefs.

    DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src \
        python3 scripts/x7_pharma_freeze_hashes.py
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np  # noqa: E402
import scipy  # noqa: E402

CASE_ID = "adb_c47"
OUT = _ROOT / "docs" / "x7_pharma_prereg_2026-11-08.sha256.json"

SOURCE_FILES = [
    "dmaic_bench/v2/pilot_cases/meta_analysis_evidence.py",
    "dmaic_bench/truth/pharma_meta.py",
    "dmaic_bench/truth/verifiers.py",
    "dmaic_bench/taxonomy.yaml",
    "dmaic_bench/v2/correspondence.py",
    "harbor/templates/solution/solve.sh",
    "harbor/src/dmaic_harbor/build.py",
    "harbor/src/dmaic_harbor/verify.py",
    "harbor/src/dmaic_harbor/v2_tasks.py",
    "harbor/src/dmaic_harbor/spec.py",
    "harbor/src/dmaic_harbor/steward_service.py",
    "harbor/templates/instruction.md.j2",
    "scripts/x6_inprocess_e2e.py",
    "tests/test_x7_pharma_cases.py",
    "tests/test_sc_branch_inference.py",
    "tests/test_precondition_not_branch_evidence.py",
    "tests/test_core.py",
    "docs/x7_pharma_prereg_2026-11-08.md",
    "dmaic_bench/v2/pilot_cases/data/MANIFEST.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hahn2001.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hine1989.json",
    "dmaic_bench/v2/pilot_cases/data/meta_bcg.json",
    "dmaic_bench/v2/pilot_cases/data/meta_normand1999.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hackshaw1998.json",
    "dmaic_bench/v2/pilot_cases/data/meta_egger2001.json",
    "dmaic_bench/v2/pilot_cases/data/meta_cannon2006_ep4.json",
    "dmaic_bench/v2/pilot_cases/data/meta_anker2025.json",
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _build(brief: str, out_dir: Path) -> None:
    os.environ["DMAIC_PILOT_BRIEF"] = brief
    os.environ["DMAIC_PILOT_DOMAINS"] = "1"
    os.environ["DMAIC_BENCH_PUBLIC_IDENTITY"] = "1"
    from dmaic_harbor import build as B
    B.build_v2(out_dir, cases=[CASE_ID],
               verifier_base="ghcr.io/dmaic-bench/verifier:0.2.0-x7-base")


def main() -> int:
    manifest = {
        "preregistration": "docs/x7_pharma_prereg_2026-11-08.md",
        "frozen_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "python": platform.python_version(),
        "build_command": (
            "DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 "
            "DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src python3 -m dmaic_harbor.build "
            "--v2 --cases adb_c47 --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base "
            "--out <dataset>"),
        "sources": {f: _sha(_ROOT / f) for f in SOURCE_FILES},
        "datasets": {},
    }
    with tempfile.TemporaryDirectory(prefix="x7-pharma-freeze-") as tmp:
        for brief, label, path_hint in (("protocol", "protocol", "harbor/datasets/x7-pharma"),
                                        ("thresholds", "thresholds",
                                         "harbor/datasets/x7-pharma-bare")):
            out_dir = Path(tmp) / label
            _build(brief, out_dir)
            tasks = {}
            for task in sorted(p for p in out_dir.iterdir() if (p / "instruction.md").exists()):
                tasks[task.name] = {
                    "instruction_sha256": _sha(task / "instruction.md"),
                    "truth_sha256": _sha(task / "tests" / "stage" / "truth.json"),
                }
            manifest["datasets"][label] = {"path": path_hint, "tasks": tasks}
    OUT.write_text(json.dumps(manifest, indent=4) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(manifest['sources'])} source hashes, "
          f"{sum(len(d['tasks']) for d in manifest['datasets'].values())} task hashes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
