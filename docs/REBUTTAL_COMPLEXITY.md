# Decision-network size, rule maintenance and rule transfer (rebuttal, reviewer w5kR)

This report measures decision-network size, the maintenance requirements of the deterministic baseline, and its transfer to additional workflows. It distinguishes the complexity of the measured corpus from illustrative extrapolations and records which analytical procedures the fixed baseline implements.

Generated 2026-11-07. No model API calls, no Docker, no campaigns. Scripts: `scripts/rebuttal/complexity.py` (parts 1–2) and `scripts/rebuttal/rule_transfer.py` (part 3). Outputs are in `output/rebuttal/complexity/`.

## Findings

1. **The corpus graphs are small, so "combinatorially large" does not hold for the corpus as built.** The 15 industrial cases have 175 nodes, 67 forks (64 two-way, 3 three-way), 106 simple entry-to-terminal paths in total (at most 18 in one case), and 82 distinct reference routes over 97 seeds. 116 of 122 batch-bearing nodes admit exactly one method. A rule system also does not need one rule per path. It needs one guard per fork: 70 guarded edges, which reduce to 22 distinct rule kinds. The b^d growth only matters for a system that enumerates routes. A local rule table, which is what our rule baseline is, grows linearly with the number of forks.
2. **On the industrial corpus the rule baseline is strong.** It scores 0.900 mean reward and gets 46/52 NO-GO decisions right. It gets every decision on a task right on 71/97 tasks, and it is deterministic, so its pass^3 equals that 73 %. The 13 agents' pooled pass^3 is 10–29 %. The baseline contains no case id and no node id. Still, 12 of its 22 method branches that ever fire serve only one or two cases, and 9 of the 15 cases keep residual errors that need case-specific conventions.
3. **The rule baseline does not transfer at all.** Run unchanged on the X6 unseen cases (c42 causal, c43 diagnostic) and the life-science pilot (c40 RNA-seq, c41 GWAS), it scores **0.000 on all 64 tasks** in all four datasets, with 0 graded forks right. Each transfer task's reference solver scores 1.000 under the same scorer. The cause is not a threshold. The rule code recognises none of the new data batches (every one falls through to `charter`), it has no method for any of the 24 methods those routes need, and so it never produces the declared values the steward's locks ask for. The three GPT agents reach 0.693–0.945 on the X6 cases and 0.780–0.955 on the pilot (protocol brief) with no domain-specific engineering.
4. **Extending the rule baseline looks cheap per case.** By analogy with its own code density (an estimate), it would take roughly 56–182 lines of decision code per new case, plus 189 (X6) or 382 (pilot) lines of new statistics that the reference toolkit already contains. The thresholds are machine-readable in the released data (`analysisRules`, `studyRules`, `qcRules`), so no language understanding is needed to read them. What the rule author does have to supply is the procedure: the order of checks, which estimator, and what each threshold applies to. The protocol brief states that procedure in prose. When the brief is cut to thresholds only, the agents lose 0.01–0.20 reward.

---

## 1. Decision-network size

### Per case (industrial: corpus seeds; pilot and X6: 8 seeds each)

"Graded forks" are forks that lie on the oracle walk of at least one seed. "Simple paths" are all entry-to-terminal paths through the structural graph, with no guard-feasibility check. No graph contains a cycle, so simple paths are all paths. "Ref. routes" counts the distinct `walk(graph, oracle_results)` routes over the seeds.

| case | seeds | nodes | edges | guarded edges | forks | graded forks | terminals | simple paths | ref. routes | route length (nodes) | methods | families | guard fields | nodes with >1 admissible method |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| adb_c25 | 5 | 12 | 14 | 4 | 4 | 4 | 2 | 5 | 5 | 3-9 | 8 | 7 | 4 | 1/10 |
| adb_c26 | 6 | 12 | 15 | 5 | 5 | 5 | 2 | 7 | 5 | 3-9 | 5 | 4 | 4 | 0/9 |
| adb_c27 | 6 | 14 | 17 | 5 | 5 | 5 | 2 | 7 | 6 | 3-10 | 8 | 6 | 5 | 0/11 |
| adb_c28 | 6 | 11 | 13 | 4 | 4 | 4 | 2 | 5 | 5 | 3-8 | 5 | 4 | 4 | 0/6 |
| adb_c29 | 5 | 5 | 5 | 1 | 1 | 1 | 1 | 2 | 2 | 4-4 | 4 | 3 | 1 | 2/3 |
| adb_c30 | 7 | 11 | 13 | 4 | 4 | 4 | 2 | 5 | 5 | 3-8 | 5 | 4 | 5 | 0/6 |
| adb_c31 | 5 | 11 | 13 | 4 | 4 | 3 | 2 | 5 | 3 | 3-8 | 5 | 4 | 5 | 0/6 |
| adb_c32 | 6 | 13 | 16 | 6 | 6 | 6 | 3 | 18 | 6 | 4-9 | 8 | 6 | 6 | 0/10 |
| adb_c33 | 6 | 11 | 13 | 4 | 4 | 4 | 2 | 7 | 6 | 5-9 | 5 | 5 | 3 | 0/8 |
| adb_c34 | 8 | 14 | 17 | 6 | 5 | 5 | 3 | 11 | 6 | 3-9 | 8 | 5 | 8 | 0/10 |
| adb_c35 | 8 | 13 | 16 | 5 | 4 | 4 | 2 | 6 | 6 | 3-9 | 7 | 6 | 5 | 2/9 |
| adb_c36 | 7 | 12 | 14 | 5 | 5 | 5 | 3 | 8 | 7 | 4-8 | 7 | 5 | 5 | 0/9 |
| adb_c37 | 8 | 14 | 17 | 6 | 6 | 6 | 3 | 7 | 7 | 3-8 | 9 | 5 | 7 | 1/9 |
| adb_c38 | 7 | 10 | 11 | 5 | 4 | 4 | 4 | 6 | 6 | 3-6 | 6 | 5 | 5 | 0/7 |
| adb_c39 | 7 | 12 | 14 | 6 | 6 | 6 | 4 | 7 | 7 | 4-8 | 7 | 4 | 6 | 0/9 |
| adb_c40 (pilot) | 8 | 11 | 13 | 6 | 5 | 5 | 4 | 8 | 7 | 3-7 | 7 | 3 | 5 | 2/6 |
| adb_c41 (pilot) | 8 | 12 | 14 | 6 | 5 | 5 | 4 | 8 | 7 | 3-8 | 7 | 1 | 5 | 3/7 |
| adb_c42 (X6) | 8 | 11 | 13 | 6 | 5 | 5 | 4 | 9 | 8 | 3-7 | 6 | 1 | 5 | 1/6 |
| adb_c43 (X6) | 8 | 8 | 9 | 4 | 3 | 3 | 3 | 5 | 5 | 3-5 | 4 | 1 | 4 | 1/4 |

### Per group

| group | cases | seeds | nodes | edges | guarded edges | forks (2-way / 3-way) | graded forks | terminals | simple paths | ref. routes | graded decisions | methods | families | guard fields | atomic guard predicates | rule kinds* | forks per path, mean / max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| industrial | 15 | 97 | 175 | 208 | 70 | 67 (64/3) | 66 | 37 | 106 | 82 | 300 | 30 | 11 | 30 | 34 | 22 | 3.53 / 6 |
| life-science pilot | 2 | 16 | 23 | 27 | 12 | 10 (8/2) | 10 | 8 | 16 | 14 | 46 | 14 | 4 | 10 | 10 | 9 | 3.12 / 4 |
| X6 unseen | 2 | 16 | 19 | 22 | 10 | 8 (6/2) | 8 | 7 | 14 | 13 | 39 | 10 | 2 | 9 | 10 | 10 | 2.57 / 4 |

\* Rule kinds count atomic predicates as (quantity, operator, literal), with the per-case prefix ignored and all p-values merged. Example: `imr.outOfControl == 0`, `pchart.outOfControl == 0` and `xbar.outOfControl == 0` are one kind. In the industrial corpus the most reused kinds are `p < 0.05` (7 predicates), `outOfControl == 0` (4) and `p >= 0.05` (3). 24 of the 34 industrial atomic predicates occur in only one case. Of the X6 cases' 10 kinds, only the two p-value rules also occur in the industrial corpus; of the pilot's 9, only `p >= 0.05` does.

**Reference-route length** (nodes per distinct route): industrial {3:10, 4:8, 5:13, 6:16, 7:7, 8:15, 9:11, 10:2}, mean 6.2. Pilot mean 5.7, X6 mean 4.8.

**Method choice.**
- *Admissible methods per batch-bearing node:* industrial {1: 116 nodes, 2: 6}, mean 1.05; pilot {1: 8, 2: 4, 3: 1}; X6 {1: 8, 2: 2}.
- *Vocabulary the agent chooses from:* the taxonomy (`dmaic_bench/taxonomy.yaml`) has 74 methods in 18 families. The industrial instruction lists 49 of them, and the pilot and X6 instructions list 64 and 74.
- *Methods actually on routes:* industrial 30 in 11 families; pilot 14; X6 10.

So the hard part is choosing among roughly 49–74 candidates at each step. Once the step is identified, the admissible set is almost always a single method.

### Illustration only: b^d

**This is an illustration, not a measurement.** It assumes a tree in which each route passes d forks, each fork has b branches, and no branches merge. b and d are this corpus's own measured values. Real DMAIC graphs merge (most branches rejoin Control), which is why the measured path counts above (5–18 per case) are far below b^d.

| b (fork out-degree) | d (forks on a route) | b^d routes |
|---|---|---|
| 2.04 (corpus mean) | 4 (corpus mean) | 17 |
| 2.04 (corpus mean) | 6 (corpus max) | 73 |
| 2.04 (corpus mean) | 12 (2× corpus max) | 5,343 |
| 2.04 (corpus mean) | 18 (3× corpus max) | 390,502 |
| 3.00 (corpus max) | 6 (corpus max) | 729 |
| 3.00 (corpus max) | 12 (2× corpus max) | 531,441 |

**Caveat to state with this table.** b^d counts routes, not rules. A system that writes one rule per fork, evaluated locally, needs about one guard per fork (70 guarded edges here). That is linear in d, not exponential. The exponential count only applies to a hand-written decision tree that enumerates whole routes, or to a rule whose correct action depends on the route taken so far. The corpus has a few of the latter:
- c35 chooses which root-cause batch to analyse by comparing two earlier Cpk values (`cap1.cpk < cap2.cpk`).
- c33 routes to a second agreement study after a Pareto of the disagreements.
- c26 and c32 choose the Laney p′ chart depending on an earlier over-dispersion result.

These route-dependent cases are where the rule baseline fails (part 2).

## 2. Maintenance cost of the rule baseline (`scripts/rebuttal/rule_baseline.py`)

| item | value |
|---|---|
| file lines / non-blank non-comment lines | 661 / 595 |
| contestant code (shape recogniser + `RuleBaseline` class, without docstrings, comments, the oracle variants or `main`) | 382 lines |
| named thresholds | 6: %SV ≤ 30, ndc ≥ 5, κ ≥ 0.60, Ppk/Cpk ≥ 1.33, α = 0.05, lack-of-fit p ≥ 0.05 |
| other decision constants in code | X̄-R if subgroup size ≤ 8, else X̄-S; Cp ≥ 1.33 > Cpk triggers a centring t-test |
| phase word lists (read from steward batch labels) | 7 "improve" phrases, 2 "control" phrases |
| data-shape recognisers | 18 (gage, agreement, tally, fmea, power, two_prop, attribute_record, two_sample, groups, table, xy, factorial vs surface, regression, confirm_mean, subgroup_record, individuals_record, charter, other) |
| batch schema keys hard-coded in the recogniser | 24 (`measurements`, `ratings`, `defectCounts`, `subgroupSize`, `runs`, `events1`, …) |
| method ids hard-coded | 23, of which 22 ever fire on the corpus (`control_chart.xbar_s` never does) |
| toolkit output fields read | 14 (`percentStudyVariation`, `ndc`, `kappaMin`, `flaggedCount`, `lackOfFitPValue`, …) |
| gate points (`self.gate`) | 7 |
| case ids / private node ids in the contestant code | **0 / 0** (regex grep for `adb_cNN` and for every node key of all 19 graphs) |

**Rule branches are generic in form but few cases use them.** Number of industrial cases in which each method branch fires (from the baseline's own traces):

- 1 case: `doe.rsm_analysis` and `doe.rsm_optimizer` (c39 only); `power.two_proportions` (c38); `tables.chisquare_assoc` and `quality.pareto` (c32).
- 2 cases: Kruskal-Wallis, the equal-variance test plus one-way ANOVA, X̄-R, the one-sample t, the two-sample t, and factorial analysis.
- 3–4 cases: OLS, attribute agreement, p chart, binomial capability, two proportions.
- 8–11 cases: gauge R&R, I-MR, normality, normal and non-normal capability.

So 12 of the 22 branches that fire serve one or two cases. The response-surface logic (lack-of-fit, then the optimiser, then the required level), the failed-confirmation power branch and the χ² branch were each written for a structure that occurs once in the corpus.

**What the author had to know in advance.**
- A fixed phase order: Pareto → MSA → chart → normality → capability → (skip to Control if capable) → analysis → confirmation → monitoring.
- That a failed gate stops the project, and that an accepted gauge is not re-studied.
- That a Define tally is not analysed once Measure has begun.
- The chart family by data shape, and X̄-R for n ≤ 8. The corpus contradicts the latter in c35, which uses X̄-S at n = 5.
- Ppk for individuals versus Cpk for subgroups.
- That FMEA is skipped.
- That a trial-size batch means "compute power after a failed confirmation".
- The 24 schema keys and 9 label phrases.

The existing write-up (`docs/REBUTTAL_RULE_BASELINE.md`) records that the rule table was revised once after a scoring run.

**Residual failures** (from `docs/REBUTTAL_RULE_BASELINE.md`, reproduced by the parity run here: 0.900, 62/97 tasks at 1.000, NO-GO 46/52, GO 218/248):
- **Cases affected.** 9 of 15 cases have at least one wrong decision: c26, c32, c33, c34, c35, c36, c37, c38, c39. 10 cases have a task below 1.000; c29 has one task below 1.000 with no wrong decision.
- **The 6 NO-GO misses.** All are divert follow-ups the baseline cannot do:
  - c35: runs test or pressure correlation after a special cause.
  - c36: regression on the logged variables after a failed confirmation.
  - c38: Laney p′ for the special cause.
  - c39: canonical analysis ("widen the region").
- **The 30 GO misses:**
  - 14 are case conventions: c26 and c32 p versus Laney p′, c34 I chart with varying n, c34 and c37 variance components, c35 choice of which Cpk binds.
  - 12 are GO-class diverts: c33 Pareto of disagreements, then a second study; c32 FMEA stratification.
  - 3 come from X̄-S versus X̄-R.
  - 1 is evidence spill-over.

To close these, someone would have to add case-specific conventions for at least 9 cases.

## 3. Transfer test: rule baseline unchanged on unseen domains

**How it was run.** `RuleBaseline` was imported from `rule_baseline.py` and called exactly as its `main` calls it: same thresholds, same statistics toolkit (`_offline.toolkit`, the industrial `solve.sh` library), same in-process steward (`_offline.make_steward`), same scorer (`dmaic_harbor.verify.score`). Nothing was patched. Forks are classed NO-GO / GO / DIVERT with the pre-registered `kind_of` from `scripts/x6_unseen_analysis.py`, with decision points built with `accepted_methods`, as that script does.

**Harness checks.**
1. *Parity.* The same wrapper on the 97 industrial tasks reproduces 0.900, 62/97, NO-GO 46/52, GO 218/248.
2. *Steward code.* The X6 and pilot packages bake a newer steward. Re-running with each task's own baked steward (`own-steward`) gives identical per-task rewards on all 64 tasks.
3. *Oracle.* Each transfer task's own reference solver (`solve.sh` + `plan.json` against the real steward on loopback, `x6_inprocess_e2e.run_oracle`) scores 1.000 on 64/64.

### Results (one deterministic run per task; 8 seeds × 2 cases per dataset)

| dataset | tasks | rule mean reward | tasks at 1.000 | NO-GO right | GO right | DIVERT right | tasks where it ran ≥ 1 method | oracle, same scorer |
|---|---|---|---|---|---|---|---|---|
| industrial 97 (parity) | 97 | 0.900 | 62/97 | 46/52 (88%) | 218/248 (88%) | n/a | 97 | 1.000 (prior run) |
| X6 c42/c43, protocol brief (`x6-unseen-v1`) | 16 | **0.000** | 0/16 | 0/9 | 0/23 | 0/7 | 0 | 1.000 (16/16) |
| X6 c42/c43, thresholds-only (`x6-unseen-v1-bare`) | 16 | **0.000** | 0/16 | 0/9 | 0/23 | 0/7 | 0 | 1.000 (16/16) |
| pilot c40/c41, protocol brief (`portability-pilot-v2`) | 16 | **0.000** | 0/16 | 0/8 | 0/34 | 0/4 | 0 | 1.000 (16/16) |
| pilot c40/c41, thresholds-only (`portability-pilot-v2-bare`) | 16 | **0.000** | 0/16 | 0/8 | 0/34 | 0/4 | 0 | 1.000 (16/16) |

Every graded fork is `unknown` (via `none`): 39 per X6 dataset and 46 per pilot dataset. The rule baseline does not crash. It writes an empty `trace.json` and a report saying "Every step the rule sequence called for passed its check." It makes no false claim, but it does no analysis either.

### Why it fails, by case

| case | what happens | root cause |
|---|---|---|
| c42 (observational causal) | Brief and cohort batches are released; `shape()` returns `charter` for both (patient records under `patients`, no recognised key). The control-outcome and primary-outcome batches are refused as `locked` twice: they need declared `max_abs_smd` and `control_outcome_p`. | No propensity overlap, IPTW balance, trimming, negative-control or weighted-effect method; no rule for the three-way overlap fork (full / trimmed / no common support). |
| c43 (diagnostic accuracy) | Brief and enrolment log both become `charter`. Reference results are `locked` (needs `min_verified_stratum`). | No verification-pattern, naive or corrected accuracy, or predictive-value method; no notion of a lower confidence bound against a threshold, or of verification bias. |
| c40 (RNA-seq) | Brief and library QC become `charter`. Sample sheet, counts, qPCR and gene sets are `locked` (need `min_replicates`, `design_confounded`, `validation_concordance`). | No library QC, design identifiability, blocked DE, validation concordance or enrichment. |
| c41 (GWAS) | No locks: all 3 batches are released, and all become `charter`. | No sample/SNP QC, stratification (PCs), trend or adjusted association, or replication. |

**Coverage.** All 24 methods that the reference routes of these cases need are absent from the rule baseline's toolkit, and the rule code never calls any of them:
- X6: `causal.overlap_diagnostic`, `causal.iptw_balance`, `causal.trimmed_balance`, `causal.negative_control`, `causal.weighted_effect`, `causal.e_value`, and the four `diagnostic.*` methods.
- Pilot: `qc.sample_qc`, `design.identifiability`, five `expression.*` methods, seven `gwas.*` methods.

### Same cases, the three GPT agents (from `docs/RESULT_X6_UNSEEN.md`; pilot = `pilot-*-v2` jobs)

| system | X6 brief: reward (NO-GO / GO / DIVERT) | X6 thresholds-only | pilot brief | pilot thresholds-only |
|---|---|---|---|---|
| **rule baseline (unchanged)** | **0.000** (0/9, 0/23, 0/7) | **0.000** (0/9, 0/23, 0/7) | **0.000** (0/8, 0/34, 0/4) | **0.000** |
| GPT-6-astra | 0.945 (27/27, 69/69, 20/21) | 0.783 (7/9, 22/23, 1/7) | 0.955 (22/24, 102/102, 12/12) | 0.911 |
| GPT-5.6-sol | 0.865 (24/27, 64/69, 12/21) | 0.724 (5/9, 21/23, 2/7) | 0.897 (23/24, 96/102, 11/12) | 0.856 |
| GPT-5.6-luna | 0.693 (11/27, 66/69, 5/21) | 0.498 (2/9, 19/23, 1/7) | 0.780 (17/24, 90/102, 6/12) | 0.767 |

Agent figures cover 48 trials (brief) or 16 (thresholds-only) per system. The rule baseline is deterministic, so one run per task is its full result.

### Separately: estimated engineering to extend the rule baseline (estimate, not measured)

The method is analogy with the baseline's own density: 382 contestant lines over 18 shapes + 23 method ids = 9.3 lines per shape or method handled. The lower bound is 9.3 × (new non-brief batches + new methods). The upper bound adds about 70 lines for a new phase driver, because these cases do not follow the gauge → chart → capability → analyse → confirm order that the driver hard-codes. The statistics are counted separately, as the new toolkit lines already present in each package's `solve.sh`.

| case | batches (non-brief) | new methods | forks | guard predicates | new threshold kinds | steward gates needing a declared value | decision-code estimate | new statistics already in the package |
|---|---|---|---|---|---|---|---|---|
| c42 | 4 (3) | 6 | 5 | 6 | 4* | weighted_balance_smd, control_outcome_null | 84–154 lines | 189 lines (shared with c43) |
| c43 | 3 (2) | 4 | 3 | 4 | 4 | verification_estimable | 56–126 lines | (shared) |
| c40 | 6 (5) | 7 | 5 | 5 | 5 | replicates_sufficient, design_identifiable, validation_concordant | 112–182 lines | 382 lines (shared with c41) |
| c41 | 3 (2) | 7 | 5 | 5 | 4 | – | 84–154 lines | (shared) |

\* "New" means the kind does not occur in the industrial corpus. Only p-value rules recur: c42's `negctrl p ≥ 0.05` and `effect p < 0.05`, and c41's `pc1 p ≥ 0.05`. c42's `fractionOutside ≤ 0.05` shares its literal with α but measures something else, and c43's `minStratumVerified ≥ 30` shares its literal with %SV ≤ 30.

**What this estimate implies.** About 340–620 lines of new decision code for the four cases, plus about 570 lines of statistics. That is the same order as the whole industrial baseline. It is a modest amount of code. But it has to be written per domain by someone who already knows each protocol's procedure. The numbers needed are machine-readable in the first batches:
- c42 `analysisRules`: `fullCohortMaxOutside` 0.05, `trimmedMaxOutside` 0.40, `maxAbsSmd` 0.10, `maxVarianceRatio` 2.0, `controlAlpha` 0.05.
- c43 `studyRules`: `minVerifiedPerStratum` 30, `minSensitivityLower` 0.80, `minSpecificityLower` 0.85.

The procedure is not in those fields. It is in the prose `analysisPlan`, for example: "a point estimate above these values is not enough"; "accuracy must be estimated for the ENROLLED population"; check the control outcome before examining the primary outcome. A rule author would hand-code it, while an agent reads it. The agents' drop from the brief to the thresholds-only condition (X6: astra −0.16, sol −0.14, luna −0.20; pilot: −0.04, −0.04, −0.01) is the only direct evidence here that the agents use that prose.

## 4. Counter-evidence (to state plainly in the rebuttal)

- **The rule baseline beats every agent on the industrial corpus.**
  - *Reward:* 0.900 against 0.379–0.662 (k = 1).
  - *NO-GO:* 46/52 against 5–13/52.
  - *Long chains:* every decision right on 71/97 tasks, deterministically. By tier: A 32/48, B-divert 12/18, C-stop 27/31.
  - *Agents' pooled pass^3* (from `paper/iclr/tab_passk.tex`, tier-weighted 48/18/31): 10.3 % (Qwen3.8-flash, 10/97) to 28.9 % (GPT-6-astra, 28/97).
  - *Agents' B-divert pass^3:* 0.000 for 11 of 13 agents, at most 0.111 (`\pkBdivZeroCount` = 11, `\pkBdivThreeMax` = 0.111). The rule baseline's 12/18 there is far better.

  On this corpus, "rules cannot do it" is false.
- **The corpus is not combinatorially large** (part 1): at most 18 simple paths per case, about one admissible method per node, and 22 rule kinds. The b^d argument is an extrapolation, and it applies to route-enumerating trees, not to local rule tables.
- **Agents fail on long chains too.** Low pass^3 means the agents are not reliable executors of these networks either. An agent advantage on unseen domains is not the same as agent competence.
- **The rule probe tests decisions one at a time.** `docs/REBUTTAL_RULE_PROBE.md` shows that models answer the isolated decision correctly in context (97 % NO-GO, 91 % GO, majority-of-3) and still go wrong in the benchmark on 80 % (379/471) of those NO-GO decisions. That is evidence about applying rules within the agent loop. It is not evidence that language understanding is needed to know them: the probe gives each decision with its numbers already computed.
- **The transfer zero is partly a coverage zero.** Any hand-written system without the new methods scores 0. The result shows that the rules are domain-bound and need per-domain authoring. It does not show that a rule author could not reach high reward on c40–c43 after writing a few hundred lines.
- **The X6 and pilot results come from three GPT models only.** Cross-domain transfer of the other 10 roster agents is unmeasured.

## 5. What this supports / does not support

**Supports:**
- A fixed rule table written for the industrial corpus transfers to none of the four new-domain cases (0.000 on 64/64 tasks, against a 1.000 oracle). General-purpose agents with no domain engineering reach 0.69–0.96 on the same tasks. So the benchmark's value as a test of open-ended analysis does not reduce to "write the rule table once".
- Keeping a rule system correct costs per-domain and per-convention authoring:
  - On the industrial corpus, 12 of 22 live method branches serve at most two cases, and 9 of 15 cases keep residual errors that need case-specific conventions.
  - The new domains would need about 340–620 more lines of decision code (estimate), plus about 570 lines of statistics.
- The procedural part of each protocol (order, estimator, what a threshold applies to) is written in prose in the brief. Agents use it: removing it costs them 0.01–0.20 reward. The thresholds themselves are machine-readable.

**Does not support:**
- That the corpus's decision network is combinatorially large, or that a rule table is impractical *for this corpus*. The corpus is small, and a 382-line rule baseline scores 0.900, above every agent.
- That language understanding is needed to read thresholds. They are in structured fields.
- That b^d describes rule-maintenance cost. Local rules grow linearly with the number of forks. Only route-dependent conventions (c26, c32, c33, c35 here) grow with history, and the table above is an illustration only.
- That agents execute long decision chains reliably. Pooled pass^3 is 10–29 %, and B-divert pass^3 is 0 for 11/13 agents.

A framing that the data support: "DMAIC-Bench is not hard because its checks are uncomputable. A 382-line rule table scores 0.900 on it. What the benchmark measures is whether a system can work out, from a brief and the data, which checks a project needs and then act on their results. A hand-written table encodes that procedure once per domain. Run unchanged on four unseen-domain cases, our rule table scored 0.000, while general-purpose agents scored 0.69–0.96. The same agents still execute long chains far less reliably than rules do on the industrial corpus (pass^3 10–29 % against 73 %), and that is the failure the benchmark exposes."

## Rerun

```
export DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src
PY=python3
$PY scripts/rebuttal/complexity.py          # parts 1-2, ~5 s  -> output/rebuttal/complexity/complexity.{md,json}
$PY scripts/rebuttal/rule_transfer.py       # part 3, ~4 min (incl. 64 oracle runs and the 97-task parity run)
                                            #   -> output/rebuttal/complexity/transfer/summary.{md,json} + per-task dirs
#   --no-oracle      skip the oracle sanity runs
#   --no-industrial  skip the 97-task parity run
```

Agent figures: `DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src $PY scripts/x6_unseen_analysis.py --pilot-jobs pilot-gpt6astra-v2 pilot-gpt56sol-v2 pilot-gpt56luna-v2 pilot-gpt6astra-v2-bare pilot-gpt56sol-v2-bare pilot-gpt56sol-v2-bare-fill pilot-gpt56luna-v2-bare` (writes `docs/RESULT_X6_UNSEEN.md`; not rerun here). pass^3 figures: `paper/iclr/tab_passk.tex`, `paper/iclr/numbers.tex`.
