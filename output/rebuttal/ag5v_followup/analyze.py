"""Read retained X2 and X4 trials. Write the aG5v follow-up evidence as JSON."""

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "harbor/src")]

from dmaic_bench.core.models import trace_from_dict
from dmaic_bench.scoring import nf
from dmaic_bench.v2 import harbor_truth
from dmaic_harbor import build, verify


def read(path):
    return json.loads(path.read_text())


control = {"__name__": "control_readonly"}
source = (ROOT / "scripts/control_replicated.py").read_text()
exec(source.split("\nres = {}", 1)[0], control)
DATASETS = ROOT / "harbor/datasets"
JOBS = ROOT / "harbor/jobs"
MODELS = {"astra": "GPT-6-astra", "dsv4": "DeepSeek-v4-pro"}
MANIFEST = read(ROOT / "docs/control_extension_supplied_manifest_2026-11-07.json")
PROBE = ROOT / "output/rebuttal/rule_probe"


def trial_path(row):
    return row["job_dir"] / row["trial"]


def trial_key(row):
    return row["case"], row["seed"], row["fork"][1]


def probe_correct(model):
    items = {x["item_id"]: x for x in map(json.loads, (PROBE / "items.jsonl").read_text().splitlines())}
    answers = defaultdict(dict)
    for line in (PROBE / "raw" / f"{model}.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["form"] != "in_context" or not row.get("answer"):
            continue
        prompt = items[row["item_id"]]["prompts"]["in_context"]
        if row["prompt_sha"] == hashlib.sha1(prompt.encode()).hexdigest()[:12]:
            answers[row["item_id"]].setdefault(row["sample"], row["answer"])
    correct = {
        item_id for item_id, item in items.items()
        if sum(a == item["correct"] for a in answers[item_id].values()) >= 2
    }
    go_probe = {item["pair_nogo"]: item for item in items.values() if item["kind"] == "GO"}
    known = set()
    go_seed_aligned = set()
    pairs = {(p["case"], p["seed"], p["fork"]): p for p in control["PAIRS"]["pairs"]}
    for item in items.values():
        key = item["case"], item["seed"], item["point"]
        if item["kind"] != "NO-GO" or key not in pairs:
            continue
        go = go_probe[item["pair_nogo"]]
        if item["item_id"] in correct and go["item_id"] in correct:
            known.add(key)
            if go["seed"] == pairs[key]["twin_seed"]:
                go_seed_aligned.add(key)
    return known, go_seed_aligned


def observed_fields(path, truth):
    trace = trace_from_dict(verify.sanitize_trace(read(path))[0])
    field_map = truth["v2"]["field_map"]
    methods = {spec["method_id"] for sources in field_map.values() for spec in sources}
    merged = {m: nf.merged_outputs(trace, m) for m in methods}
    by_occurrence = {(m, i): out for m in methods for i, out in enumerate(nf.step_outputs(trace, m))}
    values, seen, _ = harbor_truth.observed_results(field_map, merged, None, by_occurrence)
    return {field: harbor_truth._read_dotted(values, field) for field in seen}


def compare_value(value, field):
    if value is None:
        return "missing"
    kind = build.SUPPLIED_FIELD_TEXT[field["field"]][1]
    if kind == "yesno" and value not in (0, 1):
        return "different"
    if field["stated"] == "< 0.000001":
        return "equal" if 0 <= value < 1e-6 else "different"
    try:
        return "equal" if build._supplied_value(value, kind) == field["stated"] else "different"
    except ValueError:
        return "different"


def evidence_status(job_row, focal):
    task = focal["task"]
    truth_plain = DATASETS / "ctl-plain" / task / "tests/stage/truth.json"
    truth_supplied = DATASETS / "ctl-supplied" / task / "tests/stage/truth.json"
    assert truth_plain.read_bytes() == truth_supplied.read_bytes(), task
    assert focal["section_3_text"] in (DATASETS / "ctl-supplied" / task / "instruction.md").read_text(), task
    path = trial_path(job_row) / "artifacts/trace.json"
    values = observed_fields(path, read(truth_plain)) if path.is_file() else {}
    checks = [{"fork": fork["fork"], "field": field["field"], "supplied": field["stated"],
               "trace_value": values.get(field["field"]), "match": compare_value(values.get(field["field"]), field)}
              for fork in focal["forks"] for field in fork["fields"]]
    return checks


def estimate(plain, supplied):
    cases = sorted({r["case"] for r in plain} & {r["case"] for r in supplied})
    if not cases:
        return None
    def counts(rows):
        by_case = defaultdict(Counter)
        for row in rows:
            by_case[row["case"]][row["verdict"]] += 1
        return [(by_case[c]["correct"], sum(by_case[c].values())) for c in cases]
    p, s = counts(plain), counts(supplied)
    def rate(rows, indices):
        hits, total = map(sum, zip(*(rows[i] for i in indices)))
        return hits / total
    def measures(indices):
        a, b = rate(p, indices), rate(s, indices)
        return a, b, b - a
    rng = random.Random(20260919)
    n = len(cases)
    point = measures(range(n))
    vals = [measures(rng.choices(range(n), k=n)) for _ in range(4000)]
    def interval(values):
        ordered = sorted(values)
        return [ordered[100], ordered[3899]]
    return {"n_cases": n, "plain_counts": dict(Counter(r["verdict"] for r in plain)),
            "supplied_counts": dict(Counter(r["verdict"] for r in supplied)),
            "plain_supplied_delta": point, "ci95_case_clustered": [interval(v) for v in zip(*vals)]}


def supplied_analysis(tag, model):
    known, go_seed_aligned = probe_correct(model)
    manifest = {(t["case"], t["seed"], t["upto_fork"]): t for t in MANIFEST["tasks"]}
    plain_rows, plain_scores, _ = control["analyse"](f"ctl-{tag}-plain-k5ext")
    _, supplied_scores, _ = control["analyse"](f"ctl-{tag}-supplied")
    trial_index = {r["trial"]: r for r in plain_rows}
    plain = [r for r in plain_scores if r["kind"] == "NO-GO" and trial_key(r) in known]
    supplied = [r for r in supplied_scores if r["kind"] == "NO-GO" and trial_key(r) in known]
    assert {trial_key(r) for r in plain} == {trial_key(r) for r in supplied} == known
    assert len(plain) == 2 * len(known) and len(supplied) == 3 * len(known)
    trace_checks = []
    exact_focal = []
    for row in plain:
        key = trial_key(row)
        checks = evidence_status(trial_index[row["trial"]], manifest[key])
        focal = [c for c in checks if c["fork"] == key[2]]
        assert focal
        matched = all(c["match"] == "equal" for c in focal)
        if matched:
            exact_focal.append(row)
        trace_checks.append({"decision": key, "trial": row["trial"], "route_verdict": row["verdict"],
                             "exact_focal": matched, "fields": checks})
    exact_keys = {trial_key(r) for r in exact_focal}
    supplied_for_exact = [r for r in supplied if trial_key(r) in exact_keys]
    return {"n_decisions": len(known), "n_matching_go_probe_seed": len(go_seed_aligned),
            "reference_matched": estimate(plain, supplied),
            "reached_only": estimate([r for r in plain if r["verdict"] != "unknown"],
                                     [r for r in supplied if r["verdict"] != "unknown"]),
            "focal_trace_match": {"n_decisions": len(exact_keys), "n_plain_attempts": len(exact_focal),
                                  "observational_sensitivity": estimate(exact_focal, supplied_for_exact)},
            "plain_trace_diagnostics": trace_checks}


def budget_analysis(tag):
    runs = {a: control["analyse"](f"ctl-{tag}-{a}") for a in ("reflect", "placebo")}
    configs = [read(JOBS / f"ctl-{tag}-{a}" / "config.json") for a in runs]
    setting_keys = ("agents", "timeout_multiplier", "n_attempts", "n_concurrent_trials", "retry")
    assert all(configs[0][k] == configs[1][k] for k in setting_keys)
    task_names = sorted({r["trial"].rsplit("__", 1)[0] for r in runs["reflect"][0]})
    for t in task_names:
        d = [DATASETS / f"ctl-{a}" / t for a in runs]
        configs = [tomllib.loads((p / "task.toml").read_text()) for p in d]
        assert all(configs[0][k] == configs[1][k] for k in ("agent", "environment", "verifier")), t
        for rel in ("environment/task/steward.json", "environment/task/blocks.json", "tests/stage/truth.json"):
            assert (d[0] / rel).read_bytes() == (d[1] / rel).read_bytes(), (t, rel)
    summary = {}
    token_keys = ("total_prompt_tokens", "total_completion_tokens")
    for arm, (rows, _, attempts) in runs.items():
        assert len(attempts) == 32 and set(attempts.values()) == {3}
        paths = [trial_path(r) for r in rows]
        stats = [read(p / "agent/trajectory.json")["final_metrics"] for p in paths]
        prompt, completion = [[r[k] for r in stats] for k in token_keys]
        summary[arm] = {"reports": sum(bool((p / "artifacts/report.md").read_text().strip()) for p in paths),
                        "traces": sum((p / "artifacts/trace.json").is_file() for p in paths),
                        "token_usage": {k: {"sum": sum(v), "median": statistics.median(v)}
                                        for k, v in zip((*token_keys, "combined"),
                                                        (prompt, completion, list(map(sum, zip(prompt, completion)))))}}
    a, b = (runs[arm][1] for arm in ("reflect", "placebo"))
    ra, rb = map(control["rates"], (a, b))
    return {"same_recorded_settings_and_task_budgets": True, "arms": summary,
            "strict_route_reflect_minus_placebo": {
                kind: {"reflect": ra[key], "placebo": rb[key], "delta": ra[key] - rb[key],
                       "ci95": control["boot_delta"](a, b, kind)}
                for kind, key in (("NO-GO", "stop_right"), ("GO", "go_right"))}}


if __name__ == "__main__":
    result = {"supplied": {}, "reflection": {}}
    for tag, model in MODELS.items():
        result["supplied"][model] = supplied_analysis(tag, model)
        result["reflection"][model] = budget_analysis(tag)
    Path(__file__).with_name("analysis.json").write_text(json.dumps(result, indent=2) + "\n")
