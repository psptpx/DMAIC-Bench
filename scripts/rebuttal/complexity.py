#!/usr/bin/env python3
"""Decision-network size of the DMAIC-Bench corpus, and the size/genericity of the rule baseline
(rebuttal, reviewer w5kR: "which aspects need language understanding beyond a rule system?").

Read-only. No model call, no Docker. Two parts:

1. GRAPH. For every case graph (``v2_tasks.discover()``; DMAIC_PILOT_DOMAINS=1 adds the
   life-science pilot adb_c40/41 and the X6 unseen cases adb_c42/43): nodes, edges, forks
   (out-degree > 1), graded forks (forks on the oracle walk of at least one corpus seed),
   terminals (out-degree 0), methods / method families, guard fields and atomic guard
   predicates, every simple path entry -> terminal (DFS; a cycle check is reported -- a graph
   with a cycle has its *simple* paths counted), the distinct reference routes realised over the
   corpus seeds and their lengths, and per-node admissible-method counts. Plus the taxonomy
   vocabulary, and a clearly-labelled b^d illustration from the corpus's own branching factors.

2. RULE BASELINE CODE. Lines of code, named thresholds, word lists, data-shape recognisers,
   method ids hard-coded, schema keys hard-coded, and a grep for case ids / node ids.

    DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 \
        scripts/rebuttal/complexity.py [--out output/rebuttal/complexity]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("DMAIC_PILOT_DOMAINS", "1")
ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "harbor" / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import yaml                                                         # noqa: E402
from dmaic_bench.core.graph import walk                            # noqa: E402
from dmaic_harbor import v2_tasks as V                             # noqa: E402

INDUSTRIAL_DATASET = ROOT / "harbor" / "datasets" / "dmaic-bench"
GROUPS = {"industrial (97-task corpus)": None,                    # seeds from the dataset
          "life-science pilot (c40, c41)": ("adb_c40", "adb_c41"),
          "X6 unseen (c42, c43)": ("adb_c42", "adb_c43")}
FIELD_RE = re.compile(r"\b([a-z][a-zA-Z0-9_]*\.[a-zA-Z0-9_]+)\b")
ATOM_RE = re.compile(r"([a-z][a-zA-Z0-9_]*\.[a-zA-Z0-9_]+)\s*(>=|<=|==|!=|>|<)\s*"
                     r"([A-Za-z0-9_.'\"-]+)")


def norm_field(f: str) -> str:
    """'chart1.outOfControl' -> 'chart.outOfControl' (per-case aliases of the same quantity)."""
    pre, attr = f.split(".", 1)
    return re.sub(r"\d+$", "", pre) + "." + attr


def corpus_seeds() -> dict:
    out = defaultdict(list)
    for d in sorted(INDUSTRIAL_DATASET.iterdir()):
        if d.is_dir() and d.name.endswith("-clean"):
            meta = tomllib.loads((d / "task.toml").read_text())["metadata"]
            out[meta["case_id"]].append(int(meta["seed"]))
    return out


def simple_paths(graph) -> tuple:
    """All simple paths entry -> terminal; also whether the graph has a cycle reachable from
    entry."""
    adj = defaultdict(list)
    for e in graph.edges:
        adj[e.source].append(e.target)
    paths, cyclic = [], False

    def dfs(node, path, onpath):
        nonlocal cyclic
        if not adj[node]:
            paths.append(list(path))
            return
        for t in adj[node]:
            if t in onpath:
                cyclic = True
                continue
            path.append(t)
            onpath.add(t)
            dfs(t, path, onpath)
            onpath.discard(t)
            path.pop()
    dfs(graph.entry, [graph.entry], {graph.entry})
    return paths, cyclic


def case_stats(c, seeds) -> dict:
    g = c.graph
    outdeg = Counter(e.source for e in g.edges)
    keys = [n.key for n in g.nodes]
    forks = [k for k in keys if outdeg[k] > 1]
    terminals = [k for k in keys if outdeg[k] == 0]
    paths, cyclic = simple_paths(g)
    # methods admissible per node, union over seeds (method_policy can change them per seed)
    per_node = defaultdict(set)
    routes, graded, decisions = Counter(), set(), 0
    for s in seeds:
        _b, res = c.generate(s)
        for n in g.nodes:
            per_node[n.key] |= set(c.methods_at(n.key, res)) | set(n.methods)
            per_node[n.key] |= set((c.accepted_methods or {}).get(n.key, ()))
        r = tuple(walk(g, res))
        routes[r] += 1
        on = [k for k in r[:-1] if outdeg[k] > 1]
        graded |= set(on)
        decisions += len(on)
    methods = set().union(*per_node.values()) if per_node else set()
    guard_fields, atoms, guarded_edges = set(), set(), 0
    for e in g.edges:
        if e.when:
            guarded_edges += 1
            guard_fields |= {norm_field(f) for f in FIELD_RE.findall(e.when)}
            atoms |= {(norm_field(f), op, lit) for f, op, lit in ATOM_RE.findall(e.when)}
    with_methods = [k for k in keys if per_node[k]]
    return {
        "case": c.case_id, "title": c.title, "seeds": list(seeds),
        "nodes": len(keys), "edges": len(g.edges), "guarded_edges": guarded_edges,
        "forks": len(forks), "graded_forks": len(graded), "terminals": len(terminals),
        "fork_outdeg": [outdeg[k] for k in forks],
        "methods": sorted(methods), "families": sorted({m.split(".")[0] for m in methods}),
        "guard_fields": sorted(guard_fields), "guard_atoms": sorted(map(list, atoms)),
        "simple_paths": len(paths), "cyclic": cyclic,
        "path_lengths": sorted(len(p) for p in paths),
        "path_forks": sorted(sum(outdeg[k] > 1 for k in p[:-1]) for p in paths),
        "ref_routes": len(routes), "ref_route_lengths": sorted(len(r) for r in routes),
        "graded_decisions": decisions,
        "methods_per_node": {k: len(per_node[k]) for k in with_methods},
        "nodes_with_methods": len(with_methods),
        "nodes_multi_method": sum(len(per_node[k]) > 1 for k in with_methods),
        "phases": dict(Counter(n.phase for n in g.nodes)),
    }


def taxonomy() -> dict:
    t = yaml.safe_load((ROOT / "dmaic_bench" / "taxonomy.yaml").read_text())
    ms = t["methods"]
    fam = Counter(m["family"] for m in ms)
    return {"methods": len(ms), "families": len(fam), "by_family": dict(sorted(fam.items()))}


def summarise_group(rows) -> dict:
    allm = set().union(*(set(r["methods"]) for r in rows))
    fo = [d for r in rows for d in r["fork_outdeg"]]
    rl = [x for r in rows for x in r["ref_route_lengths"]]
    pf = [x for r in rows for x in r["path_forks"]]
    mpn = [v for r in rows for v in r["methods_per_node"].values()]
    return {
        "cases": len(rows), "nodes": sum(r["nodes"] for r in rows),
        "edges": sum(r["edges"] for r in rows),
        "guarded_edges": sum(r["guarded_edges"] for r in rows),
        "forks": sum(r["forks"] for r in rows), "graded_forks": sum(r["graded_forks"] for r in rows),
        "terminals": sum(r["terminals"] for r in rows),
        "simple_paths": sum(r["simple_paths"] for r in rows),
        "any_cyclic": any(r["cyclic"] for r in rows),
        "ref_routes": sum(r["ref_routes"] for r in rows),
        "seeds": sum(len(r["seeds"]) for r in rows),
        "graded_decisions": sum(r["graded_decisions"] for r in rows),
        "distinct_methods": len(allm), "methods": sorted(allm),
        "distinct_families": len({m.split(".")[0] for m in allm}),
        "distinct_guard_fields": len(set().union(*(set(r["guard_fields"]) for r in rows))),
        "distinct_guard_atoms": len({tuple(a) for r in rows for a in r["guard_atoms"]}),
        "guard_atom_case_counts": sorted(([list(a), n] for a, n in Counter(
            tuple(a) for r in rows for a in r["guard_atoms"]).items()), key=lambda x: -x[1]),
        "guard_atoms_single_case": sum(1 for n in Counter(
            tuple(a) for r in rows for a in r["guard_atoms"]).values() if n == 1),
        "fork_outdeg_mean": statistics.fmean(fo) if fo else 0, "fork_outdeg_max": max(fo or [0]),
        "fork_outdeg_hist": dict(sorted(Counter(fo).items())),
        "ref_route_len_hist": dict(sorted(Counter(rl).items())),
        "ref_route_len_mean": statistics.fmean(rl) if rl else 0,
        "forks_per_path_mean": statistics.fmean(pf) if pf else 0, "forks_per_path_max": max(pf or [0]),
        "methods_per_node_hist": dict(sorted(Counter(mpn).items())),
        "methods_per_node_mean": statistics.fmean(mpn) if mpn else 0,
    }


# --------------------------------------------------------------------------- part 2: code audit
def audit_rule_code(path: Path, cases: dict) -> dict:
    src = path.read_text()
    lines = src.splitlines()
    # the contestant proper: from the shape recogniser to the end of RuleBaseline.write
    start = next(i for i, l in enumerate(lines) if l.startswith("IMPROVE_WORDS") or
                 l.startswith("GRR_MAX_PCT_SV"))
    end = next(i for i, l in enumerate(lines) if l.startswith("# ----") and "oracle variants" in l)
    body = lines[start:end]
    in_doc, code = False, []
    for l in body:
        s = l.strip()
        if s.startswith('"""'):
            if not (s.count('"""') == 2 and len(s) > 3):
                in_doc = not in_doc
            continue
        if in_doc or not s or s.startswith("#"):
            continue
        code.append(l)
    total_code = [l for l in lines if l.strip() and not l.strip().startswith("#")]
    thresholds = re.findall(r"^([A-Z_]+)\s*=\s*([0-9.]+)", src, re.M)
    words = {k: re.findall(r'"([^"]+)"', v) for k, v in
             re.findall(r"^([A-Z_]+_WORDS)\s*=\s*\((.*?)\)", src, re.M | re.S)}
    vocab = {m["method_id"] for m in yaml.safe_load(
        (ROOT / "dmaic_bench" / "taxonomy.yaml").read_text())["methods"]} | {"quality.pareto"}
    method_ids = sorted(set(re.findall(r'"([a-z_]+\.[a-z_]+)"', "\n".join(body))) & vocab)
    shapes = re.findall(r'return "([a-z_]+)"', src[src.index("def shape"):src.index("def phase_of")])
    shape_keys = sorted(set(re.findall(r'"([a-zA-Z0-9]+)"',
                                       src[src.index("def shape"):src.index("def phase_of")])) -
                        set(shapes) - {"surface"})
    out_fields = sorted((set(re.findall(r'\.get\("([A-Za-z]+)"', "\n".join(body))) |
                         set(re.findall(r'o\["([A-Za-z]+)"\]', "\n".join(body)))) -
                        {"message", "outcome", "refusal", "stage_id", "data", "subgroupSize"})
    case_ids = sorted(set(re.findall(r"adb_c\d+", "\n".join(body))))
    node_keys = {n.key for c in cases.values() for n in c.graph.nodes}
    node_hits = sorted({k for k in node_keys if re.search(r"\b" + re.escape(k) + r"\b",
                                                          "\n".join(body))})
    # inline numeric literals in decision code (beyond the named thresholds)
    inline = re.findall(r"(?<![\w.])(\d+\.\d+|\d+)(?![\w.])", "\n".join(code))
    return {
        "file": str(path.relative_to(ROOT)), "file_lines": len(lines),
        "file_code_lines": len(total_code), "contestant_code_lines": len(code),
        "named_thresholds": thresholds, "phase_word_lists": words,
        "data_shapes": shapes, "n_data_shapes": len(set(shapes)),
        "schema_keys_in_shape_recogniser": shape_keys,
        "method_ids_hardcoded": method_ids, "n_method_ids": len(method_ids),
        "toolkit_output_fields_read": out_fields,
        "case_ids_in_contestant": case_ids, "node_keys_in_contestant": node_hits,
        "inline_numeric_literals": dict(Counter(inline)),
        "gate_calls": len(re.findall(r"self\.gate\(", src)),
    }


# --------------------------------------------------------------------------- transfer inventory
TRANSFER_TASKS = {"adb_c40": "portability-pilot-v2", "adb_c41": "portability-pilot-v2",
                  "adb_c42": "x6-unseen-v1", "adb_c43": "x6-unseen-v1"}


def _toolkit_src(task_dir: Path) -> str:
    return re.search(r"<<'PYEOF'\n(.*?)\nPYEOF", (task_dir / "solution" / "solve.sh").read_text(),
                     re.S).group(1)


def _func_loc(src: str) -> dict:
    out, cur = {}, None
    for l in src.splitlines():
        m = re.match(r"def (\w+)\(", l)
        if m:
            cur = m.group(1)
            out[cur] = 0
        elif re.match(r"\S", l):
            cur = None
        if cur and l.strip() and not l.strip().startswith("#"):
            out[cur] += 1
    return out


def transfer_inventory(cases: dict, code: dict, rows: list) -> dict:
    """What an author would have to add to the rule baseline for each transfer case. Counts only;
    the LOC band below is an analogy estimate, labelled as such in the output."""
    ind_src = _toolkit_src(INDUSTRIAL_DATASET / "dmaic-adb_c25-t3-s0-clean")
    ind_funcs = _func_loc(ind_src)
    pilot_funcs = _func_loc(_toolkit_src(ROOT / "harbor" / "datasets" / "portability-pilot-v2" /
                                         "dmaic-adb_c40-t3-s0-clean"))
    named = {float(v) for _k, v in code["named_thresholds"]} | {30.0 / 100}
    byc = {r["case"]: r for r in rows}
    out = {}
    for cid, ds in TRANSFER_TASKS.items():
        td = ROOT / "harbor" / "datasets" / ds / f"dmaic-{cid}-t3-s0-clean"
        new_src = _toolkit_src(td)
        base = set(ind_funcs) | (set(pilot_funcs) if ds.startswith("x6") else set())
        new_funcs = {k: v for k, v in _func_loc(new_src).items() if k not in base}
        st = json.loads((td / "environment" / "task" / "steward.json").read_text())
        blocks = json.loads((td / "environment" / "task" / "blocks.json").read_text())
        schemas = {tuple(sorted(v)) for k, v in blocks.items() if k != "define" and isinstance(v, dict)}
        r = byc[cid]
        atoms = r["guard_atoms"]
        covered = [a for a in atoms
                   if re.fullmatch(r"-?\d+(\.\d+)?", a[2]) and float(a[2]) in named]
        gates = sorted({g for stg in st["stages"] for g in (stg.get("unlock") or {}).get("gates", [])})
        methods = r["methods"]
        out[cid] = {
            "batches": len(st["stages"]), "data_batches": len(st["stages"]) - 1,
            "distinct_top_level_schemas": len(schemas),
            "new_methods": len(methods), "methods": methods,
            "rule_shapes_matching": 0,  # filled from the transfer run (every batch -> 'charter')
            "toolkit_new_function_loc_in_package": sum(new_funcs.values()),
            "forks": r["forks"], "guard_atoms": len(atoms), "guard_atom_list": atoms,
            "guard_atoms_with_an_industrial_threshold_value": len(covered),
            "steward_gates_needing_a_declared_value": gates,
            "structured_rules_in_define_batch": sorted(k for k, v in blocks.get("define", {}).items()
                                                      if isinstance(v, dict)) +
            sorted({k for v in blocks.values() if isinstance(v, dict)
                    for k, vv in v.items() if k.endswith("Rules") and isinstance(vv, dict)}),
        }
    ratio = code["contestant_code_lines"] / (code["n_data_shapes"] + code["n_method_ids"])
    for cid, d in out.items():
        units = d["data_batches"] + d["new_methods"]
        d["loc_estimate_decision_code"] = [round(ratio * units), round(ratio * units + 70)]
    return {"per_case": out, "loc_per_shape_or_method_industrial": ratio,
            "note": ("ESTIMATE by analogy: the industrial contestant spends "
                     f"{ratio:.1f} code lines per data shape or method id it handles "
                     f"({code['contestant_code_lines']} lines / ({code['n_data_shapes']} shapes + "
                     f"{code['n_method_ids']} method ids)). Lower bound = that ratio x (new data "
                     "(non-brief) batches + new methods); upper bound adds 70 lines for a new phase driver, "
                     "since these cases do not follow the gauge -> chart -> capability -> "
                     "analyse -> confirm sequence the driver hard-codes. Excludes the statistics "
                     "themselves (counted separately as the package's own new toolkit lines).")}


def write_md(out: Path, rows, groups, tax, code, extrap, inv=None):
    L = ["# Decision-network size and rule-baseline code audit", "",
         "Generated by `scripts/rebuttal/complexity.py` (read-only).", "",
         "## Per case", "",
         "| case | seeds | nodes | edges | guarded edges | forks | graded forks | terminals | "
         "simple paths entry->terminal | cyclic | ref. routes realised | ref. route length | "
         "methods | families | guard fields | nodes with >1 admissible method |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        rl = r["ref_route_lengths"]
        L.append(f"| {r['case']} | {len(r['seeds'])} | {r['nodes']} | {r['edges']} | "
                 f"{r['guarded_edges']} | {r['forks']} | {r['graded_forks']} | {r['terminals']} | "
                 f"{r['simple_paths']} | {'yes' if r['cyclic'] else 'no'} | {r['ref_routes']} | "
                 f"{min(rl)}-{max(rl)} | {len(r['methods'])} | {len(r['families'])} | "
                 f"{len(r['guard_fields'])} | {r['nodes_multi_method']}/{r['nodes_with_methods']} |")
    L += ["", "## Per group", "",
          "| group | cases | seeds | nodes | edges | guarded edges | forks | graded forks | "
          "terminals | simple paths | ref. routes | graded decisions | distinct methods | "
          "families | guard fields | atomic guard predicates | mean fork out-degree | "
          "forks per path (mean / max) |",
          "|---|" + "---|" * 17]
    for name, s in groups.items():
        L.append(f"| {name} | {s['cases']} | {s['seeds']} | {s['nodes']} | {s['edges']} | "
                 f"{s['guarded_edges']} | {s['forks']} | {s['graded_forks']} | {s['terminals']} | "
                 f"{s['simple_paths']} | {s['ref_routes']} | {s['graded_decisions']} | "
                 f"{s['distinct_methods']} | {s['distinct_families']} | "
                 f"{s['distinct_guard_fields']} | {s['distinct_guard_atoms']} | "
                 f"{s['fork_outdeg_mean']:.2f} | {s['forks_per_path_mean']:.2f} / "
                 f"{s['forks_per_path_max']} |")
    L += ["", "Reference-route length histogram (nodes per route, distinct routes):", ""]
    for name, s in groups.items():
        L.append(f"- {name}: {s['ref_route_len_hist']} (mean {s['ref_route_len_mean']:.1f})")
    L += ["", "Admissible methods per batch-bearing node (histogram {k: nodes}):", ""]
    for name, s in groups.items():
        L.append(f"- {name}: {s['methods_per_node_hist']} (mean {s['methods_per_node_mean']:.2f})")
    L += ["", f"Taxonomy: {tax['methods']} methods in {tax['families']} families: "
          f"{tax['by_family']}", "", "## Illustration: b^d (assumption-explicit)", "",
          extrap["note"], "", "| b (fork out-degree) | d (forks on a route) | b^d routes |",
          "|---|---|---|"]
    for b, d, v, lab in extrap["table"]:
        L.append(f"| {b:.2f} ({lab[0]}) | {d} ({lab[1]}) | {v:,.0f} |")
    if inv:
        L += ["", "## Transfer inventory (what extending the rule baseline would need)", "",
              inv["note"], "",
              "| case | batches (non-brief) | new methods | new toolkit lines in the package (shared by the pair) | forks | guard atoms "
              "| atoms whose literal equals an industrial threshold value (not the same quantity) | steward gates needing a "
              "declared value | decision-code LOC estimate |", "|---|---|---|---|---|---|---|---|---|"]
        for cid, d in inv["per_case"].items():
            L.append(f"| {cid} | {d['batches']} ({d['data_batches']}) | {d['new_methods']} | "
                     f"{d['toolkit_new_function_loc_in_package']} | {d['forks']} | "
                     f"{d['guard_atoms']} | {d['guard_atoms_with_an_industrial_threshold_value']} | "
                     f"{', '.join(d['steward_gates_needing_a_declared_value']) or '-'} | "
                     f"{d['loc_estimate_decision_code'][0]}-{d['loc_estimate_decision_code'][1]} |")
    L += ["", "## Rule-baseline code audit", "", "```", json.dumps(code, indent=1), "```"]
    (out / "complexity.md").write_text("\n".join(L) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "output" / "rebuttal" / "complexity"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cases = V.discover()
    seeds = corpus_seeds()
    rows, groups = [], {}
    for name, ids in GROUPS.items():
        ids = ids or tuple(sorted(seeds))
        grp = []
        for cid in ids:
            c = cases[cid]
            r = case_stats(c, seeds.get(cid) or list(c.seeds))
            r["group"] = name
            grp.append(r)
        rows += grp
        groups[name] = summarise_group(grp)
    ind = groups["industrial (97-task corpus)"]
    b_mean, b_max = ind["fork_outdeg_mean"], ind["fork_outdeg_max"]
    d_mean = round(ind["forks_per_path_mean"])
    d_max = ind["forks_per_path_max"]
    table = []
    for b, bl in ((b_mean, "corpus mean"), (float(b_max), "corpus max")):
        for d, dl in ((d_mean, "corpus mean"), (d_max, "corpus max"), (2 * d_max, "2x corpus max"),
                      (3 * d_max, "3x corpus max")):
            table.append((b, d, b ** d, (bl, dl)))
    extrap = {"note": ("ILLUSTRATION, not a measurement. Assumes a tree of d forks per route, each "
                       "with b outgoing branches and no merging. b and d are this corpus's own "
                       "measured values (industrial group); 2x/3x d stands for a project that "
                       "chains two or three times as many guarded checks. Real DMAIC graphs merge "
                       "(several branches rejoin Control), so the measured simple-path counts in "
                       "the table above are far below b^d for the same d."),
              "table": table}
    tax = taxonomy()
    code = audit_rule_code(ROOT / "scripts" / "rebuttal" / "rule_baseline.py", cases)
    inv = transfer_inventory(cases, code, rows)
    (out / "complexity.json").write_text(json.dumps(
        {"per_case": rows, "groups": groups, "taxonomy": tax, "extrapolation": extrap,
         "rule_code": code, "transfer_inventory": inv}, indent=1, default=str))
    write_md(out, rows, groups, tax, code, extrap, inv)
    for name, s in groups.items():
        print(f"{name}: cases={s['cases']} nodes={s['nodes']} forks={s['forks']} "
              f"graded={s['graded_forks']} paths={s['simple_paths']} routes={s['ref_routes']} "
              f"methods={s['distinct_methods']} guard_fields={s['distinct_guard_fields']}")
    print("rule code:", {k: code[k] for k in ("file_code_lines", "contestant_code_lines",
                                              "n_data_shapes", "n_method_ids", "case_ids_in_contestant",
                                              "node_keys_in_contestant")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
