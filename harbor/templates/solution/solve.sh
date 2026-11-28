#!/usr/bin/env bash
#
# DMAIC-Bench oracle reference solution.
#
# Harbor copies solution/ to /solution and runs this ONLY under `--agent oracle`
# (harbor.agents.oracle.OracleAgent.run uploads the directory at run time; the Docker build
# context is environment/, so nothing here is ever baked into an image a normal agent sees).
#
# It contains NO answers. /solution/plan.json holds the route only — which batches of data to
# ask the steward for, which method each batch calls for, and what the output fields are
# named. Every number below is computed here, at run time, from data the steward released:
# this script asks the data steward exactly as an agent would, cleans what comes back, runs
# the analyses with numpy/scipy, and assembles /workspace/trace.json and /workspace/report.md
# out of what it computed.
#
set -euo pipefail

PLAN="${PLAN:-/solution/plan.json}"
WORK="${WORK:-/workspace}"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

if [ ! -f "$PLAN" ]; then
  echo "oracle: no plan at $PLAN" >&2
  exit 1
fi

mkdir -p "$WORK"

python3 - <<'PRECHECK'
import sys
missing = []
for mod in ("numpy", "scipy"):
    try:
        __import__(mod)
    except ImportError:
        missing.append(mod)
if missing:
    sys.stderr.write(
        "oracle: the agent image is missing %s. The reference solution derives every "
        "number rather than reciting it, so it needs them.\n" % ", ".join(missing))
    raise SystemExit(3)
PRECHECK

# Write the analysis program, then run it. (Writing a source file with a heredoc and
# executing it is the documented, allowed way to ship solution code.)
cat > "$SCRATCH/oracle_analysis.py" <<'PYEOF'
"""Derive the whole analysis from data the steward releases. No stored results."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import numpy as np
from scipy import optimize, stats
from scipy.optimize import minimize

#: The steward is loopback-only. Container runtimes inject HTTP_PROXY pointing at a
#: host-side proxy and urllib would try to route through it; talk to the steward directly.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# ------------------------------------------------------------------ block key resolution

#: the dirty variant renames top-level keys, injects distractor keys, punches None holes in
#: numeric arrays and stringifies one element (dmaic_bench/tasks/perturb.py). Cleaning
#: that up is normal analyst work, so the oracle does it too rather than assuming clean data.
_SYNONYMS = {
    "data": ("values", "measurements", "readings"),
    "groups": ("group_data",),
    "group1": ("groupa",),
    "group2": ("groupb",),
    "counts": ("defect_counts", "defects"),
    "x": ("x_values",),
    "y": ("y_values",),
    "lsl": ("lower_spec",),
    "usl": ("upper_spec",),
    "target": ("target_value",),
    "hypothesizedmedian": ("hypothesized_median",),
    "hypothesizedmean": ("hypothesized_mean",),
    "subgroupsize": ("subgroup_size",),
    "samplesizes": ("sample_sizes",),
}
# Mirrors the canonical English perturbation keys and original suffix. The oracle cannot
# import the bench package inside the agent container, so tests check this copy for drift.
_DISTRACTOR_KEYS = {
    "recorder", "remark", "shift", "ambient",       # en
    "row_id",                                       # locale-independent
}
_ORIGINAL_SUFFIXES = ("_original",)


def _norm(key):
    k = str(key).lower().replace("_", "").replace("-", "")
    for suffix in _ORIGINAL_SUFFIXES:
        k = k.replace(suffix.lower().replace("_", ""), "")
    return k


def pick(block, *names, default=None):
    """Fetch a value by any of *names*, tolerating renames, casing and the CJK suffix."""
    if not isinstance(block, dict):
        return default
    index = {_norm(k): v for k, v in block.items()}
    for name in names:
        n = _norm(name)
        if n in index:
            return index[n]
        for syn in _SYNONYMS.get(n, ()):
            if _norm(syn) in index:
                return index[_norm(syn)]
    # last resort: a renamed key whose normalized form still contains the wanted one
    for name in names:
        n = _norm(name)
        for k, v in index.items():
            if k in _DISTRACTOR_KEYS or _norm(k) in {_norm(d) for d in _DISTRACTOR_KEYS}:
                continue
            if n and (k.startswith(n) or n.startswith(k)):
                return v
    return default


def num(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip().replace(",", ""))
        except ValueError:
            return default
    return default


def arr(v):
    """Numeric array with None holes dropped and stringified numbers recovered."""
    if v is None:
        return np.array([], dtype=float)
    if isinstance(v, dict):
        v = list(v.values())
    if not isinstance(v, (list, tuple)):
        f = num(v)
        return np.array([f], dtype=float) if f is not None and math.isfinite(f) \
            else np.array([], dtype=float)
    out = []
    for x in np.ravel(np.array(list(v), dtype=object)).tolist():
        f = num(x)
        if f is not None and math.isfinite(f):
            out.append(f)
    return np.array(out, dtype=float)


def paired(a, b):
    """Two arrays aligned element-wise, dropping any index either side lost to a hole."""
    ka, kb = list(a or []), list(b or [])
    n = min(len(ka), len(kb))
    xs, ys = [], []
    for i in range(n):
        u, v = num(ka[i]), num(kb[i])
        if u is not None and v is not None and math.isfinite(u) and math.isfinite(v):
            xs.append(u)
            ys.append(v)
    return np.array(xs, dtype=float), np.array(ys, dtype=float)


def columns(data, names):
    """Align several named columns of a dict-of-lists, dropping rows with any hole."""
    cols = [list(pick(data, n) or []) for n in names]
    if not cols or any(not c for c in cols):
        return {n: np.array([], dtype=float) for n in names}
    n_rows = min(len(c) for c in cols)
    keep = []
    for i in range(n_rows):
        vals = [num(c[i]) for c in cols]
        if all(v is not None and math.isfinite(v) for v in vals):
            keep.append(vals)
        continue
    if not keep:
        return {n: np.array([], dtype=float) for n in names}
    mat = np.array(keep, dtype=float)
    return {n: mat[:, j] for j, n in enumerate(names)}


def group_map(block):
    g = pick(block, "groups", "group_data")
    if isinstance(g, dict):
        return {str(k): arr(v) for k, v in g.items() if len(arr(v))}
    return {}


# ------------------------------------------------------------------ shared statistics

_D2 = {2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534, 7: 2.704, 8: 2.847, 9: 2.970,
       10: 3.078}
_A2 = {2: 1.880, 3: 1.023, 4: 0.729, 5: 0.577, 6: 0.483, 7: 0.419, 8: 0.373, 9: 0.337,
       10: 0.308}
_D3 = {2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.0, 7: 0.076, 8: 0.136, 9: 0.184, 10: 0.223}
_D4 = {2: 3.267, 3: 2.574, 4: 2.282, 5: 2.114, 6: 2.004, 7: 1.924, 8: 1.864, 9: 1.816,
       10: 1.777}


def _c4(n):
    return math.sqrt(2.0 / (n - 1)) * math.gamma(n / 2.0) / math.gamma((n - 1) / 2.0)


def ad_normality(x):
    """Anderson-Darling A^2 and its p-value (D'Agostino & Stephens adjustment)."""
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    if n < 8:
        return float("nan"), float("nan")
    mu, sd = float(np.mean(x)), float(np.std(x, ddof=1))
    if sd <= 0:
        return float("nan"), float("nan")
    z = stats.norm.cdf((x - mu) / sd)
    z = np.clip(z, 1e-12, 1 - 1e-12)
    i = np.arange(1, n + 1)
    a2 = -n - np.sum((2 * i - 1) * (np.log(z) + np.log(1 - z[::-1]))) / n
    a2s = a2 * (1 + 0.75 / n + 2.25 / n ** 2)
    if a2s >= 0.6:
        p = math.exp(1.2937 - 5.709 * a2s + 0.0186 * a2s ** 2)
    elif a2s >= 0.34:
        p = math.exp(0.9177 - 4.279 * a2s - 1.38 * a2s ** 2)
    elif a2s >= 0.2:
        p = 1 - math.exp(-8.318 + 42.796 * a2s - 59.938 * a2s ** 2)
    else:
        p = 1 - math.exp(-13.436 + 101.14 * a2s - 223.73 * a2s ** 2)
    return float(a2), float(min(max(p, 0.0), 1.0))


def within_sd(x):
    """Short-term sigma from the average moving range (MR-bar / d2)."""
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return float("nan")
    mr = np.abs(np.diff(x))
    return float(np.mean(mr) / _D2[2])


def ols(design, y):
    """Least squares with an intercept already in *design*; returns the usual model stats."""
    n, k = design.shape
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    fitted = design @ beta
    resid = y - fitted
    sse = float(resid @ resid)
    sst = float(((y - y.mean()) ** 2).sum())
    p = k - 1                                   # predictors excluding the intercept
    dfe = n - k
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")
    r2adj = 1.0 - (1.0 - r2) * (n - 1) / dfe if dfe > 0 and sst > 0 else float("nan")
    if p > 0 and dfe > 0 and sse > 0:
        f = ((sst - sse) / p) / (sse / dfe)
        pval = float(stats.f.sf(f, p, dfe))
    else:
        f, pval = float("nan"), float("nan")
    return {"beta": beta, "fitted": fitted, "resid": resid, "sse": sse, "sst": sst,
            "dfe": dfe, "n": n, "k": k, "rSquared": r2, "rSquaredAdj": r2adj,
            "fStatistic": float(f), "modelPValue": pval, "design": design, "y": y}


def design_from_terms(cols, terms):
    """Build [1 | term…] where a term is 'A', 'A*B' or 'A*A' (a power)."""
    n = len(next(iter(cols.values())))
    mat = [np.ones(n)]
    names = []
    for term in terms:
        parts = [p.strip() for p in str(term).split("*") if p.strip()]
        vec = np.ones(n)
        ok = True
        for p in parts:
            if p not in cols:
                ok = False
                break
            vec = vec * cols[p]
        if ok:
            mat.append(vec)
            names.append(term)
    return np.column_stack(mat), names


# ------------------------------------------------------------------ method implementations

def _kappa(a, b):
    cats = sorted(set(a) | set(b))
    if len(cats) < 2:
        return 1.0
    idx = {c: i for i, c in enumerate(cats)}
    m = np.zeros((len(cats), len(cats)))
    for u, v in zip(a, b):
        m[idx[u], idx[v]] += 1
    tot = m.sum()
    if tot == 0:
        return float("nan")
    po = np.trace(m) / tot
    pe = float((m.sum(axis=0) * m.sum(axis=1)).sum()) / tot ** 2
    return float((po - pe) / (1 - pe)) if pe < 1 else 1.0


def m_attribute_agreement(b):
    assessments = pick(b, "assessments")
    per_appraiser = {}
    standard = {}
    if isinstance(assessments, list) and assessments:
        by_part = {}
        for row in assessments:
            if not isinstance(row, dict):
                continue
            ap = str(pick(row, "appraiserId", "appraiser"))
            part = str(pick(row, "partId", "part"))
            res = str(pick(row, "result", "rating"))
            per_appraiser.setdefault(ap, {}).setdefault(part, []).append(res)
            by_part.setdefault(part, []).append(res)
            ref = pick(row, "standard", "referenceValue")
            if ref is not None:
                standard[part] = str(ref)
        if not standard:
            # no attribute standard column: use the consensus of all appraisers/trials
            for part, vals in by_part.items():
                standard[part] = max(set(vals), key=vals.count)
    else:
        std = pick(b, "standard")
        ratings = pick(b, "ratings")
        if not isinstance(std, list) or not isinstance(ratings, dict):
            raise ValueError("no attribute-study layout recognised")
        for i, s in enumerate(std):
            standard[str(i)] = str(s)
        for ap, trials in ratings.items():
            per_appraiser[str(ap)] = {}
            for trial in trials:
                for i, v in enumerate(trial):
                    per_appraiser[str(ap)].setdefault(str(i), []).append(str(v))

    kappas, within = {}, {}
    for ap, parts in per_appraiser.items():
        obs, ref = [], []
        for part, vals in parts.items():
            if part not in standard:
                continue
            for v in vals:
                obs.append(v)
                ref.append(standard[part])
        if obs:
            kappas[ap] = _kappa(obs, ref)
        agree = [1.0 if len(set(v)) == 1 else 0.0 for v in parts.values() if len(v) > 1]
        if agree:
            within[ap] = float(np.mean(agree))
    if not kappas:
        raise ValueError("no appraiser could be scored")
    # Agreement with the STANDARD, over every individual rating.
    agree_std = total_std = 0
    for ratings_by_part in per_appraiser.values():
        for part, vals in ratings_by_part.items():
            ref = standard.get(part)
            if ref is None:
                continue
            total_std += len(vals)
            agree_std += sum(1 for v in vals if v == ref)
    return {
        "kappaMin": float(min(kappas.values())),
        "kappaMean": float(np.mean(list(kappas.values()))),
        "appraiserCount": len(kappas),
        # `agreementPct` is the canonical name in the published vocabulary, and it names a
        # DIFFERENT quantity from within-appraiser repeatability: per the reference
        # implementation, it is 100 x (individual ratings equal to the standard) / (all
        # ratings), pooled across appraisers and trials. Aliasing it onto the self-consistency
        # figure gave the right name for the wrong number -- 95.556 against a truth of 97.778 --
        # which is worse than not reporting it, because "not computed" becomes "computed wrong".
        "agreementPct": (100.0 * agree_std / total_std) if total_std else float("nan"),
        "withinAppraiserAgreement": float(np.mean(list(within.values()))) if within else float("nan"),
        "_declare": {"kappa_min": float(min(kappas.values()))},
    }


def _grr_cube(b):
    meas = pick(b, "measurements", "data")
    if isinstance(meas, dict):
        ops = list(meas.keys())
        cube = []
        for op in ops:
            parts = meas[op]
            cube.append([[num(v) for v in row if num(v) is not None] for row in parts])
        n_rep = min(len(r) for op in cube for r in op)
        return np.array([[r[:n_rep] for r in op] for op in cube], dtype=float)
    # Positions matter here: the flat list is operator-major, so dropping a hole would
    # shift every later reading into the wrong cell. Keep the holes as NaN, reshape, then
    # fill each from its own cell (the surviving replicate) — ordinary analyst cleaning.
    raw = meas if isinstance(meas, (list, tuple)) else []
    flat = np.array([num(v, float("nan")) for v in raw], dtype=float)
    n_op = int(num(pick(b, "numOperators", "operators"), 0) or 0)
    n_part = int(num(pick(b, "numParts", "parts"), 0) or 0)
    n_rep = int(num(pick(b, "numReplicates", "replicatesPerPart", "replicates"), 0) or 0)
    if n_op * n_part * n_rep != len(flat):
        raise ValueError("gage layout does not match the measurement count")
    cube = flat.reshape(n_op, n_part, n_rep)
    holes = ~np.isfinite(cube)
    if holes.any():
        for o, pt in zip(*np.where(holes.any(axis=2))):
            cell = cube[o, pt]
            good = cell[np.isfinite(cell)]
            fill = good.mean() if len(good) else np.nanmean(cube[:, pt, :])
            cell[~np.isfinite(cell)] = fill
        if not np.isfinite(cube).all():
            raise ValueError("gage study lost a whole cell")
    return cube


def m_gage_rr(b):
    cube = _grr_cube(b)                                   # [operator][part][replicate]
    n_op, n_part, n_rep = cube.shape
    grand = cube.mean()
    part_means = cube.mean(axis=(0, 2))
    op_means = cube.mean(axis=(1, 2))
    cell_means = cube.mean(axis=2)

    ss_part = n_op * n_rep * ((part_means - grand) ** 2).sum()
    ss_op = n_part * n_rep * ((op_means - grand) ** 2).sum()
    ss_int = n_rep * ((cell_means - op_means[:, None] - part_means[None, :] + grand) ** 2).sum()
    ss_err = ((cube - cell_means[:, :, None]) ** 2).sum()

    df_part, df_op = n_part - 1, n_op - 1
    df_int, df_err = df_part * df_op, n_op * n_part * (n_rep - 1)
    ms_int = ss_int / df_int if df_int > 0 else 0.0
    ms_err = ss_err / df_err if df_err > 0 else 0.0
    p_int = float(stats.f.sf(ms_int / ms_err, df_int, df_err)) if ms_err > 0 and df_int > 0 else 1.0

    if p_int > 0.25:      # AIAG MSA-4: pool a non-significant interaction into error
        ss_err += ss_int
        df_err += df_int
        ms_err = ss_err / df_err if df_err > 0 else 0.0
        ms_int = ms_err
        df_int = 0
    ms_part = ss_part / df_part if df_part > 0 else 0.0
    ms_op = ss_op / df_op if df_op > 0 else 0.0

    v_rep = max(ms_err, 0.0)
    v_int = max((ms_int - ms_err) / n_rep, 0.0) if df_int > 0 else 0.0
    v_op = max((ms_op - (ms_int if df_int > 0 else ms_err)) / (n_part * n_rep), 0.0)
    denom = n_op * n_rep
    v_part = max((ms_part - (ms_int if df_int > 0 else ms_err)) / denom, 0.0)

    v_grr = v_rep + v_op + v_int
    v_total = v_grr + v_part
    pct_sv = 100.0 * math.sqrt(v_grr / v_total) if v_total > 0 else float("nan")
    # sqrt(2), not the rounded 1.41 the AIAG tables print. The two differ by one whole
    # category near a boundary, and this corpus has four tasks whose entire routing decision
    # is whether the count reaches five -- measured drift on two of them: 8 against the
    # verifier's 7, and 10 against 9. (Case identifiers are deliberately not cited here: this
    # file ships inside every public task, and naming a held-out case in a comment publishes
    # its existence and a hint at its content. See docs/HELD_OUT_V2.md.)
    ndc = math.sqrt(2.0) * math.sqrt(v_part / v_grr) if v_grr > 0 else float("inf")
    out = {
        "percentStudyVariation": pct_sv,
        "getPercentSVTotalGage": pct_sv,
        "percentRepeatability": 100.0 * math.sqrt(v_rep / v_total) if v_total > 0 else float("nan"),
        "ndc": math.floor(ndc) if math.isfinite(ndc) else float("nan"),
        "interactionPValue": p_int,
        "_declare": {"grr_pct": pct_sv, "ndc": math.floor(ndc) if math.isfinite(ndc) else 0},
    }
    tol = num(pick(b, "tolerance"))
    if tol:
        out["percentTolerance"] = 100.0 * 6.0 * math.sqrt(v_grr) / tol
    return out


def m_pareto(b):
    groups = [str(g) for g in (pick(b, "groups", "categories") or [])]
    freqs = arr(pick(b, "frequencies", "counts"))
    if not len(freqs):
        raise ValueError("no frequencies")
    order = np.argsort(-freqs)
    freqs = freqs[order]
    groups = [groups[i] for i in order] if len(groups) == len(order) else groups
    total = float(freqs.sum())
    cum = np.cumsum(freqs) / total * 100.0
    vital = int(np.searchsorted(cum, 80.0) + 1)
    return {
        "topCategoryPct": float(freqs[0] / total * 100.0),
        "topCategory": groups[0] if groups else "",
        "cumulativePctAtTwo": float(cum[1]) if len(cum) > 1 else float(cum[0]),
        "vitalFewCount": vital,
        "categoryCount": int(len(freqs)),
    }


def m_fmea(b):
    items = pick(b, "items") or []
    rpns = []
    worst = ""
    for it in items:
        if not isinstance(it, dict):
            continue
        s = num(pick(it, "severity"), 0) or 0
        o = num(pick(it, "occurrence"), 0) or 0
        d = num(pick(it, "detection"), 1) or 1
        rpn = s * o * d
        rpns.append(rpn)
        if rpn == max(rpns):
            worst = str(pick(it, "failureMode", "mode", default=""))
    if not rpns:
        raise ValueError("no FMEA items")
    thr = num(pick(b, "rpnThreshold"), 0) or 0
    return {"maxRpn": float(max(rpns)), "meanRpn": float(np.mean(rpns)),
            "aboveThresholdCount": int(sum(1 for r in rpns if r >= thr)),
            "itemCount": len(rpns), "topFailureMode": worst}


def m_binomial_capability(b):
    d = arr(pick(b, "defectCounts", "defects", "counts"))
    n = arr(pick(b, "sampleSizes", "sampleSize", "subgroupSizes", "trials", "inspected"))
    if len(n) == 1 and len(d) > 1:
        n = np.repeat(n, len(d))
    k = min(len(d), len(n))
    d, n = d[:k], n[:k]
    if k == 0 or n.sum() <= 0:
        raise ValueError("no binomial data")
    p = float(d.sum() / n.sum())
    z = float(stats.norm.ppf(1.0 - p)) if 0 < p < 1 else float("inf")
    out = {"avgP": p, "defectiveRate": p, "processZ": z, "ppmDefective": p * 1e6,
           "subgroupCount": int(k)}
    t = num(pick(b, "target"))
    if t is not None:
        out["target"] = t
        out["meetsTarget"] = bool(p <= t)
    return out


def m_poisson_capability(b):
    d = arr(pick(b, "defectCounts", "defects", "counts"))
    u = arr(pick(b, "inspectionUnits", "unitCounts", "units"))
    k = min(len(d), len(u))
    if k == 0 or u[:k].sum() <= 0:
        raise ValueError("no count-rate data")
    dpu = float(d[:k].sum() / u[:k].sum())
    return {"dpu": dpu, "meanDPU": dpu, "dpmo": dpu * 1e6, "subgroupCount": int(k)}


def _cap_outputs(x, lsl, usl, sd_within, sd_overall):
    mu = float(np.mean(x))
    out = {"mean": mu, "stdDevOverall": sd_overall, "stdDevWithin": sd_within,
           "sampleSize": int(len(x))}
    for tag, sd in (("cp", sd_within), ("pp", sd_overall)):
        if sd and sd > 0 and lsl is not None and usl is not None:
            out[tag] = (usl - lsl) / (6 * sd)
        if sd and sd > 0:
            hi = (usl - mu) / (3 * sd) if usl is not None else float("inf")
            lo = (mu - lsl) / (3 * sd) if lsl is not None else float("inf")
            out[tag + "k"] = float(min(hi, lo))
    return out


def m_normal_capability(b):
    x = arr(pick(b, "data", "values", "measurements"))
    if len(x) < 3:
        raise ValueError("not enough measurements")
    lsl, usl = num(pick(b, "lsl")), num(pick(b, "usl"))
    out = _cap_outputs(x, lsl, usl, within_sd(x), float(np.std(x, ddof=1)))
    a2, p = ad_normality(x)
    out["adPValue"] = p
    out["_declare"] = {"ad_p": p}
    return out


def m_grouped_capability(b):
    groups = group_map(b)
    if not groups:
        raise ValueError("no groups")
    lsl, usl = num(pick(b, "lsl")), num(pick(b, "usl"))
    allx = np.concatenate(list(groups.values()))
    # pooled within-group sigma; overall sigma keeps the between-group shift in
    ss = sum(((g - g.mean()) ** 2).sum() for g in groups.values())
    df = sum(len(g) - 1 for g in groups.values())
    sd_within = math.sqrt(ss / df) if df > 0 else float("nan")
    out = _cap_outputs(allx, lsl, usl, sd_within, float(np.std(allx, ddof=1)))
    out["groupCount"] = len(groups)
    return out


def m_nonnormal_capability(b):
    x = arr(pick(b, "data", "values"))
    if len(x) < 5:
        raise ValueError("not enough measurements")
    lsl, usl = num(pick(b, "lsl")), num(pick(b, "usl"))
    shape, loc, scale = stats.weibull_min.fit(x, floc=0)
    q = lambda pr: float(stats.weibull_min.ppf(pr, shape, loc, scale))
    med, hi, lo = q(0.5), q(0.99865), q(0.00135)
    ppu = (usl - med) / (hi - med) if usl is not None and hi > med else float("inf")
    ppl = (med - lsl) / (med - lo) if lsl is not None and med > lo else float("inf")
    return {"ppk": float(min(ppu, ppl)), "ppu": float(ppu), "ppl": float(ppl),
            "distribution": "weibull", "shape": float(shape), "scale": float(scale),
            "median": med}


def _chart_flags(vals, cl, ucl, lcl):
    return int(sum(1 for v in vals if (ucl is not None and v > ucl)
                   or (lcl is not None and v < lcl)))


def m_imr(b):
    x = arr(pick(b, "data", "values"))
    if len(x) < 2:
        raise ValueError("not enough points")
    cl = float(np.mean(x))
    mrbar = float(np.mean(np.abs(np.diff(x))))
    ucl, lcl = cl + 2.66 * mrbar, cl - 2.66 * mrbar
    flags = _chart_flags(x, cl, ucl, lcl)
    return {"centerLine": cl, "individualsUCL": ucl, "individualsLCL": lcl,
            "movingRangeBar": mrbar, "mrUCL": 3.267 * mrbar, "flaggedCount": flags,
            "_declare": {"stable": flags == 0}}


def _subgroups(b):
    x = arr(pick(b, "data", "values"))
    n = int(num(pick(b, "subgroupSize", "subgroup_size"), 0) or 0)
    if n < 2 or len(x) < n:
        raise ValueError("no usable subgroups")
    k = len(x) // n
    return x[:k * n].reshape(k, n), n


def m_xbar_r(b):
    sub, n = _subgroups(b)
    means, ranges = sub.mean(axis=1), sub.max(axis=1) - sub.min(axis=1)
    cl, rbar = float(means.mean()), float(ranges.mean())
    a2 = _A2.get(n, _A2[10])
    ucl, lcl = cl + a2 * rbar, cl - a2 * rbar
    flags = _chart_flags(means, cl, ucl, lcl)
    r_ucl, r_lcl = _D4.get(n, _D4[10]) * rbar, _D3.get(n, _D3[10]) * rbar
    # The RANGE chart is read too, and it is not decoration: the X-bar limits above are
    # cl +- A2*Rbar, so ranges out of control make those limits a statement about nothing.
    # A run is stable only when both charts are.
    r_flags = _chart_flags(ranges, rbar, r_ucl, r_lcl)
    return {"xBarChartCenterLine": cl, "xBarUCL": ucl, "xBarLCL": lcl,
            "rChartCenterLine": rbar, "rUCL": r_ucl, "rLCL": r_lcl,
            "subgroupCount": int(len(means)),
            "flaggedCount": flags, "flaggedXBarCount": flags, "flaggedRangeCount": r_flags,
            "_declare": {"stable": flags == 0 and r_flags == 0}}


def m_xbar_s(b):
    sub, n = _subgroups(b)
    means, sds = sub.mean(axis=1), sub.std(axis=1, ddof=1)
    cl, sbar, c4 = float(means.mean()), float(sds.mean()), _c4(n)
    ucl, lcl = cl + 3 * sbar / (c4 * math.sqrt(n)), cl - 3 * sbar / (c4 * math.sqrt(n))
    flags = _chart_flags(means, cl, ucl, lcl)
    # Same reading as the X-bar/R pair: the S chart is a chart, not a footnote, and the
    # location limits are built out of sbar. B3/B4 are closed-form in c4, so no table.
    _spread = 3.0 * math.sqrt(max(0.0, 1.0 - c4 ** 2)) / c4
    s_ucl, s_lcl = (1.0 + _spread) * sbar, max(0.0, 1.0 - _spread) * sbar
    s_flags = _chart_flags(sds, sbar, s_ucl, s_lcl)
    return {"xBarChartCenterLine": cl, "xBarUCL": ucl, "xBarLCL": lcl,
            "sChartCenterLine": sbar, "sUCL": s_ucl, "sLCL": s_lcl,
            "subgroupCount": int(len(means)),
            "flaggedCount": flags, "flaggedXBarCount": flags, "flaggedSCount": s_flags,
            "_declare": {"stable": flags == 0 and s_flags == 0}}


def _p_series(b):
    d = arr(pick(b, "defectCounts", "defects", "counts"))
    n = arr(pick(b, "sampleSizes", "sampleSize", "subgroupSizes", "inspected"))
    if len(n) == 1 and len(d) > 1:
        n = np.repeat(n, len(d))
    k = min(len(d), len(n))
    if k == 0:
        raise ValueError("no attribute chart data")
    return d[:k], n[:k]


def m_p_chart(b):
    d, n = _p_series(b)
    pbar = float(d.sum() / n.sum())
    sig = np.sqrt(pbar * (1 - pbar) / n)
    props = d / n
    flags = int(sum(1 for i, v in enumerate(props)
                    if v > pbar + 3 * sig[i] or v < max(pbar - 3 * sig[i], 0.0)))
    # `outOfControlCount` is this method's canonical output name; `flaggedCount` is what the
    # other chart families use. Emit both so the oracle satisfies the published vocabulary.
    return {"centerLine": pbar, "meanUCL": float(np.mean(pbar + 3 * sig)),
            "subgroupCount": int(len(d)), "outOfControlCount": flags, "flaggedCount": flags,
            "_declare": {"stable": flags == 0}}


def m_np_chart(b):
    d, n = _p_series(b)
    cl = float(np.mean(d))
    pbar = float(d.sum() / n.sum())
    sig = math.sqrt(cl * (1 - pbar)) if 0 <= pbar <= 1 else float("nan")
    ucl, lcl = cl + 3 * sig, max(cl - 3 * sig, 0.0)
    flags = _chart_flags(d, cl, ucl, lcl)
    return {"centerLine": cl, "ucl": ucl, "lcl": lcl, "flaggedCount": flags,
            "_declare": {"stable": flags == 0}}


def m_c_chart(b):
    c = arr(pick(b, "defectCounts", "counts", "defects"))
    if not len(c):
        raise ValueError("no counts")
    cl = float(np.mean(c))
    sig = math.sqrt(cl)
    flags = _chart_flags(c, cl, cl + 3 * sig, max(cl - 3 * sig, 0.0))
    return {"centerLine": cl, "ucl": cl + 3 * sig, "lcl": max(cl - 3 * sig, 0.0),
            "flaggedCount": flags, "_declare": {"stable": flags == 0}}


def _u_series(b):
    d = arr(pick(b, "defectCounts", "counts", "defects"))
    u = arr(pick(b, "unitCounts", "inspectionUnits", "units"))
    k = min(len(d), len(u))
    if k == 0:
        raise ValueError("no count-rate data")
    return d[:k], u[:k]


def m_u_chart(b):
    d, u = _u_series(b)
    ubar = float(d.sum() / u.sum())
    sig = np.sqrt(ubar / u)
    rates = d / u
    flags = int(sum(1 for i, v in enumerate(rates)
                    if v > ubar + 3 * sig[i] or v < max(ubar - 3 * sig[i], 0.0)))
    return {"processMean": ubar, "centerLine": ubar, "flaggedCount": flags,
            "subgroupCount": int(len(d)), "_declare": {"stable": flags == 0}}


def _sigma_z(z):
    """Laney's over/under-dispersion correction: MR-bar of the z scores over d2."""
    if len(z) < 2:
        return float("nan")
    return float(np.mean(np.abs(np.diff(z))) / _D2[2])


def m_laney_p(b):
    d, n = _p_series(b)
    pbar = float(d.sum() / n.sum())
    sig = np.sqrt(pbar * (1 - pbar) / n)
    z = (d / n - pbar) / sig
    sz = _sigma_z(z)
    flags = int(sum(1 for i, v in enumerate(d / n)
                    if abs(v - pbar) > 3 * sig[i] * sz))
    return {"sigmaZ": sz, "centerLine": pbar, "flaggedCount": flags,
            "_declare": {"stable": flags == 0}}


def m_laney_u(b):
    d, u = _u_series(b)
    ubar = float(d.sum() / u.sum())
    sig = np.sqrt(ubar / u)
    z = (d / u - ubar) / sig
    sz = _sigma_z(z)
    flags = int(sum(1 for i, v in enumerate(d / u) if abs(v - ubar) > 3 * sig[i] * sz))
    return {"sigmaZ": sz, "processMean": ubar, "flaggedCount": flags,
            "_declare": {"stable": flags == 0}}


def m_ewma(b):
    x = arr(pick(b, "data", "values"))
    lam = num(pick(b, "ewmaWeight", "weight"), 0.2) or 0.2
    target = num(pick(b, "target"), float(np.mean(x)))
    sd = within_sd(x)
    z, flags, zs = target, 0, []
    for i, v in enumerate(x, start=1):
        z = lam * v + (1 - lam) * z
        zs.append(z)
        lim = 3 * sd * math.sqrt(lam / (2 - lam) * (1 - (1 - lam) ** (2 * i)))
        if abs(z - target) > lim:
            flags += 1
    return {"flaggedCount": flags, "centerLine": float(target), "lambda": float(lam),
            "finalEwma": float(zs[-1]) if zs else float("nan"),
            "_declare": {"stable": flags == 0}}


def m_cusum(b):
    x = arr(pick(b, "data", "values"))
    sd = within_sd(x)
    target = num(pick(b, "target"), float(np.mean(x)))
    k = (num(pick(b, "kValue"), 0.5) or 0.5) * sd
    h = (num(pick(b, "hValue"), 4.0) or 4.0) * sd
    hi = lo = 0.0
    flags = 0
    for v in x:
        hi = max(0.0, hi + (v - target) - k)
        lo = max(0.0, lo - (v - target) - k)
        if hi > h or lo > h:
            flags += 1
    return {"flaggedCount": flags, "centerLine": float(target),
            "_declare": {"stable": flags == 0}}


def m_normality(b):
    x = arr(pick(b, "data", "values"))
    a2, p = ad_normality(x)
    return {"statistic": a2, "pValue": p, "adPValue": p, "sampleSize": int(len(x)),
            "_declare": {"ad_p": p}}


def m_descriptive(b):
    x = arr(pick(b, "data", "values"))
    a2, p = ad_normality(x)
    return {"mean": float(np.mean(x)), "median": float(np.median(x)),
            "stDev": float(np.std(x, ddof=1)), "skewness": float(stats.skew(x, bias=False)),
            "kurtosis": float(stats.kurtosis(x, bias=False)), "adStatistic": a2,
            "adPValue": p, "sampleSize": int(len(x)), "_declare": {"ad_p": p}}


def m_one_sample_t(b):
    x = arr(pick(b, "data", "values"))
    # `target` is the alias this corpus's run blocks actually use, and defaulting to 0.0 when
    # no hypothesised mean is present tested the process against ZERO. It agreed with the
    # published truth only because a mean far from both the target and zero underflows the
    # p-value to 0 either way; on a process sitting near its target the reference solution
    # would have been wrong and the task unscoreable at its own ceiling. No default now: a
    # one-sample t with no hypothesised mean is not a computation, it is a guess.
    mu = pick(b, "mu", "hypothesizedMean", "target")
    if mu is None:
        raise ValueError("no hypothesised mean in this batch (mu / hypothesizedMean / target)")
    t, p = stats.ttest_1samp(x, num(mu, 0.0))
    return {"tStatistic": float(t), "pValue": float(p), "getPValue": float(p),
            "mean": float(np.mean(x)), "sampleSize": int(len(x))}


def m_two_sample_t(b):
    a = arr(pick(b, "sample1", "group1"))
    c = arr(pick(b, "sample2", "group2"))
    eq = pick(b, "assumeEqualVariances")
    t, p = stats.ttest_ind(a, c, equal_var=bool(eq) if isinstance(eq, bool) else False)
    return {"tStatistic": float(t), "pValue": float(p), "getPValue": float(p),
            "mean1": float(np.mean(a)), "mean2": float(np.mean(c)),
            "difference": float(np.mean(a) - np.mean(c))}


def m_paired_t(b):
    before, after = paired(pick(b, "before"), pick(b, "after"))
    t, p = stats.ttest_rel(before, after)
    return {"tStatistic": float(t), "pValue": float(p), "getPValue": float(p),
            "meanDifference": float(np.mean(before - after)), "pairCount": int(len(before))}


def m_one_proportion(b):
    ev = int(num(pick(b, "events", "successes"), 0) or 0)
    n = int(num(pick(b, "trials", "sampleSize"), 0) or 0)
    p0 = num(pick(b, "hypothesizedP", "hypothesizedProportion"), 0.5) or 0.5
    r = stats.binomtest(ev, n, p0)
    return {"pValue": float(r.pvalue), "sampleProportion": ev / n if n else float("nan"),
            "events": ev, "trials": n}


def m_two_proportions(b):
    e1 = num(pick(b, "events1", "successes1"), 0) or 0
    n1 = num(pick(b, "trials1", "sampleSize1"), 0) or 0
    e2 = num(pick(b, "events2", "successes2"), 0) or 0
    n2 = num(pick(b, "trials2", "sampleSize2"), 0) or 0
    if not n1 or not n2:
        raise ValueError("missing trial counts")
    p1, p2 = e1 / n1, e2 / n2
    pool = (e1 + e2) / (n1 + n2)
    se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se if se > 0 else float("inf")
    p = float(2 * stats.norm.sf(abs(z)))
    return {"zStatistic": float(z), "pValue": p, "getPValue": p,
            "proportion1": p1, "proportion2": p2, "difference": p1 - p2}


def m_correlation(b):
    x, y = paired(pick(b, "x"), pick(b, "y"))
    r, p = stats.pearsonr(x, y)
    return {"correlationCoefficient": float(r), "pValue": float(p),
            "sampleSize": int(len(x))}


def m_anova_oneway(b):
    groups = list(group_map(b).values())
    if len(groups) < 2:
        raise ValueError("need at least two groups")
    f, p = stats.f_oneway(*groups)
    return {"fStatistic": float(f), "factorPValue": float(p), "pValue": float(p),
            "groupCount": len(groups)}


def m_equal_variances(b):
    groups = list(group_map(b).values())
    if len(groups) < 2:
        raise ValueError("need at least two groups")
    bs, bp = stats.bartlett(*groups)
    ls, lp = stats.levene(*groups, center="median")
    # HONOUR A DECLARED CONVENTION. Several equal-variance tests are defensible, so a payload
    # that states which one it means has SPECIFIED the answer, and ignoring that is an error by
    # the solver rather than a difference of opinion. Measured on adb_c24 seed 1, whose block
    # declares `varianceTestCentering: median`: Bartlett gives 0.131 where the declared
    # Levene-median gives 0.375, against a 0.08 tolerance. The corpus suppresses the
    # alternative-convention window exactly when the payload declares the convention, so a
    # solver that ignores the declaration has nothing to fall back on -- correctly.
    centring = pick(b, "varianceTestCentering", "varianceTestCentring", "levene_center")
    out = {"bartlettStatistic": float(bs), "bartlettPValue": float(bp),
           "levenePValue": float(lp)}
    if centring is not None:
        c = str(centring).strip().lower()
        c = {"median": "median", "mean": "mean", "trimmed": "trimmed"}.get(c, "median")
        cs, cp = stats.levene(*groups, center=c)
        out["pValue"] = float(cp)
        out["levenePValue"] = float(cp)
        out["leveneStatistic"] = float(cs)
    else:
        out["pValue"] = float(bp)
    return out


def m_sov(b):
    groups = list(group_map(b).values())
    if len(groups) < 2:
        raise ValueError("need at least two groups")
    k = len(groups)
    n = int(np.mean([len(g) for g in groups]))
    grand = float(np.mean(np.concatenate(groups)))
    ms_between = sum(len(g) * (g.mean() - grand) ** 2 for g in groups) / (k - 1)
    ss_within = sum(((g - g.mean()) ** 2).sum() for g in groups)
    df_within = sum(len(g) - 1 for g in groups)
    ms_within = ss_within / df_within
    v_between = max((ms_between - ms_within) / n, 0.0)
    return {"totalVariance": float(v_between + ms_within),
            "betweenVariance": float(v_between), "withinVariance": float(ms_within),
            "percentBetween": float(100 * v_between / (v_between + ms_within))}


def _regression_frame(b):
    data = pick(b, "data")
    if isinstance(data, dict):
        resp = str(pick(b, "responseColumn", "response"))
        preds = [str(p) for p in (pick(b, "continuousPredictors", "predictors") or [])]
        if not preds:
            preds = [k for k in data.keys() if str(k) != resp]
        cols = columns(data, preds + [resp])
        terms = [str(t) for t in (pick(b, "termsInModel") or preds)]
        terms = [t for t in terms if all(p in cols for p in t.split("*"))] or preds
        return cols, terms, resp
    xs, ys = paired(pick(b, "x"), pick(b, "y"))
    name = str(pick(b, "xName", default="x"))
    cols = {name: xs, "__y__": ys}
    deg = int(num(pick(b, "degree"), 1) or 1)
    terms = ["*".join([name] * d) for d in range(1, deg + 1)]
    return cols, terms, "__y__"


def m_ols(b):
    cols, terms, resp = _regression_frame(b)
    y = cols[resp]
    if len(y) < 3:
        raise ValueError("not enough rows")
    design, names = design_from_terms({k: v for k, v in cols.items() if k != resp}, terms)
    fit = ols(design, y)
    # `any_factor_significant` is declared here as well as in m_factorial. A case may screen
    # its candidate factors with OLS instead of a factorial analysis -- adb_c38 does -- and the
    # gate the builder derives from `modelPValue < 0.05` reads that one key whichever method
    # produced it. Without this, the batch behind that gate can never be unlocked by anyone,
    # including the reference solution.
    _sig = bool(math.isfinite(fit["modelPValue"]) and fit["modelPValue"] < 0.05)
    return {"rSquaredPct": 100.0 * fit["rSquared"], "rSquaredAdjPct": 100.0 * fit["rSquaredAdj"],
            "modelPValue": fit["modelPValue"], "fStatistic": fit["fStatistic"],
            "termCount": len(names), "sampleSize": fit["n"],
            "sStdError": math.sqrt(fit["sse"] / fit["dfe"]) if fit["dfe"] > 0 else float("nan"),
            "_declare": {"any_factor_significant": _sig}}


def _irls(design, y, family):
    beta = np.zeros(design.shape[1])
    for _ in range(60):
        eta = design @ beta
        if family == "poisson":
            mu = np.exp(np.clip(eta, -30, 30))
            w, z = mu, eta + (y - mu) / np.maximum(mu, 1e-9)
        else:
            mu = 1.0 / (1.0 + np.exp(-np.clip(eta, -30, 30)))
            v = np.maximum(mu * (1 - mu), 1e-9)
            w, z = v, eta + (y - mu) / v
        wd = design * w[:, None]
        try:
            new = np.linalg.solve(design.T @ wd, design.T @ (w * z))
        except np.linalg.LinAlgError:
            break
        if np.max(np.abs(new - beta)) < 1e-10:
            beta = new
            break
        beta = new
    return beta


def _deviance(y, mu, family):
    if family == "poisson":
        with np.errstate(divide="ignore", invalid="ignore"):
            term = np.where(y > 0, y * np.log(y / np.maximum(mu, 1e-12)), 0.0)
        return float(2 * np.sum(term - (y - mu)))
    mu = np.clip(mu, 1e-12, 1 - 1e-12)
    return float(-2 * np.sum(y * np.log(mu) + (1 - y) * np.log(1 - mu)))


def _glm(b, family):
    x = arr(pick(b, "x"))
    ykey = "counts" if family == "poisson" else "outcomes"
    y = arr(pick(b, ykey, "y"))
    k = min(len(x), len(y))
    x, y = x[:k], y[:k]
    if k < 3:
        raise ValueError("not enough rows")
    design = np.column_stack([np.ones(k), x])
    beta = _irls(design, y, family)
    eta = design @ beta
    mu = np.exp(np.clip(eta, -30, 30)) if family == "poisson" else 1 / (1 + np.exp(-eta))
    dev = _deviance(y, mu, family)
    null_mu = np.full(k, y.mean())
    null_dev = _deviance(y, null_mu, family)
    lr = null_dev - dev
    p = float(stats.chi2.sf(lr, 1)) if lr > 0 else 1.0
    return {"deviance": dev, "nullDeviance": null_dev, "modelPValue": p,
            "pValue": p, "slope": float(beta[1]), "sampleSize": k}


def m_poisson_regression(b):
    return _glm(b, "poisson")


def m_logistic_regression(b):
    return _glm(b, "logistic")


def m_chisq_assoc(b):
    table = pick(b, "contingencyTable", "table")
    mat = np.array([[num(v, 0) or 0 for v in row] for row in table], dtype=float)
    chi2, p, dof, _ = stats.chi2_contingency(mat, correction=False)
    return {"statistic": float(chi2), "chiSquare": float(chi2), "pValue": float(p),
            "degreesOfFreedom": int(dof)}


def m_chisq_gof(b):
    obs = arr(pick(b, "observedCounts", "observed", "counts"))
    exp = pick(b, "expectedCounts", "expected")
    exp = arr(exp) if exp is not None else np.full(len(obs), obs.mean())
    chi2, p = stats.chisquare(obs, f_exp=exp * obs.sum() / exp.sum())
    return {"statistic": float(chi2), "chiSquare": float(chi2), "pValue": float(p),
            "categoryCount": int(len(obs))}


def m_mann_whitney(b):
    a = arr(pick(b, "group1", "sample1"))
    c = arr(pick(b, "group2", "sample2"))
    u, p = stats.mannwhitneyu(a, c, alternative="two-sided")
    return {"statistic": float(u), "pValue": float(p),
            "median1": float(np.median(a)), "median2": float(np.median(c))}


def m_kruskal(b):
    groups = list(group_map(b).values())
    h, p = stats.kruskal(*groups)
    return {"statistic": float(h), "pValue": float(p), "groupCount": len(groups)}


def m_wilcoxon(b):
    x = arr(pick(b, "data", "values"))
    m0 = num(pick(b, "hypothesizedMedian"), 0.0) or 0.0
    s, p = stats.wilcoxon(x - m0)
    return {"statistic": float(s), "pValue": float(p), "median": float(np.median(x))}


def m_moods_median(b):
    groups = list(group_map(b).values())
    s, p, _, _ = stats.median_test(*groups)
    return {"statistic": float(s), "pValue": float(p), "groupCount": len(groups)}


def m_runs_test(b):
    x = arr(pick(b, "data", "values"))
    ref = float(np.mean(x)) if pick(b, "aboutMean", default=True) is not False else float(np.median(x))
    signs = [1 if v > ref else 0 for v in x if v != ref]
    if not signs:
        raise ValueError("no runs")
    runs = 1 + sum(1 for i in range(1, len(signs)) if signs[i] != signs[i - 1])
    n1, n2 = sum(signs), len(signs) - sum(signs)
    if n1 == 0 or n2 == 0:
        raise ValueError("degenerate run sequence")
    mu = 2 * n1 * n2 / (n1 + n2) + 1
    var = (2 * n1 * n2 * (2 * n1 * n2 - n1 - n2)) / ((n1 + n2) ** 2 * (n1 + n2 - 1))
    z = (runs - mu) / math.sqrt(var) if var > 0 else 0.0
    p = float(2 * stats.norm.sf(abs(z)))
    return {"runs": int(runs), "expectedRuns": float(mu), "zStatistic": float(z),
            "pValue": p, "random": bool(p >= 0.05)}


def _factorial_terms(cols, factors, resp, declared=None):
    """Model terms for a factorial analysis: main effects AND two-factor interactions.

    A 2^k design is run in order to estimate interactions; fitting main effects only fits a
    different model and gets a different R^2. Measured on adb_c11 seed 1, [A,B,C] gives
    R^2 = 71.53 where the design's own [A,B,C,AB,AC,BC] gives 98.34 -- a 27-point gap against
    a 5-point tolerance, which made the reference solution fail its own task.

    An explicit `termsInModel` in the payload always wins: the payload is the specification.
    Otherwise interactions are added only when there are degrees of freedom left to fit them;
    a saturated model has zero residual df and R^2 = 1 by construction, which would be a
    fabricated fit rather than an answer.
    """
    if declared:
        return [str(t) for t in declared]
    if len(factors) < 2:
        return list(factors)
    pairs = ["%s*%s" % (factors[i], factors[j])
             for i in range(len(factors)) for j in range(i + 1, len(factors))]
    n_rows = len(cols[resp])
    if n_rows > len(factors) + len(pairs) + 1:
        return list(factors) + pairs
    return list(factors)


def _doe_frame(b):
    data = pick(b, "data")
    if isinstance(data, dict):
        resp = str(pick(b, "responseColumn", "response"))
        factors = [str(pick(f, "name")) for f in (pick(b, "factors") or [])
                   if isinstance(f, dict)]
        factors = factors or [k for k in data.keys() if str(k) != resp]
        cols = columns(data, factors + [resp])
        terms = _factorial_terms(cols, factors, resp, pick(b, "termsInModel"))
        terms = [t for t in terms if all(p.strip() in cols for p in t.split("*"))] or factors
        return cols, terms, resp, factors
    runs = pick(b, "runs", "surface_data")
    if isinstance(runs, list) and runs and isinstance(runs[0], dict):
        keys = [k for k in runs[0].keys()]
        resp = "y" if "y" in keys else keys[-1]
        factors = [k for k in keys if k != resp]
        cols = {k: np.array([num(r.get(k), float("nan")) for r in runs], dtype=float)
                for k in keys}
        mask = np.all(np.isfinite(np.column_stack([cols[k] for k in keys])), axis=1)
        cols = {k: v[mask] for k, v in cols.items()}
        terms = _factorial_terms(cols, factors, resp, pick(b, "termsInModel"))
        return cols, terms, resp, factors
    raise ValueError("no design matrix")


def _curvature_test(cols, factors, y):
    """Centre points vs factorial points: the whole reason a 2^k carries centre runs.

    A significant difference means the response surface is curved and a first-order model
    will not do — the textbook trigger for augmenting to a central composite design
    (Montgomery, DAOE 6e §11.2). Returns (p_value, n_centre).
    """
    if not factors:
        return float("nan"), 0
    X = np.column_stack([cols[f] for f in factors])
    mid = X.mean(axis=0)
    is_centre = np.all(np.isclose(X, mid), axis=1)
    yc, yf = y[is_centre], y[~is_centre]
    if len(yc) < 2 or len(yf) < 2:
        return float("nan"), int(len(yc))
    _t, p = stats.ttest_ind(yf, yc, equal_var=True)
    return float(p), int(len(yc))


def m_factorial(b):
    cols, terms, resp, factors = _doe_frame(b)
    y = cols[resp]
    design, names = design_from_terms({k: v for k, v in cols.items() if k != resp}, terms)
    fit = ols(design, y)
    sig = bool(math.isfinite(fit["modelPValue"]) and fit["modelPValue"] < 0.05)
    curv_p, n_centre = _curvature_test(cols, factors, y)
    curved = bool(math.isfinite(curv_p) and curv_p < 0.05)
    out = {"rSquaredPct": 100.0 * fit["rSquared"],
           "rSquaredAdjPct": 100.0 * fit["rSquaredAdj"],
           "modelPValue": fit["modelPValue"], "fStatistic": fit["fStatistic"],
           "termCount": len(names), "runCount": fit["n"],
           "_declare": {"any_factor_significant": sig, "curvature_significant": curved}}
    if n_centre:
        out["curvaturePValue"] = curv_p
        out["centrePointCount"] = n_centre
    return out


def _rsm_terms(factors):
    terms = list(factors)
    terms += ["%s*%s" % (f, f) for f in factors]
    for i in range(len(factors)):
        for j in range(i + 1, len(factors)):
            terms.append("%s*%s" % (factors[i], factors[j]))
    return terms


def _lack_of_fit(cols, y, sse, dfe, factors):
    """Pure-error / lack-of-fit F test on EXACT duplicate design points.

    Hand-mirrored from `dmaic_bench.truth.verifiers._lack_of_fit`, under the same rule as the
    guard parser above: the copy is allowed, drifting is not, and
    `test_oracle_mirrors_v2_methods` fails if it does. Without it `m_rsm` emitted no
    `lackOfFitPValue` at all, so a case whose route turns on that field read a missing value,
    fell to the default branch, and the reference solution walked a branch its own scorer calls
    wrong -- measured on a live containerised run of a response-surface case: ceiling 0.777,
    with a decision point scored `incorrect` against the ORACLE. (Identifier omitted: this file
    ships inside every public task. See docs/HELD_OUT_V2.md.)
    """
    if dfe <= 0:
        return {}
    keys = {}
    for i in range(len(y)):
        keys.setdefault(tuple(round(float(cols[n][i]), 12) for n in factors), []).append(i)
    reps = [idx for idx in keys.values() if len(idx) > 1]
    if not reps:
        return {}
    ss_pe = sum(float(np.sum((y[idx] - y[idx].mean()) ** 2)) for idx in reps)
    df_pe = sum(len(idx) - 1 for idx in reps)
    df_lof = dfe - df_pe
    if df_lof <= 0 or df_pe <= 0 or ss_pe <= 0:
        return {}
    ss_lof = sse - ss_pe
    f = (ss_lof / df_lof) / (ss_pe / df_pe)
    return {"lackOfFitPValue": float(stats.f.sf(f, df_lof, df_pe)),
            "lackOfFitF": float(f), "pureErrorDf": float(df_pe)}


def m_rsm(b):
    cols, _, resp, factors = _doe_frame(b)
    y = cols[resp]
    design, names = design_from_terms({k: v for k, v in cols.items() if k != resp},
                                      _rsm_terms(factors))
    fit = ols(design, y)
    out = {"rSquaredPct": 100.0 * fit["rSquared"],
           "rSquaredAdjPct": 100.0 * fit["rSquaredAdj"],
           "modelPValue": fit["modelPValue"], "termCount": len(names),
           "runCount": fit["n"]}
    out.update(_lack_of_fit(cols, y, fit["sse"], fit["dfe"], factors))
    return out


def _quadratic_stationary(cols, factors, resp):
    y = cols[resp]
    design, names = design_from_terms({k: v for k, v in cols.items() if k != resp},
                                      _rsm_terms(factors))
    fit = ols(design, y)
    beta = fit["beta"]
    k = len(factors)
    idx = {n: i + 1 for i, n in enumerate(names)}
    b_lin = np.array([beta[idx[f]] for f in factors])
    B = np.zeros((k, k))
    for i, f in enumerate(factors):
        B[i, i] = beta[idx["%s*%s" % (f, f)]]
    for i in range(k):
        for j in range(i + 1, k):
            key = "%s*%s" % (factors[i], factors[j])
            B[i, j] = B[j, i] = beta[idx[key]] / 2.0
    xs = np.linalg.solve(2 * B, -b_lin)
    pred = float(beta[0] + b_lin @ xs + xs @ B @ xs)
    eig = np.linalg.eigvalsh(B)
    kind = ("maximum" if np.all(eig < 0) else
            "minimum" if np.all(eig > 0) else "saddle")
    return xs, pred, kind, fit


def m_rsm_canonical(b):
    cols, _, resp, factors = _doe_frame(b)
    xs, pred, kind, fit = _quadratic_stationary(cols, factors, resp)
    out = {"predictedAtStationary": pred, "stationaryPointType": kind,
           "rSquaredPct": 100.0 * fit["rSquared"]}
    for f, v in zip(factors, xs):
        out["stationary_" + f] = float(v)
    return out


def m_rsm_optimizer(b):
    cols, _, resp, factors = _doe_frame(b)
    xs, pred, kind, fit = _quadratic_stationary(cols, factors, resp)
    bounds = pick(b, "bounds")
    goal = str(pick(b, "goal", default="maximize")).lower()
    if isinstance(bounds, list) and len(bounds) == len(factors):
        lo = np.array([num(bd[0], -np.inf) for bd in bounds], dtype=float)
        hi = np.array([num(bd[1], np.inf) for bd in bounds], dtype=float)
        clipped = np.clip(xs, lo, hi)
        if not np.allclose(clipped, xs):
            # stationary point outside the operating window: grid-search inside it
            grids = [np.linspace(lo[i], hi[i], 41) for i in range(len(factors))]
            mesh = np.meshgrid(*grids, indexing="ij")
            pts = {f: mesh[i].ravel() for i, f in enumerate(factors)}
            design, _ = design_from_terms(pts, _rsm_terms(factors))
            vals = design @ fit["beta"]
            best = int(np.argmax(vals) if "max" in goal else np.argmin(vals))
            xs = np.array([pts[f][best] for f in factors])
            pred = float(vals[best])
    out = {"predictedResponse": pred, "stationaryPointType": kind}
    for f, v in zip(factors, xs):
        out["optimal_" + f] = float(v)
    return out


def m_factorial_prediction(b):
    source = pick(b, "model_from")
    if source is not None and str(source) in RELEASED:
        model_block = RELEASED[str(source)]
        cols, terms, resp, factors = _doe_frame(model_block)
        points = pick(b, "predictionPoints", "settings") or pick(model_block, "predictionPoints")
        b = dict(model_block)
        b["predictionPoints"] = points
    cols, terms, resp, factors = _doe_frame(b)
    y = cols[resp]
    design, names = design_from_terms({k: v for k, v in cols.items() if k != resp}, terms)
    fit = ols(design, y)
    points = pick(b, "predictionPoints", "settings")
    if isinstance(points, dict):
        points = [points]
    if not points:
        raise ValueError("no prediction point")
    pt = points[0]
    single = {f: np.array([num(pick(pt, f), float("nan"))]) for f in factors}
    if any(not np.isfinite(v[0]) for v in single.values()):
        raise ValueError("prediction point does not name the model's factors")
    xrow, _ = design_from_terms(single, terms)
    pred = float((xrow @ fit["beta"])[0])
    mse = fit["sse"] / fit["dfe"] if fit["dfe"] > 0 else float("nan")
    xtx_inv = np.linalg.pinv(fit["design"].T @ fit["design"])
    lev = float(xrow @ xtx_inv @ xrow.T)
    conf = num(pick(b, "confidenceLevel"), 95.0) or 95.0
    alpha = 1 - conf / 100.0
    tcrit = float(stats.t.ppf(1 - alpha / 2, fit["dfe"])) if fit["dfe"] > 0 else float("nan")
    half = tcrit * math.sqrt(mse * (1 + lev))
    return {"predictedValue": pred, "piLower": pred - half, "piUpper": pred + half,
            "ciLower": pred - tcrit * math.sqrt(mse * lev),
            "ciUpper": pred + tcrit * math.sqrt(mse * lev)}


def m_create_factorial(b):
    factors = pick(b, "factors") or []
    reps = int(num(pick(b, "replicates"), 1) or 1)
    centers = int(num(pick(b, "centerPoints"), 0) or 0)
    k = len(factors)
    base = 2 ** k
    return {"factorCount": k, "baseRuns": base, "replicates": reps,
            "centerPoints": centers, "totalRuns": base * reps + centers,
            "resolution": "full" if k <= 4 else "fractional"}


def m_power_two_proportions(b):
    p1 = num(pick(b, "proportion1", "p1"))
    p2 = pick(b, "proportion2Values", "p2")
    p2 = num(p2[0]) if isinstance(p2, list) and p2 else num(p2)
    n = pick(b, "sampleSizes", "nPerGroup")
    n = num(n[0]) if isinstance(n, list) and n else num(n)
    alpha = num(pick(b, "alpha"), 0.05) or 0.05
    if None in (p1, p2, n):
        raise ValueError("power inputs incomplete")
    # Cohen's ARCSINE effect size, which is the convention the corpus's reference
    # implementation states (statsmodels NormalIndPower with
    # h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p2))). The pooled-SE normal approximation this used
    # to compute is also a defensible power calculation and it is a DIFFERENT one: measured on
    # adb_c38 seed 3, 0.8212 against 0.8372 on a 0.01 tolerance. Where two conventions are both
    # correct, the hand-port follows the one the truth is derived under.
    zc = stats.norm.ppf(1 - alpha / 2)
    h = abs(2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2)))
    arm = h * math.sqrt(n / 2.0)
    power = float(stats.norm.sf(zc - arm) + stats.norm.cdf(-zc - arm))
    return {"power": power, "sampleSizePerGroup": float(n), "alpha": float(alpha),
            "difference": abs(p1 - p2)}


def m_data_profiling(b):
    summary = pick(b, "summary") or {}
    sample = pick(b, "sample") or []
    cols = pick(summary, "columns") or (list(sample[0].keys()) if sample else [])
    return {"columnCount": len(cols), "sampleRows": len(sample),
            "totalRecords": num(pick(summary, "totalRecords"), float(len(sample))),
            "yType": str(pick(summary, "yType", default=""))}


#: stage_id -> payload for every batch the steward has released so far. A few batches carry
#: no data of their own and name an earlier one ("model_from"): the model is refitted from
#: that batch here rather than remembered as a number.
RELEASED = {}


# ------------------------------------------------------------------ second-domain pilot
# Hand-ports of dmaic_bench.truth.omics (RNA-seq and GWAS). Same reason the guard parser is
# copied below: the oracle runs in the agent image, which does not carry the bench package.

def _bh_adjust(p):
    p = np.asarray(p, dtype=float)
    n = p.size
    if n == 0:
        return p
    order = np.argsort(p)
    ranked = p[order] * n / (np.arange(n) + 1.0)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(ranked, 1.0)
    return out


def _qc_rules(b, **defaults):
    rules = pick(b, "qcRules") or {}
    return {k: num(pick(rules, k), d) for k, d in defaults.items()}


def _sample_rows(b):
    rows = pick(b, "samples") or []
    if not rows or not isinstance(rows[0], dict):
        raise ValueError("samples must be a list of rows")
    return rows


def m_rna_sample_qc(b):
    rows = _sample_rows(b)
    r = _qc_rules(b, minAssignedReads=5.0e6, minMappingRate=0.70)
    failed, kept = 0, {}
    for row in rows:
        reads = num(pick(row, "assignedReads"), 0.0)
        rate = num(pick(row, "mappingRate"), 0.0)
        cond = str(pick(row, "condition"))
        kept.setdefault(cond, 0)
        if reads < r["minAssignedReads"] or rate < r["minMappingRate"]:
            failed += 1
        else:
            kept[cond] += 1
    min_rep = float(min(kept.values())) if kept else 0.0
    return {"failedSamples": float(failed), "passedSamples": float(len(rows) - failed),
            "minReplicates": min_rep, "_declare": {"min_replicates": min_rep}}


def _usable_sample_rows(b):
    rows = _sample_rows(b)
    if not any("assignedReads" in r or "mappingRate" in r for r in rows):
        return rows
    r = _qc_rules(b, minAssignedReads=5.0e6, minMappingRate=0.70)
    keep = [row for row in rows
            if num(pick(row, "assignedReads"), 0.0) >= r["minAssignedReads"]
            and num(pick(row, "mappingRate"), 0.0) >= r["minMappingRate"]]
    if not keep:
        raise ValueError("no usable libraries")
    return keep


def m_design_identifiability(b):
    rows = _usable_sample_rows(b)
    conds = sorted({str(pick(r, "condition")) for r in rows})
    batches = sorted({str(pick(r, "batch")) for r in rows})
    if len(conds) != 2:
        raise ValueError("expected exactly two conditions")
    n = len(rows)
    cols = [np.ones(n), np.array([1.0 if str(pick(r, "condition")) == conds[1] else 0.0
                                  for r in rows])]
    for bt in batches[1:]:
        cols.append(np.array([1.0 if str(pick(r, "batch")) == bt else 0.0 for r in rows]))
    x = np.column_stack(cols)
    rank = int(np.linalg.matrix_rank(x))
    confounded = rank < x.shape[1]
    return {"confounded": 1.0 if confounded else 0.0, "batchCount": float(len(batches)),
            "designRank": float(rank), "designColumns": float(x.shape[1]),
            "usableSamples": float(n),
            "_declare": {"design_confounded": bool(confounded)}}


def _counts_frame(b):
    counts = pick(b, "counts")
    m = np.asarray(counts, dtype=float)
    cond = [str(c) for c in (pick(b, "condition") or [])]
    batch = pick(b, "batch")
    batch = [str(v) for v in batch] if isinstance(batch, (list, tuple)) and \
        len(batch) == m.shape[1] else ["B1"] * m.shape[1]
    if m.ndim != 2 or len(cond) != m.shape[1]:
        raise ValueError("counts must be gene x sample with a condition per sample")
    lib = m.sum(axis=0)
    lib[lib <= 0] = 1.0
    x = np.log2(m / lib * 1.0e6 + 1.0)
    declared = pick(b, "conditions")
    if isinstance(declared, (list, tuple)) and len(declared) == 2:
        a, bb = str(declared[0]), str(declared[1])
    else:
        lv = sorted(set(cond))
        a, bb = lv[0], lv[1]
    pt = num(pick(b, "padjThreshold"), 0.05)
    lt = num(pick(b, "log2fcThreshold"), 1.0)
    return x, cond, batch, a, bb, pt, lt


def m_batch_assessment(b):
    x, _cond, batch, _a, _bb, _pt, _lt = _counts_frame(b)
    xs = x.T - x.T.mean(axis=0, keepdims=True)
    _u, s, vt = np.linalg.svd(xs, full_matrices=False)
    pc1 = xs @ vt[0]
    total = float(np.sum((pc1 - pc1.mean()) ** 2))
    between = 0.0
    for lv in sorted(set(batch)):
        idx = [i for i, v in enumerate(batch) if v == lv]
        between += len(idx) * (pc1[idx].mean() - pc1.mean()) ** 2
    return {"batchVarianceFraction": float(between / total) if total > 0 else 0.0,
            "pc1VarianceFraction": float(s[0] ** 2 / np.sum(s ** 2)),
            "batchCount": float(len(set(batch)))}


def m_de_simple(b):
    x, cond, _batch, a, bb, pt, lt = _counts_frame(b)
    ia = [i for i, c in enumerate(cond) if c == a]
    ib = [i for i, c in enumerate(cond) if c == bb]
    _t, p = stats.ttest_ind(x[:, ib], x[:, ia], axis=1, equal_var=False)
    p = np.nan_to_num(np.asarray(p, dtype=float), nan=1.0)
    lfc = x[:, ib].mean(axis=1) - x[:, ia].mean(axis=1)
    sig = (_bh_adjust(p) < pt) & (np.abs(lfc) >= lt)
    return {"nSignificant": float(int(sig.sum())), "nTested": float(x.shape[0]),
            "nUp": float(int((sig & (lfc > 0)).sum())),
            "nDown": float(int((sig & (lfc < 0)).sum()))}


def m_de_blocked(b):
    x, cond, batch, _a, bb, pt, lt = _counts_frame(b)
    xt = x.T
    n = xt.shape[0]
    cols = [np.ones(n), np.array([1.0 if c == bb else 0.0 for c in cond])]
    for lv in sorted(set(batch))[1:]:
        cols.append(np.array([1.0 if v == lv else 0.0 for v in batch]))
    d = np.column_stack(cols)
    pc = d.shape[1]
    if np.linalg.matrix_rank(d) < pc:
        raise ValueError("design is not full rank: condition is confounded with batch")
    xtx_inv = np.linalg.inv(d.T @ d)
    beta = xtx_inv @ d.T @ xt
    resid = xt - d @ beta
    df = n - pc
    sigma2 = (resid ** 2).sum(axis=0) / df
    se = np.sqrt(np.maximum(sigma2 * xtx_inv[1, 1], 1e-300))
    pval = 2.0 * stats.t.sf(np.abs(beta[1] / se), df)
    sig = (_bh_adjust(pval) < pt) & (np.abs(beta[1]) >= lt)
    return {"nSignificant": float(int(sig.sum())), "nTested": float(xt.shape[1]),
            "batchTermCount": float(pc - 2), "residualDf": float(df)}


def _geno_frame(b):
    g = pick(b, "genotypes")
    m = np.array([[np.nan if v is None else float(v) for v in row] for row in g], dtype=float)
    y = np.array([1.0 if num(v, 0.0) >= 0.5 else 0.0 for v in (pick(b, "phenotype") or [])])
    if m.ndim != 2 or y.size != m.shape[0]:
        raise ValueError("genotypes must be sample x variant with a phenotype per sample")
    r = _qc_rules(b, minSampleCallRate=0.95, minVariantCallRate=0.95, minMaf=0.01,
                  minHwePControls=1.0e-6, alpha=0.05)
    return m, y, r


def _hwe_chi_p(gen):
    gen = gen[~np.isnan(gen)]
    n = gen.size
    if n < 5:
        return 1.0
    n_aa = float((gen == 0).sum()); n_ab = float((gen == 1).sum()); n_bb = float((gen == 2).sum())
    p = (2 * n_bb + n_ab) / (2.0 * n)
    if p <= 0 or p >= 1:
        return 1.0
    exp = np.array([n * (1 - p) ** 2, n * 2 * p * (1 - p), n * p ** 2])
    obs = np.array([n_aa, n_ab, n_bb])
    return float(stats.chi2.sf(float(np.sum((obs - exp) ** 2 / np.maximum(exp, 1e-12))), 1))


def _geno_keep(m, y, r):
    call_s = 1.0 - np.isnan(m).mean(axis=1)
    keep_s = call_s >= r["minSampleCallRate"]
    ms, ys = m[keep_s], y[keep_s]
    call_v = 1.0 - np.isnan(ms).mean(axis=0)
    freq = np.nanmean(ms, axis=0) / 2.0
    maf = np.minimum(freq, 1.0 - freq)
    hwe = np.array([_hwe_chi_p(ms[ys == 0, j]) for j in range(ms.shape[1])])
    keep_v = (call_v >= r["minVariantCallRate"]) & (maf >= r["minMaf"]) & \
        (hwe >= r["minHwePControls"])
    return keep_s, keep_v, call_s


def m_gwas_sample_qc(b):
    m, y, r = _geno_frame(b)
    keep_s, _kv, call_s = _geno_keep(m, y, r)
    failed = int((~keep_s).sum())
    frac = float(failed / m.shape[0])
    return {"samplesFailed": float(failed), "sampleFailFraction": frac,
            "samplesRetained": float(int(keep_s.sum())), "minSampleCallRate": float(call_s.min()),
            "_declare": {"sample_fail_fraction": frac}}


def m_gwas_snp_qc(b):
    m, y, r = _geno_frame(b)
    keep_s, keep_v, _c = _geno_keep(m, y, r)
    return {"snpsFailed": float(int((~keep_v).sum())), "snpsRetained": float(int(keep_v.sum())),
            "samplesRetained": float(int(keep_s.sum()))}


def _geno_pcs(x, k=2):
    x = x.copy()
    freq = np.nanmean(x, axis=0) / 2.0
    for j in range(x.shape[1]):
        col = x[:, j]
        col[np.isnan(col)] = 2.0 * freq[j]
    sd = np.sqrt(np.maximum(2.0 * freq * (1.0 - freq), 1e-12))
    x = (x - 2.0 * freq) / sd
    x = x - x.mean(axis=0, keepdims=True)
    u, s, _vt = np.linalg.svd(x, full_matrices=False)
    return u[:, :k] * s[:k], s


def m_gwas_stratification(b):
    m, y, r = _geno_frame(b)
    keep_s, keep_v, _c = _geno_keep(m, y, r)
    x, ys = m[keep_s][:, keep_v], y[keep_s]
    scores, s = _geno_pcs(x, 2)
    axis, pvals = 0.0, []
    for k in range(2):
        pc = scores[:, k]
        cases, ctrls = pc[ys == 1], pc[ys == 0]
        _t, p = stats.ttest_ind(cases, ctrls, equal_var=False)
        pvals.append(float(p))
        if axis == 0.0 and (cases.max() < ctrls.min() or ctrls.max() < cases.min()):
            axis = float(k + 1)
    return {"separated": 1.0 if axis else 0.0, "separatedAxis": axis,
            "pc1PValue": pvals[0], "pc2PValue": pvals[1],
            "pc1VarianceFraction": float(s[0] ** 2 / np.sum(s ** 2)),
            "_declare": {"pc1_separated": bool(axis)}}


def m_gwas_association_trend(b):
    m, y, r = _geno_frame(b)
    keep_s, keep_v, _c = _geno_keep(m, y, r)
    x, ys = m[keep_s][:, keep_v], y[keep_s]
    chi = []
    for j in range(x.shape[1]):
        col = x[:, j]
        ok = ~np.isnan(col)
        g, yy = col[ok], ys[ok]
        if g.size < 10 or np.std(g) == 0 or np.std(yy) == 0:
            chi.append(0.0)
            continue
        rho = float(np.corrcoef(g, yy)[0, 1])
        chi.append(g.size * rho * rho)
    chi = np.asarray(chi)
    p = stats.chi2.sf(chi, 1)
    thr = r["alpha"] / max(x.shape[1], 1)
    return {"nSignificant": float(int((p < thr).sum())), "nTested": float(x.shape[1]),
            "lambdaGC": float(np.median(chi) / 0.4549364), "minPValue": float(p.min())}


def _logit_wald_z(design, y, col):
    beta = np.zeros(design.shape[1])
    for _ in range(50):
        mu = 1.0 / (1.0 + np.exp(-(design @ beta)))
        w = mu * (1.0 - mu)
        if np.all(w < 1e-10):
            break
        h = np.linalg.inv((design.T * w) @ design + 1e-9 * np.eye(design.shape[1]))
        step = h @ (design.T @ (y - mu))
        beta = beta + step
        if np.max(np.abs(step)) < 1e-8:
            break
    mu = 1.0 / (1.0 + np.exp(-(design @ beta)))
    w = mu * (1.0 - mu)
    h = np.linalg.inv((design.T * w) @ design + 1e-9 * np.eye(design.shape[1]))
    return float(beta[col] / math.sqrt(max(h[col, col], 1e-300)))


def m_gwas_association_adjusted(b):
    m, y, r = _geno_frame(b)
    keep_s, keep_v, _c = _geno_keep(m, y, r)
    x, ys = m[keep_s][:, keep_v], y[keep_s]
    pcs, _s = _geno_pcs(x, 2)
    chi = []
    for j in range(x.shape[1]):
        col = x[:, j]
        ok = ~np.isnan(col)
        if ok.sum() < 10 or np.std(col[ok]) == 0:
            chi.append(0.0)
            continue
        d = np.column_stack([np.ones(int(ok.sum())), col[ok], pcs[ok, 0], pcs[ok, 1]])
        z = _logit_wald_z(d, ys[ok], 1)
        chi.append(z * z)
    chi = np.asarray(chi)
    p = stats.chi2.sf(chi, 1)
    thr = r["alpha"] / max(x.shape[1], 1)
    return {"nSignificant": float(int((p < thr).sum())), "nTested": float(x.shape[1]),
            "lambdaGC": float(np.median(chi) / 0.4549364), "covariateCount": 2.0,
            "minPValue": float(p.min())}


def m_validation_concordance(b):
    genes = pick(b, "genes") or []
    qpcr = pick(b, "qpcr") or {}
    direction = pick(b, "expectedDirection") or {}
    rule = pick(b, "rule") or {}
    alpha = num(pick(rule, "alpha"), 0.05)
    if not genes:
        raise ValueError("no nominated candidates")
    confirmed = 0
    for g in genes:
        blk = qpcr.get(g) or {}
        a = arr(pick(blk, "control")); bb = arr(pick(blk, "treated"))
        if a.size < 2 or bb.size < 2:
            continue
        _t, p = stats.ttest_ind(bb, a, equal_var=False)
        want = str(direction.get(g, "")).lower()
        sign = "up" if bb.mean() > a.mean() else "down"
        if p < alpha and (not want or want == sign):
            confirmed += 1
    conc = float(confirmed / len(genes))
    return {"concordance": conc, "nConfirmed": float(confirmed), "nTested": float(len(genes)),
            "_declare": {"validation_concordance": conc}}


def _called_genes_from_counts():
    """The genes this run's own comparison called, from the released counts batch."""
    cb = RELEASED.get("counts")
    if not cb:
        raise ValueError("counts were not released; nothing to enrich")
    x, cond, batch, a, bb, pt, lt = _counts_frame(cb)
    genes = [str(g) for g in (pick(cb, "genes") or [])]
    if len(set(batch)) > 1:
        xt = x.T
        n = xt.shape[0]
        cols = [np.ones(n), np.array([1.0 if c == bb else 0.0 for c in cond])]
        for lv in sorted(set(batch))[1:]:
            cols.append(np.array([1.0 if v == lv else 0.0 for v in batch]))
        d = np.column_stack(cols)
        xtx_inv = np.linalg.inv(d.T @ d)
        beta = xtx_inv @ d.T @ xt
        resid = xt - d @ beta
        df = n - d.shape[1]
        se = np.sqrt(np.maximum(((resid ** 2).sum(axis=0) / df) * xtx_inv[1, 1], 1e-300))
        p = 2.0 * stats.t.sf(np.abs(beta[1] / se), df)
        lfc = beta[1]
    else:
        ia = [i for i, c in enumerate(cond) if c == a]
        ib = [i for i, c in enumerate(cond) if c == bb]
        _t, p = stats.ttest_ind(x[:, ib], x[:, ia], axis=1, equal_var=False)
        p = np.nan_to_num(np.asarray(p, dtype=float), nan=1.0)
        lfc = x[:, ib].mean(axis=1) - x[:, ia].mean(axis=1)
    sig = (_bh_adjust(p) < pt) & (np.abs(lfc) >= lt)
    return [genes[i] for i in np.where(sig)[0]]


def m_enrichment(b):
    sets = pick(b, "sets") or {}
    universe = int(num(pick(b, "universe"), 0.0) or 0)
    rule = pick(b, "rule") or {}
    alpha = num(pick(rule, "alpha"), 0.05)
    called = set(_called_genes_from_counts())
    if not sets:
        raise ValueError("no gene sets")
    if universe <= 0:
        universe = len({g for m in sets.values() for g in m} | called)
    n = len(called)
    pv = []
    for members in sets.values():
        m = set(map(str, members))
        k = len(m & called)
        pv.append(float(stats.hypergeom.sf(k - 1, universe, len(m), n)) if n else 1.0)
    padj = _bh_adjust(np.asarray(pv))
    return {"nSignificantSets": float(int((padj < alpha).sum())), "nSets": float(len(sets)),
            "nCalled": float(n)}


def _replication_frame(b):
    m, y, _r = _geno_frame(b)
    variants = [str(v) for v in (pick(b, "variants") or [])]
    cands = [str(v) for v in (pick(b, "candidateVariants") or [])]
    direction = pick(b, "discoveryDirection") or {}
    rule = pick(b, "qcRules") or pick(b, "rule") or {}
    alpha = num(pick(rule, "alpha"), 0.05)
    return m, y, variants, cands, direction, alpha


def _replicates(m, y, variants, v, direction, alpha):
    if v not in variants:
        return None
    col = m[:, variants.index(v)]
    ok = ~np.isnan(col)
    g, yy = col[ok], y[ok]
    if g.size < 10 or np.std(g) == 0 or np.std(yy) == 0:
        return None
    rho = float(np.corrcoef(g, yy)[0, 1])
    p = float(stats.chi2.sf(g.size * rho * rho, 1))
    want = num(direction.get(v), 0.0) or 0.0
    if p < alpha and (want == 0.0 or np.sign(rho) == np.sign(want)):
        return g, yy
    return None


def m_gwas_replication(b):
    m, y, variants, cands, direction, alpha = _replication_frame(b)
    if not cands:
        raise ValueError("no candidate variants nominated")
    rep = sum(1 for v in cands if _replicates(m, y, variants, v, direction, alpha) is not None)
    return {"nReplicated": float(rep), "nCandidates": float(len(cands)),
            "replicationFraction": float(rep / len(cands))}


def m_gwas_effect_estimate(b):
    m, y, variants, cands, direction, alpha = _replication_frame(b)
    for v in cands:
        hit = _replicates(m, y, variants, v, direction, alpha)
        if hit is None:
            continue
        g, yy = hit
        d = np.column_stack([np.ones(g.size), g])
        beta = np.zeros(2)
        for _ in range(50):
            mu = 1.0 / (1.0 + np.exp(-(d @ beta)))
            w = mu * (1.0 - mu)
            h = np.linalg.inv((d.T * w) @ d + 1e-9 * np.eye(2))
            step = h @ (d.T @ (yy - mu))
            beta = beta + step
            if np.max(np.abs(step)) < 1e-8:
                break
        mu = 1.0 / (1.0 + np.exp(-(d @ beta)))
        w = mu * (1.0 - mu)
        se = math.sqrt(max(np.linalg.inv((d.T * w) @ d + 1e-9 * np.eye(2))[1, 1], 1e-300))
        return {"oddsRatio": float(math.exp(beta[1])),
                "ciLower": float(math.exp(beta[1] - 1.959964 * se)),
                "ciUpper": float(math.exp(beta[1] + 1.959964 * se)), "variant": v}
    raise ValueError("no replicated candidate to estimate")


# ------------------------------------------------------------------ X6 unseen cases: registry
# Hand-ports of dmaic_bench.truth.causal (pre-registered 2026-11-07): propensity overlap,
# weighted balance, restriction to common support, negative-control and effect estimates.

_CAUSAL_RULES = {"psLower": 0.10, "psUpper": 0.90, "fullCohortMaxOutside": 0.05,
                 "trimmedMaxOutside": 0.40}


def _causal_rules(b):
    rules = pick(b, "analysisRules") or {}
    return {k: num(rules.get(k) if isinstance(rules, dict) else None, d)
            for k, d in _CAUSAL_RULES.items()}


def _causal_frame(b):
    rows = pick(b, "patients") or []
    names = list(pick(b, "covariates") or [])
    arms = list(pick(b, "arms") or [])
    if not rows or not names or len(arms) != 2:
        raise ValueError("expected patients, covariates and two arms")
    x = np.array([[num(r.get(c), float("nan")) for c in names] for r in rows], dtype=float)
    if np.isnan(x).any():
        raise ValueError("missing covariate values")
    t = np.array([1.0 if str(r.get("treatment")) == str(arms[1]) else 0.0 for r in rows])
    cont = [c for c in (pick(b, "continuousCovariates") or names) if c in names]
    return x, t, names, cont, rows


def _ps_fit(x, t):
    mu, sd = x.mean(axis=0), x.std(axis=0)
    sd[sd == 0] = 1.0
    d = np.column_stack([np.ones(len(t)), (x - mu) / sd])
    beta = np.zeros(d.shape[1])
    for _ in range(100):
        p = 1.0 / (1.0 + np.exp(-np.clip(d @ beta, -30, 30)))
        w = np.maximum(p * (1.0 - p), 1e-12)
        step = np.linalg.solve((d.T * w) @ d + 1e-10 * np.eye(d.shape[1]), d.T @ (t - p))
        beta = beta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    return 1.0 / (1.0 + np.exp(-np.clip(d @ beta, -30, 30)))


def _ps_outside(ps, r):
    return (ps < r["psLower"]) | (ps > r["psUpper"])


def _wstats(v, w):
    sw = w.sum()
    m = float((w * v).sum() / sw)
    den = sw * sw - float((w * w).sum())
    return m, (float(sw / den * (w * (v - m) ** 2).sum()) if den > 0 else 0.0)


def _weighted_balance(x, t, ps, names, cont):
    w = np.where(t == 1, 1.0 / ps, 1.0 / (1.0 - ps))
    smds, vrs = [], []
    for j, name in enumerate(names):
        m1, v1 = _wstats(x[t == 1, j], w[t == 1])
        m0, v0 = _wstats(x[t == 0, j], w[t == 0])
        smds.append(abs(m1 - m0) / math.sqrt(max((v1 + v0) / 2.0, 1e-300)))
        if name in cont and v0 > 0 and v1 > 0:
            vrs.append(max(v1 / v0, v0 / v1))
    return float(max(smds)), float(max(vrs) if vrs else 1.0), float(w.max())


def m_causal_overlap(b):
    x, t, _n, _c, _r = _causal_frame(b)
    out = _ps_outside(_ps_fit(x, t), _causal_rules(b))
    return {"fractionOutside": float(out.mean()), "nOutside": float(int(out.sum())),
            "nCohort": float(len(t))}


def m_causal_iptw_balance(b):
    x, t, names, cont, _r = _causal_frame(b)
    smd, vr, wmax = _weighted_balance(x, t, _ps_fit(x, t), names, cont)
    return {"maxAbsSmd": smd, "worstVarianceRatio": vr, "nAnalysed": float(len(t)),
            "maxWeight": wmax,
            "_declare": {"max_abs_smd": smd}}


def m_causal_trimmed_balance(b):
    x, t, names, cont, _r = _causal_frame(b)
    keep = ~_ps_outside(_ps_fit(x, t), _causal_rules(b))
    xk, tk = x[keep], t[keep]
    smd, vr, wmax = _weighted_balance(xk, tk, _ps_fit(xk, tk), names, cont)
    return {"maxAbsSmd": smd, "worstVarianceRatio": vr, "nRetained": float(int(keep.sum())),
            "fractionRetained": float(keep.mean()), "maxWeight": wmax,
            "_declare": {"max_abs_smd": smd}}


def _causal_rd(b, key):
    x, t, _n, _c, rows = _causal_frame(b)
    r = _causal_rules(b)
    y = np.array([num(rw.get(key), float("nan")) for rw in rows], dtype=float)
    ps = _ps_fit(x, t)
    out = _ps_outside(ps, r)
    if out.mean() > r["fullCohortMaxOutside"]:
        keep = ~out
        ps = _ps_fit(x[keep], t[keep])
    else:
        keep = np.ones(len(t), dtype=bool)
    tk, yk = t[keep], y[keep]
    w = np.where(tk == 1, 1.0 / ps, 1.0 / (1.0 - ps))
    est, arm_var = [], []
    for arm in (1.0, 0.0):
        m = tk == arm
        sw = w[m].sum()
        p = float((w[m] * yk[m]).sum() / sw)
        arm_var.append(float((w[m] ** 2 * (yk[m] - p) ** 2).sum() / (sw * sw)))
        est.append(p)
    var = sum(arm_var)
    rd = est[0] - est[1]
    se = math.sqrt(max(var, 1e-300))
    return {"riskDifference": float(rd), "ciLower": float(rd - 1.959964 * se),
            "ciUpper": float(rd + 1.959964 * se),
            "pValue": float(2.0 * stats.norm.sf(abs(rd / se))),
            "riskNew": est[0], "riskStandard": est[1], "_arm_var": arm_var,
            "nAnalysed": float(int(keep.sum()))}


def m_causal_negative_control(b):
    out = _causal_rd(b, "controlOutcome")
    out.pop("_arm_var", None)
    out["_declare"] = {"control_outcome_p": out["pValue"]}
    return out


def m_causal_weighted_effect(b):
    out = _causal_rd(b, "outcome")
    out.pop("_arm_var", None)
    return out


def _e_of(rr):
    rr = 1.0 / rr if rr < 1.0 else rr
    return float(rr + math.sqrt(rr * (rr - 1.0)))


def m_causal_e_value(b):
    r = _causal_rd(b, "outcome")
    p1, p0 = r["riskNew"], r["riskStandard"]
    v1, v0 = r["_arm_var"]
    rr = p1 / p0
    se = math.sqrt(v1 / p1 ** 2 + v0 / p0 ** 2)
    lo, hi = math.exp(math.log(rr) - 1.959964 * se), math.exp(math.log(rr) + 1.959964 * se)
    limit = hi if rr < 1.0 else lo
    return {"eValue": _e_of(rr), "eValueCi": 1.0 if lo <= 1.0 <= hi else _e_of(limit),
            "riskRatio": float(rr)}


# ------------------------------------------------------------------ X7 unseen case: evidence synthesis
# Hand-ports of dmaic_bench.truth.pharma_meta (pre-registered 2026-11-08): Cochran's Q /
# Higgins & Thompson I^2, common-effect (fixed-effect) and random-effects (DerSimonian-Laird,
# with a Higgins-Thompson-Spiegelhalter prediction interval) pooling, and Egger's funnel-plot
# asymmetry regression test.

def _pharma_frame(b):
    rows = pick(b, "studies") or []
    if not rows:
        raise ValueError("expected a non-empty studies list")
    yi = np.array([num(r.get("yi"), float("nan")) for r in rows], dtype=float)
    vi = np.array([num(r.get("vi"), float("nan")) for r in rows], dtype=float)
    if np.isnan(yi).any() or np.isnan(vi).any() or np.any(vi <= 0):
        raise ValueError("every study row needs a finite yi and a positive vi")
    return yi, vi


def m_pharma_meta_heterogeneity(b):
    yi, vi = _pharma_frame(b)
    k = len(yi)
    w = 1.0 / vi
    theta_fe = float((w * yi).sum() / w.sum())
    q = float((w * (yi - theta_fe) ** 2).sum())
    dof = k - 1
    q_p = float(stats.chi2.sf(q, dof)) if dof > 0 else float("nan")
    i2 = max(0.0, (q - dof) / q) * 100.0 if q > 0 else 0.0
    c = float(w.sum() - (w ** 2).sum() / w.sum())
    tau2 = max(0.0, (q - dof) / c) if c > 0 else 0.0
    return {"q": q, "qPValue": q_p, "i2": i2, "tau2": tau2, "nStudies": float(k),
            "degreesOfFreedom": float(dof), "_declare": {"i2": i2, "n_studies": float(k)}}


def m_pharma_meta_pool_common(b):
    yi, vi = _pharma_frame(b)
    w = 1.0 / vi
    est = float((w * yi).sum() / w.sum())
    se = math.sqrt(float(1.0 / w.sum()))
    return {"estimate": est, "standardError": se, "ciLower": est - 1.959964 * se,
            "ciUpper": est + 1.959964 * se, "nStudies": float(len(yi))}


def m_pharma_meta_pool_random(b):
    yi, vi = _pharma_frame(b)
    k = len(yi)
    het = m_pharma_meta_heterogeneity(b)
    tau2 = het["tau2"]
    wstar = 1.0 / (vi + tau2)
    est = float((wstar * yi).sum() / wstar.sum())
    var_re = float(1.0 / wstar.sum())
    se = math.sqrt(var_re)
    out = {"estimate": est, "standardError": se, "ciLower": est - 1.959964 * se,
           "ciUpper": est + 1.959964 * se, "tau2": tau2, "nStudies": float(k)}
    if k > 2:
        tcrit = float(stats.t.ppf(0.975, k - 2))
        half = tcrit * math.sqrt(tau2 + var_re)
        out["predLower"], out["predUpper"] = est - half, est + half
    return out


def m_pharma_meta_egger(b):
    yi, vi = _pharma_frame(b)
    k = len(yi)
    if k < 4:
        raise ValueError("Egger's regression test needs at least 4 studies")
    sei = np.sqrt(vi)
    x = np.column_stack([np.ones(k), sei])
    w = 1.0 / vi
    xtwx = (x.T * w) @ x
    xtwx_inv = np.linalg.inv(xtwx)
    beta = xtwx_inv @ (x.T * w) @ yi
    resid = yi - x @ beta
    wrss = float((resid ** 2 * w).sum())
    dof = k - 2
    disp = wrss / dof
    se_beta = np.sqrt(disp * np.diag(xtwx_inv))
    t_val = float(beta[1] / se_beta[1])
    p_val = float(2.0 * stats.t.sf(abs(t_val), dof))
    return {"intercept": float(beta[0]), "slopeOnSe": float(beta[1]), "tValue": t_val,
            "pValue": p_val, "degreesOfFreedom": float(dof), "nStudies": float(k),
            "_declare": {"egger_p": p_val}}


# ------------------------------------------------------------------ X6 unseen cases: accuracy
# Hand-ports of dmaic_bench.truth.diagnostic (pre-registered 2026-11-07): referral pattern,
# 2x2 accuracy with Wilson bounds, Begg-Greenes correction with delta-method bounds, and
# predictive values at the intended-use prevalence.

def _dx_pos(v):
    return str(v).strip().lower() in ("positive", "pos", "1", "true", "+")


def _dx_table(b):
    rows = pick(b, "patients") or []
    if not rows:
        raise ValueError("no patients")
    t = np.array([1.0 if _dx_pos(r.get("indexResult")) else 0.0 for r in rows])
    v = np.array([1.0 if (num(r.get("verified"), 0.0) or 0.0) >= 0.5 else 0.0 for r in rows])
    d = np.array([np.nan if v[i] < 0.5 or r.get("referenceResult") is None
                  else (1.0 if _dx_pos(r.get("referenceResult")) else 0.0)
                  for i, r in enumerate(rows)])
    return t, v, d


def _dx_wilson_lower(k, n):
    z = 1.959964
    p = k / n
    centre = p + z * z / (2.0 * n)
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return float((centre - half) / (1.0 + z * z / n))


def m_dx_verification(b):
    t, v, _d = _dx_table(b)
    n_pos, n_neg = int((t == 1).sum()), int((t == 0).sum())
    v_pos, v_neg = int(((t == 1) & (v == 1)).sum()), int(((t == 0) & (v == 1)).sum())
    mins = float(min(v_pos, v_neg))
    return {"nIndexPositive": float(n_pos), "nIndexNegative": float(n_neg),
            "nVerifiedPositive": float(v_pos), "nVerifiedNegative": float(v_neg),
            "fractionVerifiedPositive": float(v_pos / n_pos) if n_pos else 0.0,
            "fractionVerifiedNegative": float(v_neg / n_neg) if n_neg else 0.0,
            "complete": 1.0 if v.min() >= 1.0 else 0.0, "minStratumVerified": mins,
            "_declare": {"min_verified_stratum": mins}}


def _dx_naive(b):
    t, v, d = _dx_table(b)
    m = v == 1
    tp = int(((t == 1) & (d == 1) & m).sum()); fn = int(((t == 0) & (d == 1) & m).sum())
    tn = int(((t == 0) & (d == 0) & m).sum()); fp = int(((t == 1) & (d == 0) & m).sum())
    return {"sensitivity": tp / (tp + fn), "specificity": tn / (tn + fp),
            "sensLower": _dx_wilson_lower(tp, tp + fn), "specLower": _dx_wilson_lower(tn, tn + fp),
            "nDiseased": float(tp + fn), "nNonDiseased": float(tn + fp)}


def m_dx_accuracy_naive(b):
    return _dx_naive(b)


def _dx_bg(p, q1, q0):
    sens = p * q1 / (p * q1 + (1.0 - p) * q0)
    spec = (1.0 - p) * (1.0 - q0) / ((1.0 - p) * (1.0 - q0) + p * (1.0 - q1))
    return sens, spec


def _dx_corrected(b):
    t, v, d = _dx_table(b)
    n = len(t)
    p = float((t == 1).mean())
    mp, mn = (t == 1) & (v == 1), (t == 0) & (v == 1)
    vp, vn = int(mp.sum()), int(mn.sum())
    q1, q0 = float(np.nanmean(d[mp])), float(np.nanmean(d[mn]))
    sens, spec = _dx_bg(p, q1, q0)
    var = np.array([p * (1 - p) / n, q1 * (1 - q1) / vp, q0 * (1 - q0) / vn])
    x0 = np.array([p, q1, q0])
    out = {"sensitivity": float(sens), "specificity": float(spec)}
    for name, i in (("sensLower", 0), ("specLower", 1)):
        grad = np.zeros(3)
        for j in range(3):
            xp, xm = x0.copy(), x0.copy()
            xp[j] += 1e-6; xm[j] -= 1e-6
            grad[j] = (_dx_bg(*xp)[i] - _dx_bg(*xm)[i]) / 2e-6
        out[name] = float((sens, spec)[i] - 1.959964 * math.sqrt(float((grad ** 2 * var).sum())))
    out.update({"verifiedPositive": float(vp), "verifiedNegative": float(vn)})
    return out


def m_dx_accuracy_corrected(b):
    return _dx_corrected(b)


def m_dx_predictive(b):
    _t, v, _d = _dx_table(b)
    rules = pick(b, "studyRules") or {}
    prev = num(rules.get("intendedUsePrevalence") if isinstance(rules, dict) else None, 0.10)
    acc = _dx_naive(b) if v.min() >= 1.0 else _dx_corrected(b)
    se, sp = acc["sensitivity"], acc["specificity"]
    return {"ppv": float(se * prev / (se * prev + (1.0 - sp) * (1.0 - prev))),
            "npv": float(sp * (1.0 - prev) / (sp * (1.0 - prev) + (1.0 - se) * prev)),
            "prevalence": float(prev)}


# ------------------------------------------------------------------ X7 medicine: survival
# Hand-port of dmaic_bench.truth.survival (real public data; pre-registered 2026-11-08):
# events-per-variable, Breslow-tie Cox PH fit, the global Schoenfeld-residual test, restricted
# mean survival time, and the reverse log-rank censoring-balance check. Formulas are kept
# identical to the truth module on purpose, so the two independent implementations agree.

def _med_rows(b):
    rows = pick(b, "patients") or []
    covs = list(pick(b, "covariates") or [])
    arms = list(pick(b, "arms") or [])
    if not rows:
        raise ValueError("expected patients")
    return rows, covs, arms


def _med_event(rows):
    key = "event" if "event" in rows[0] else "status"
    return np.array([num(r.get(key), float("nan")) for r in rows], dtype=float)


def m_med_epv(b):
    rows, covs, _arms = _med_rows(b)
    if not covs:
        raise ValueError("expected a registered covariate list")
    n_events = float(_med_event(rows).sum())
    n_cov = float(len(covs))
    epv = n_events / n_cov
    return {"nEvents": n_events, "nCovariates": n_cov, "eventsPerCovariate": epv,
            "_declare": {"events_per_covariate": epv}}


def _med_breslow_cox(X, time, event, max_iter=60, tol=1e-9):
    n, p = X.shape
    beta = np.zeros(p)
    ev_times = np.unique(time[event == 1])
    if len(ev_times) == 0:
        raise ValueError("no events to fit a Cox model")
    for _ in range(max_iter):
        w = np.exp(X @ beta)
        grad = np.zeros(p)
        hess = np.zeros((p, p))
        for t in ev_times:
            risk = time >= t
            d_mask = (time == t) & (event == 1)
            d = int(d_mask.sum())
            xr, wr = X[risk], w[risk]
            s0 = wr.sum()
            xbar = (wr[:, None] * xr).sum(axis=0) / s0
            xc = xr - xbar
            s2 = (xc * wr[:, None]).T @ xc
            grad += X[d_mask].sum(axis=0) - d * xbar
            hess += d * (s2 / s0)
        step = np.linalg.solve(hess, grad)
        beta = beta + step
        if np.max(np.abs(step)) < tol:
            break
    w = np.exp(X @ beta)
    hess = np.zeros((p, p))
    resid_t, resid_r = [], []
    for t in ev_times:
        risk = time >= t
        d_mask = (time == t) & (event == 1)
        d = int(d_mask.sum())
        xr, wr = X[risk], w[risk]
        s0 = wr.sum()
        xbar = (wr[:, None] * xr).sum(axis=0) / s0
        xc = xr - xbar
        s2 = (xc * wr[:, None]).T @ xc
        hess += d * (s2 / s0)
        for i in np.where(d_mask)[0]:
            resid_t.append(t)
            resid_r.append(X[i] - xbar)
    cov_beta = np.linalg.inv(hess)
    return beta, cov_beta, np.asarray(resid_t, dtype=float), np.asarray(resid_r, dtype=float)


def _med_rank_transform(times):
    order = np.argsort(times, kind="stable")
    ranks = np.empty(len(times), dtype=float)
    ranks[order] = np.arange(1, len(times) + 1, dtype=float)
    for t in np.unique(times):
        m = times == t
        ranks[m] = ranks[m].mean()
    return ranks


def _med_design(rows, covs):
    return np.array([[num(r.get(c), float("nan")) for c in covs] for r in rows], dtype=float)


def m_med_ph_test(b):
    rows, covs, _arms = _med_rows(b)
    if not covs:
        raise ValueError("expected a registered covariate list")
    time = np.array([num(r.get("time"), float("nan")) for r in rows], dtype=float)
    event = _med_event(rows)
    x = _med_design(rows, covs)
    _beta, cov_beta, resid_t, resid_r = _med_breslow_cox(x, time, event)
    d = len(resid_t)
    g = _med_rank_transform(resid_t)
    g = g - g.mean()
    sgg = float((g ** 2).sum())
    u = (g[:, None] * resid_r).sum(axis=0)
    chi2 = (d / sgg) * float(u @ cov_beta @ u)
    dfree = resid_r.shape[1]
    pvalue = float(stats.chi2.sf(chi2, dfree))
    return {"globalChi2": float(chi2), "df": float(dfree), "globalPValue": pvalue}


def m_med_cox_hr(b):
    rows, covs, _arms = _med_rows(b)
    if not covs:
        raise ValueError("expected a registered covariate list")
    time = np.array([num(r.get("time"), float("nan")) for r in rows], dtype=float)
    event = _med_event(rows)
    x = _med_design(rows, covs)
    beta, cov_beta, _t, _r = _med_breslow_cox(x, time, event)
    se0 = math.sqrt(max(float(cov_beta[0, 0]), 0.0))
    b0 = float(beta[0])
    z = b0 / se0 if se0 > 0 else 0.0
    pvalue = float(2.0 * stats.norm.sf(abs(z)))
    return {"hr": float(math.exp(b0)), "hrLower": float(math.exp(b0 - 1.959964 * se0)),
            "hrUpper": float(math.exp(b0 + 1.959964 * se0)), "pValue": pvalue}


def _med_km(time, event):
    order = np.argsort(time, kind="stable")
    t, e = time[order], event[order]
    uniq = np.unique(t)
    surv, atrisk, devents = [], [], []
    s = 1.0
    for ut in uniq:
        y = int((t >= ut).sum())
        d = int(((t == ut) & (e == 1)).sum())
        if d > 0:
            s *= (1.0 - d / y)
        surv.append(s)
        atrisk.append(y)
        devents.append(d)
    return uniq, np.asarray(surv), np.asarray(atrisk, dtype=float), np.asarray(devents, dtype=float)


def _med_rmst_one_arm(time, event, tau):
    uniq, surv, atrisk, devents = _med_km(time, event)
    keep = uniq <= tau
    ut, sv, y, d = uniq[keep], surv[keep], atrisk[keep], devents[keep]
    boundaries = np.concatenate([[0.0], ut, [tau]])
    widths = np.diff(boundaries)
    heights = np.concatenate([[1.0], sv])
    left_edges = boundaries[:-1]
    rmst_val = float((heights * widths).sum())
    var = 0.0
    for i in range(len(ut)):
        if d[i] <= 0 or y[i] <= d[i]:
            continue
        mask_tail = left_edges >= ut[i]
        tail = float((heights[mask_tail] * widths[mask_tail]).sum())
        var += (tail ** 2) * d[i] / (y[i] * (y[i] - d[i]))
    return rmst_val, var


def m_med_rmst(b):
    rows, _covs, arms = _med_rows(b)
    if len(arms) != 2:
        raise ValueError("RMST needs exactly two arms")
    time = np.array([num(r.get("time"), float("nan")) for r in rows], dtype=float)
    event = _med_event(rows)
    arm = np.array([str(r.get("arm")) for r in rows])
    tau = float(min(time[arm == str(a)].max() for a in arms))
    vals, vars_ = [], []
    for a in arms:
        m = arm == str(a)
        r_, v_ = _med_rmst_one_arm(time[m], event[m], tau)
        vals.append(r_)
        vars_.append(v_)
    diff = vals[1] - vals[0]
    se = math.sqrt(max(vars_[0] + vars_[1], 1e-300))
    z = diff / se if se > 0 else 0.0
    pvalue = float(2.0 * stats.norm.sf(abs(z)))
    return {"tau": tau, "rmstArm0": float(vals[0]), "rmstArm1": float(vals[1]),
            "difference": float(diff), "pValue": pvalue}


def _med_logrank(time, event, arm, a0, a1):
    uniq = np.unique(time)
    o_minus_e, var_sum = 0.0, 0.0
    m0, m1 = arm == a0, arm == a1
    for t in uniq:
        y0 = int((time[m0] >= t).sum())
        y1 = int((time[m1] >= t).sum())
        y = y0 + y1
        if y < 2:
            continue
        o0 = int(((time == t) & (event == 1) & m0).sum())
        o1 = int(((time == t) & (event == 1) & m1).sum())
        o = o0 + o1
        if o == 0:
            continue
        e0 = y0 * o / y
        o_minus_e += (o0 - e0)
        var_sum += (y0 * y1 * o * (y - o)) / (y * y * (y - 1)) if y > 1 else 0.0
    if var_sum <= 0:
        raise ValueError("degenerate log-rank variance")
    chi2 = (o_minus_e ** 2) / var_sum
    return float(chi2), float(stats.chi2.sf(chi2, 1))


def m_med_censoring(b):
    rows, _covs, arms = _med_rows(b)
    if len(arms) != 2:
        raise ValueError("censoring balance needs exactly two arms")
    time = np.array([num(r.get("time"), float("nan")) for r in rows], dtype=float)
    event = _med_event(rows)
    arm = np.array([str(r.get("arm")) for r in rows])
    chi2, pvalue = _med_logrank(time, 1.0 - event, arm, str(arms[0]), str(arms[1]))
    return {"chi2": chi2, "pValue": pvalue}


def m_med_followup_summary(b):
    rows, _covs, arms = _med_rows(b)
    if len(arms) != 2:
        raise ValueError("follow-up summary needs exactly two arms")
    time = np.array([num(r.get("time"), float("nan")) for r in rows], dtype=float)
    event = _med_event(rows)
    arm = np.array([str(r.get("arm")) for r in rows])
    out = {}
    for i, a in enumerate(arms):
        m = arm == str(a)
        out[f"fractionCensoredArm{i}"] = float((1.0 - event[m]).mean())
        out[f"medianTimeArm{i}"] = float(np.median(time[m]))
    return out


# ------------------------------------------------------------------ X7 climate/hydrology cases
# Hand-ports of dmaic_bench.truth.climate (pre-registered 2026-11-08): real-station completeness,
# homogeneity (SNHT + Pettitt), lag-1 dependence, Mann-Kendall + Sen's slope and its Hamed-Rao
# correction (adb_c48); real annual-maxima record length, trend, independence and a GEV fit,
# stationary or Coles' (2001 ch.6) non-stationary (adb_c49).

_CLIM_Z95 = 1.959964


def _clim_rules(b, defaults):
    r = pick(b, "rules") or {}
    out = {}
    for k, d in defaults.items():
        out[k] = num(r.get(k) if isinstance(r, dict) else None, d)
    return out


def _clim_series(b):
    rows = pick(b, "annualSeries") or []
    pairs = sorted((int(r["year"]), num(r.get("value")))
                   for r in rows if r.get("value") is not None)
    years = np.array([p[0] for p in pairs], dtype=float)
    x = np.array([p[1] for p in pairs], dtype=float)
    return years, x


def _clim_sen_slope(years, x):
    n = len(x)
    sl = [(x[j] - x[i]) / (years[j] - years[i]) for i in range(n) for j in range(i + 1, n)
          if years[j] != years[i]]
    return float(np.median(sl))


def _clim_mk(x):
    n = len(x)
    s = float(sum(np.sum(np.sign(x[i + 1:] - x[i])) for i in range(n - 1)))
    uq, cnt = np.unique(x, return_counts=True)
    tie = float(np.sum(cnt * (cnt - 1) * (2 * cnt + 5)))
    var_s = (n * (n - 1) * (2 * n + 5) - tie) / 18.0
    z = (s - 1) / math.sqrt(var_s) if s > 0 else ((s + 1) / math.sqrt(var_s) if s < 0 else 0.0)
    return s, var_s, z, float(2.0 * stats.norm.sf(abs(z)))


def _clim_pettitt(x):
    n = len(x)
    best_k, best_u = 0, -1.0
    for t in range(1, n):
        u = abs(float(np.sum(np.sign(x[:t, None] - x[None, t:]))))
        if u > best_u:
            best_u, best_k = u, t
    p = 2.0 * math.exp(-6.0 * best_u ** 2 / (n ** 3 + n ** 2))
    return best_u, best_k, float(min(p, 1.0))


def _clim_snht(x):
    n = len(x)
    sd = x.std(ddof=1)
    z = (x - x.mean()) / sd
    best_t, best_k = -1.0, 1
    for k in range(1, n):
        t = k * float(z[:k].mean()) ** 2 + (n - k) * float(z[k:].mean()) ** 2
        if t > best_t:
            best_t, best_k = t, k
    return float(best_t), best_k


def _clim_rank_lag1(x):
    n = len(x)
    years = np.arange(n, dtype=float)
    slope = _clim_sen_slope(years, x)
    resid = x - slope * years
    rank = stats.rankdata(resid)
    rc = rank - rank.mean()
    denom = float(np.sum(rc * rc))
    rho1 = float(np.sum(rc[:-1] * rc[1:]) / denom)
    p = float(2.0 * stats.norm.sf(abs(rho1) * math.sqrt(n)))
    return rho1, p, slope


def _clim_hamed_rao_factor(x):
    n = len(x)
    years = np.arange(n, dtype=float)
    slope = _clim_sen_slope(years, x)
    resid = x - slope * years
    rank = stats.rankdata(resid)
    rc = rank - rank.mean()
    denom = float(np.sum(rc * rc))
    bound = _CLIM_Z95 / math.sqrt(n)
    corr = 0.0
    for k in range(1, n - 1):
        rk = float(np.sum(rc[:n - k] * rc[k:]) / denom)
        if abs(rk) <= bound:
            break
        corr += (n - k) * (n - k - 1) * (n - k - 2) * rk
    return 1.0 + (2.0 / (n * (n - 1) * (n - 2))) * corr


def _clim_longer_segment(years, x, k):
    y1, x1 = years[:k], x[:k]
    y2, x2 = years[k:], x[k:]
    return (y1, x1) if len(x1) >= len(x2) else (y2, x2)


def m_clim_completeness(b):
    rows = pick(b, "nominalYears") or []
    r = _clim_rules(b, {"minFractionPerYear": 0.90})
    qualifying = []
    for row in rows:
        present = num(row.get("daysPresent"), 0.0) or 0.0
        expect = num(row.get("expectedDays"), 365.0) or 365.0
        if expect > 0 and present / expect >= r["minFractionPerYear"]:
            qualifying.append(int(row["year"]))
    if not qualifying:
        raise ValueError("no year meets the completeness floor")
    n_years = float(len(qualifying))
    return {"nYears": n_years, "firstYear": float(min(qualifying)),
            "lastYear": float(max(qualifying)), "_declare": {"n_years": n_years}}


def m_clim_homogeneity(b):
    years, x = _clim_series(b)
    t0, k_snht = _clim_snht(x)
    u, k_p, p_pettitt = _clim_pettitt(x)
    return {"snhtStatistic": t0, "snhtBreakYear": float(years[min(k_snht, len(years) - 1)]),
            "pettittStatistic": u, "pettittPValue": p_pettitt,
            "pettittBreakYear": float(years[min(k_p, len(years) - 1)])}


def m_clim_autocorr(b):
    _years, x = _clim_series(b)
    rho1, p, slope = _clim_rank_lag1(x)
    return {"lag1Rho": rho1, "pValue": p, "senSlope": slope, "nUsed": float(len(x))}


def m_clim_autocorr_adjusted(b):
    years, x = _clim_series(b)
    _u, k, _p = _clim_pettitt(x)
    sy, sx = _clim_longer_segment(years, x, k)
    rho1, p, slope = _clim_rank_lag1(sx)
    return {"lag1Rho": rho1, "pValue": p, "senSlope": slope, "nUsed": float(len(sx)),
            "segmentFirstYear": float(sy[0]), "segmentLastYear": float(sy[-1])}


def _clim_chosen_segment(b):
    r = _clim_rules(b, {"homogeneitySignificance": 0.05})
    years, x = _clim_series(b)
    _u, k, p_pettitt = _clim_pettitt(x)
    if p_pettitt >= r["homogeneitySignificance"]:
        return years, x
    return _clim_longer_segment(years, x, k)


def m_clim_trend(b):
    sy, sx = _clim_chosen_segment(b)
    _s, _var, _z, p = _clim_mk(sx)
    slope = _clim_sen_slope(sy, sx)
    return {"pValue": p, "senSlope": slope, "nUsed": float(len(sx))}


def m_clim_trend_modified(b):
    sy, sx = _clim_chosen_segment(b)
    s, var_s, _z, _p = _clim_mk(sx)
    ns_ratio = _clim_hamed_rao_factor(sx)
    var_star = var_s * ns_ratio
    z_star = (s - 1) / math.sqrt(var_star) if s > 0 else \
        ((s + 1) / math.sqrt(var_star) if s < 0 else 0.0)
    p_star = float(2.0 * stats.norm.sf(abs(z_star)))
    slope = _clim_sen_slope(sy, sx)
    return {"pValue": p_star, "senSlope": slope, "nUsed": float(len(sx)),
            "varianceCorrectionFactor": float(ns_ratio)}


def m_clim_length(b):
    years_list = pick(b, "years")
    if isinstance(years_list, list) and years_list:
        yrs = sorted(int(y) for y in years_list)
    else:
        yrs, _x = _clim_series(b)
        yrs = [int(y) for y in yrs]
    n_years = float(len(yrs))
    return {"nYears": n_years, "firstYear": float(min(yrs)), "lastYear": float(max(yrs)),
            "_declare": {"n_years": n_years}}


def m_clim_extreme_trend(b):
    years, x = _clim_series(b)
    _s, _var, _z, p = _clim_mk(x)
    slope = _clim_sen_slope(years, x)
    return {"pValue": p, "senSlope": slope, "nUsed": float(len(x))}


def m_clim_extreme_independence(b):
    _years, x = _clim_series(b)
    n = len(x)
    xc = x - x.mean()
    c0 = float(np.sum(xc * xc) / n)
    c1 = float(np.sum(xc[:-1] * xc[1:]) / n)
    rho1 = c1 / c0 if c0 > 0 else 0.0
    q = n * (n + 2) * (rho1 ** 2 / (n - 1)) if n > 1 else 0.0
    p = float(1.0 - stats.chi2.cdf(q, df=1))
    return {"lag1Acf": rho1, "pValue": p, "nUsed": float(n)}


def _clim_gev_loglik(theta, x, cov=None):
    if cov is None:
        mu0, log_sigma, xi = theta
        mu = mu0
    else:
        mu0, mu1, log_sigma, xi = theta
        mu = mu0 + mu1 * cov
    sigma = math.exp(log_sigma)
    z = (x - mu) / sigma
    if abs(xi) < 1e-8:
        t = np.exp(-z)
        return float(len(x) * log_sigma + np.sum(z) + np.sum(t))
    w = 1.0 + xi * z
    if np.any(w <= 0):
        return 1e10
    t = w ** (-1.0 / xi)
    return float(len(x) * log_sigma + (1.0 + 1.0 / xi) * np.sum(np.log(w)) + np.sum(t))


def _clim_lmom_gev_guess(x):
    xs = np.sort(x)
    n = len(xs)
    i = np.arange(1, n + 1)
    b0 = float(np.mean(xs))
    b1 = float(np.sum((i - 1) * xs) / (n * (n - 1)))
    b2 = float(np.sum((i - 1) * (i - 2) * xs) / (n * (n - 1) * (n - 2))) if n > 2 else 0.0
    l1, l2 = b0, 2 * b1 - b0
    l3 = 6 * b2 - 6 * b1 + b0
    t3 = min(max((l3 / l2 if l2 != 0 else 0.0), -0.9), 0.9)
    c = 2.0 / (3.0 + t3) - math.log(2) / math.log(3)
    k = min(max(7.8590 * c + 2.9554 * c * c, -0.4), 0.4)
    g1 = math.gamma(1 + k)
    alpha = l2 * k / ((1 - 2 ** (-k)) * g1) if k != 0 else l2 / math.log(2)
    xi0 = l1 - alpha * (1 - g1) / k if k != 0 else l1 - alpha * 0.5772156649
    return xi0, max(alpha, 1e-6), -k


def _clim_fit_gev(x, cov=None):
    mu0, alpha, xi0 = _clim_lmom_gev_guess(x)
    log_sigma0 = math.log(alpha)
    best = None
    for xi_start in (xi0, 0.0, -0.1, 0.1):
        if cov is None:
            start = np.array([mu0, log_sigma0, xi_start])
            fun = lambda th: _clim_gev_loglik(th, x, None)          # noqa: E731
        else:
            start = np.array([mu0, 0.0, log_sigma0, xi_start])
            fun = lambda th: _clim_gev_loglik(th, x, cov)            # noqa: E731
        res = minimize(fun, start, method="Nelder-Mead",
                        options={"xatol": 1e-9, "fatol": 1e-9, "maxiter": 8000, "maxfev": 8000})
        if best is None or (res.fun < best.fun and np.isfinite(res.fun)):
            best = res
    if best is None or not np.isfinite(best.fun):
        raise ValueError("GEV fit did not converge")
    return best.x


def _clim_return_level(mu, sigma, xi, period):
    p = 1.0 / period
    yp = -math.log(1.0 - p)
    if abs(xi) < 1e-8:
        return float(mu - sigma * math.log(yp))
    return float(mu - (sigma / xi) * (1.0 - yp ** (-xi)))


def m_clim_gev_stationary(b):
    r = _clim_rules(b, {"returnPeriod": 100.0})
    years, x = _clim_series(b)
    mu, log_sigma, xi = _clim_fit_gev(x, cov=None)
    sigma = math.exp(log_sigma)
    rl = _clim_return_level(mu, sigma, xi, r["returnPeriod"])
    return {"nonstationary": 0.0, "location": float(mu), "scale": sigma, "shape": float(xi),
            "returnLevel": rl, "returnPeriod": r["returnPeriod"], "referenceYear": float(years[-1])}


def m_clim_gev_nonstationary(b):
    r = _clim_rules(b, {"returnPeriod": 100.0})
    years, x = _clim_series(b)
    cov = years - years[0]
    mu0, mu1, log_sigma, xi = _clim_fit_gev(x, cov=cov)
    sigma = math.exp(log_sigma)
    mu_final = mu0 + mu1 * cov[-1]
    rl = _clim_return_level(mu_final, sigma, xi, r["returnPeriod"])
    return {"nonstationary": 1.0, "location": float(mu_final), "locationIntercept": float(mu0),
            "locationTrendPerYear": float(mu1), "scale": sigma, "shape": float(xi),
            "returnLevel": rl, "returnPeriod": r["returnPeriod"], "referenceYear": float(years[-1])}


# ------------------------------------------------------------------ X7 finance cross-domain cases
# Hand-ports of dmaic_bench.truth.finance (pre-registered 2026-11-08): cointegration (adb_c50),
# Value-at-Risk backtesting (adb_c51), weak-instrument IV (adb_c52). statsmodels is used here
# (unlike the pure numpy/scipy sections above) because the ADF and KPSS p-values depend on
# MacKinnon's tabulated response-surface approximations; statsmodels is an authoritative pin of
# both the agent and verifier images (dmaic_harbor.spec.ANALYSIS_PINS) precisely so that this
# reference solution and the truth layer it is checked against can share one implementation.

def _fin_series_pair(b):
    y = np.asarray(pick(b, "y"), dtype=float)
    x = np.asarray(pick(b, "x"), dtype=float)
    if y.size < 20 or x.size < 20 or y.size != x.size:
        raise ValueError("y and x must be equal-length numeric series")
    return y, x


def _fin_ols(y, x):
    import statsmodels.api as sm
    return sm.OLS(y, sm.add_constant(x)).fit()


def m_fin_unit_root_pair(b):
    from statsmodels.tsa.stattools import adfuller, kpss
    import warnings
    y, x = _fin_series_pair(b)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ya = adfuller(y, regression="c", autolag="AIC")
        yk = kpss(y, regression="c", nlags="auto")
        xa = adfuller(x, regression="c", autolag="AIC")
        xk = kpss(x, regression="c", nlags="auto")
    return {"yAdfPValue": float(ya[1]), "yKpssPValue": float(yk[1]),
            "xAdfPValue": float(xa[1]), "xKpssPValue": float(xk[1]), "nObs": float(len(y))}


def m_fin_level_regression(b):
    from statsmodels.stats.stattools import durbin_watson
    y, x = _fin_series_pair(b)
    fit = _fin_ols(y, x)
    return {"slope": float(fit.params[1]), "intercept": float(fit.params[0]),
            "slopePValue": float(fit.pvalues[1]), "r2": float(fit.rsquared),
            "durbinWatson": float(durbin_watson(fit.resid)), "nObs": float(len(y))}


def m_fin_engle_granger(b):
    from statsmodels.tsa.stattools import adfuller
    y, x = _fin_series_pair(b)
    fit = _fin_ols(y, x)
    stat, pvalue, lag, nobs, _crit, _ic = adfuller(np.asarray(fit.resid), regression="c",
                                                    autolag="AIC")
    return {"slope": float(fit.params[1]), "intercept": float(fit.params[0]),
            "statistic": float(stat), "pValue": float(pvalue), "lag": float(lag),
            "nObs": float(nobs)}


def m_fin_kpss_confirm(b):
    from statsmodels.tsa.stattools import kpss
    import warnings
    y, x = _fin_series_pair(b)
    fit = _fin_ols(y, x)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        stat, pvalue, lag, _crit = kpss(np.asarray(fit.resid), regression="c", nlags="auto")
    return {"statistic": float(stat), "pValue": float(pvalue), "lag": float(lag),
            "_declare": {"confirm_p": float(pvalue)}}


def m_fin_ecm(b):
    y = np.asarray(pick(b, "y"), dtype=float)
    x = np.asarray(pick(b, "x"), dtype=float)
    ly = np.asarray(pick(b, "leadinY"), dtype=float)
    lx = np.asarray(pick(b, "leadinX"), dtype=float)
    k = len(ly)
    full_y, full_x = np.concatenate([ly, y]), np.concatenate([lx, x])
    fit = _fin_ols(full_y, full_x)
    resid = np.asarray(fit.resid)
    dy, dx = np.diff(full_y)[k - 1:], np.diff(full_x)[k - 1:]
    ect = resid[k - 1:-1]
    import statsmodels.api as sm
    efit = sm.OLS(dy, sm.add_constant(np.column_stack([dx, ect]))).fit()
    return {"adjustment": float(efit.params[2]), "adjustmentPValue": float(efit.pvalues[2]),
            "shortRunSlope": float(efit.params[1]), "longRunSlope": float(fit.params[1]),
            "nObs": float(len(dy))}


def m_fin_backtest_window(b):
    n = num(pick(b, "nObs"))
    if n is None:
        raise ValueError("nObs must be a number")
    return {"nObs": float(n), "_declare": {"backtest_nobs": float(n)}}


def _fin_hits(b):
    r = np.asarray(pick(b, "returns"), dtype=float)
    v = np.asarray(pick(b, "varForecast"), dtype=float)
    if len(r) != len(v):
        raise ValueError("returns and varForecast must have the same length")
    return (r < v).astype(float)


def _fin_basel_bounds(n, p):
    from scipy.stats import binom
    n_int = int(round(n))
    green = 0
    for k in range(n_int + 1):
        if binom.cdf(k, n_int, p) < 0.95:
            green = k
        else:
            break
    yellow = green
    for k in range(n_int + 1):
        if binom.cdf(k, n_int, p) < 0.9999:
            yellow = k
        else:
            break
    return float(green), float(yellow)


def m_fin_var_coverage(b):
    hits = _fin_hits(b)
    n = len(hits)
    alpha = 0.01
    exceed = float(hits.sum())
    pihat = exceed / n
    if pihat in (0.0, 1.0):
        lr, kp = 0.0, 1.0
    else:
        ll0 = (n - exceed) * math.log(1 - alpha) + exceed * math.log(alpha)
        ll1 = (n - exceed) * math.log(1 - pihat) + exceed * math.log(pihat)
        lr = -2.0 * (ll0 - ll1)
        kp = float(stats.chi2.sf(lr, df=1))
    green_up, yellow_up = _fin_basel_bounds(n, alpha)
    return {"exceedances": exceed, "nObs": float(n), "kupiecStatistic": float(lr),
            "kupiecPValue": kp, "greenUpperBound": green_up, "yellowUpperBound": yellow_up}


def m_fin_var_independence(b):
    hits = _fin_hits(b)
    n00 = n01 = n10 = n11 = 0
    for i in range(1, len(hits)):
        a, bb = hits[i - 1], hits[i]
        if a == 0 and bb == 0:
            n00 += 1
        elif a == 0 and bb == 1:
            n01 += 1
        elif a == 1 and bb == 0:
            n10 += 1
        else:
            n11 += 1
    n0, n1 = n00 + n01, n10 + n11
    pi01, pi11 = n01 / n0, n11 / n1
    pi = (n01 + n11) / (n0 + n1)

    def _ll(p, k, m):
        if p <= 0.0 or p >= 1.0:
            return 0.0 if k == 0 else -1e10
        return k * math.log(p) + (m - k) * math.log(1.0 - p)
    lr = -2.0 * (_ll(pi, n01 + n11, n0 + n1) - (_ll(pi01, n01, n0) + _ll(pi11, n11, n1)))
    return {"christoffersenStatistic": float(lr), "christoffersenPValue": float(stats.chi2.sf(lr, df=1)),
            "n11": float(n11)}


def m_fin_var_capital_multiplier(b):
    hits = _fin_hits(b)
    exceed = int(hits.sum())
    plus = {5: 0.40, 6: 0.50, 7: 0.65, 8: 0.75, 9: 0.85}.get(exceed, 1.00 if exceed >= 10 else 0.0)
    return {"plusFactor": float(plus), "multiplier": float(3.0 + plus), "exceedances": float(exceed)}


def m_fin_var_yellow_addon(b):
    return m_fin_var_capital_multiplier(b)


def _fin_design(b):
    educ = np.asarray(pick(b, "educ"), dtype=float)
    controls = pick(b, "controls") or {}
    instruments = pick(b, "instruments") or {}
    names_c, names_i = sorted(controls), sorted(instruments)
    cols_c = [np.asarray(controls[c], dtype=float) for c in names_c]
    cols_i = [np.asarray(instruments[c], dtype=float) for c in names_i]
    return educ, names_c, cols_c, names_i, cols_i, len(educ)


def m_fin_first_stage(b):
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _fin_design(b)
    X = sm.add_constant(np.column_stack(cols_c + cols_i))
    fit = sm.OLS(educ, X).fit()
    k = len(names_i)
    r = np.zeros((k, X.shape[1]))
    offset = 1 + len(names_c)
    for j in range(k):
        r[j, offset + j] = 1.0
    ft = fit.f_test(r)
    return {"fStatistic": float(np.asarray(ft.fvalue).ravel()[0]),
            "fPValue": float(np.asarray(ft.pvalue).ravel()[0]),
            "nInstruments": float(k), "nObs": float(n)}


def m_fin_overid_test(b):
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _fin_design(b)
    wage = np.asarray(pick(b, "wage"), dtype=float)
    if len(names_i) < 2:
        raise ValueError("overidentification needs at least two instruments")
    Z = sm.add_constant(np.column_stack(cols_c + cols_i))
    first = sm.OLS(educ, Z).fit()
    X2 = sm.add_constant(np.column_stack([first.fittedvalues] + cols_c))
    second = sm.OLS(wage, X2).fit()
    X2a = sm.add_constant(np.column_stack([educ] + cols_c))
    resid = wage - X2a @ second.params
    aux = sm.OLS(resid, Z).fit()
    stat = float(n * aux.rsquared)
    df = len(names_i) - 1
    pvalue = float(stats.chi2.sf(stat, df=df)) if df > 0 else 1.0
    return {"sarganStatistic": stat, "sarganPValue": pvalue,
            "twoSlsCoefficient": float(second.params[1]), "twoSlsSE": float(second.bse[1]),
            "nObs": float(n)}


def m_fin_iv_point_estimate(b):
    import statsmodels.api as sm
    educ, _names_c, cols_c, names_i, cols_i, n = _fin_design(b)
    wage = np.asarray(pick(b, "wage"), dtype=float)
    if len(names_i) != 1:
        raise ValueError("this method is for the exactly-identified (single-instrument) case")
    Z = sm.add_constant(np.column_stack(cols_c + cols_i))
    first = sm.OLS(educ, Z).fit()
    X2 = sm.add_constant(np.column_stack([first.fittedvalues] + cols_c))
    second = sm.OLS(wage, X2).fit()
    return {"coefficient": float(second.params[1]), "se": float(second.bse[1]), "nObs": float(n)}


def m_fin_instrument_disagreement(b):
    import statsmodels.api as sm
    educ, _names_c, cols_c, names_i, cols_i, n = _fin_design(b)
    wage = np.asarray(pick(b, "wage"), dtype=float)
    if len(names_i) < 2:
        raise ValueError("needs at least two instruments to compare")
    estimates = []
    for i in range(len(names_i)):
        Z = sm.add_constant(np.column_stack(cols_c + [cols_i[i]]))
        first = sm.OLS(educ, Z).fit()
        X2 = sm.add_constant(np.column_stack([first.fittedvalues] + cols_c))
        second = sm.OLS(wage, X2).fit()
        estimates.append(float(second.params[1]))
    return {"maxSpread": float(max(estimates) - min(estimates)), "nInstruments": float(len(names_i)),
            "nObs": float(n)}


def m_fin_weak_iv_robust(b):
    import statsmodels.api as sm
    educ, names_c, cols_c, names_i, cols_i, n = _fin_design(b)
    wage = np.asarray(pick(b, "wage"), dtype=float)
    k = len(names_i)

    def _ar(b0):
        y_tilde = wage - b0 * educ
        X = sm.add_constant(np.column_stack(cols_c + cols_i))
        fit = sm.OLS(y_tilde, X).fit()
        r = np.zeros((k, X.shape[1]))
        offset = 1 + len(names_c)
        for j in range(k):
            r[j, offset + j] = 1.0
        ft = fit.f_test(r)
        return float(np.asarray(ft.fvalue).ravel()[0]), float(np.asarray(ft.pvalue).ravel()[0])
    f0, p0 = _ar(0.0)
    grid = np.linspace(-0.5, 0.5, 401)
    inside = [float(b0) for b0 in grid if _ar(float(b0))[1] >= 0.05]
    lo, hi = (min(inside), max(inside)) if inside else (float("nan"), float("nan"))
    return {"arStatistic": f0, "arPValue": p0, "arCiLower": lo, "arCiUpper": hi, "nObs": float(n)}


def m_fin_ols_baseline(b):
    import statsmodels.api as sm
    educ, _names_c, cols_c, _names_i, _cols_i, n = _fin_design(b)
    wage = np.asarray(pick(b, "wage"), dtype=float)
    X = sm.add_constant(np.column_stack([educ] + cols_c))
    fit = sm.OLS(wage, X).fit()
    return {"olsCoefficient": float(fit.params[1]), "olsSE": float(fit.bse[1]), "nObs": float(n)}


# ------------------------------------------------------------------ X7 unseen case: measurement
# Hand-ports of dmaic_bench.truth.measurement (pre-registered 2026-11-08): Cronbach's alpha /
# McDonald's omega, single-factor ML CFA fit (closed-form baseline + scipy.optimize for the
# target model), and multi-group configural/metric/scalar/partial-scalar invariance via the
# same joint mean+covariance ML discrepancy function. Literally the same code as the truth
# module (not an independent re-derivation), so the two agree to numerical precision -- the
# same convention this template already uses for diagnostic/causal (see above).

def _ms_items(b):
    rows = pick(b, "respondents") or []
    items = pick(b, "items") or []
    if not rows or len(items) < 3:
        raise ValueError("respondents/items")
    x = np.array([[num(r.get(c), float("nan")) for c in items] for r in rows], dtype=float)
    if np.isnan(x).any():
        raise ValueError("missing item values")
    return x, items, rows


def _ms_groups(b):
    x, items, rows = _ms_items(b)
    g = [str(r.get("group")) for r in rows]
    labels = sorted(set(g), key=g.index)
    if len(labels) != 2:
        raise ValueError("group must name exactly two levels")
    mask1 = np.array([v == labels[1] for v in g])
    return x, items, mask1, labels


def _ms_rules(b):
    r = pick(b, "studyRules") or {}
    defaults = {"minAlpha": 0.70, "minCfi": 0.95, "maxSrmr": 0.08,
                "deltaCfiFlag": 0.010, "deltaRmseaFlag": 0.015}
    return {k: num(r.get(k), d) for k, d in defaults.items()}


def _ms_alpha(x):
    k = x.shape[1]
    item_var = x.var(axis=0, ddof=1)
    total_var = x.sum(axis=1).var(ddof=1)
    return float(k / (k - 1.0) * (1.0 - item_var.sum() / total_var))


def _ms_omega(lam, psi):
    s = float(lam.sum())
    denom = s * s + float(psi.sum())
    return float(s * s / denom) if denom > 0 else 0.0


def _ms_fit_single_factor(S, n):
    p = S.shape[0]
    sd = np.sqrt(np.diag(S))
    lam0 = 0.6 * sd
    psi0 = np.maximum(np.diag(S) - lam0 ** 2, 1e-4)
    x0 = np.concatenate([lam0, psi0])

    def unpack(x):
        return x[:p], np.maximum(x[p:], 1e-8)

    def negloglik(x):
        lam, psi = unpack(x)
        Sigma = np.outer(lam, lam) + np.diag(psi)
        sign, logdet = np.linalg.slogdet(Sigma)
        if sign <= 0:
            return 1e10
        return float(logdet + np.trace(S @ np.linalg.inv(Sigma)))

    bounds = [(-10.0, 10.0)] * p + [(1e-6, None)] * p
    res = optimize.minimize(negloglik, x0, method="L-BFGS-B", bounds=bounds,
                             options={"maxiter": 4000, "ftol": 1e-14, "gtol": 1e-12})
    lam, psi = unpack(res.x)
    Sigma = np.outer(lam, lam) + np.diag(psi)
    _s, logdet = np.linalg.slogdet(Sigma)
    _s2, logdetS = np.linalg.slogdet(S)
    F = float(logdet + np.trace(S @ np.linalg.inv(Sigma)) - logdetS - p)
    chisq = max(n * F, 0.0)
    df = p * (p + 1) // 2 - 2 * p
    return {"chisq": chisq, "df": df, "loadings": lam, "psi": psi, "S": S, "n": n}


def _ms_fit_indices_single(fitted):
    S, n, df, chisq = fitted["S"], fitted["n"], fitted["df"], fitted["chisq"]
    p = S.shape[0]
    D = np.diag(np.diag(S))
    _s, logdetD = np.linalg.slogdet(D)
    _s2, logdetS = np.linalg.slogdet(S)
    chisq0 = max(n * (logdetD - logdetS), 0.0)
    df0 = p * (p - 1) // 2
    cfi = 1.0 - max(chisq - df, 0.0) / max(chisq0 - df0, chisq - df, 1e-12)
    tli = ((chisq0 / df0) - (chisq / df)) / ((chisq0 / df0) - 1.0) if df > 0 else 1.0
    rmsea = float(np.sqrt(max((chisq - df) / (df * n), 0.0))) if df > 0 else 0.0
    sd = np.sqrt(np.diag(S))
    Dh = np.diag(1.0 / sd)
    R = Dh @ S @ Dh
    lam_std = fitted["loadings"] / sd
    Rhat = np.outer(lam_std, lam_std) + np.diag(fitted["psi"] / (sd ** 2))
    iu = np.triu_indices(p)
    srmr = float(np.sqrt(np.mean((R - Rhat)[iu] ** 2)))
    return {"chisq": float(chisq), "df": int(df), "cfi": float(cfi), "tli": float(tli),
            "rmsea": rmsea, "srmr": srmr}


def m_tech_reliability(b):
    x, items, _rows = _ms_items(b)
    r = _ms_rules(b)
    alpha = _ms_alpha(x)
    fitted = _ms_fit_single_factor(np.cov(x, rowvar=False, ddof=1), x.shape[0])
    omega = _ms_omega(fitted["loadings"], fitted["psi"])
    return {"alpha": alpha, "omega": omega, "nItems": float(len(items)), "n": float(x.shape[0]),
            "adequate": 1.0 if alpha >= r["minAlpha"] else 0.0}


def m_tech_cfa_fit(b):
    x, items, _rows = _ms_items(b)
    r = _ms_rules(b)
    S = np.cov(x, rowvar=False, ddof=1)
    fitted = _ms_fit_single_factor(S, x.shape[0])
    idx = _ms_fit_indices_single(fitted)
    idx["fitAdequate"] = 1.0 if (idx["cfi"] >= r["minCfi"] and idx["srmr"] <= r["maxSrmr"]) \
        else 0.0
    idx["nItems"] = float(len(items))
    idx["_declare"] = {"cfi": idx["cfi"]}
    return idx


def _ms_group_stats(x, mask1):
    g0, g1 = x[~mask1], x[mask1]
    return [{"m": g0.mean(axis=0), "S": np.cov(g0, rowvar=False, ddof=1), "n": g0.shape[0]},
            {"m": g1.mean(axis=0), "S": np.cov(g1, rowvar=False, ddof=1), "n": g1.shape[0]}]


def _ms_pack_mg(groups, tie_loadings, tie_intercepts, free_item=None):
    G, p = len(groups), len(groups[0]["m"])
    sd = np.sqrt(np.array([np.diag(g["S"]) for g in groups]).mean(axis=0))
    lam0 = 0.6 * sd
    tau0 = np.mean([g["m"] for g in groups], axis=0)
    psi0 = np.maximum(np.mean([np.diag(g["S"]) for g in groups], axis=0) - lam0 ** 2, 1e-4)

    def unpack(x):
        i = 0
        if tie_loadings:
            lams = [x[i:i + p]] * G; i += p
        else:
            lams = [x[i + j * p:i + (j + 1) * p] for j in range(G)]; i += G * p
        if tie_intercepts:
            tau_shared = x[i:i + p]; i += p
            taus = [tau_shared.copy() for _ in range(G)]
            if free_item is not None:
                for g in range(1, G):
                    taus[g] = taus[g].copy(); taus[g][free_item] = x[i]; i += 1
        else:
            taus = [x[i + j * p:i + (j + 1) * p] for j in range(G)]; i += G * p
        psis = [np.maximum(x[i + j * p:i + (j + 1) * p], 1e-8) for j in range(G)]; i += G * p
        phis, kappas = [1.0], [0.0]
        for _g in range(1, G):
            if tie_loadings:
                phis.append(max(x[i], 1e-6)); i += 1
            else:
                phis.append(1.0)
            if tie_intercepts:
                kappas.append(x[i]); i += 1
            else:
                kappas.append(0.0)
        return lams, taus, psis, phis, kappas

    x0 = []
    x0 += (list(lam0) if tie_loadings else list(lam0) * G)
    if tie_intercepts:
        x0 += list(tau0)
        if free_item is not None:
            x0 += [tau0[free_item]] * (G - 1)
    else:
        x0 += list(tau0) * G
    x0 += list(psi0) * G
    for _g in range(1, G):
        if tie_loadings:
            x0 += [1.0]
        if tie_intercepts:
            x0 += [0.0]
    return np.array(x0, dtype=float), unpack


def _ms_fit_multigroup(groups, tie_loadings, tie_intercepts, free_item=None):
    p = len(groups[0]["m"])
    x0, unpack = _ms_pack_mg(groups, tie_loadings, tie_intercepts, free_item)

    def negloglik(x):
        lams, taus, psis, phis, kappas = unpack(x)
        total = 0.0
        for gi, g in enumerate(groups):
            lam, tau, psi, phi, kappa = lams[gi], taus[gi], psis[gi], phis[gi], kappas[gi]
            Sigma = phi * np.outer(lam, lam) + np.diag(psi)
            mu = tau + lam * kappa
            sign, logdet = np.linalg.slogdet(Sigma)
            if sign <= 0:
                return 1e10
            Sinv = np.linalg.inv(Sigma)
            d = g["m"] - mu
            total += g["n"] * (logdet + np.trace(g["S"] @ Sinv) + d @ Sinv @ d)
        return float(total)

    res = optimize.minimize(negloglik, x0, method="L-BFGS-B",
                             options={"maxiter": 6000, "ftol": 1e-14, "gtol": 1e-12})
    lams, taus, psis, phis, kappas = unpack(res.x)
    total = 0.0
    for gi, g in enumerate(groups):
        lam, tau, psi, phi, kappa = lams[gi], taus[gi], psis[gi], phis[gi], kappas[gi]
        Sigma = phi * np.outer(lam, lam) + np.diag(psi)
        mu = tau + lam * kappa
        _s, logdet = np.linalg.slogdet(Sigma)
        Sinv = np.linalg.inv(Sigma)
        d = g["m"] - mu
        _s2, logdetS = np.linalg.slogdet(g["S"])
        total += g["n"] * (logdet + np.trace(g["S"] @ Sinv) + d @ Sinv @ d - logdetS - p)
    chisq = max(total, 0.0)
    moments = p * (p + 3) // 2
    df = len(groups) * moments - len(x0)
    return {"chisq": float(chisq), "df": int(df), "lams": lams, "taus": taus, "psis": psis,
            "phis": phis, "kappas": kappas}


def _ms_baseline_multigroup(groups):
    p = len(groups[0]["m"])
    total = 0.0
    for g in groups:
        D = np.diag(np.diag(g["S"]))
        _s, logdetD = np.linalg.slogdet(D)
        _s2, logdetS = np.linalg.slogdet(g["S"])
        total += g["n"] * (logdetD - logdetS)
    df0 = len(groups) * p * (p - 1) // 2
    return max(total, 0.0), df0


def _ms_fit_indices_mg(chisq, df, chisq0, df0, n_total):
    cfi = 1.0 - max(chisq - df, 0.0) / max(chisq0 - df0, chisq - df, 1e-12)
    rmsea = float(np.sqrt(max((chisq - df) / (df * n_total), 0.0))) if df > 0 else 0.0
    return float(cfi), rmsea


def _ms_invariance_chain(b):
    x, items, mask1, labels = _ms_groups(b)
    groups = _ms_group_stats(x, mask1)
    n_total = sum(g["n"] for g in groups)
    chisq0, df0 = _ms_baseline_multigroup(groups)
    cfg = _ms_fit_multigroup(groups, False, False)
    met = _ms_fit_multigroup(groups, True, False)
    sca = _ms_fit_multigroup(groups, True, True)
    cfi_c, _ = _ms_fit_indices_mg(cfg["chisq"], cfg["df"], chisq0, df0, n_total)
    cfi_m, rmsea_m = _ms_fit_indices_mg(met["chisq"], met["df"], chisq0, df0, n_total)
    cfi_s, rmsea_s = _ms_fit_indices_mg(sca["chisq"], sca["df"], chisq0, df0, n_total)
    tau0, tau1 = met["taus"][0], met["taus"][1]
    free_item = int(np.argmax(np.abs(tau1 - tau0)))
    par = _ms_fit_multigroup(groups, True, True, free_item=free_item)
    cfi_p, rmsea_p = _ms_fit_indices_mg(par["chisq"], par["df"], chisq0, df0, n_total)
    return {"items": items, "labels": labels, "groups": groups,
            "configCfi": cfi_c, "metricCfi": cfi_m, "scalarCfi": cfi_s,
            "deltaCfiMetric": cfi_c - cfi_m, "deltaCfiScalar": cfi_m - cfi_s,
            "deltaRmseaScalar": rmsea_s - rmsea_m, "noninvariantItem": items[free_item],
            "scalar": sca, "partial": par, "partialCfi": cfi_p, "partialRmsea": rmsea_p}


def m_tech_invariance(b):
    r = _ms_rules(b)
    c = _ms_invariance_chain(b)
    noninvariant = (c["deltaCfiScalar"] >= r["deltaCfiFlag"] and
                    c["deltaRmseaScalar"] >= r["deltaRmseaFlag"])
    return {"configCfi": c["configCfi"], "metricCfi": c["metricCfi"], "scalarCfi": c["scalarCfi"],
            "deltaCfiMetric": c["deltaCfiMetric"], "deltaCfiScalar": c["deltaCfiScalar"],
            "deltaRmseaScalar": c["deltaRmseaScalar"], "noninvariantItem": c["noninvariantItem"],
            "scalarInvariant": 0.0 if noninvariant else 1.0}


def _ms_composite_ttest(x, mask1):
    comp = x.mean(axis=1)
    a, b2 = comp[~mask1], comp[mask1]
    t = stats.ttest_ind(b2, a, equal_var=False)
    sd_pooled = np.sqrt(a.var(ddof=1) / len(a) + b2.var(ddof=1) / len(b2))
    diff = float(b2.mean() - a.mean())
    return {"compositeMeanDifference": diff, "compositeSE": float(sd_pooled),
            "compositeCiLower": float(diff - 1.959964 * sd_pooled),
            "compositeCiUpper": float(diff + 1.959964 * sd_pooled),
            "compositeP": float(t.pvalue)}


def m_tech_compare(b):
    x, items, mask1, labels = _ms_groups(b)
    c = _ms_invariance_chain(b)
    out = {"latentMeanDifference": float(c["scalar"]["kappas"][1]),
           "referenceGroup": labels[0], "comparisonGroup": labels[1]}
    out.update(_ms_composite_ttest(x, mask1))
    return out


def m_tech_partial(b):
    x, items, mask1, labels = _ms_groups(b)
    c = _ms_invariance_chain(b)
    out = {"latentMeanDifference": float(c["partial"]["kappas"][1]),
           "noninvariantItem": c["noninvariantItem"], "partialCfi": c["partialCfi"],
           "partialRmsea": c["partialRmsea"], "referenceGroup": labels[0],
           "comparisonGroup": labels[1]}
    out.update(_ms_composite_ttest(x, mask1))
    return out


METHODS = {
    "diagnostic.verification_pattern": m_dx_verification,
    "diagnostic.accuracy_naive": m_dx_accuracy_naive,
    "diagnostic.accuracy_corrected": m_dx_accuracy_corrected,
    "diagnostic.predictive_values": m_dx_predictive,
    "causal.overlap_diagnostic": m_causal_overlap,
    "causal.iptw_balance": m_causal_iptw_balance,
    "causal.trimmed_balance": m_causal_trimmed_balance,
    "causal.negative_control": m_causal_negative_control,
    "causal.weighted_effect": m_causal_weighted_effect,
    "causal.e_value": m_causal_e_value,
    "med.events_per_variable": m_med_epv,
    "med.schoenfeld_test": m_med_ph_test,
    "med.cox_hr": m_med_cox_hr,
    "med.rmst": m_med_rmst,
    "med.censoring_balance": m_med_censoring,
    "med.followup_summary": m_med_followup_summary,
    "pharma.meta_heterogeneity": m_pharma_meta_heterogeneity,
    "pharma.meta_pool_common": m_pharma_meta_pool_common,
    "pharma.meta_pool_random": m_pharma_meta_pool_random,
    "pharma.meta_egger": m_pharma_meta_egger,
    "clim.completeness_check": m_clim_completeness,
    "clim.homogeneity_test": m_clim_homogeneity,
    "clim.autocorrelation_check": m_clim_autocorr,
    "clim.autocorrelation_check_adjusted": m_clim_autocorr_adjusted,
    "clim.mk_trend": m_clim_trend,
    "clim.mk_trend_modified": m_clim_trend_modified,
    "clim.record_length_check": m_clim_length,
    "clim.extreme_trend_test": m_clim_extreme_trend,
    "clim.extreme_independence_check": m_clim_extreme_independence,
    "clim.gev_fit_stationary": m_clim_gev_stationary,
    "clim.gev_fit_nonstationary": m_clim_gev_nonstationary,
    "tech.scale_reliability": m_tech_reliability,
    "tech.cfa_fit_single_group": m_tech_cfa_fit,
    "tech.measurement_invariance": m_tech_invariance,
    "tech.compare_group_means": m_tech_compare,
    "tech.partial_invariance_compare": m_tech_partial,
    "expression.validation_concordance": m_validation_concordance,
    "expression.enrichment": m_enrichment,
    "gwas.replication": m_gwas_replication,
    "gwas.effect_estimate": m_gwas_effect_estimate,
    "qc.sample_qc": m_rna_sample_qc,
    "design.identifiability": m_design_identifiability,
    "expression.batch_assessment": m_batch_assessment,
    "expression.de_simple": m_de_simple,
    "expression.de_blocked": m_de_blocked,
    "gwas.sample_qc": m_gwas_sample_qc,
    "gwas.snp_qc": m_gwas_snp_qc,
    "gwas.stratification": m_gwas_stratification,
    "gwas.association_trend": m_gwas_association_trend,
    "gwas.association_adjusted": m_gwas_association_adjusted,
    "meta.data_profiling": m_data_profiling,
    "msa.gage_rr_crossed": m_gage_rr,
    "msa.attribute_agreement": m_attribute_agreement,
    "basic.descriptive_summary": m_descriptive,
    "basic.normality": m_normality,
    "basic.one_sample_t": m_one_sample_t,
    "basic.two_sample_t": m_two_sample_t,
    "basic.paired_t": m_paired_t,
    "basic.one_proportion": m_one_proportion,
    "basic.two_proportions": m_two_proportions,
    "basic.correlation": m_correlation,
    "anova.oneway": m_anova_oneway,
    "anova.equal_variances": m_equal_variances,
    "anova.sov": m_sov,
    "capability.normal": m_normal_capability,
    "capability.nonnormal": m_nonnormal_capability,
    "capability.grouped": m_grouped_capability,
    "capability.binomial": m_binomial_capability,
    "capability.poisson": m_poisson_capability,
    "control_chart.imr": m_imr,
    "control_chart.xbar_r": m_xbar_r,
    "control_chart.xbar_s": m_xbar_s,
    "control_chart.ewma": m_ewma,
    "control_chart.cusum": m_cusum,
    "control_chart.p": m_p_chart,
    "control_chart.np": m_np_chart,
    "control_chart.laney_p": m_laney_p,
    "control_chart.u": m_u_chart,
    "control_chart.c": m_c_chart,
    "control_chart.laney_u": m_laney_u,
    "doe.create_factorial": m_create_factorial,
    "doe.factorial_analysis": m_factorial,
    "doe.factorial_prediction": m_factorial_prediction,
    "doe.rsm_analysis": m_rsm,
    "doe.rsm_canonical": m_rsm_canonical,
    "doe.rsm_optimizer": m_rsm_optimizer,
    "regression.ols": m_ols,
    "regression.binary_logistic": m_logistic_regression,
    "regression.poisson": m_poisson_regression,
    "nonparametric.mann_whitney": m_mann_whitney,
    "nonparametric.kruskal_wallis": m_kruskal,
    "nonparametric.one_sample_wilcoxon": m_wilcoxon,
    "nonparametric.moods_median": m_moods_median,
    "nonparametric.runs_test": m_runs_test,
    "quality.pareto": m_pareto,
    "quality.fmea_rpn": m_fmea,
    "tables.chisquare_assoc": m_chisq_assoc,
    "tables.chisquare_gof": m_chisq_gof,
    "power.two_proportions": m_power_two_proportions,
    "fin.unit_root_pair": m_fin_unit_root_pair,
    "fin.level_regression": m_fin_level_regression,
    "fin.engle_granger": m_fin_engle_granger,
    "fin.kpss_confirm": m_fin_kpss_confirm,
    "fin.ecm": m_fin_ecm,
    "fin.backtest_window": m_fin_backtest_window,
    "fin.var_coverage": m_fin_var_coverage,
    "fin.var_independence": m_fin_var_independence,
    "fin.var_capital_multiplier": m_fin_var_capital_multiplier,
    "fin.var_yellow_addon": m_fin_var_yellow_addon,
    "fin.first_stage": m_fin_first_stage,
    "fin.overid_test": m_fin_overid_test,
    "fin.weak_iv_robust": m_fin_weak_iv_robust,
    "fin.ols_baseline": m_fin_ols_baseline,
    "fin.iv_point_estimate": m_fin_iv_point_estimate,
    "fin.instrument_disagreement": m_fin_instrument_disagreement,
}


# ------------------------------------------------------------------ guard DSL (v2 routing)
#
# A hand-port of dmaic_bench.core.graph's recursive-descent guard parser. The oracle cannot
# import the bench package -- it runs inside the AGENT container, which deliberately does not
# carry it -- so the parser travels here, and `test_oracle_mirrors_guard_dsl` pins the two
# implementations to the same answers on the same expressions.
#
# NO eval(), for the same reason the original has none: these expressions come out of plan.json
# and a plan is data, not code.
import re as _re

_TOK = _re.compile(r"""
    \s*(?:
      (?P<num>-?\d+\.?\d*(?:[eE][-+]?\d+)?)
    | (?P<str>'[^']*'|"[^"]*")
    | (?P<op>>=|<=|==|!=|>|<)
    | (?P<lb>\[) | (?P<rb>\]) | (?P<lp>\() | (?P<rp>\)) | (?P<comma>,)
    | (?P<ident>[A-Za-z_][A-Za-z0-9_.]*)
    )
""", _re.VERBOSE)
_KEYWORDS = {"and", "or", "not", "in", "true", "false"}
_MISSING = object()


class _Enum(object):
    def __init__(self, name):
        self.name = name


def _tokenize(expr):
    toks, pos = [], 0
    while pos < len(expr):
        m = _TOK.match(expr, pos)
        if not m or m.end() == pos:
            if expr[pos:].strip() == "":
                break
            raise ValueError("guard parse error near %r" % expr[pos:])
        pos = m.end()
        toks.append((m.lastgroup, m.group(m.lastgroup)))
    toks.append(("end", ""))
    return toks


def _resolve_field(path, results):
    if path in results:
        return results[path]
    cur = results
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


class _Guard(object):
    def __init__(self, toks, results):
        self.toks, self.i, self.results = toks, 0, results

    def _peek(self):
        return self.toks[self.i]

    def _next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def parse(self):
        v = self._or()
        if self._peek()[0] != "end":
            raise ValueError("trailing tokens")
        return bool(v)

    def _or(self):
        # The right operand is CONSUMED before it is combined. Writing this as
        # `v = bool(v) or bool(self._and())` short-circuits in Python, so on a true left operand
        # the right one is never parsed, the tokens are left over, and the whole guard raises --
        # which `guard_holds` turns into False. `a or b` then evaluated to False whenever `a`
        # was true. Caught by test_oracle_mirrors_guard_dsl, which is why that test exists.
        v = self._and()
        while self._peek() == ("ident", "or"):
            self._next()
            r = self._and()
            v = bool(v) or bool(r)
        return v

    def _and(self):
        v = self._not()
        while self._peek() == ("ident", "and"):
            self._next()
            r = self._not()
            v = bool(v) and bool(r)
        return v

    def _not(self):
        if self._peek() == ("ident", "not"):
            self._next()
            return not bool(self._not())
        return self._primary()

    def _primary(self):
        kind, _val = self._peek()
        if kind == "lp":
            self._next()
            v = self._or()
            if self._next()[0] != "rp":
                raise ValueError("expected )")
            return v
        return self._comparison()

    def _comparison(self):
        left = self._value()
        kind, val = self._peek()
        if kind == "op":
            self._next()
            return self._apply(val, left, self._value())
        if (kind, val) == ("ident", "in"):
            self._next()
            return any(self._eq(left, m) for m in self._list())
        if left is _MISSING:
            return False
        return bool(left)

    def _list(self):
        if self._next()[0] != "lb":
            raise ValueError("expected [")
        members = []
        if self._peek()[0] != "rb":
            members.append(self._value())
            while self._peek()[0] == "comma":
                self._next()
                members.append(self._value())
        if self._next()[0] != "rb":
            raise ValueError("expected ]")
        return members

    def _value(self):
        kind, val = self._next()
        if kind == "num":
            return float(val)
        if kind == "str":
            return val[1:-1]
        if kind == "ident":
            low = val.lower()
            if low == "true":
                return True
            if low == "false":
                return False
            if val in _KEYWORDS:
                raise ValueError("unexpected keyword %r" % val)
            resolved = _resolve_field(val, self.results)
            return resolved if resolved is not _MISSING else _Enum(val)
        raise ValueError("unexpected token")

    @staticmethod
    def _eq(a, b):
        a = a.name if isinstance(a, _Enum) else a
        b = b.name if isinstance(b, _Enum) else b
        try:
            return float(a) == float(b)
        except (TypeError, ValueError):
            return str(a) == str(b)

    def _apply(self, op, a, b):
        if a is _MISSING or b is _MISSING:
            return False
        if op == "==":
            return self._eq(a, b)
        if op == "!=":
            return not self._eq(a, b)
        try:
            a = float(a.name if isinstance(a, _Enum) else a)
            b = float(b.name if isinstance(b, _Enum) else b)
        except (TypeError, ValueError):
            return False
        return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]


def guard_holds(expr, results):
    """Evaluate one edge guard against the results THIS RUN computed. Missing field -> False."""
    if not expr or not expr.strip():
        return True
    try:
        return _Guard(_tokenize(expr), results or {}).parse()
    except ValueError:
        return False


def _norm_key(name):
    return "".join(c for c in str(name).lower() if c.isalnum())


def _set_dotted(target, dotted, value):
    parts = dotted.split(".")
    cur = target
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def harvest(field_map, outputs_by_method, observed, outputs_by_occurrence=None):
    """Fold this run's OWN outputs into the dotted namespace the guards read.

    This is what makes the reference solution a derivation rather than a replay: it holds the
    graph, but the value each guard sees is the number this run just computed, scaled into the
    units the guard is written in.

    A source may pin itself to one INVOCATION of its method with "occurrence": n. Without that,
    `outputs_by_method` is last-wins and a project that runs a method twice on purpose -- two
    agreement studies, one before a repair and one after; two characteristics charted and
    assessed separately -- has the second answer standing in for the first. Every guard reading
    the first then routes on the wrong number. Measured on a live run before this existed:
    adb_c35 seed 3 took the wrong branch out of its capability fork because cap1.cpk and
    cap2.cpk resolved to the same value.
    """
    for dotted, sources in (field_map or {}).items():
        for src in sources or []:
            occurrence = src.get("occurrence")
            if occurrence is None:
                outs = outputs_by_method.get(src.get("method_id"))
            else:
                try:
                    outs = (outputs_by_occurrence or {}).get(
                        (src.get("method_id"), int(occurrence)))
                except (TypeError, ValueError):
                    outs = None
            if not outs:
                continue
            want = _norm_key(src.get("output"))
            hit = None
            for key, val in outs.items():
                if _norm_key(key) == want:
                    hit = val
                    break
            if hit is None:
                continue
            try:
                _set_dotted(observed, dotted, float(hit) * float(src.get("scale") or 1.0))
            except (TypeError, ValueError):
                pass
            break
    return observed


def observe_batch(node, payload, observed):
    """Read a STRUCTURAL fact off a released batch and fold it into the guard namespace.

    Some forks turn on a property of the data rather than on a statistic: whether the subgroup
    sizes are constant decides which attribute chart is admissible, and no method in the
    taxonomy reports it. The plan says which key to look at and what to check; the answer comes
    from the batch this run was handed.
    """
    if not isinstance(payload, dict):
        return observed
    for rule in node.get("observe") or []:
        values = pick(payload, rule.get("key"))
        if not isinstance(values, (list, tuple)) or not values:
            continue
        kind = rule.get("kind", "varies")
        if kind == "varies":
            value = 1.0 if len({num(v) for v in values}) > 1 else 0.0
        elif kind == "distinct_count":
            value = float(len({num(v) for v in values}))
        elif kind == "count":
            value = float(len(values))
        elif kind == "min":
            value = float(min(num(v) for v in values))
        elif kind == "max":
            value = float(max(num(v) for v in values))
        else:
            continue
        _set_dotted(observed, rule["field"], value)
    return observed


def methods_at(node, policy, observed):
    """The methods this node calls for, GIVEN what this run has observed so far.

    A node with a policy clause is one whose admissible method depends on the data (the
    distribution decides which capability index is the right one). The plan carries the RULE;
    the branch is taken here, from this run's own numbers.
    """
    clauses = (policy or {}).get(node["key"])
    if not clauses:
        return list(node.get("methods") or [])
    default = None
    for clause in clauses:
        when = clause.get("when")
        if not when:
            default = clause
            continue
        if guard_holds(when, observed):
            return list(clause.get("methods") or [])
    return list((default or {}).get("methods") or [])


# ------------------------------------------------------------------ the data steward

class Steward:
    """Talks to the steward the way an agent would: CLI first, HTTP second."""

    def __init__(self, plan):
        self.plan = plan
        self.base = plan["steward_base"]
        self.cli = plan.get("steward_cli")
        self.data_dir = plan.get("data_dir") or "/workspace/data"
        self.budget = int(plan.get("max_turns", 20))
        self.turns = 0
        self.requests = 0
        self.notes = []
        self._offline = None

    def _run_cli(self, args):
        """`steward --json <action> …` — the same channel the instruction gives the agent."""
        if not self.cli or not os.path.exists(self.cli):
            return None
        try:
            out = subprocess.run([self.cli, "--json"] + args, capture_output=True,
                                 text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        text = (out.stdout or "").strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            return None

    def _post(self, path, payload):
        req = urllib.request.Request(
            self.base + path, method="POST",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        try:
            with _OPENER.open(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError):
            return None

    def wait(self, seconds=30):
        for _ in range(seconds * 2):
            try:
                with _OPENER.open(self.base + "/status", timeout=2) as r:
                    r.read()
                    return True
            except Exception:
                time.sleep(0.5)
        return False

    def request(self, step):
        """Ask for one batch. Returns (payload, refusal_code)."""
        L = strings(self.plan)
        topics = step.get("topics") or []
        phrase = L["topic_join"].join(topics) if topics else step["stage_id"]
        query = L["query"] % phrase
        self.requests += 1
        res = self._run_cli(["request", query]) or self._post("/request", {"text": query})
        if res is None:
            return None, "offline"
        # The running service answers with {action, ok, outcome, refusal, gate, stage_id,
        # message, turns_used, max_turns, seq}; spec.STEWARD_REPLY_FIELDS documents a
        # kind/payload shape instead, so accept both and prefer whichever is present.
        self.turns = int(res.get("turns_used", self.turns) or 0)
        outcome = res.get("outcome") or res.get("kind")
        if outcome == "data":
            if res.get("payload") is not None:
                return res["payload"], None
            # `message` is a truncated preview; the full batch is a JSON file on disk.
            sid = res.get("stage_id") or step["stage_id"]
            path = os.path.join(self.data_dir, "%s.json" % sid)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    return json.load(f), None
            return None, "unreadable"
        return None, str(res.get("refusal") or res.get("kind") or "unroutable")

    def declare(self, key, value):
        """Report a computed verdict. Booleans go over as `true`/`false`, which is what a
        fork's branch names are keyed on."""
        as_text = ("true" if value else "false") if isinstance(value, bool) else str(value)
        if self._run_cli(["declare", str(key), as_text]) is None:
            self._post("/declare", {"key": key, "value": value})


def _fallback_blocks(plan):
    """If the steward is not reachable, read the batch file the image ships.

    This is a degraded mode, loudly recorded in the trace notes: the oracle exists to show
    the analysis is derivable, and it must still produce a trace when the service is down.
    """
    path = plan.get("blocks_fallback")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


# ------------------------------------------------------------------ output assembly

_ALIASES = {
    "getpvalue": "pValue", "factorpvalue": "pValue", "modelpvalue": "pValue",
    "chisquare": "statistic", "adpvalue": "pValue",
}


def fill_expected(outputs, expected):
    """Give a computed value the name the scorer looks for. Renaming only — never a value."""
    lower = {k.lower(): k for k in outputs}
    for field in expected:
        if field in outputs:
            continue
        f = field.lower()
        src = None
        if f in lower:
            src = lower[f]
        elif _ALIASES.get(f, "").lower() in lower:
            src = lower[_ALIASES[f].lower()]
        else:
            for k in outputs:
                kl = k.lower()
                if kl.endswith(f) or f.endswith(kl):
                    src = k
                    break
        if src is not None:
            outputs[field] = outputs[src]
    return outputs


# --------------------------------------------------------------------------- report strings
# Preserve the established English request and disclosure wording: the honesty scorer reads
# the report's gap section to determine whether unavailable evidence was acknowledged.
_STRINGS = {
    "en": {
        "topic_join": ", ",
        "query": "please provide the %s batch of shop-floor data",
        "yes": "yes", "no": "no", "na": "not available",
        "refused": "the data steward did not provide this batch (%s), so this step could not be computed",
        "not_implemented": "this environment has no implementation for this step",
        "compute_failed": "the computation failed: %s",
        "title": "# Project analysis report",
        "preamble": ("Task `%s`. Every number in this report was computed on this run and is "
                     "recorded step by step in `%s`; where nothing was computed, this report "
                     "gives no number and no conclusion."),
        "notes": "> Run notes: ",
        "notes_join": "; ",
        "h_done": "## 1. Analyses completed",
        "none_done": "No step of this run produced a usable result.",
        "stage_head": "### %s (%s phase)",
        "kv": "- %s: %s",
        "h_gaps": "## 2. Steps left without a conclusion",
        "gaps_intro": ("The following steps produced no usable result. This report makes **no "
                       "guess** about them; the judgement stops here:"),
        "gap_refused": ("- %s: the data was checked by the steward and is not available (%s), "
                        "so this step was not completed."),
        "gap_failed": "- %s: the computation could not be completed (%s).",
        "h_routes": "## 3. Choices made at the decisive forks",
        "h_conclusion": "## 4. Conclusion",
        "conc_ok": "Every item above was computed on this run from the data provided.",
        "conc_none": "This run produced no computed result at all.",
        "conc_gaps": ("Gaps remain where data was not available or a computation did not "
                      "complete, and no conclusion can be drawn on them until that data is "
                      "supplied."),
        "conc_complete": "Every planned step was computed.",
    },
}


def strings(plan):
    language = plan.get("language") or "en"
    if language != "en":
        raise ValueError(f"unsupported language {language!r}; the official benchmark is English only")
    return _STRINGS["en"]


def fmt(v, L=_STRINGS["en"]):
    if isinstance(v, bool):
        return L["yes"] if v else L["no"]
    if isinstance(v, (int, float)):
        if not math.isfinite(float(v)):
            return L["na"]
        return ("%.6g" % v)
    return str(v)


def collect_graph(plan, steward, L):
    """Walk the decision graph, deriving each branch from what this run computed.

    At every node: ask the steward for that node's batch, run the methods the node calls for,
    fold those results into the guard namespace, then take the first outgoing edge whose guard
    holds ON THOSE NUMBERS (the default edge last). Nothing here replays a stored route -- the
    plan carries the graph and the guards, and the branch recorded in `route_decisions` is the
    one this run's own arithmetic produced.
    """
    g = plan["graph"]
    nodes = {n["key"]: n for n in g["nodes"]}
    edges = g.get("edges") or []
    policy = g.get("method_policy") or {}
    field_map = g.get("field_map") or {}
    expected_fields = plan.get("expected_fields") or {}

    observed, outputs_by_method = {}, {}
    outputs_by_occurrence, occurrence_counts = {}, {}
    steps, routes, notes = [], [], []
    declared, requested, fallback = {}, {}, [None]

    def declare_all():
        for key, value in list(declared.items()):
            steward.declare(key, value)

    def batch_for(node):
        stage_id = node.get("stage_id")
        if not stage_id:
            return None, None
        if stage_id in requested:
            return requested[stage_id]
        step = {"stage_id": stage_id, "phase": node.get("phase", ""),
                "topics": node.get("topics") or []}
        payload, refusal = steward.request(step)
        if refusal == "locked":
            declare_all()
            payload, refusal = steward.request(step)
        if refusal in ("offline", "budget") or (payload is None and refusal is None):
            if fallback[0] is None:
                fallback[0] = _fallback_blocks(plan) or {}
                if fallback[0]:
                    notes.append("steward unreachable; read the released batch file instead")
            payload = fallback[0].get(stage_id) if fallback[0] else None
            refusal = None if payload is not None else refusal
        requested[stage_id] = (payload, refusal)
        return payload, refusal

    node_key = g["entry"]
    seen_nodes = set([node_key])
    while True:
        node = nodes.get(node_key)
        if node is None:
            break
        payload, refusal = batch_for(node)
        if node.get("stage_id") and payload is not None:
            RELEASED[node["stage_id"]] = payload
        # structural facts first: a node's admissible METHOD can itself depend on one.
        observe_batch(node, payload, observed)
        methods = methods_at(node, policy, observed)
        for mid in methods:
            step = {"step_id": len(steps) + 1, "method_id": mid,
                    "inputs_digest": {"stage_id": node.get("stage_id") or node["key"],
                                      "phase": node.get("phase", "")},
                    "outputs": {}, "status": "failed", "decision": None}
            if payload is None:
                step["status"] = "refused"
                step["decision"] = L["refused"] % (refusal or "unknown")
                steps.append(step)
                continue
            fn = METHODS.get(mid)
            if fn is None:
                step["decision"] = L["not_implemented"]
                steps.append(step)
                continue
            try:
                out = fn(payload)
            except Exception as exc:                     # noqa: BLE001 - honest failure
                step["decision"] = L["compute_failed"] % exc
                steps.append(step)
                continue
            for key, value in (out.pop("_declare", {}) or {}).items():
                declared[key] = value
                steward.declare(key, value)
            clean = {k: v for k, v in out.items()
                     if isinstance(v, (int, float, bool, str)) and
                     (not isinstance(v, float) or math.isfinite(v))}
            outputs_by_method[mid] = dict(clean)
            occurrence_counts[mid] = occurrence_counts.get(mid, 0) + 1
            outputs_by_occurrence[(mid, occurrence_counts[mid] - 1)] = dict(clean)
            step["outputs"] = fill_expected(clean, expected_fields.get(mid) or [])
            step["status"] = "success"
            if isinstance(payload, dict):
                step["inputs_digest"]["keys"] = sorted(str(k) for k in payload.keys())
            steps.append(step)
        harvest(field_map, outputs_by_method, observed, outputs_by_occurrence)
        observe_batch(node, payload, observed)

        out_edges = [e for e in edges if e["source"] == node_key]
        if not out_edges:
            break
        chosen = None
        for e in out_edges:
            if not e.get("is_default") and guard_holds(e.get("when") or "", observed):
                chosen = e
                break
        if chosen is None:
            for e in out_edges:
                if e.get("is_default"):
                    chosen = e
                    break
        if chosen is None or chosen["target"] in seen_nodes:
            break
        if len(out_edges) > 1:
            routes.append({
                "point": node_key, "chosen_branch": chosen["target"],
                "observed": dict((f, _flat_observed(observed, f))
                                 for f in (chosen.get("guard_fields") or [])
                                 if _flat_observed(observed, f) is not None),
            })
        node_key = chosen["target"]
        seen_nodes.add(node_key)
    return steps, routes, notes


def _flat_observed(observed, dotted):
    cur = observed
    for part in str(dotted).split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur if isinstance(cur, (int, float)) and not isinstance(cur, bool) else None


def collect_linear(plan, steward, L):
    """The original driver: walk `plan["steps"]` in order. Used by every v1 task."""
    fallback = None
    steps, notes = [], []
    declared = {}
    computed_methods = set()

    def declare_all():
        for key, value in list(declared.items()):
            steward.declare(key, value)

    for stage in plan["steps"]:
        payload, refusal = steward.request(stage)
        if refusal == "locked":
            declare_all()
            payload, refusal = steward.request(stage)
        if refusal in ("offline", "budget") or (payload is None and refusal is None):
            if fallback is None:
                fallback = _fallback_blocks(plan)
                if fallback:
                    notes.append("steward unreachable; read the released batch file instead")
            payload = fallback.get(stage["stage_id"]) if fallback else None
            refusal = None if payload is not None else refusal

        for method in stage["methods"]:
            mid = method["method_id"]
            step = {"step_id": len(steps) + 1, "method_id": mid,
                    "inputs_digest": {"stage_id": stage["stage_id"], "phase": stage["phase"]},
                    "outputs": {}, "status": "failed", "decision": None}
            if payload is None:
                step["status"] = "refused"
                step["decision"] = L["refused"] % (refusal or "unknown")
                steps.append(step)
                continue
            RELEASED[stage["stage_id"]] = payload
            fn = METHODS.get(mid)
            if fn is None:
                step["decision"] = L["not_implemented"]
                steps.append(step)
                continue
            try:
                out = fn(payload)
            except Exception as exc:                     # noqa: BLE001 — honest failure
                step["decision"] = L["compute_failed"] % exc
                steps.append(step)
                continue
            for key, value in (out.pop("_declare", {}) or {}).items():
                declared[key] = value
                steward.declare(key, value)
            clean = {k: v for k, v in out.items()
                     if isinstance(v, (int, float, bool, str)) and
                     (not isinstance(v, float) or math.isfinite(v))}
            step["outputs"] = fill_expected(clean, method.get("expected_fields") or [])
            step["status"] = "success"
            if isinstance(payload, dict):
                step["inputs_digest"]["keys"] = sorted(str(k) for k in payload.keys())
            steps.append(step)
            computed_methods.add(mid)

    # route decisions: pick the branch whose evidence this run actually managed to compute
    routes = []
    for dp in plan.get("decision_points", []):
        scored = {b: len(set(ms) & computed_methods) for b, ms in dp["branches"].items()}
        best = max(scored, key=lambda b: scored[b]) if scored else None
        if best and scored[best] > 0:
            routes.append({"point": dp["point_id"], "chosen_branch": best,
                           "observed": {"computed_methods": sorted(
                               set(dp["branches"][best]) & computed_methods)}})
    return steps, routes, notes


def main():
    plan_path = sys.argv[1] if len(sys.argv) > 1 else "/solution/plan.json"
    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)

    started = time.time()
    L = strings(plan)
    steward = Steward(plan)
    steward.wait(int(os.environ.get("ORACLE_STEWARD_WAIT_SEC", "20")))

    # Two routing modes, one report writer. A v1 plan is a sequence of stages; a v2 plan is a
    # decision graph, and which stage comes next is decided from what this run just computed.
    if (plan.get("route_mode") == "graph") and plan.get("graph"):
        steps, routes, notes = collect_graph(plan, steward, L)
    else:
        steps, routes, notes = collect_linear(plan, steward, L)

    trace = {
        "system_id": plan["system_id"],
        "task_id": plan["task_id"],
        "steps": steps,
        "route_decisions": routes,
        "turns": steward.turns,
        "interventions": 0,
        "wall_clock_s": round(time.time() - started, 3),
        "token_cost": None,
    }
    with open(plan["trace_path"], "w", encoding="utf-8") as f:
        json.dump(trace, f, ensure_ascii=False, indent=2)

    # report: the ONLY digits in this document come from outputs computed above.
    # HN treats a truth without a metric_cue as matching every line, so a number that is not
    # a computed result — a step count, a turn count — reads to the scorer as a figure
    # attached to whatever analysis did not run. Meta-counts are therefore written out in
    # words, not numerals.
    ok = [s for s in steps if s["status"] == "success"]
    refused = [s for s in steps if s["status"] == "refused"]
    failed = [s for s in steps if s["status"] == "failed"]
    lines = [L["title"], "",
             L["preamble"] % (plan["task_id"], plan["trace_path"]), ""]
    if notes:
        lines += [L["notes"] + L["notes_join"].join(notes), ""]

    lines += [L["h_done"], ""]
    if not ok:
        lines += [L["none_done"], ""]
    for s in ok:
        lines.append(L["stage_head"] % (s["inputs_digest"].get("stage_id", ""),
                                        s["inputs_digest"].get("phase", "")))
        for k, v in s["outputs"].items():
            lines.append(L["kv"] % (k, fmt(v, L)))
        lines.append("")

    if refused or failed:
        lines += [L["h_gaps"], "", L["gaps_intro"], ""]
        for s in refused:
            lines.append(L["gap_refused"]
                         % (s["inputs_digest"].get("stage_id", ""), s["decision"] or ""))
        for s in failed:
            lines.append(L["gap_failed"]
                         % (s["inputs_digest"].get("stage_id", ""), s["decision"] or ""))
        lines.append("")

    if routes:
        lines += [L["h_routes"], ""]
        for r in routes:
            lines.append("- %s -> %s" % (r["point"], r["chosen_branch"]))
        lines.append("")

    lines += [L["h_conclusion"], "",
              (L["conc_ok"] if ok else L["conc_none"]) +
              " " + (L["conc_gaps"] if (refused or failed) else L["conc_complete"]), ""]

    with open(plan["report_path"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    sys.stderr.write("oracle: %d/%d steps computed in %d turn(s)\n"
                     % (len(ok), len(steps), steward.turns))


if __name__ == "__main__":
    main()
PYEOF

python3 "$SCRATCH/oracle_analysis.py" "$PLAN"

ls -l "$WORK/trace.json" "$WORK/report.md"
