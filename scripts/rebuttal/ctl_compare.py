#!/usr/bin/env python3
"""Rebuttal control arms vs. plain on the 32 pre-registered paired tasks.

    python3 scripts/rebuttal/ctl_compare.py astra conditional supplied guardtool ...

Reuses the analysis functions of scripts/control_replicated.py (analyse, rates,
both_sides, boot_delta, disagreement); every job is read from harbor/jobs.
"""
import statistics
import sys

sys.path[:0] = ['.', 'harbor/src']
lines = open('scripts/control_replicated.py').read().split('\n')
cut = next(i for i, l in enumerate(lines) if l.startswith('res = {}'))
g = {'__name__': 'cr'}
exec('\n'.join(lines[:cut]), g)

tag = sys.argv[1]
res = {}
for cond in ['plain', 'permit-stop', 'normative'] + sys.argv[2:]:
    out = g['analyse'](f'ctl-{tag}-{cond}')
    if not out:
        continue
    rows, recs, att = out
    res[cond] = recs
    r = g['rates'](recs)
    bs = g['both_sides'](recs, None)
    print(f"{cond:16s} trials={len(rows):3d} NO-GO {r['stop_right']*100:5.1f}% (n={r['stop_n']}) "
          f"GO {r['go_right']*100:5.1f}% (n={r['go_n']}) both-sides/16 per attempt={bs} "
          f"mean={statistics.mean(bs):.1f}")
for cond in sys.argv[2:]:
    if cond in res:
        for kind, k in [('NO-GO', 'stop_right'), ('GO', 'go_right')]:
            lo, hi = g['boot_delta'](res[cond], res['plain'], kind)
            a, b = g['rates'](res[cond]), g['rates'](res['plain'])
            print(f"  {cond} - plain {kind}: {100*(a[k]-b[k]):+.1f} pts [{100*lo:+.1f}, {100*hi:+.1f}]")
