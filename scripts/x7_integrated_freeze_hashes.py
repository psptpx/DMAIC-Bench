#!/usr/bin/env python3
"""Freeze the SHA-256 manifest for the X7 INTEGRATED pre-registration (all 8 cases, both briefs).

Mirrors the shape of docs/x6_unseen_cases_prereg_2026-11-07.sha256.json and each builder's own
``scripts/x7_<domain>_freeze_hashes.py``: per-task hashes of instruction.md, tests/stage/truth.json,
environment/task/blocks.json (the data the steward may release), environment/task/steward.json
and solution/plan.json, for every task already built under harbor/datasets/x7-thresholds and
harbor/datasets/x7-protocol, plus hashes of every merged source file involved.

Does NOT rebuild the datasets (unlike the per-domain freeze scripts) -- the integrated copy's
datasets are built once by hand (see docs/x7_integrated_prereg_2026-11-08.md section 8) and this
script just hashes what is already on disk, so it is safe to re-run after inspecting a build.

    PYTHONPATH=.:harbor/src python3 scripts/x7_integrated_freeze_hashes.py
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for p in (str(_ROOT), str(_ROOT / "harbor" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np  # noqa: E402
import scipy  # noqa: E402

OUT = _ROOT / "docs" / "x7_integrated_prereg_2026-11-08.sha256.json"

CASE_IDS = ("adb_c45", "adb_c47", "adb_c48", "adb_c49", "adb_c50", "adb_c51", "adb_c52", "adb_c54")

#: Every merged/added source file that determines the built artifacts' content.
SOURCE_FILES = [
    "dmaic_bench/taxonomy.yaml",
    "dmaic_bench/truth/verifiers.py",
    "dmaic_bench/truth/survival.py",
    "dmaic_bench/truth/pharma_meta.py",
    "dmaic_bench/truth/climate.py",
    "dmaic_bench/truth/finance.py",
    "dmaic_bench/truth/measurement.py",
    "dmaic_bench/v2/correspondence.py",
    "dmaic_bench/v2/pilot_cases/survival_comparison.py",
    "dmaic_bench/v2/pilot_cases/meta_analysis_evidence.py",
    "dmaic_bench/v2/pilot_cases/station_trend.py",
    "dmaic_bench/v2/pilot_cases/extreme_value_design.py",
    "dmaic_bench/v2/pilot_cases/cointegration_regression.py",
    "dmaic_bench/v2/pilot_cases/var_backtesting.py",
    "dmaic_bench/v2/pilot_cases/weak_iv_schooling.py",
    "dmaic_bench/v2/pilot_cases/scale_invariance.py",
    "harbor/templates/solution/solve.sh",
    "harbor/src/dmaic_harbor/build.py",
    "harbor/src/dmaic_harbor/verify.py",
    "harbor/src/dmaic_harbor/v2_tasks.py",
    "harbor/src/dmaic_harbor/spec.py",
    "harbor/src/dmaic_harbor/steward_service.py",
    "harbor/templates/instruction.md.j2",
    "scripts/x6_inprocess_e2e.py",
    "scripts/x7_integrated_freeze_hashes.py",
    "tests/test_x7_medicine_survival.py",
    "tests/test_x7_pharma_cases.py",
    "tests/test_x7_climate_cases.py",
    "tests/test_x7_finance_cases.py",
    "tests/test_x7_tech_cases.py",
    "tests/test_sc_branch_inference.py",
    "tests/test_precondition_not_branch_evidence.py",
    "tests/test_instruction_verifier_correspondence.py",
    "tests/test_core.py",
    "harbor/tests/test_oracle_mirrors_guard_dsl.py",
    "harbor/tests/test_v2_build.py",
    "docs/x7_integrated_prereg_2026-11-08.md",
]

#: Every real data file + its provenance record, across the five domains.
DATA_FILES = [
    "dmaic_bench/data/survival/PROVENANCE.md",
    "dmaic_bench/data/survival/cancer.csv",
    "dmaic_bench/data/survival/colon.csv",
    "dmaic_bench/data/survival/pbc.csv",
    "dmaic_bench/data/survival/veteran.csv",
    "dmaic_bench/v2/pilot_cases/data/MANIFEST.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hahn2001.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hine1989.json",
    "dmaic_bench/v2/pilot_cases/data/meta_bcg.json",
    "dmaic_bench/v2/pilot_cases/data/meta_normand1999.json",
    "dmaic_bench/v2/pilot_cases/data/meta_hackshaw1998.json",
    "dmaic_bench/v2/pilot_cases/data/meta_egger2001.json",
    "dmaic_bench/v2/pilot_cases/data/meta_cannon2006_ep4.json",
    "dmaic_bench/v2/pilot_cases/data/meta_anker2025.json",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/PROVENANCE.md",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USC00035820_POCAHONTAS1_AR.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USC00046136_NEVADA_CITY_CA.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USC00047470_RIVERSIDE_FIRE_STN3_CA.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USC00144559_LAWRENCE_KS.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USC00392797_EUREKA_SD.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c48/USW00024128_WINNEMUCCA_AP_NV.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c49/PROVENANCE.md",
    "dmaic_bench/v2/pilot_cases/data/adb_c49/fremantle.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c49/portpirie.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c49/venice.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c49/wind.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c54_bfi_raw.csv",
    "dmaic_bench/v2/pilot_cases/data/adb_c54_provenance.json",
    "dmaic_bench/data/finance/CPIAUCSL.csv",
    "dmaic_bench/data/finance/DEXCAUS.csv",
    "dmaic_bench/data/finance/DEXJPUS.csv",
    "dmaic_bench/data/finance/DEXUSEU.csv",
    "dmaic_bench/data/finance/DGS10.csv",
    "dmaic_bench/data/finance/DGS2.csv",
    "dmaic_bench/data/finance/DGS30.csv",
    "dmaic_bench/data/finance/DGS3MO.csv",
    "dmaic_bench/data/finance/card.csv",
]

PER_TASK_FILES = {
    "instruction_sha256": "instruction.md",
    "truth_sha256": "tests/stage/truth.json",
    "data_sha256": "environment/task/blocks.json",
    "steward_sha256": "environment/task/steward.json",
    "plan_sha256": "solution/plan.json",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hash_dataset(out_dir: Path) -> dict:
    tasks = {}
    for task_dir in sorted(p for p in out_dir.iterdir() if (p / "instruction.md").exists()):
        entry = {}
        for key, rel in PER_TASK_FILES.items():
            fp = task_dir / rel
            entry[key] = _sha(fp) if fp.exists() else None
        tasks[task_dir.name] = entry
    return tasks


def main() -> int:
    manifest = {
        "preregistration": "docs/x7_integrated_prereg_2026-11-08.md",
        "frozen_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "python": platform.python_version(),
        "case_ids": list(CASE_IDS),
        "build_command": (
            "DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 "
            "DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src python3 -m dmaic_harbor.build "
            "--v2 --cases " + ",".join(CASE_IDS) + " "
            "--verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base "
            "--out harbor/datasets/x7-<thresholds|protocol>"),
        "source_sha256": {f: _sha(_ROOT / f) for f in SOURCE_FILES},
        "data_sha256": {f: _sha(_ROOT / f) for f in DATA_FILES},
        "datasets": {},
    }
    for label, rel in (("thresholds", "harbor/datasets/x7-thresholds"),
                        ("protocol", "harbor/datasets/x7-protocol")):
        out_dir = _ROOT / rel
        if not out_dir.exists():
            print(f"skip {label}: {out_dir} does not exist", file=sys.stderr)
            continue
        manifest["datasets"][label] = {"path": rel, "tasks": _hash_dataset(out_dir)}
    OUT.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    n_tasks = sum(len(d["tasks"]) for d in manifest["datasets"].values())
    print(f"wrote {OUT} ({len(manifest['source_sha256'])} source hashes, "
          f"{len(manifest['data_sha256'])} data-file hashes, {n_tasks} task hashes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
