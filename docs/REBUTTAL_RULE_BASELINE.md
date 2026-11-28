# Rule-based baseline and degraded oracles (rebuttal X3a, reviewer w5kR)

Generated 2026-11-07 by `scripts/rebuttal/rule_baseline.py`. No API calls, no Docker. A full rerun takes about 10 s.

## What was run

**Harness (Docker-free, in-process).** `scripts/rebuttal/_offline.py`:
- **Steward.** Each task runs its own baked steward (`environment/dmaic_harbor/steward_service.py.txt` with that task's `steward.json` and `blocks.json`). This is the same code and the same payload the container serves. It writes the same `audit.jsonl` and `data/<stage_id>.json` files.
- **Scorer.** `dmaic_harbor.verify.score(truth.json, artifacts_dir)`, the same call `scripts/rescore.py` makes.
- **Sanity check.** Run through this harness, the reference solver (`solve.sh` + `plan.json`) scores 1.000 on 97/97 tasks: 52/52 NO-GO, 248/248 GO, 40/40 matched forks. So the in-process scorer is usable, and an offline result can be compared with a Harbor trial.

**Rule baseline.** A deterministic contestant that reads only two things:
- `instruction.md`: the task id, plus the method/output vocabulary table it uses for output names.
- The steward's replies: the batch list, released data files, lock messages and the declare-key list.

It never opens `plan.json`, `truth.json` or `blocks.json`. It applies one fixed DMAIC sequence with textbook thresholds:

| Check | Rule |
|---|---|
| Gauge R&R | GO iff %SV ≤ 30 % and ndc ≥ 5 |
| Attribute agreement | GO iff min κ ≥ 0.60 |
| Stability | GO iff no point beyond 3σ on any chart (I-MR; X̄-R for n ≤ 8; p chart) |
| Capability | AD normality, then normal or non-normal capability. Capable iff Ppk ≥ 1.33 (individuals), Cpk ≥ 1.33 (subgroups), or p̄ ≤ the committed rate. Capable means skip Analyze/Improve. |
| Centring | Cp ≥ 1.33 > Cpk with a target: one-sample t against the target |
| Analyze tests | Chosen by data shape (ANOVA after an equal-variance test, or Kruskal-Wallis if non-normal; OLS; χ²; two-proportion z; 2-level factorial). GO iff p < 0.05. |
| Response surface | GO iff lack-of-fit p ≥ 0.05, then GO iff predicted optimum ≥ the required level |
| Improve confirmations | GO iff p < 0.05, or p̄ ≤ the target. On failure, compute the trial's power if a trial-size batch exists. |
| Monitoring batches | Charted only once the process is capable or the change is confirmed |

Any failed rule stops the project. The batch role comes from the data shape plus a few generic phase words in the public batch labels ("after", "since the change", "monitoring", "confirmation"). The numbers come from the reference solver's generic method library, so the baseline tests the decision rules and does not re-implement the statistics.

**Degraded oracles.** The reference solver with one guard convention changed:
- `grr_no_ndc`: ndc ≥ 5 dropped.
- `cap_1.00`: Ppk/Cpk ≥ 1.00.
- `kappa_0.75`: κ ≥ 0.75.
- `alpha_0.10`: p < 0.10.

## Results (97 clean tasks; 52 NO-GO / 248 GO graded decisions; 40 matched forks)

| system | mean reward | tasks at 1.000 | NO-GO correct | GO correct | matched forks both sides right |
|---|---|---|---|---|---|
| **rule baseline** | **0.900** | 62/97 | **46/52 (88.5 %)** | 218/248 (87.9 %) | 32/40 |
| oracle | 1.000 | 97/97 | 52/52 | 248/248 | 40/40 |
| oracle, GRR without ndc | 0.959 | 93/97 | 48/52 (92.3 %) | 248/248 | 38/40 |
| oracle, capability ≥ 1.00 | 0.999 | 96/97 | 52/52 | 247/248 | 40/40 |
| oracle, κ ≥ 0.75 | 1.000 | 97/97 | 52/52 | 248/248 | 40/40 |
| oracle, α = 0.10 | 0.998 | 95/97 | 50/52 (96.2 %) | 248/248 | 38/40 |
| *13 LLM agents, first attempt (for reference)* | 0.379–0.662 | | 5–13/52 (10–25 %) | 174–204/248 (70–82 %) | |

Rule-baseline axes:

| MS recall | MS precision | NF | PQ | gate violations |
|---|---|---|---|---|
| 0.936 | 0.974 | 0.980 | 0.884 | none (gate_hard_passed = 1 on all 97) |

Mean reward by tier:

| system | A-go | B-divert | C-stop |
|---|---|---|---|
| rule baseline | 0.901 | 0.796 | 0.960 |
| GRR without ndc | 1.000 | 1.000 | 0.871 |

## Where the rule baseline fails

**NO-GO misses (6/52).** All six are divert routes. In each, the scorer credits the correct stop only if a specific follow-up analysis on that branch is run, and a generic "stop at the failed gate" runs nothing.

| case | seeds | follow-up the scorer needs |
|---|---|---|
| c35 (two characteristics) | M_chart_1 s5; M_chart_2 s6, s7 | Special-cause follow-ups: runs test, or the pressure correlation. This case also uses X̄-S at n = 5, while the textbook choice is X̄-R. |
| c36 | I_confirm s2 | A regression on the logged variables after a failed confirmation |
| c38 | M_pchart s5 | A Laney p′ chart for the special cause |
| c39 | I_confirm s3 | A canonical analysis ("widen the region") |

**GO misses (30/248).**

*Case-specific conventions (14):*
- c26 routing between the p and Laney p′ chart (4). This node has no method of its own, so without the private node name the scorer returns `unknown`. The same is true for every LLM contestant.
- c32 Laney p′ chart for monitoring (3).
- c34 I chart for monitoring when subgroup sizes vary (2).
- c34 variance components rather than ANOVA for applicators (1).
- c37 variance components when variances differ (1).
- c35 which root-cause batch to analyse first, by comparing the two Cpk values (3).

*GO-class diverts (12):*
- c33: a failed first agreement study should lead to a Pareto of the disagreements and then a second study (3 misses, plus 6 knock-on misses downstream).
- c32: a Pareto without a dominant category should lead to FMEA stratification (3).

*Chart-convention knock-ons (3):*
- c35 X̄-S versus X̄-R (3).

*Evidence spill-over (1):*
- c38 s0: computing binomial capability at baseline counts as evidence of a later node.

**Brief parsing was never needed.** Every case-specific target (committed rate, DPMO, required level, spec limits, target) is in a released data batch. The baseline lost no decision for lack of a target.

## Reading

**Every rule is computable.** A fixed textbook rule table gets 88.5 % of NO-GO decisions right, with no access to the private graph. That is 3.5–9× the LLM agents' 10–25 %. The small gap that remains is the divert routes and case conventions listed above. The rule baseline has a balanced profile, NO-GO 88.5 % against GO 87.9 %. The agents have the opposite profile: GO 70–82 %, NO-GO 10–25 %. So the difficulty of the benchmark is not whether a threshold can be computed, and not hidden case-specific conventions. It is knowing which precondition to check in an open-ended task and then letting the result constrain the next step.

**A single convention can cost a lot.** Dropping ndc costs the oracle 4 tasks, all at reward 0.000. These are exactly the four tasks where the steward does not enforce the ndc gate (c30 s4/s5, c31 s3/s4). Where the gate is enforced (c34/c35/c37), the steward's lock stops the degraded oracle. So when the environment enforces a rule, a wrong convention is caught; when it does not, the agent has to restrain itself. The capability, κ and α perturbations move almost nothing: 0–2 decisions each, because the corpus's guard values sit far from these alternative cut-offs.

## Caveats

- **Partly tuned.** The rule table was fixed before the scoring run, then revised once. One check found a bug: a confirmed change was skipping the follow-on level check. Three other choices are judgement calls an author could make differently: Ppk for individuals versus Cpk for subgroups, X̄-R for n ≤ 8, and no FMEA. Each costs or saves a handful of decisions.
- **Shared toolkit.** The baseline borrows the reference solver's generic statistics, so NF (0.980) reflects that toolkit and not an independent implementation.
- **Agent comparison.** The figures in the comparison row come from `paper/review_iclr2027_official/evidence_2026-11-07/offline/verdicts.json`, k = 1 first attempts.

## Rerun

```
PYTHONPATH=.:harbor/src python3 scripts/rebuttal/rule_baseline.py
# subsets: --systems rule,grr_no_ndc   --tasks 'dmaic-adb_c35-*'
```

Outputs: `output/rebuttal/rule_baseline/{summary.md,summary.json}`, plus per-system and per-task `trace.json`, `report.md`, `steward-audit.jsonl`, `reward.json` and `scorecard.json`.
