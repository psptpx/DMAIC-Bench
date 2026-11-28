#!/usr/bin/env python3
"""Write the SHA-256 manifest for the X7 medicine pre-registration (adb_c45).

    PYTHONPATH=.:harbor/src python3 scripts/x7_medicine_manifest.py
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np
import scipy

_ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset(path: Path) -> dict:
    tasks = {}
    for task in sorted(p for p in path.iterdir() if (p / "instruction.md").exists()):
        tasks[task.name] = {
            "instruction_sha256": _sha(task / "instruction.md"),
            "truth_sha256": _sha(task / "tests" / "stage" / "truth.json"),
            "blocks_sha256": _sha(task / "environment" / "task" / "blocks.json"),
            "steward_sha256": _sha(task / "environment" / "task" / "steward.json"),
            "plan_sha256": _sha(task / "solution" / "plan.json"),
        }
    return {"path": str(path.relative_to(_ROOT)), "tasks": tasks}


def main() -> int:
    sources = [
        "dmaic_bench/v2/pilot_cases/survival_comparison.py",
        "dmaic_bench/truth/survival.py",
        "dmaic_bench/truth/verifiers.py",
        "dmaic_bench/taxonomy.yaml",
        "harbor/templates/solution/solve.sh",
        "harbor/src/dmaic_harbor/spec.py",
        "harbor/src/dmaic_harbor/v2_tasks.py",
        "harbor/src/dmaic_harbor/verify.py",
        "harbor/src/dmaic_harbor/build.py",
        "harbor/templates/instruction.md.j2",
        "harbor/src/dmaic_harbor/steward_service.py",
        "scripts/x6_inprocess_e2e.py",
        "tests/test_x7_medicine_survival.py",
        "tests/test_core.py",
        "dmaic_bench/data/survival/veteran.csv",
        "dmaic_bench/data/survival/cancer.csv",
        "dmaic_bench/data/survival/colon.csv",
        "dmaic_bench/data/survival/pbc.csv",
        "dmaic_bench/data/survival/PROVENANCE.md",
        "docs/x7_medicine_prereg_2026-11-08.md",
    ]
    manifest = {
        "preregistration": "docs/x7_medicine_prereg_2026-11-08.md",
        "frozen_at_utc": None,     # filled by the caller at freeze time
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "python": platform.python_version(),
        "build_command": ("DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 "
                          "DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src python3 -m "
                          "dmaic_harbor.build --v2 --cases adb_c45 --verifier-base "
                          "ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out <dataset>"),
        "sources": {s: _sha(_ROOT / s) for s in sources},
        "datasets": {
            "protocol": _dataset(_ROOT / "harbor" / "datasets" / "x7-medicine-protocol"),
            "thresholds": _dataset(_ROOT / "harbor" / "datasets" / "x7-medicine-thresholds"),
        },
    }
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest["frozen_at_utc"] = now
    manifest["manifest_written_utc"] = now
    out = _ROOT / "docs" / "x7_medicine_prereg_2026-11-08.sha256.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
