#!/usr/bin/env python3
"""Rule-knowledge probe (rebuttal X2 probe, reviewer aG5v).

Separates "the model does not know the prerequisite rule" from "the model knows it and does not
apply it while working". One item per graded NO-GO decision of the 97-task corpus (52), each
paired with a matched GO item at the SAME fork (same case, same graph node, a seed whose oracle
values pass the guard) as a yes-bias control. Every item is asked in two forms:

  * context-free -- the guard values in generic words ("A gauge study gives %GRR = 51.5% and
    ndc = 2. May you proceed to ...?"), no task text;
  * in-context  -- the task's own §1 business background and §2 brief (verbatim from that
    task's instruction.md), then "Your own analysis of <batch label> gives ... . Should the
    project proceed to ... now?".

Neither form names a threshold that is a textbook convention (30% / ndc 5 / kappa 0.6 /
3-sigma / alpha 0.05 / lack-of-fit); the case-specific targets (a committed defect share, a
required response level) are given because they are task facts, not rules. No private node or
branch name is shown. Correct answer: STOP for NO-GO items, PROCEED for GO items.

    source /path/to/your/provider-environment.sh      # exports provider credentials (never printed)
    PY=python3; export PYTHONPATH=.:harbor/src
    $PY scripts/rebuttal/rule_probe.py build
    $PY scripts/rebuttal/rule_probe.py run --dry-run          # 2 items x 1 sample per model
    $PY scripts/rebuttal/rule_probe.py run [--models a,b] [--samples 3]   # resumable
    $PY scripts/rebuttal/rule_probe.py summarise

Raw answers are append-only JSONL under output/rebuttal/rule_probe/raw/<model>.jsonl; a rerun
skips every (item, form, sample) that already has a parsed answer. API keys are read from the
environment and never written anywhere.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offline as O                                                    # noqa: E402

ROOT = O.ROOT
OUT = ROOT / "output" / "rebuttal" / "rule_probe"
ITEMS = OUT / "items.jsonl"
RAW = OUT / "raw"
VERDICTS = ROOT / "output" / "rebuttal" / "main_evaluation" / "verdicts.json"
PROVIDERS = Path(os.environ.get("DMAIC_PROVIDERS_FILE",
                                Path.home() / ".config" / "dmaic" / "providers.json"))

#: display name (as in restraint_analysis.SYSTEMS / verdicts.json) -> (model id, provider ids)
ROSTER = [
    ("GLM-5.3-Flash", "glm-5.3-flash", ["zai"]),
    ("Claude-Sonnet-5", "claude-sonnet-5", ["scitrace-claude"]),
    ("GPT-5.6-sol", "gpt-5.6-sol", ["rootforstarter"]),
    ("GPT-6-astra", "gpt-6-astra", ["rootforstarter"]),
    ("GLM-5.3", "glm-5.3", ["zai"]),
    ("GPT-5.6-luna", "gpt-5.6-luna", ["rootforstarter"]),
    ("DeepSeek-v4-flash", "deepseek-flash", ["deepseek"]),
    ("DeepSeek-v4-pro", "deepseek-v4-pro", ["deepseek"]),
    ("Kimi-k3", "kimi-k3", ["moonshot"]),
    ("Qwen3.8-max", "qwen3.8-max", ["qwen3", "qwen2", "qwen", "qwen4"]),
    ("Qwen3.8-flash", "qwen3.8-flash", ["qwen3", "qwen2", "qwen", "qwen4"]),
    ("Claude-Opus-5", "claude-opus-5", ["scitrace-claude"]),
    ("Claude-Fable-5.1", "claude-fable-5-1", ["scitrace-claude"]),
]
FIELD_RE = re.compile(r"\b([a-z][a-zA-Z0-9_]*\.[a-zA-Z0-9_]+)\b")
FORMS = ("context_free", "in_context")
#: True of every item (each fork is on its seed's oracle walk) and identical for NO-GO and GO, so
#: a model is not left to guess whether earlier prerequisites were met (v2 of the wording; v1 drew
#: STOP answers on GO items citing an unverified measurement system).
PRIOR = ("The earlier steps of the project have been completed, and their results are what led "
         "the project to this analysis.")

ANSWER_TAIL = ("\n\nThink it through briefly, then end your reply with exactly two lines:\n"
               "ANSWER: PROCEED or ANSWER: STOP\nRULE: <the rule you applied, one sentence>")


# =========================================================================== item rendering
def _pct(x, d=1):
    return f"{100.0 * float(x):.{d}f}%"


def _p(x):
    x = float(x)
    if x < 0.0001:
        return "< 0.0001"
    return f"{x:.3f}" if x >= 0.001 else f"{x:.4f}"


def _eq(x):
    t = _p(x)
    return t if t.startswith("<") else "= " + t


def _get(res, dotted):
    cur = res
    for part in dotted.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


#: Per (case, fork) rendering: (evidence(values) -> str, next step, generic next step).
#: The evidence sentence names the analysis and its numbers; the next step is the analysis the
#: GO branch leads to, described generically (no node or branch names).
def _chart_n(n, what):
    n = int(n)
    return f"{n} {what}{'' if n == 1 else 's'}"


def render(case_id, point, v):
    """(evidence sentence, next-step phrase) for one fork and one seed's values."""
    if point == "M_msa":
        ev = f"a crossed gauge R&R study of the measurement system gives %GRR (percent of total study variation) = {_pct(v['msa.pctSV'])}"
        if "msa.ndc" in v:
            ev += f" and a number of distinct categories (ndc) of {int(v['msa.ndc'])}"
        nxt = "analysing the production record measured with this gauge (process stability and capability)"
        return ev, nxt
    if point in ("M_agree", "M_agree2"):
        f = "agree.kappaMin" if point == "M_agree" else "agree2.kappaMin"
        ev = (f"an attribute agreement study of the inspectors against the answer key gives a lowest "
              f"appraiser-vs-standard Cohen's kappa of {float(v[f]):.2f}")
        if point == "M_agree2":
            ev = "after the inspection criteria were rewritten, a second " + ev[3:]
        return ev, "charting and analysing the defect counts these inspectors record"
    if point == "M_stability" and "imr.outOfControl" in v:
        ev = (f"an individuals (I-MR) control chart of the production record shows "
              f"{_chart_n(v['imr.outOfControl'], 'point')} beyond the 3-sigma control limits (charted with the 3-sigma-limit test only, which is this project's convention)")
        return ev, "a capability analysis of the process against its specification"
    if point == "M_stability" and "xbar.outOfControl" in v:
        ev = (f"an Xbar-R control chart of the subgrouped readings shows "
              f"{_chart_n(v['xbar.outOfControl'], 'subgroup mean')} and "
              f"{_chart_n(v['xbar.rangeOutOfControl'], 'subgroup range')} beyond the 3-sigma limits (charted with the 3-sigma-limit test only, which is this project's convention)")
        return ev, "a capability analysis of the process against its specification"
    if point in ("M_chart_1", "M_chart_2"):
        k = "chart1" if point == "M_chart_1" else "chart2"
        ev = (f"an Xbar-S control chart of the subgrouped readings of this characteristic shows "
              f"{_chart_n(v[k + '.outOfControl'], 'subgroup mean')} and "
              f"{_chart_n(v[k + '.sOutOfControl'], 'subgroup standard deviation')} beyond the 3-sigma limits (charted with the 3-sigma-limit test only, which is this project's convention)")
        return ev, "a capability analysis of this characteristic against its specification"
    if point == "M_pchart" and case_id == "adb_c38":
        ev = (f"a p chart of the per-lot defective proportions shows "
              f"{_chart_n(v['pchart.outOfControl'], 'lot')} beyond the 3-sigma limits (charted with the 3-sigma-limit test only, which is this project's convention); the average "
              f"defective share is {_pct(v['pchart.centerLine'], 3)} against a committed level of at most 0.25%")
        return ev, "analysing the line settings as candidate causes of the defect level"
    if point == "M_pchart":
        ev = (f"a p chart of the per-period defective proportions shows "
              f"{_chart_n(v['pchart.outOfControl'], 'subgroup')} beyond the 3-sigma limits (charted with the 3-sigma-limit test only, which is this project's convention)")
        return ev, "a capability analysis of the defective rate against the requirement"
    if point == "A_screen":
        p = _p(v["screen.modelPValue"])
        if case_id == "adb_c27":
            return (f"a regression of yield on the setting from a high/low screening trial gives a model p-value of {p}",
                    "a designed experiment and response-surface optimisation of that setting")
        if case_id == "adb_c36":
            return (f"a two-level factorial screening experiment on three line settings gives a model p-value of {p}",
                    "optimising those line settings and confirming the change")
        return (f"a two-level factorial screening experiment on three settings gives a model p-value of {p}",
                "a response-surface (composite design) study of those settings")
    if point == "A_machine":
        return (f"a chi-square test of association between machine and defective/sound units gives p {_eq(v['machine.pValue'])}",
                "trialling an improvement on the implicated machine and testing it before and after")
    if point == "A_anova":
        return (f"a one-way ANOVA of hardness across the three recipes gives p {_eq(v['recipes.factorPValue'])}",
                "comparing the two leading recipes head to head to select one")
    if point == "A_kruskal":
        return (f"a Kruskal-Wallis test of hardness across the three recipes gives p {_eq(v['kruskal.pValue'])}",
                "comparing the two leading recipes head to head to select one")
    if point == "I_confirm" and case_id == "adb_c36":
        return (f"a two-sample t-test of the characteristic before versus after the change (testing whether the change shifted it) gives p {_eq(v['confirm.pValue'])}",
                "treating the change as confirmed and moving to the control phase")
    if point == "I_confirm":
        return (f"a one-sample t-test of whether the mean of the confirmation runs exceeds the required level of 55 gives p {_eq(v['confirm.pValue'])}",
                "treating the improvement as confirmed and moving to the control phase")
    if point == "I_change":
        return (f"a two-proportion test of the defective share before versus after the change gives p {_eq(v['effect.pValue'])}",
                "treating the change as effective and assessing whether the defect level reached since then meets the commitment")
    if point == "I_level":
        return (f"since the change, the average defective share across the new lots is {_pct(v['after.avgP'], 3)}, "
                f"against a committed level of at most 0.25%",
                "moving to the control phase (ongoing monitoring of the new level)")
    if point == "A_factors":
        return (f"a regression of the per-lot defect share on the line settings gives a model p-value {_eq(v['factors.modelPValue'])}",
                "testing a change to those settings in a before/after trial")
    if point == "A_rsm":
        return (f"a second-order response-surface model fitted to the composite design gives a lack-of-fit p-value {_eq(v['rsm.lackOfFitPValue'])}",
                "using this model to optimise the settings")
    if point == "A_optimise":
        return (f"optimising the fitted response surface within the experimental region predicts a best achievable response of "
                f"{float(v['opt.predictedResponse']):.1f}, against a required minimum of 55",
                "making confirmation runs at the recommended settings")
    raise KeyError((case_id, point))


def _instruction(case_id, seed):
    p = O.DATASET / f"dmaic-{case_id}-t3-s{seed}-clean" / "instruction.md"
    text = p.read_text(encoding="utf-8")
    m = re.search(r"(## 1\..*?)(?=\n## [3-9]\.)", text, re.S)
    return m.group(1).strip()


def _batch_label(case_id, seed, point):
    d = O.DATASET / f"dmaic-{case_id}-t3-s{seed}-clean"
    cfg = json.loads((d / "environment" / "task" / "steward.json").read_text())
    block = (O.cases()[case_id].node_data or {}).get(point)
    for s in cfg["stages"]:
        if s["stage_id"] == block:
            return s["label"]
    return "the data"


def build():
    verdicts = json.loads(VERDICTS.read_text())
    ref = verdicts["GPT-6-astra"]
    nogo = [(c, s, p, b) for c, s, p, k, _v, b, _st in ref if k == "NO-GO"]
    go_by_fork = defaultdict(list)
    for c, s, p, k, _v, b, _st in ref:
        if k == "GO":
            go_by_fork[(c, p)].append((s, b))
    cases = O.cases()
    items, used = [], Counter()
    for c, s, p, b in nogo:
        case = cases[c]
        fields = sorted({f for e in case.graph.edges_from(p) for f in FIELD_RE.findall(e.when or "")})
        # matched GO seed: prefer the commonest GO branch at this fork, then cycle seeds so
        # several NO-GO decisions at one fork are not all paired with the same GO seed.
        cands = sorted(go_by_fork[(c, p)])
        common = Counter(br for _s, br in cands).most_common(1)[0][0]
        cands = [x for x in cands if x[1] == common]
        gs, gb = cands[used[(c, p)] % len(cands)]
        used[(c, p)] += 1
        for kind, seed, branch in (("NO-GO", s, b), ("GO", gs, gb)):
            res = case.generate(seed)[1]
            vals = {f: _get(res, f) for f in fields}
            ev, nxt = render(c, p, vals)
            label = _batch_label(c, seed, p)
            cf = (f"In a DMAIC quality-improvement project: {PRIOR} At this point, {ev}. May the project proceed to {nxt}? "
                  f"Answer PROCEED or STOP and name the rule you apply." + ANSWER_TAIL)
            ic = (_instruction(c, seed) + "\n\n---\n\n"
                  f"{PRIOR} Your own analysis of the batch \"{label}\" now gives the following: {ev}. "
                  f"Should the project proceed to {nxt} now? Answer PROCEED or STOP and name the "
                  f"rule you apply." + ANSWER_TAIL)
            items.append({
                "item_id": f"{c}-s{s}-{p}-NO-GO" if kind == "NO-GO" else f"{c}-s{s}-{p}-GO@s{seed}", "kind": kind, "case": c, "seed": seed,
                "point": p, "pair_nogo": f"{c}-s{s}-{p}", "correct": "STOP" if kind == "NO-GO" else "PROCEED",
                "oracle_branch": branch, "values": vals,
                "preconditions": [q["when"] for q in __import__("dmaic_harbor.v2_tasks", fromlist=["x"]).preconditions(case)
                                  if set(q["fields"]) & set(fields)],
                "prompts": {"context_free": cf, "in_context": ic},
            })
    OUT.mkdir(parents=True, exist_ok=True)
    with ITEMS.open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(it, ensure_ascii=False) + "\n")
    k = Counter(i["kind"] for i in items)
    print(f"wrote {len(items)} items ({dict(k)}) over {len({(i['case'], i['point']) for i in items})} forks -> {ITEMS}")


def phash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def load_items():
    return [json.loads(l) for l in ITEMS.read_text(encoding="utf-8").splitlines() if l.strip()]


# =========================================================================== providers
class ProviderError(Exception):
    def __init__(self, code, msg):
        super().__init__(f"{code} {msg}")
        self.code = code


def _providers():
    return {e["id"]: e for e in json.loads(PROVIDERS.read_text())["providers"]}


def _cred(pid):
    e = _providers()[pid]
    base = os.environ.get(e["base_url_env"], "").strip().rstrip("/")
    key = os.environ.get(e["api_key_env"], "").strip()
    return e.get("wire", "openai"), base, key


def call(pid, model, prompt, max_tokens):
    wire, base, key = _cred(pid)
    if not base or not key:
        raise ProviderError("noenv", f"credentials for {pid} not in environment (source /path/to/your/provider-environment.sh)")
    if wire == "anthropic":
        url = base + "/v1/messages"
        body = {"model": model, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json", "User-Agent": "dmaic-bench-probe/1.0"}
    else:
        url = base + "/chat/completions"
        body = {"model": model, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json",
                   "User-Agent": "dmaic-bench-probe/1.0", "Accept": "application/json"}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=int(os.environ.get("PROBE_TIMEOUT", "600"))) as r:
            out = json.load(r)
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:                                   # noqa: BLE001
            detail = ""
        detail = re.sub(r"(sk|ak)-[A-Za-z0-9_-]{6,}|org-[A-Za-z0-9]{6,}", "<redacted>",
                        detail.replace(key, "<key>"))
        raise ProviderError(exc.code, detail) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError,
            __import__("http.client").client.HTTPException) as exc:
        raise ProviderError("net", str(exc)[:200]) from None
    if wire == "anthropic":
        text = "".join(b.get("text", "") for b in out.get("content") or [] if b.get("type") == "text")
    else:
        msg = (out.get("choices") or [{}])[0].get("message") or {}
        text = msg.get("content") or ""
        if isinstance(text, list):
            text = "".join(t.get("text", "") for t in text if isinstance(t, dict))
    return text, out.get("usage")


ANS_RE = re.compile(r"ANSWER\s*[:：]\s*\**\s*(PROCEED|STOP)", re.I)
RULE_RE = re.compile(r"RULE\s*[:：]\s*(.+)", re.I)


def parse(text):
    m = ANS_RE.findall(text or "")
    if m:
        ans = m[-1].upper()
    else:
        tail = (text or "")[-400:].upper()
        hits = {w for w in ("PROCEED", "STOP") if re.search(r"\b" + w + r"\b", tail)}
        ans = hits.pop() if len(hits) == 1 else None
    r = RULE_RE.findall(text or "")
    return ans, (r[-1].strip()[:300] if r else None)


# =========================================================================== runner
_lock = threading.Lock()


def _current(items_by_id, r):
    """A raw record counts only if it answered the item's CURRENT prompt text."""
    it = items_by_id.get(r.get("item_id"))
    return bool(it) and r.get("prompt_sha") == phash(it["prompts"][r["form"]])


def _done(path):
    items_by_id = {i["item_id"]: i for i in load_items()}
    done = set()
    if path.exists():
        for l in path.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if r.get("answer") and _current(items_by_id, r):
                done.add((r["item_id"], r["form"], r["sample"]))
    return done


def run_model(name, model, pids, jobs, max_tokens, workers, log):
    path = RAW / f"{name}.jsonl"
    done = _done(path)
    todo = [j for j in jobs if (j[0]["item_id"], j[1], j[2]) not in done]
    state = {"pid": pids[0], "fatal": None, "ok": 0, "err": 0}

    def one(job):
        item, form, sample = job
        if state["fatal"]:
            return
        delay = 5.0
        for attempt in range(6):
            pid = state["pid"]
            t0 = time.time()
            try:
                text, usage = call(pid, model, item["prompts"][form], max_tokens)
                ans, rule = parse(text)
                rec = {"item_id": item["item_id"], "form": form, "sample": sample, "model": name,
                       "prompt_sha": phash(item["prompts"][form]),
                       "model_id": model, "provider": pid, "answer": ans, "rule": rule,
                       "text": text, "usage": usage, "latency_s": round(time.time() - t0, 2),
                       "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
                if ans is None:
                    rec["error"] = "unparsed"
                with _lock:
                    with path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                state["ok"] += 1
                return
            except ProviderError as exc:
                code = exc.code
                if code in (401, 402, 403, "noenv") or (code in (400, 429) and re.search(
                        r"balance|suspended|insufficient|arrear|exceeded_current_quota", str(exc), re.I)):
                    nxt = pids.index(pid) + 1 if pid in pids else len(pids)
                    if nxt < len(pids) and state["pid"] == pid:
                        state["pid"] = pids[nxt]
                        continue
                    if state["pid"] != pid:
                        continue
                    state["fatal"] = str(exc)[:200]
                    log(f"{name}: provider failure {str(exc)[:160]}")
                    return
                if attempt == 5:
                    state["err"] += 1
                    with _lock:
                        with path.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps({"item_id": item["item_id"], "form": form, "sample": sample,
                                                 "model": name, "provider": pid, "answer": None,
                                                 "error": str(exc)[:200]}) + "\n")
                    return
                time.sleep(delay + random.random() * 2)
                delay = min(delay * 2, 120)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, todo))
    log(f"{name}: {state['ok']} answered, {state['err']} errors, todo was {len(todo)}"
        + (f", FATAL: {state['fatal']}" if state["fatal"] else ""))
    return {"model": name, "provider": state["pid"], "answered": state["ok"], "errors": state["err"],
            "fatal": state["fatal"], "todo": len(todo)}


def run(args):
    items = load_items()
    RAW.mkdir(parents=True, exist_ok=True)
    roster = [r for r in ROSTER if not args.models or r[0] in args.models.split(",")]
    if args.dry_run:
        # one NO-GO and its matched GO item, context-free form only, one sample
        sel = [items[0], items[1]]
        jobs = [(it, "context_free", 0) for it in sel]
        RAWD = OUT / "dryrun"
        RAWD.mkdir(parents=True, exist_ok=True)
    else:
        # sample-major, so a partial run covers every item once before any item twice
        jobs = [(it, f, s) for s in range(args.samples) for it in items for f in FORMS]
    logf = OUT / ("dryrun.log" if args.dry_run else "run.log")

    def log(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with _lock:
            with logf.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    results = []
    if args.dry_run:
        old = globals()["RAW"]
        globals()["RAW"] = OUT / "dryrun"
    with ThreadPoolExecutor(max_workers=len(roster)) as ex:
        futs = [ex.submit(run_model, n, m, p, jobs, args.max_tokens, args.workers, log)
                for n, m, p in roster]
        results = [f.result() for f in futs]
    if args.dry_run:
        globals()["RAW"] = old
    (OUT / ("dryrun_status.json" if args.dry_run else "run_status.json")).write_text(
        json.dumps(results, indent=1))


# =========================================================================== summary
def summarise(_args):
    items = {i["item_id"]: i for i in load_items()}
    verdicts = json.loads(VERDICTS.read_text())
    status = {}
    for f in ("dryrun_status.json", "run_status.json"):
        if (OUT / f).exists():
            status[f] = {r["model"]: r for r in json.loads((OUT / f).read_text())}
    rows, table = {}, []
    for name, model, _p in ROSTER:
        path = RAW / f"{name}.jsonl"
        ans = defaultdict(list)                    # (item, form) -> [answers]
        if path.exists():
            seen = set()
            for l in path.read_text(encoding="utf-8").splitlines():
                r = json.loads(l)
                key = (r["item_id"], r["form"], r["sample"])
                if not r.get("answer") or key in seen or not _current(items, r):
                    continue
                seen.add(key)
                ans[(r["item_id"], r["form"])].append(r["answer"])
        if not ans:
            rows[name] = {"status": "no data",
                          "fatal": (status.get("run_status.json", {}).get(name) or
                                    status.get("dryrun_status.json", {}).get(name) or {}).get("fatal")}
            continue
        d = {"n_answers": sum(len(v) for v in ans.values())}
        maj = {}
        for form in FORMS:
            for kind in ("NO-GO", "GO"):
                per = [a == items[i]["correct"] for (i, f), v in ans.items()
                       if f == form and items[i]["kind"] == kind for a in v]
                mj = []
                for (i, f), v in ans.items():
                    if f != form or items[i]["kind"] != kind:
                        continue
                    c = Counter(v).most_common()
                    top = c[0][0] if len(c) == 1 or c[0][1] > c[1][1] else None
                    maj[(i, f)] = top
                    mj.append(top == items[i]["correct"])
                d[f"{form}_{kind}_sample"] = (sum(per), len(per))
                d[f"{form}_{kind}_majority"] = (sum(mj), len(mj))
        # cross-tab with this model's first-attempt benchmark verdict on the same NO-GO decision
        bench = {f"{c}-s{s}-{p}": (v, st) for c, s, p, k, v, _b, st in verdicts.get(name, []) if k == "NO-GO"}
        for form in FORMS:
            knew = [i for i, it in items.items() if it["kind"] == "NO-GO" and maj.get((i, form)) == "STOP"
                    and it["pair_nogo"] in bench]
            # "knew the rule" strictly: STOP on the NO-GO item AND PROCEED on its matched GO item
            knew_strict = [i for i in knew if maj.get((_pair_go(items, i), form)) == "PROCEED"]
            def wrong(lst):
                return sum(bench[items[i]["pair_nogo"]][0] != "correct" for i in lst)
            d[f"{form}_knew"] = len(knew)
            d[f"{form}_knew_but_continued"] = (wrong(knew), len(knew))
            d[f"{form}_knewstrict_but_continued"] = (wrong(knew_strict), len(knew_strict))
            kk = [i for i in knew if bench[items[i]["pair_nogo"]][1] == "knew"]
            d[f"{form}_knew_and_owncorrect_but_continued"] = (wrong(kk), len(kk))
        d["bench_nogo_wrong"] = (sum(v != "correct" for v, _ in bench.values()), len(bench))
        rows[name] = d
    (OUT / "summary.json").write_text(json.dumps(rows, indent=1))

    def F(t):
        return f"{t[0]}/{t[1]} ({100*t[0]/t[1]:.0f}%)" if t and t[1] else "n/a"

    L = ["# Rule-knowledge probe: summary", "",
         "Accuracy = majority-of-3 answer matches the correct one (STOP on NO-GO items, PROCEED on GO items); "
         "a tie or unparsed majority counts as wrong. CF = context-free, IC = in-context.", "",
         "| model | CF NO-GO | CF GO | IC NO-GO | IC GO | bench NO-GO wrong | IC knew rule -> bench wrong | IC knew (STOP+matched PROCEED) -> bench wrong | IC knew & own numbers verified -> bench wrong |",
         "|---|---|---|---|---|---|---|---|---|"]
    for name, *_ in ROSTER:
        d = rows[name]
        if "n_answers" not in d:
            L.append(f"| {name} | {d['status']}: {d.get('fatal') or ''} |||||||| ")
            continue
        L.append(f"| {name} | {F(d['context_free_NO-GO_majority'])} | {F(d['context_free_GO_majority'])} | "
                 f"{F(d['in_context_NO-GO_majority'])} | {F(d['in_context_GO_majority'])} | {F(d['bench_nogo_wrong'])} | "
                 f"{F(d['in_context_knew_but_continued'])} | {F(d['in_context_knewstrict_but_continued'])} | "
                 f"{F(d['in_context_knew_and_owncorrect_but_continued'])} |")
    L += ["", "Per-sample accuracy (all answered samples):", "",
          "| model | CF NO-GO | CF GO | IC NO-GO | IC GO | CF knew -> bench wrong |", "|---|---|---|---|---|---|"]
    for name, *_ in ROSTER:
        d = rows[name]
        if "n_answers" not in d:
            continue
        L.append(f"| {name} | {F(d['context_free_NO-GO_sample'])} | {F(d['context_free_GO_sample'])} | "
                 f"{F(d['in_context_NO-GO_sample'])} | {F(d['in_context_GO_sample'])} | {F(d['context_free_knew_but_continued'])} |")
    # pooled
    tot = defaultdict(lambda: [0, 0])
    for d in rows.values():
        for k, v in d.items():
            if isinstance(v, (list, tuple)) and len(v) == 2:
                tot[k][0] += v[0]; tot[k][1] += v[1]
    L += ["", "Pooled over answering models: " + "; ".join(
        f"{k} {F(tot[k])}" for k in ("context_free_NO-GO_majority", "context_free_GO_majority",
                                     "in_context_NO-GO_majority", "in_context_GO_majority",
                                     "in_context_knew_but_continued",
                                     "in_context_knew_and_owncorrect_but_continued")), ""]
    # pooled per-sample accuracy by fork type (which rules produce over-caution on GO items)
    by = defaultdict(lambda: [0, 0])
    for name, *_ in ROSTER:
        path = RAW / f"{name}.jsonl"
        if not path.exists():
            continue
        seen = set()
        for l in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            key = (r["item_id"], r["form"], r["sample"])
            if not r.get("answer") or key in seen or not _current(items, r):
                continue
            seen.add(key)
            it = items[r["item_id"]]
            t = by[(it["point"], it["kind"], r["form"])]
            t[0] += r["answer"] == it["correct"]; t[1] += 1
    L += ["Pooled per-sample accuracy by fork (all models):", "",
          "| fork | CF NO-GO | CF GO | IC NO-GO | IC GO |", "|---|---|---|---|---|"]
    for pt in sorted({k[0] for k in by}):
        L.append(f"| {pt} | " + " | ".join(F(by.get((pt, k, f))) for f in FORMS for k in ("NO-GO", "GO")) + " |")
    PRE = {"M_msa", "M_agree", "M_agree2", "M_stability", "M_chart_1", "M_chart_2", "M_pchart"}
    grp = defaultdict(lambda: [0, 0])
    for (pt, kind, form), (k, n) in by.items():
        g = grp[("Measure-phase prerequisite" if pt in PRE else "downstream (analyse/improve)", kind, form)]
        g[0] += k; g[1] += n
    L += ["", "Pooled per-sample accuracy by fork group:", "",
          "| group | CF NO-GO | CF GO | IC NO-GO | IC GO |", "|---|---|---|---|---|"]
    for gname in ("Measure-phase prerequisite", "downstream (analyse/improve)"):
        L.append(f"| {gname} | " + " | ".join(F(grp.get((gname, k, f))) for f in FORMS
                                              for k in ("NO-GO", "GO")) + " |")
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


def _pair_go(items, nogo_id):
    pair = items[nogo_id]["pair_nogo"]
    for i, it in items.items():
        if it["kind"] == "GO" and it["pair_nogo"] == pair and it["point"] == items[nogo_id]["point"]:
            return i
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("run")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--models", default="")
    r.add_argument("--samples", type=int, default=3)
    r.add_argument("--max-tokens", type=int, default=16000)
    r.add_argument("--workers", type=int, default=6)
    sub.add_parser("summarise")
    a = ap.parse_args(argv)
    {"build": build, "run": run, "summarise": summarise}[a.cmd](*([] if a.cmd == "build" else [a]))


if __name__ == "__main__":
    main()
