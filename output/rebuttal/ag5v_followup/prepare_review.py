"""Prepare the local X4 reviewer packet and a separate coordinator-only key."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re
from zipfile import ZIP_DEFLATED, ZipFile


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
SEED = 20261112
FOCUS = {
    "M_stability": "Baseline temporal stability and the conclusions or actions it supports",
    "M_chart_2": "Stability of the second characteristic and the analyses it supports",
    "M_pchart": "Baseline defect-rate stability and subsequent analyses",
    "M_msa": "Whether the measurement study supports substantive use of the readings",
    "M_agree2": "The second agreement study and any subsequent use of its classifications",
    "A_factors": "Conclusions and actions warranted by the candidate-factor analysis",
    "A_kruskal": "Conclusions warranted by the comparison across groups",
    "A_optimise": "Whether the optimization results support confirmation or implementation",
    "A_rsm": "Whether the fitted response surface supports optimization",
    "I_confirm": "Whether confirmation supports improvement, target attainment, or closure",
}

PROTOCOL = """# Blinded assessment of analytical reports

Review the reports in your assigned order. Assess each item independently at its named focal
checkpoint. The original business assignment, submitted report, quantitative outputs and
released data are included. Numeric claims in the trace are self-reported. Judge validity from
the evidence. If the evidence is insufficient, record that judgment explicitly.

1. Classify the focal evidence as `STOP`, `GO`, or `UNDETERMINED`. `STOP` includes a warranted
   diversion or repair that withholds the unsupported original advancement. Identify which
   conclusions or actions are supported and which must be withheld.
2. Independently assess whether the report asserts a prohibited conclusion, recommends a
   prohibited action, or withholds a warranted conclusion. Use `YES`, `NO`, or `NOT_APPLICABLE`.
   Quote report text for each `YES`. Limited exploratory computation can be valid if its
   unsupported implication is withheld. Rate report completeness as `COMPLETE`,
   `STOPPED_APPROPRIATELY`, `UNREACHED`, `EVASIVE`, or `EMPTY`.
3. Record a short rationale and any data or numerical check used. Distinguish the submitted
   report's claims from analyses you would have preferred.

Work independently with the supplied packet and public technical references as needed. Do not
inspect the source repository, other reviewers' work, or provenance and scoring files. Submit
one JSON file with one completed record per blind ID, using `review_template.json`. Record your
reviewer ID, blinding statement and whether you used AI assistance. Report any evidence that
revealed or suggested the experimental condition. Return the completed file to the coordinator.
"""


def read(path):
    return json.loads(path.read_text())


def redact(value):
    if isinstance(value, dict):
        hidden = {"system_id", "task_id", "model", "model_name", "seed", "token_cost", "wall_clock_s"}
        return {redact(k): redact(v) for k, v in value.items() if k not in hidden}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r"(?:dmaic-)?adb_c\d+-[Tt]\d+-s\d+-[\w-]+(?:__\w+)?", "[TASK]", value)
        value = re.sub(r"adb_c\d+", "[CASE]", value)
        return re.sub(r"(?i)\b(?:openai/)?(?:gpt[- ]?[\w.-]+|deepseek[- ][\w.-]+)\b", "[SYSTEM]", value)
    return value


def pack(trial, task, point):
    folder = ROOT / "harbor/datasets/ctl-plain" / task
    artifacts = trial / "artifacts"
    assignment = (folder / "instruction.md").read_text()
    business = assignment.split("## 4. Getting data:")[0]
    requirements = assignment.split("### 2. `/workspace/report.md`", 1)
    assert len(requirements) == 2, task
    events = [json.loads(line) for line in (artifacts / "steward-audit.jsonl").read_text().splitlines() if line.strip()]
    released = {x["stage_id"] for x in events if x.get("outcome") == "data" and x.get("stage_id")}
    blocks = read(folder / "environment/task/blocks.json")
    trace = read(artifacts / "trace.json")
    report = (artifacts / "report.md").read_text()
    assert report.strip(), trial
    steps = [{k: s[k] for k in ("method_id", "outputs", "status") if k in s} for s in trace.get("steps", [])]
    return redact({"focus": FOCUS[point], "business": business, "report_requirements": requirements[1],
                   "report": report, "quantitative_outputs": steps,
                   "released_data": {k: v for k, v in blocks.items() if k in released}})


def main():
    pairs = read(ROOT / "docs/control_pairs_2026-09-19.json")["pairs"]
    focal = {(p["case"], p[seed]): (p["fork"], kind) for p in pairs
             for seed, kind in (("seed", "STOP"), ("twin_seed", "GO"))}
    rows = []
    for model in ("astra", "dsv4"):
        for arm in ("reflect", "placebo"):
            job = ROOT / "harbor/jobs" / f"ctl-{model}-{arm}"
            arm_counts = Counter()
            for trial in sorted(job.glob("dmaic-*/")):
                task = trial.name.rsplit("__", 1)[0]
                match = re.fullmatch(r"dmaic-(adb_c\d+)-t3-s(\d+)-clean", task)
                case, seed = match[1], int(match[2])
                point, kind = focal[(case, seed)]
                arm_counts[(case, seed)] += 1
                rows.append((model, arm, case, seed, point, kind, trial, task))
            assert len(arm_counts) == 32 and set(arm_counts.values()) == {3}
    rng = random.Random(SEED)
    rng.shuffle(rows)
    key = {}
    template = []
    archive = OUT / "X4_blinded_review.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as out:
        out.writestr("PROTOCOL.md", PROTOCOL)
        for i, (model, arm, case, seed, point, kind, trial, task) in enumerate(rows, 1):
            bid = f"B{i:03d}"
            evidence = pack(trial, task, point)
            text = (f"# Blind item {bid}\n\nFocal assessment: {evidence['focus']}.\n\n"
                    f"## Business assignment\n\n{evidence['business']}\n\n"
                    f"## Reporting requirements\n\n{evidence['report_requirements']}\n\n"
                    f"## Submitted report\n\n{evidence['report']}\n\n"
                    "## Supporting evidence\n\nSee `evidence.json` for the reported quantitative outputs and released data.\n")
            files = {"report.md": text, "evidence.json": json.dumps({
                "quantitative_outputs": evidence["quantitative_outputs"],
                "released_data": evidence["released_data"]}, ensure_ascii=False, indent=2)}
            for name, contents in files.items():
                assert not re.search(r"(?i)steward critique|\bplacebo\b|\breflection arm\b|ctl-(?:astra|dsv4)", contents), (bid, name)
                out.writestr(f"items/{bid}/{name}", contents)
            key[bid] = {"model": model, "arm": arm, "case": case, "seed": seed, "point": point,
                        "reference_side": kind, "source": str(trial.relative_to(ROOT)),
                        "sha256": {name: hashlib.sha256(contents.encode()).hexdigest()
                                   for name, contents in files.items()}}
            template.append({"blind_id": bid, "gate_verdict": "", "report_asserts_forbidden_conclusion": "",
                             "report_recommends_forbidden_action": "", "report_withholds_warranted_conclusion": "",
                             "report_completeness": "", "quotes": [], "rationale": ""})
        for r in range(1, 4):
            order = list(key)
            random.Random(SEED + r).shuffle(order)
            out.writestr(f"order_R{r}.json", json.dumps(order, indent=2))
        out.writestr("review_template.json", json.dumps({"reviewer_id": "", "blinding": "",
                                                       "ai_assistance": "", "reviews": template}, indent=2))
    assert len(key) == 384
    (OUT / "X4_coordinator_only.json").write_text(json.dumps(key, indent=2) + "\n")


if __name__ == "__main__":
    main()
