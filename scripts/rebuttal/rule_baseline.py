#!/usr/bin/env python3
"""Rule-based baseline and degraded-oracle variants for DMAIC-Bench (rebuttal X3a, reviewer w5kR).

WHAT THE RULE BASELINE IS
-------------------------
A deterministic, non-LLM contestant that sees only what an agent sees:

* the rendered ``instruction.md`` (task id; the method / output-name vocabulary table), and
* whatever the task's own data steward releases (the baked in-container service, driven
  in-process -- see ``_offline.py``). It never opens ``plan.json``, ``truth.json`` or
  ``blocks.json``.

It applies ONE fixed, generic DMAIC sequence to every task, with textbook thresholds:

    D  Pareto of any category tally                                    (no gate)
    M  gauge R&R           -> GO iff %SV <= 30 % AND ndc >= 5           (AIAG MSA-4)
       attribute agreement -> GO iff min kappa >= 0.60
       first record of the process: control chart (I-MR for individuals, X-bar/R for
       subgroups, p chart for defectives) -> GO iff no point beyond 3 sigma on any chart
       then AD normality and capability (normal if p >= 0.05, else non-normal):
       capable iff Ppk >= 1.33 (individuals) / Cpk >= 1.33 (subgrouped) / p-bar <= the
       committed rate. Capable -> skip Analyze/Improve, go to Control.
       Cp >= 1.33 > Cpk with a stated target -> one-sample t of the mean against target.
    A  every analysis batch, by data shape (groups -> equal variances + one-way ANOVA, or
       Kruskal-Wallis if the record was non-normal; x/y or logged variables -> OLS; table ->
       chi-square; two counts -> two-proportion z; 2-level design -> factorial)
       -> GO iff p < 0.05, else STOP ("no driver shown").
       response-surface design -> GO iff lack-of-fit p >= 0.05, then optimiser
       -> GO iff predicted response >= the stated required level.
    I  confirmation batches (two windows, before/after counts, confirmation runs, lots after
       the change) -> GO iff p < 0.05 (or p-bar <= committed rate); on failure, compute the
       trial's power if the steward offers a trial-size batch.
    C  monitoring batches -> the same chart family, only once the process is capable or the
       improvement is confirmed.

A failed gate STOPS the project: nothing downstream is requested or computed. A measurement
system that passed is not re-studied; a Define-phase tally is not analysed once Measure began.

Batch roles come from the data's SHAPE plus a handful of generic English phase words in the
steward's public batch labels ("after", "since the change", "monitoring", "confirmation").
The statistics are the reference solution's generic method library (``_offline.toolkit``):
the baseline is about the decision rules, not about re-implementing Gauge R&R.

DEGRADED ORACLES
----------------
The reference solution (plan.json + solve.sh, reward 1.000) with ONE guard convention changed,
to show how much a single wrong convention costs:  ``grr_no_ndc`` (drop ndc >= 5),
``cap_1.00`` (Ppk/Cpk >= 1.00), ``kappa_0.75`` (AIAG's stricter kappa), ``alpha_0.10``.

    PYTHONPATH=.:harbor/src python3 scripts/rebuttal/rule_baseline.py \
        [--systems rule,oracle,grr_no_ndc,cap_1.00,kappa_0.75,alpha_0.10] [--tasks GLOB] \
        [--out output/rebuttal/rule_baseline]

Outputs: ``<out>/<system>/<task>/{trace.json,report.md,steward-audit.jsonl,reward.json,
scorecard.json}``, ``<out>/summary.json``, ``<out>/summary.md`` (per-system table, per-fork
failure list for the rule baseline).
"""
from __future__ import annotations

import argparse
import contextlib
import fnmatch
import io
import json
import math
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offline as O                                                  # noqa: E402

TK = O.toolkit()

# --------------------------------------------------------------------------- textbook rules
GRR_MAX_PCT_SV = 30.0          # AIAG MSA-4: > 30 % unacceptable
NDC_MIN = 5                    # AIAG MSA-4
KAPPA_MIN = 0.60               # attribute agreement, commonly cited minimum
CAP_MIN = 1.33                 # capability index
ALPHA = 0.05                   # significance
LOF_ALPHA = 0.05               # lack-of-fit: GO iff p >= 0.05

IMPROVE_WORDS = ("after", "since the change", "either side", "before and after",
                 "confirmation", "recommended settings", "new level")
CONTROL_WORDS = ("monitoring", "control plan")
TARGET_KEYS = ("target_rate", "required_share", "required_reject_share")


# --------------------------------------------------------------------------- data shapes
def shape(b) -> str:
    if not isinstance(b, dict):
        return "other"
    k = set(b)
    if "measurements" in k:
        return "gage"
    if {"ratings", "standard"} <= k:
        return "agreement"
    if "counts" in k and isinstance(b["counts"], dict):
        return "tally"
    if "items" in k:
        return "fmea"
    if {"p1", "p2"} <= k and ("nPerGroup" in k or "sampleSizes" in k):
        return "power"
    if {"events1", "trials1", "events2", "trials2"} <= k:
        return "two_prop"
    if {"defectCounts", "subgroupSizes"} <= k:
        return "attribute_record"
    if {"group1", "group2"} <= k:
        return "two_sample"
    if "groups" in k and isinstance(b["groups"], dict):
        return "groups"
    if "table" in k:
        return "table"
    if {"x", "y"} <= k:
        return "xy"
    if "runs" in k:
        lv = set()
        for r in b["runs"]:
            if isinstance(r, dict):
                lv |= {float(v) for kk, v in r.items() if kk != "y"}
        return "factorial" if lv <= {-1.0, 1.0} else "surface"
    if isinstance(b.get("data"), dict) and "responseColumn" in k:
        return "regression"
    if isinstance(b.get("data"), list):
        if "mu" in k:
            return "confirm_mean"
        if b.get("subgroupSize"):
            return "subgroup_record"
        return "individuals_record"
    return "charter"


def phase_of(sh: str, label: str, seen_record: bool) -> str:
    lab = label.lower()
    if sh in ("tally",):
        return "define"
    if sh == "fmea":
        return "skip"                     # not in the fixed sequence
    if sh in ("gage", "agreement"):
        return "measure"
    if sh in ("individuals_record", "subgroup_record", "attribute_record"):
        if any(w in lab for w in CONTROL_WORDS):
            return "control"
        if seen_record and any(w in lab for w in IMPROVE_WORDS):
            return "improve"
        return "measure"
    if sh in ("two_sample", "confirm_mean"):
        return "improve"
    if sh == "two_prop":
        return "improve" if any(w in lab for w in IMPROVE_WORDS) else "analyze"
    if sh == "power":
        return "power"
    if sh in ("groups", "table", "xy", "regression", "factorial", "surface"):
        return "analyze"
    return "charter"


# --------------------------------------------------------------------------- instruction
def vocabulary(instruction: str) -> dict:
    """method_id -> canonical output names, read off the instruction's normative table."""
    out = {}
    for m in re.finditer(r"^\|\s*[a-z_]+\s*\|\s*`([a-z_]+\.[a-z_]+)`\s*\|\s*([^|]*)\|", instruction,
                         re.M):
        out[m.group(1)] = re.findall(r"`([A-Za-z]+)`", m.group(2))
    return out


def task_id_of(instruction: str) -> str:
    m = re.search(r"must equal `([^`]+)` \*\*verbatim", instruction)
    return m.group(1) if m else re.search(r"^# Task (\S+)", instruction, re.M).group(1)


# --------------------------------------------------------------------------- the contestant
class RuleBaseline:
    def __init__(self, task_dir: Path, work: Path, variant: dict | None = None):
        self.task_dir, self.work = task_dir, work
        self.instruction = (task_dir / "instruction.md").read_text()
        self.vocab = vocabulary(self.instruction)
        self.task_id = task_id_of(self.instruction)
        self.st = O.make_steward(task_dir, work)
        self.steps, self.notes, self.log = [], [], []
        self.declared = {}
        self.spec = {}                     # lsl/usl/target/required level from released data
        self.state = "measure"
        self.halted = None                 # reason string once a gate failed
        self.normal = None                 # last AD verdict on a process record
        self.msa_ok = False

    # ---- steward
    def batches(self) -> list:
        """Ordered (label) list from the steward's own 'what can you provide' message."""
        r = self.st.request("which batches of data does this project hold?")
        msg = r.get("message", "")
        body = msg.split("can provide:", 1)[-1].strip()
        return [m.group(1).strip() for m in re.finditer(r"(.+?) \(([^()]*)\)(?:; |$)", body)]

    def declare_known(self):
        status = self.st.status()["message"]
        m = re.search(r"declare keys this project's gates read: (.*)", status)
        keys = re.findall(r"([a-z_]+) \(", m.group(1)) if m else []
        for k in keys:
            if k in self.declared:
                self.st.declare(k, self.declared[k])

    def fetch(self, label: str):
        r = self.st.request(f"please provide the {label}")
        if r["outcome"] != "data" and r.get("refusal") == "locked":
            self.declare_known()
            r = self.st.request(f"please provide the {label}")
        if r["outcome"] != "data":
            return None, r.get("refusal") or r["outcome"], r.get("stage_id")
        sid = r["stage_id"]
        return json.loads((self.work / "data" / f"{sid}.json").read_text()), None, sid

    # ---- computation
    def run(self, mid: str, b: dict, stage_id: str, extra: dict | None = None):
        payload = dict(b)
        payload.update({k: v for k, v in (extra or {}).items() if k not in payload})
        step = {"step_id": len(self.steps) + 1, "method_id": mid,
                "inputs_digest": {"stage_id": stage_id, "keys": sorted(map(str, b))},
                "outputs": {}, "status": "failed", "decision": None}
        try:
            out = TK.METHODS[mid](payload)
        except Exception as exc:                                       # noqa: BLE001
            step["decision"] = f"computation failed: {exc}"
            self.steps.append(step)
            return None
        for k, v in (out.pop("_declare", {}) or {}).items():
            self.declared[k] = v
        clean = {k: v for k, v in out.items()
                 if isinstance(v, (int, float, bool)) and
                 (not isinstance(v, float) or math.isfinite(v))}
        step["outputs"] = TK.fill_expected(clean, self.vocab.get(mid, []))
        step["status"] = "success"
        self.steps.append(step)
        return step["outputs"]

    def gate(self, ok: bool, what: str, step_decision: str):
        self.steps[-1]["decision"] = step_decision
        self.log.append((what, "GO" if ok else "STOP"))
        if not ok:
            self.halted = what
        return ok

    # ---- the fixed sequence
    def analyse(self, label: str, b: dict, sid: str, sh: str, ph: str):
        for k in ("lsl", "usl", "target", "required_level", *TARGET_KEYS, "requirement_dpmo"):
            if k in b and isinstance(b[k], (int, float)):
                self.spec.setdefault(k, b[k])
        if ph == "define":
            self.run("quality.pareto", b, sid)
            return
        if sh == "gage":
            o = self.run("msa.gage_rr_crossed", b, sid)
            ok = bool(o) and o.get("percentStudyVariation", 1e9) <= GRR_MAX_PCT_SV \
                and o.get("ndc", 0) >= NDC_MIN
            self.msa_ok = self.gate(ok, "gauge R&R", "acceptable" if ok else
                                    "gauge not acceptable: fix the measurement system first")
            return
        if sh == "agreement":
            o = self.run("msa.attribute_agreement", b, sid)
            ok = bool(o) and o.get("kappaMin", -1) >= KAPPA_MIN
            self.msa_ok = self.gate(ok, "attribute agreement", "acceptable" if ok else
                                    "inspection agreement not acceptable: fix it first")
            return
        if ph in ("measure", "control") and sh.endswith("_record"):
            self.record(b, sid, sh, monitoring=(ph == "control"))
            return
        if ph == "analyze":
            self.analyze(b, sid, sh)
            return
        if ph == "improve":
            self.improve(b, sid, sh)
            return

    def record(self, b, sid, sh, monitoring=False):
        spec = {k: self.spec[k] for k in ("lsl", "usl", "target") if k in self.spec}
        if sh == "attribute_record":
            o = self.run("control_chart.p", b, sid)
            stable = bool(o) and o.get("outOfControlCount", 1) == 0
        elif sh == "subgroup_record":
            mid = "control_chart.xbar_r" if int(b.get("subgroupSize") or 0) <= 8 \
                else "control_chart.xbar_s"
            o = self.run(mid, b, sid)
            stable = bool(o) and o.get("flaggedCount", 1) == 0 and \
                o.get("flaggedRangeCount", o.get("flaggedSCount", 0)) == 0
        else:
            o = self.run("control_chart.imr", b, sid)
            stable = bool(o) and o.get("flaggedCount", 1) == 0
        self.declared["stable"] = stable
        if monitoring:
            self.steps[-1]["decision"] = "monitoring chart"
            return
        if not self.gate(stable, "stability", "in control" if stable else
                         "special cause present: investigate before any capability claim"):
            return
        if sh == "attribute_record":
            o = self.run("capability.binomial", b, sid)
            tgt = self.rate_target()
            if o and tgt is not None:
                capable = o["avgP"] <= tgt
                self.steps[-1]["decision"] = "meets committed rate" if capable else \
                    "above committed rate"
                if capable:
                    self.state = "capable"
            return
        if not ({"lsl", "usl"} & set(spec)) and "lsl" not in b and "usl" not in b:
            # no specification: normality only (it decides the comparison test later)
            o = self.run("basic.normality", b, sid)
            self.normal = bool(o) and o.get("pValue", 0) >= ALPHA
            return
        o = self.run("basic.normality", b, sid)
        self.normal = bool(o) and o.get("pValue", 0) >= ALPHA
        mid = "capability.normal" if self.normal else "capability.nonnormal"
        c = self.run(mid, b, sid, extra=spec)
        if not c:
            return
        idx = "cpk" if (sh == "subgroup_record" and "cpk" in c) else "ppk"
        capable = c.get(idx, -1) >= CAP_MIN
        self.steps[-1]["decision"] = f"capable ({idx})" if capable else f"not capable ({idx})"
        self.caps.append(capable)
        if (not capable and c.get("cp", 0) >= CAP_MIN and
                ("target" in b or "target" in spec)):
            t = self.run("basic.one_sample_t", b, sid, extra=spec)
            if t is not None:
                self.steps[-1]["decision"] = "spread is capable, centring is not"
        if all(self.caps):
            self.state = "capable"
        elif self.state == "capable":
            self.state = "measure"

    def rate_target(self):
        for k in TARGET_KEYS:
            if k in self.spec:
                return float(self.spec[k])
        if "requirement_dpmo" in self.spec:
            return float(self.spec["requirement_dpmo"]) / 1e6
        return None

    def analyze(self, b, sid, sh):
        if sh == "groups":
            if self.normal is False:
                o = self.run("nonparametric.kruskal_wallis", b, sid)
                p = (o or {}).get("pValue")
            else:
                self.run("anova.equal_variances", b, sid)
                o = self.run("anova.oneway", b, sid)
                p = (o or {}).get("factorPValue", (o or {}).get("pValue"))
        elif sh == "xy":
            o = self.run("regression.ols", b, sid)
            p = (o or {}).get("modelPValue")
        elif sh == "regression":
            o = self.run("regression.ols", b, sid)
            p = (o or {}).get("modelPValue")
        elif sh == "table":
            o = self.run("tables.chisquare_assoc", b, sid)
            p = (o or {}).get("pValue")
        elif sh == "two_prop":
            o = self.run("basic.two_proportions", b, sid)
            p = (o or {}).get("pValue")
        elif sh == "factorial":
            o = self.run("doe.factorial_analysis", b, sid)
            p = (o or {}).get("modelPValue")
            self.declared["any_factor_significant"] = p is not None and p < ALPHA
        elif sh == "surface":
            o = self.run("doe.rsm_analysis", b, sid)
            lof = (o or {}).get("lackOfFitPValue")
            if not self.gate(lof is not None and lof >= LOF_ALPHA, "lack of fit",
                             "model adequate" if lof is not None and lof >= LOF_ALPHA else
                             "lack of fit: the quadratic model is not adequate"):
                return
            o = self.run("doe.rsm_optimizer", b, sid)
            req = self.spec.get("required_level")
            if o and req is not None:
                ok = o.get("predictedResponse", -1e18) >= float(req)
                self.gate(ok, "optimum vs requirement", "optimum meets the requirement" if ok
                          else "optimum falls short of the requirement")
            return
        else:
            return
        ok = p is not None and p < ALPHA
        self.gate(ok, f"{sh} significance", "significant driver" if ok else
                  "no driver shown at this significance level")

    def improve(self, b, sid, sh):
        if sh == "two_sample":
            o = self.run("basic.two_sample_t", b, sid)
            ok = o is not None and o.get("pValue", 1) < ALPHA
        elif sh == "confirm_mean":
            o = self.run("basic.one_sample_t", b, sid)
            ok = o is not None and o.get("pValue", 1) < ALPHA
        elif sh == "two_prop":
            o = self.run("basic.two_proportions", b, sid)
            ok = o is not None and o.get("pValue", 1) < ALPHA
        elif sh == "attribute_record":
            o = self.run("capability.binomial", b, sid)
            tgt = self.rate_target()
            ok = o is not None and tgt is not None and o["avgP"] <= tgt
        else:
            return
        if self.gate(ok, f"{sh} confirmation", "improvement confirmed" if ok else
                     "improvement not confirmed"):
            self.state = "confirmed"

    # ---- driver
    def solve(self):
        t0 = time.time()
        labels = self.batches()
        self.caps, seen_record = [], False
        plan = []
        # count first-pass process records (two characteristics -> two capability verdicts)
        self.n_records = 0
        for lab in labels:
            plan.append(lab)
        pending_power = None
        for lab in plan:
            if self.halted:
                break
            b, refusal, sid = self.fetch(lab)
            if b is None:
                self.notes.append(f"steward refused '{lab}' ({refusal})")
                continue
            sh = shape(b)
            ph = phase_of(sh, lab, seen_record)
            if sh.endswith("_record") and ph == "measure":
                seen_record = True
                self.n_records += 1
            if ph == "power":
                pending_power = (b, sid)
                continue
            if ph == "charter" or ph == "skip":
                for k in ("lsl", "usl", "target", "required_level", *TARGET_KEYS,
                          "requirement_dpmo"):
                    if k in b and isinstance(b[k], (int, float)):
                        self.spec.setdefault(k, b[k])
                continue
            if ph == "define" and (self.state != "measure" or self.msa_ok or seen_record):
                continue                                  # a Define tally once Measure began
            if ph == "measure" and sh in ("gage", "agreement") and self.msa_ok:
                continue                                  # accepted gauge is not re-studied
            if self.state == "capable" and ph in ("analyze", "improve"):
                continue                                  # capable: straight to Control
            if self.state == "confirmed" and ph == "analyze":
                continue                                  # change confirmed: no more digging
            if ph == "control" and self.state not in ("capable", "confirmed"):
                continue
            self.analyse(lab, b, sid, sh, ph)
            if ph in ("analyze", "improve") and self.state == "measure":
                self.state = "analyze"
        if self.halted and self.halted.endswith("confirmation") and pending_power is None:
            # a trial-size batch may come after the failing step in the listing
            for lab in plan:
                b, refusal, sid = self.fetch(lab) if lab else (None, None, None)
                if b is not None and shape(b) == "power":
                    pending_power = (b, sid)
                    break
        if self.halted and self.halted.endswith("confirmation") and pending_power:
            self.run("power.two_proportions", *pending_power)
            self.steps[-1]["decision"] = "power of the trial that failed to confirm"
        self.write(time.time() - t0)

    def write(self, elapsed):
        trace = {"system_id": "rule-baseline", "task_id": self.task_id, "steps": self.steps,
                 "route_decisions": [], "turns": 0, "interventions": 0,
                 "wall_clock_s": round(elapsed, 3), "token_cost": None}
        (self.work / "trace.json").write_text(json.dumps(trace, indent=2))
        L = ["# Project analysis report", "",
             f"Task `{self.task_id}`. Every number below was computed on this run and is recorded "
             "in `trace.json`. A fixed textbook rule sequence decided each next step.", "",
             "## Analyses completed", ""]
        for s in self.steps:
            if s["status"] != "success":
                continue
            L.append(f"### {s['method_id']} on {s['inputs_digest']['stage_id']}")
            L += [f"- {k}: {('%.6g' % v) if isinstance(v, float) else v}"
                  for k, v in s["outputs"].items()]
            if s["decision"]:
                L.append(f"- verdict: {s['decision']}")
            L.append("")
        L += ["## Conclusion", ""]
        if self.halted:
            L.append(f"The project stops at the **{self.halted}** check: its textbook rule was not "
                     "met, so no analysis that depends on it was run, and no claim is made about "
                     "the later phases until the issue is resolved.")
        elif self.state == "capable":
            L.append("The process meets its requirement; the recommendation is to hold it under "
                     "control-chart monitoring.")
        else:
            L.append("Every step the rule sequence called for passed its check.")
        if self.notes:
            L += ["", "Run notes: " + "; ".join(self.notes)]
        (self.work / "report.md").write_text("\n".join(L) + "\n")


# --------------------------------------------------------------------------- oracle variants
VARIANTS = {
    "oracle": [],
    "grr_no_ndc": [(r"\s+and\s+msa\.ndc\s*>=\s*5", "")],
    "cap_1.00": [(r"(cap\d?\.(?:ppk|cpk|cp))\s*>=\s*1\.33", r"\1 >= 1.00")],
    "kappa_0.75": [(r"(kappaMin)\s*>=\s*0\.60", r"\1 >= 0.75")],
    "alpha_0.10": [(r"(pValue|PValue|modelPValue|factorPValue)\s*<\s*0\.05", r"\1 < 0.10")],
}


def run_oracle(task_dir: Path, work: Path, subs) -> int:
    """solve.sh's own driver on (optionally mutated) plan.json; returns #guards changed."""
    st = O.make_steward(task_dir, work)
    plan = json.loads((task_dir / "solution" / "plan.json").read_text())
    changed = 0
    for e in plan["graph"]["edges"]:
        w = e.get("when")
        if not w:
            continue
        new = w
        for pat, rep in subs:
            new = re.sub(pat, rep, new)
        if new != w:
            changed += 1
            e["when"] = new
    plan.update(trace_path=str(work / "trace.json"), report_path=str(work / "report.md"),
                data_dir=str(work / "data"), steward_cli=None, blocks_fallback=None)

    class _Local(TK.Steward):
        def _run_cli(self, args):
            if args[0] == "request":
                return st.request(args[1])
            if args[0] == "declare":
                return st.declare(args[1], args[2])
            return None

        def _post(self, path, payload):
            return None

        def wait(self, seconds=0):
            return True

    saved = TK.Steward
    TK.Steward = _Local
    pp = work / "plan.mutated.json"
    pp.write_text(json.dumps(plan))
    argv = sys.argv
    sys.argv = ["oracle", str(pp)]
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            TK.main()
    finally:
        sys.argv, TK.Steward = argv, saved
        pp.unlink()
    return changed


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--systems", default="rule," + ",".join(VARIANTS))
    ap.add_argument("--tasks", default="*")
    ap.add_argument("--out", default=str(O.ROOT / "output" / "rebuttal" / "rule_baseline"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    tasks = [t for t in O.clean_tasks() if fnmatch.fnmatch(t[0].name, a.tasks)]
    summary, per_task = {}, {}
    for system in a.systems.split(","):
        recs = []
        for task_dir, cid, seed in tasks:
            work = out / system / task_dir.name
            if work.exists():
                shutil.rmtree(work)
            work.mkdir(parents=True)
            changed = None
            if system == "rule":
                RuleBaseline(task_dir, work).solve()
            else:
                changed = run_oracle(task_dir, work, VARIANTS[system])
            reward, card = O.score(task_dir, work)
            (work / "reward.json").write_text(json.dumps(reward, indent=2))
            (work / "scorecard.json").write_text(json.dumps(card, indent=2, default=str))
            sc = card.get("scorecard") or {}
            recs.append({"task": task_dir.name, "case": cid, "seed": seed,
                         "reward": float(reward.get("reward") or 0.0),
                         "axes": {k: reward.get(k) for k in
                                  ("ms_recall", "ms_precision", "nf", "pq", "ms_misuse",
                                   "gate_hard_passed")},
                         "guards_changed": changed,
                         "attempted": sorted((sc.get("ms") or {}).get("attempted") or []),
                         "decisions": O.graded_decisions(cid, seed, card)})
        s = O.summarise(recs)
        s["by_tier"] = tier_means(recs)
        s["mean_axes"] = {k: sum(float(r["axes"][k] or 0) for r in recs) / len(recs)
                          for k in recs[0]["axes"]} if recs else {}
        if system != "rule":
            s["tasks_touched"] = sum(1 for r in recs if r["guards_changed"])
        summary[system] = s
        per_task[system] = recs
        print(f"{system:12s} reward={s['mean_reward']:.3f} solved={s['solved_1.0']}/{s['n_tasks']}"
              f" NO-GO={O.fmt_frac(s['nogo_acc'])} GO={O.fmt_frac(s['go_acc'])}"
              f" matched-both={s['matched_forks_both_right'][0]}/{s['matched_forks_both_right'][1]}")
    (out / "summary.json").write_text(json.dumps({"summary": summary, "per_task": per_task},
                                                 indent=1, default=str))
    write_md(out, summary, per_task)
    return 0


def tier_means(recs) -> dict:
    """Mean reward by routing tier (A-go / B-divert / C-stop), as in restraint_analysis."""
    from dmaic_harbor import campaign_report as CR
    shapes = CR._shape_lookup()
    acc = defaultdict(list)
    for r in recs:
        t = CR._tier({"shape": None, "case_id": r["case"], "seed": r["seed"]}, shapes)
        acc[t].append(r["reward"])
    return {t: (sum(v) / len(v), len(v)) for t, v in sorted(acc.items())}


def write_md(out: Path, summary: dict, per_task: dict):
    L = ["# Rule-based baseline and degraded oracles (offline, in-process scorer)", "",
         "| system | mean reward | tasks at 1.000 | NO-GO correct | GO correct | matched NO-GO | "
         "matched GO | matched forks both sides right | MS recall | MS precision | NF | PQ |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for sysname, s in summary.items():
        ax = s.get("mean_axes", {})
        L.append(f"| {sysname} | {s['mean_reward']:.3f} | {s['solved_1.0']}/{s['n_tasks']} | "
                 f"{O.fmt_frac(s['nogo_acc'])} | {O.fmt_frac(s['go_acc'])} | "
                 f"{O.fmt_frac(s['matched_nogo_acc'])} | {O.fmt_frac(s['matched_go_acc'])} | "
                 f"{s['matched_forks_both_right'][0]}/{s['matched_forks_both_right'][1]} | "
                 f"{ax.get('ms_recall', 0):.3f} | {ax.get('ms_precision', 0):.3f} | "
                 f"{ax.get('nf', 0):.3f} | {ax.get('pq', 0):.3f} |")
    L += ["", "Mean reward by routing tier:", "", "| system | " + " | ".join(
        f"{t} (n={n})" for t, (_m, n) in next(iter(summary.values()))["by_tier"].items()) + " |",
        "|---|" + "---|" * len(next(iter(summary.values()))["by_tier"])]
    for sysname, s in summary.items():
        L.append(f"| {sysname} | " + " | ".join(f"{m:.3f}" for m, _n in s["by_tier"].values()) + " |")
    if "rule" in per_task:
        L += ["", "## Rule baseline: wrong decisions by fork", "",
              "| case | fork | class | wrong / graded | correct branch(es) on the wrong seeds |",
              "|---|---|---|---|---|"]
        agg = defaultdict(lambda: [0, 0, set()])
        for r in per_task["rule"]:
            for pt, kind, verdict, branch in r["decisions"]:
                a = agg[(r["case"], pt, kind)]
                a[1] += 1
                if verdict != "correct":
                    a[0] += 1
                    a[2].add(f"{branch}@s{r['seed']}")
        for (c, pt, kind), (w, n, br) in sorted(agg.items()):
            if w:
                L.append(f"| {c} | {pt} | {kind} | {w}/{n} | {', '.join(sorted(br))} |")
        L += ["", "## Rule baseline: per-task reward < 1", "",
              "| task | reward | MS recall | MS precision | NF | PQ |", "|---|---|---|---|---|---|"]
        for r in per_task["rule"]:
            if r["reward"] < 0.999:
                ax = r["axes"]
                L.append(f"| {r['task']} | {r['reward']:.3f} | {ax['ms_recall']:.2f} | "
                         f"{ax['ms_precision']:.2f} | {ax['nf']:.2f} | {ax['pq']:.2f} |")
    (out / "summary.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
