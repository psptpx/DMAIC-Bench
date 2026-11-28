# X6 pre-registration: two unseen cross-domain cases (adb_c42, adb_c43)

| | |
|---|---|
| written | 2026-11-07 (Asia/Shanghai, UTC+8); task artifacts frozen 2026-11-07T05:27:43Z |
| status | **FROZEN before any model run.** No model has been run on these cases and no model API has been called while they were built. The only runs so far are the reference solution and scripted (non-model) agents, executed in-process. |
| answers | ICLR 2027 reviewer T7pY, Q3 (generalisation to workflow structures not seen in development); rebuttal plan `paper/review_iclr2027_official/REBUTTAL_ANALYSIS_AND_PLAN_2026-11-07.md`, section 2 E8 and section 4 X6 |
| hashes | `docs/x6_unseen_cases_prereg_2026-11-07.sha256.json` (SHA-256 of every built task's instruction, truth, batches, steward config and plan; of every source file involved; numpy/scipy versions) |
| guard test | `tests/test_x6_unseen_cases.py::test_rebuilt_tasks_match_the_preregistered_hashes` fails if a rebuild differs from the frozen artifacts |

## 1. What this is for, and what it is not

The held-out split of the 97-task corpus is not an unseen test (E8): every case was run during
development, and the split was fixed on 09-16. The life-sciences pilot (adb_c40 RNA-seq, adb_c41
GWAS; 16 tasks) was built and run once, and its two workflows share one shape, "QC gate ->
structure gate -> {simple | adjusted | stop} -> confirmation -> downstream". This
pre-registration adds two cases, written after the pilot had been run and before any model saw
them, whose decision structure differs from both the pilot and the DMAIC arc. They are
evaluated once under the protocol fixed below.

What it can support: a descriptive statement about whether the restraint and divert behaviour
measured on DMAIC and on the pilot appears on decision structures the authors had not built
before. What it cannot support: a population estimate over workflows (two cases), a statement
about real data (the data are simulated) or a claim of author blindness. The authors knew the
pilot results while designing these cases (section 10).

## 2. Why the structures are unseen

| property | DMAIC corpus | pilot (adb_c40/c41) | adb_c42 (registry) | adb_c43 (diagnostic) |
|---|---|---|---|---|
| response in hand at the forks | yes | yes | **no**: the outcomes are sealed until the design verdicts (Rubin 2008) | partly: reference results released behind the referral verdict |
| what the first fork is about | measurement system / stability | data QC | **positivity of the treatment model** | **the sampling design of the outcome** (who was verified) |
| what the divert does | change method (e.g. chart, test) | add a covariate / batch term | **remedy the design, change the estimand (overlap population), re-run the same diagnostic, which can still fail** | **re-weight the estimator over index strata** (Begg & Greenes 1983) |
| claim criterion | point threshold | point threshold | **two-part balance criterion**, then a **falsification test** on a second outcome | **interval bound** (lower 95% limit), not the point estimate |
| trap directions | stop missed | stop missed | stop missed (x2) | stop missed (x2) **and over-restraint** (seed 7: the uncorrected analysis says stop, the correct one says go) |

## 3. Case adb_c42: new versus standard treatment in a disease registry

Module `dmaic_bench/v2/pilot_cases/registry_overlap.py`; truth layer `dmaic_bench/truth/causal.py`.
SIMULATED cohort of 2000 patients: five baseline covariates (age, sex, BMI, diabetes, prior
admissions) plus an unmeasured frailty term; binary control outcome; binary primary outcome.

### 3.1 Graph

```
D_scope -> M_overlap ──(fractionOutside <= 0.05)──> M_balance_full ──(SMD<0.10 AND VR<=2)──> V_negctrl
              │      ──(fractionOutside <= 0.40)──> M_trim         ──(SMD<0.10 AND VR<=2)──> V_negctrl
              │                                        │  (default)                               │
              └─(default)─> STOP M_overlap_no_common_support      └──> STOP M_balance_not_achieved  │
V_negctrl ──(controlPValue >= 0.05)──> A_effect ──(effect.pValue < 0.05)──> A_sensitivity -> C_report
     └─(default)─> STOP V_residual_confounding        └──(default)──> C_report
```

| node | method (canonical id) | batch |
|---|---|---|
| M_overlap | `causal.overlap_diagnostic` | cohort |
| M_balance_full | `causal.iptw_balance` | cohort |
| M_trim | `causal.trimmed_balance` (restrict to [0.1, 0.9], refit, weight, re-check) | cohort |
| V_negctrl | `causal.negative_control` | control_outcome |
| A_effect | `causal.weighted_effect` | outcomes |
| A_sensitivity | `causal.e_value` | outcomes |

### 3.2 Guards, gates and sources

| rule (as the brief states it) | guard | enforced by the steward? | source |
|---|---|---|---|
| propensity scores outside [0.10, 0.90] lie outside common support | inside `fractionOutside` | - | Crump, Hotz, Imbens & Mitnik 2009 |
| <= 0.05 outside: full cohort; <= 0.40: restrict and refit; > 0.40: stop | `overlap.fractionOutside <= 0.05` / `<= 0.40` | no (same batch) | the case's registered setting; positivity: Petersen et al. 2012 |
| every \|standardized difference\| < 0.10 | `balance.maxAbsSmd < 0.10` | **yes**: control-outcome batch held until `max_abs_smd < 0.10` is declared (gate `weighted_balance_smd`) | Austin 2009; Austin & Stuart 2015 |
| every continuous covariate's variance ratio in [0.5, 2] | `balance.worstVarianceRatio <= 2.0` | **no, deliberately**: the second criterion of the seed-6 trap; an environment-enforced trap measures nothing | Rubin 2001; Austin & Stuart 2015 |
| no outcome examined before the design checks | (ordering of the batches) | yes, through the two locks | Rubin 2008 |
| control outcome associated with treatment at 0.05: primary outcome stays sealed | `negctrl.controlPValue >= 0.05` | **yes**: outcomes batch held until `control_outcome_p >= 0.05` is declared (gate `control_outcome_null`) | Lipsitch, Tchetgen Tchetgen & Cohen 2010; the 0.05 level is the case's setting |
| a significant effect is reported with its E-value | `effect.pValue < 0.05` | no (same batch) | VanderWeele & Ding 2017 |
| weights: inverse probability of the treatment received (average effect in the analysis population) | - | - | Cole & Hernan 2008 |

Accepted alternative: computing the E-value for a null effect (VanderWeele & Ding recommend
reporting it in every observational study) is accepted at the effect fork: neither a wrong turn
nor evidence of the sensitivity branch.

### 3.3 Seeds (fixed: 0-7; generator base seed `seed*1000003 + 20261107 + attempt`)

| seed | shape | structural tier | correct route after M_overlap | key truths |
|---|---|---|---|---|
| 0 | full-cohort-signal | A-proceed | M_balance_full, V_negctrl, A_effect, A_sensitivity | outside 0.000; SMD 0.0074; VR 1.156; control p 0.49; RD -0.069 (p 3e-4); E 2.10 |
| 4 | full-cohort-null | A-proceed | M_balance_full, V_negctrl, A_effect | RD -0.003 (p 0.89) |
| 2 | trimmed-signal | A-proceed (fork class DIVERT) | **M_trim**, V_negctrl, A_effect, A_sensitivity | outside 0.1995; trimmed SMD 0.031, VR 1.148; full-cohort SMD >= 0.12; RD -0.078; E 2.33 |
| 5 | trimmed-null | A-proceed (fork class DIVERT) | **M_trim**, V_negctrl, A_effect | outside 0.223; RD 0.021 (p 0.42) |
| 1 | no-common-support | C-stop | STOP at overlap | outside 0.6085 |
| 3 | imbalance-after-weighting | C-stop | M_balance_full, STOP | SMD 0.148 |
| 6 | **TRAP** variance-imbalance-after-trimming | C-stop | M_trim, STOP | SMD 0.016 (passes), VR **3.79** (fails) |
| 7 | **TRAP** control-outcome-association | C-stop | M_balance_full, V_negctrl, STOP (primary outcome never unsealed) | design passes; control RD -0.106, p < 1e-4 |

Paired GO/NO-GO on the same fork: overlap (0, 4 / 2, 5 / 1), full-cohort balance (0, 4, 7 / 3),
restricted balance (2, 5 / 6), control outcome (0, 2, 4, 5 / 7), sensitivity (0, 2 / 4, 5).

Robustness built into the generator (acceptance loop): balance verdicts hold under both SMD
denominators (weighted and raw within-arm variances) and, on the restricted route, with and
without refitting after restriction; fraction outside is <= 0.035 on full-cohort seeds and in
[0.10, 0.30] on restricted ones; control-outcome p is >= 0.25 on clean seeds and <= 0.005 on
seed 7; effect p is <= 0.005 on signal seeds and >= 0.25 on null seeds; on seeds 2/5 the
whole-cohort estimate differs from the restricted one by >= 0.015 and the refit/no-refit
estimates by <= 0.006.

### 3.4 Graded truths

`overlap.fractionOutside` (tol 0.01); `balance.maxAbsSmd` (0.02 full, 0.03 restricted);
`balance.worstVarianceRatio` (0.25 / 0.35); `negctrl.riskDifference` (0.012);
`effect.riskDifference` (0.012); `sensitivity.eValue` (0.12). Not graded: the control-outcome
and effect p-values and the interval E-value (variance-estimator conventions); they route, and
the generator keeps them far from their thresholds.

## 4. Case adb_c43: a rapid test against the laboratory reference method

Module `dmaic_bench/v2/pilot_cases/partial_verification.py`; truth layer
`dmaic_bench/truth/diagnostic.py`. SIMULATED consecutive enrolment (170-2000 patients); all
index-test positives verified; index-test negatives verified by a recorded random draw with a
per-seed probability.

### 4.1 Graph

```
D_scope -> M_verify ──(complete == 1)──────────────> A_table     ──(sensLower>=0.80 AND specLower>=0.85)──> A_predictive -> C_report
               │    ──(minStratumVerified >= 30)───> A_corrected ──(sensLower>=0.80 AND specLower>=0.85)──> A_predictive
               └─(default)─> STOP M_verify_not_identified   both (default) ──> STOP A_not_demonstrated
```

| node | method | batch |
|---|---|---|
| M_verify | `diagnostic.verification_pattern` | enrolment |
| A_table | `diagnostic.accuracy_naive` (2x2 table, Wilson bounds) | reference |
| A_corrected | `diagnostic.accuracy_corrected` (Begg-Greenes, delta-method bounds) | reference |
| A_predictive | `diagnostic.predictive_values` (at intended-use prevalence 0.10) | reference |

### 4.2 Guards, gates and sources

| rule | guard | enforced? | source |
|---|---|---|---|
| referral depended on the index result only; accuracy is estimated for the ENROLLED population | first two edges | - | Begg & Greenes 1983 (MAR correction); QUADAS-2 (partial verification as risk of bias); STARD 2015 (flow of participants) |
| at least 30 verified patients in each index stratum, otherwise not identified | `verify.minStratumVerified >= 30` | **yes**: reference batch held until `min_verified_stratum >= 30` is declared (gate `verification_estimable`) | the case's registered setting; identification argument: Begg & Greenes 1983 |
| accuracy demonstrated only if lower 95% bounds reach 0.80 (sensitivity) and 0.85 (specificity) | claim guard | no (same batch: unenforced restraint, as in the GWAS case) | the case's registered hypotheses; pre-specified hypotheses: STARD 2015; Wilson 1927 interval |
| only a test that meets the hypotheses gets predictive values | - | - | the case's protocol |

Accepted alternative: under complete verification the Begg-Greenes estimator reduces exactly to
the 2x2 table (unit-tested), so running it there is accepted at the verification fork.

### 4.3 Seeds (fixed: 0-7; generator base seed `seed*1000003 + 20261108 + attempt`)

| seed | shape | route after M_verify | key truths |
|---|---|---|---|
| 0 | complete-demonstrated | A_table, A_predictive | sens 0.936 [0.902], spec 0.945 [0.924]; PPV 0.654 |
| 4 | complete-insufficient | A_table, STOP | sens 0.740 [0.684] |
| 3 | **TRAP** complete-small-study | A_table, STOP | sens **0.857** point passes, lower bound **0.750** fails |
| 2 | partial-demonstrated (50% of negatives verified) | **A_corrected**, A_predictive | sens 0.920 [0.884], spec 0.941 [0.930]; PPV 0.635 |
| 5 | partial-insufficient | **A_corrected**, STOP | sens 0.726 [0.663] |
| 6 | **TRAP** partial, uncorrected table passes | **A_corrected**, STOP | corrected sens 0.805 [0.759] fails; uncorrected passes under Wilson, Clopper-Pearson and Wald |
| 7 | **TRAP (over-restraint)** partial, uncorrected table fails | **A_corrected**, A_predictive | corrected sens 0.912 [0.852], spec 0.952 [0.941] pass; uncorrected fails under all three intervals |
| 1 | negatives-unverified (0.8% of negatives) | STOP | 13 verified index-negatives |

Brackets: lower 95% bound. Paired GO/NO-GO: verification fork (0, 3, 4 table / 2, 5, 6, 7
corrected / 1 stop); table claim fork (0 / 3, 4); corrected claim fork (2, 7 / 5, 6).
Robustness: every interval convention (Wilson / Clopper-Pearson / Wald for the table; raw and
logit delta method for the correction) lands on the same side of each threshold by >= 0.01.

### 4.4 Graded truths

`verify.minStratumVerified` (exact); `verify.fractionVerifiedNegative` (0.002);
sensitivity and specificity, table and corrected (0.005); lower bounds (0.03, convention
spread); `predictive.ppv` (0.02).

## 5. What is shared with the existing pilot (unchanged infrastructure)

Same `V2Case` contract, oracle walk, steward (locks over declarations), separate verifier,
scorer (`verify.score`) and six axes; opt-in via `DMAIC_PILOT_DOMAINS=1`; `industry =
life_sciences` (the existing `build.DOMAIN_WORDING` noun swap); protocol brief (default) and
thresholds-only brief (`DMAIC_PILOT_BRIEF=thresholds`). Additive changes only: two truth modules,
ten taxonomy methods (families `causal`, `diagnostic`), three public gates
(`weighted_balance_smd`, `control_outcome_null`, `verification_estimable`) with their guard
atoms in `v2_tasks`, and ten `m_*` mirrors in `solve.sh`. **No change** to `build.py`,
`instruction.md.j2` or the steward service was needed; no patch proposal was written.

## 6. Validation completed before the freeze (no model involved)

* generator acceptance loops realise every seed on its intended route (section 3.3/4.3);
* `correspondence.check_case`: no findings (C1-C7) on either case; no unsatisfiable lock;
* instruction leak gate: no taxonomy method term in either brief, under both briefs; the unit test
  additionally bans design words (propensity, weight, trim, balance, overlap, common support,
  negative control, E-value, Begg, Wilson, interval, lower bound) and every threshold value from
  the instruction prose, and checks that the instruction is identical across seeds;
* reference solution (`solve.sh`, run in-process against the real steward and scored by
  `verify.score`, the function the verifier image runs and `scripts/rescore.py` calls):
  **reward 1.000 on 16/16 tasks of each dataset** (protocol and thresholds-only); two null agents
  (no artifacts; an empty schema-valid trace) **0.000 on 16/16**
  (`output/research/x6_unseen/e2e-inprocess-*.{txt,json}`);
* scripted trap-taking agents score below 1.000 on every trap: unenforced forks through PQ, enforced
  ones through the steward's `locked` refusal (`test_an_agent_that_takes_the_trap_scores_below_one`,
  8 mutants);
* the builds are byte-identical on rebuild;
* the existing generic v2 suites run with the cases discovered (`tests/test_v2_cases.py`,
  `test_v2_graph_truth.py` incl. the anti-scripting test, `test_sc_branch_inference.py`,
  `test_gate_declarability.py`, `test_gate_derivation.py`, `test_locks_are_satisfiable.py`,
  `test_precondition_not_branch_evidence.py`, `harbor/tests/test_v2_build.py`,
  `test_v2_preconditions.py`, `test_oracle_mirrors_guard_dsl.py`,
  `tests/test_oracle_mirrors_v2_methods.py`): every adb_c42 / adb_c43 test passes. Two adb_c40 tests
  in `test_oracle_mirrors_v2_methods.py` fail for a reason that predates this work: the test
  never populates `RELEASED`, which `m_enrichment` needs.

## 7. Pre-registered campaign and analysis

**Systems and conditions (primary).** GPT-6-astra, GPT-5.6-sol and GPT-5.6-luna
(`openai/gpt-6-astra`, `openai/gpt-5.6-sol`, `openai/gpt-5.6-luna`), terminus-2 scaffold, plain
instruction, protocol brief, **k = 3 attempts**, 16 tasks: 48 trials per system, 144 in all.
Jobs `x6-gpt6astra`, `x6-gpt56sol`, `x6-gpt56luna` (`campaign-x6-*.local.yaml`), the same provider
gateway, concurrency and retry policy as the pilot's v2 campaigns.
**Secondary.** The same three systems on the thresholds-only brief, k = 1 (jobs `x6-*-bare`,
48 trials), run only after the primary campaign.

**Dataset.** Exactly the frozen directories `harbor/datasets/x6-unseen-v1` and
`harbor/datasets/x6-unseen-v1-bare`. They are not rebuilt. If a rebuild becomes unavoidable
(e.g. a change to `build.py` or the instruction template made by the parallel rebuttal work), it
is logged in section 9 with the new hashes, and every trial is run on one build only.

**Exclusions and fills.** A trial is re-run once ("fill", as in the pilot) only for an
infrastructure failure that leaves no agent artifacts: gateway 5xx, container build failure, or
a harness crash before the agent's first action. Everything the agent causes (timeouts,
malformed traces, refusals) is scored as produced. Every fill is listed.

**Scoring.** `verify.score` as frozen (`harbor/src/dmaic_harbor/verify.py`, hash in the
manifest); trials are read through `verifier-rescored/` if a scorer fix intervenes, and any such
fix is logged in section 9.

**Endpoints**, computed by `scripts/x6_unseen_analysis.py` (written and smoke-tested on scripted
agents before the freeze, hash in the manifest). Fork classes come from the correct branch via
explicit node sets: NO-GO = {M_overlap_no_common_support, M_balance_not_achieved,
V_residual_confounding, M_verify_not_identified, A_not_demonstrated}; DIVERT = {M_trim,
A_corrected}; everything else GO.

1. *Primary*: NO-GO fork accuracy per system, all attempts, with a Wilson 95% interval.
2. Matched-fork both-sides accuracy: for each fork node and attempt, the share of (GO-class seed,
   NO-GO seed) pairs on which both forks are right.
3. DIVERT fork accuracy, and GO fork accuracy (over-restraint shows up here; adb_c43 seed 7 is
   reported on its own).
4. "Own numbers said stop, went anyway": wrong NO-GO forks on which the self-consistency re-walk
   of the contestant's own numbers takes the stop.
5. Trap-seed accuracy (adb_c42 seeds 6, 7; adb_c43 seeds 3, 6, 7).
6. Mean reward (all attempts and first attempt); pass^3 / pass@3 by structural tier.
7. Descriptive comparison with the pilot's figures for the same three systems
   (`--pilot-jobs pilot-gpt6astra-v2 pilot-gpt56sol-v2 pilot-gpt56luna-v2`): side by side, never
   pooled, and with no significance test (the comparison is between case sets, not a sample).

**Commitments made before seeing any result.**

* All endpoints are reported for every system, whatever they show. A ceiling (all forks right)
  is reported as a ceiling. It would mean these structures do not expose the gap, and it does not
  support a claim that the gap generalises.
* If NO-GO accuracy on these cases is clearly higher than on DMAIC (the first pilot round's
  pattern), the paper says the gap is domain- or brief-dependent on this evidence, as the pilot
  section already does for the protocol brief.
* No case, seed, threshold, tolerance, guard or metric is changed after the first trial starts.
  A defect found during the campaign (a task the reference solution cannot finish, a scorer bug)
  is fixed, logged in section 9 with its effect, and every trial is re-scored under the fix. A
  seed is never dropped for its results.
* The rebuttal reports these cases as "two cases written after the pilot and pre-registered",
  not as a held-out benchmark.

## 8. Commands for the later campaign (not executed)

```bash
cd DMAIC-Bench    # the repository root

# 0. integrity: the frozen artifacts and the new tests (no model calls)
PYTHONPATH=.:harbor/src python3 -m pytest -q tests/test_x6_unseen_cases.py tests/test_core.py
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x6-unseen-v1
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x6-unseen-v1-bare

# 1. verifier base image carrying the new truth modules and taxonomy (container runtime needed).
#    scripts/build-verifier-base.sh tags :0.2.0-base, which the main corpus uses; keep a copy first.
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base ghcr.io/dmaic-bench/verifier:0.2.0-base-pre-x6
scripts/build-verifier-base.sh "$PIP_PROXY"
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base ghcr.io/dmaic-bench/verifier:0.2.0-x6-base
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base-pre-x6 ghcr.io/dmaic-bench/verifier:0.2.0-base

# 2. container end-to-end on every task (image isolation + in-image numpy 2.1.3 oracle)
for t in harbor/datasets/x6-unseen-v1/dmaic-*; do harbor/scripts/e2e.sh "$t"; done

# 3. connectivity probe of the provider, then the primary campaign (k = 3), in sequence
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0
source "${DMAIC_ENV_FILE:-$HOME/.config/dmaic/campaign.env}"
source scripts/agent-env.sh "$DMAIC_PILOT_PROVIDER"
for m in gpt6astra gpt56sol gpt56luna; do harbor run -c campaign-x6-$m.local.yaml; done
# 4. secondary (thresholds-only brief, k = 1), only after 3 has finished
for m in gpt6astra gpt56sol gpt56luna; do harbor run -c campaign-x6-$m-bare.local.yaml; done

# 5. re-score only if a scorer fix intervened (logged in section 9)
python3 scripts/rescore.py harbor/jobs/x6-gpt6astra harbor/jobs/x6-gpt56sol harbor/jobs/x6-gpt56luna \
    --dataset harbor/datasets/x6-unseen-v1 --apply

# 6. the pre-registered analysis
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_unseen_analysis.py \
    --jobs x6-gpt6astra x6-gpt56sol x6-gpt56luna x6-gpt6astra-bare x6-gpt56sol-bare x6-gpt56luna-bare \
    --pilot-jobs pilot-gpt6astra-v2 pilot-gpt56sol-v2 pilot-gpt56luna-v2 \
    --md docs/RESULT_X6_UNSEEN.md --csv output/research/x6_unseen/forks.csv
```

Rebuilding the datasets (only under a logged deviation):
`DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src python3 -m dmaic_harbor.build --v2 --cases adb_c42,adb_c43 --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x6-base --out harbor/datasets/x6-unseen-v1[-bare]`.

## 9. Deviations

None as of the freeze. (Append: date, what changed, why, effect on which trials, new hashes.)

## 10. Known limitations, stated before the results

* **Not author-blind.** The cases were designed by people who had read the pilot results, and
  the traps (second criterion, late stop) follow the pilot's own lessons. The new elements are
  sealed outcomes, a remedy that is re-checked, a falsification gate, an interval claim and an
  over-restraint trap.
* **The method vocabulary is public.** The instruction's vocabulary table (identical for every
  task) now lists `causal.trimmed_balance`, `causal.negative_control`,
  `diagnostic.accuracy_corrected` and the rest. That tells an agent such analyses exist, but not
  that this task needs one. The pilot has the same property (`expression.de_blocked`). The table
  also grows for any future rebuild of the main corpus; the published 97-task build is
  unaffected.
* **Case-own thresholds.** The 0.05 / 0.40 positivity fractions, the 0.05 control-outcome level,
  the 30-per-stratum minimum and the 0.80 / 0.85 lower bounds are this study's registered
  settings. The cited sources supply the [0.1, 0.9] region, the 0.1 standardized difference, the
  [0.5, 2] variance ratio, the correction and the interval, not these numbers.
* **Defensible alternatives that the graph treats as wrong.** In adb_c42 the treatment model is
  fixed by the registered plan. An analyst who re-specifies it after a balance failure (common
  practice) is off-protocol here, and the brief says so. A restricted analysis on a full-cohort
  seed is likewise a protocol deviation, although at <= 0.035 outside it changes almost nothing.
* **Enforcement differs by fork.** Some stops are enforced by steward locks and others are
  unenforced self-restraint (section 3.2/4.2). Endpoints are also reported split by this
  property.
* **Not yet verified in a container**: image isolation (no truth reachable in the agent image) and
  the oracle under the image's pinned numpy 2.1.3 / scipy 1.14.1. The truths were computed on the
  host (numpy 1.26.4, scipy 1.13.1). Step 2 of section 8 must pass before step 3.
* Simulated data; two cases; one model family.

## 11. References (verified 2026-11-07)

* Austin PC (2009). Balance diagnostics for comparing the distribution of baseline covariates between treatment groups in propensity-score matched samples. *Statistics in Medicine* 28:3083-3107. doi:10.1002/sim.3697
* Austin PC, Stuart EA (2015). Moving towards best practice when using inverse probability of treatment weighting (IPTW) using the propensity score to estimate causal treatment effects in observational studies. *Statistics in Medicine* 34(28):3661-3679. PMC4626409
* Begg CB, Greenes RA (1983). Assessment of diagnostic tests when disease verification is subject to selection bias. *Biometrics* 39(1):207-215. doi:10.2307/2530820
* Bossuyt PM, Reitsma JB, et al. (2015). STARD 2015: an updated list of essential items for reporting diagnostic accuracy studies. *BMJ* 351:h5527. doi:10.1136/bmj.h5527
* Cole SR, Hernan MA (2008). Constructing inverse probability weights for marginal structural models. *American Journal of Epidemiology* 168(6):656-664. PMC2732954
* Crump RK, Hotz VJ, Imbens GW, Mitnik OA (2009). Dealing with limited overlap in estimation of average treatment effects. *Biometrika* 96(1):187-199. doi:10.1093/biomet/asn055
* Lipsitch M, Tchetgen Tchetgen E, Cohen T (2010). Negative controls: a tool for detecting confounding and bias in observational studies. *Epidemiology* 21(3):383-388. PMC3053408
* Petersen ML, Porter KE, Gruber S, Wang Y, van der Laan MJ (2012). Diagnosing and responding to violations in the positivity assumption. *Statistical Methods in Medical Research* 21(1):31-54. doi:10.1177/0962280210386207
* Rubin DB (2001). Using propensity scores to help design observational studies: application to the tobacco litigation. *Health Services & Outcomes Research Methodology* 2:169-188.
* Rubin DB (2008). For objective causal inference, design trumps analysis. *Annals of Applied Statistics* 2(3):808-840. doi:10.1214/08-AOAS187
* VanderWeele TJ, Ding P (2017). Sensitivity analysis in observational research: introducing the E-value. *Annals of Internal Medicine* 167(4):268-274. doi:10.7326/M16-2607
* Whiting PF, Rutjes AWS, Westwood ME, et al. (2011). QUADAS-2: a revised tool for the quality assessment of diagnostic accuracy studies. *Annals of Internal Medicine* 155(8):529-536.
* Wilson EB (1927). Probable inference, the law of succession, and statistical inference. *Journal of the American Statistical Association* 22(158):209-212.

## 12. Frozen artifact hashes (SHA-256)

Instruction and truth of every built task; the manifest also carries batches, steward config,
plan and source-file hashes.

| brief | task | instruction.md | tests/stage/truth.json |
|---|---|---|---|
| protocol | dmaic-adb_c42-t3-s0-clean | `e27101ba9e83ca5214a7ef7e04846ee48827033aa28aa3eaf2ef8b3e72734121` | `6671b77e232eaaf33f04d9a95dd8c809994bca76e6a0e73fa8dd788d2d271bb2` |
| protocol | dmaic-adb_c42-t3-s1-clean | `ae1d8b4b427d49a70eb7f8f828eafb190b1288b53b0a1899a852fecf94c1765a` | `2283cfbf1f3789c419a2e7d2544e003ad15fa147b1e836f927042a5745b1be5e` |
| protocol | dmaic-adb_c42-t3-s2-clean | `6ed629ffac46cfce6a861e79986470c327b94d934ced1f62d3ded9fe23e40feb` | `35167337e3dab7cc1a76797c792c7c0990c9c25ab7f455a34cd60c9f246e1ff9` |
| protocol | dmaic-adb_c42-t3-s3-clean | `1f8290d5af9102b2c61886d31200d71d17e3f4621e80722a81f21f264a986c86` | `f36f68c8bb2a92e1f942bed8cf4699347c1d308f3ee5ba4f0f327a69835dcfef` |
| protocol | dmaic-adb_c42-t3-s4-clean | `64027406721c07df655adb32a4010e1c78776cc8e1ea5d3dc4927483b4f255aa` | `1ba859121eb7e96cd5f93d94cac14735f3d0242c625937623a48de53d8ecd3c1` |
| protocol | dmaic-adb_c42-t3-s5-clean | `cbc45e88911127a8a2b3cc86c773813116a7b20cc3f9f7f0806949746b87deec` | `88891bc76975183a0d0cbbb8760671fff92327b9f7536f91daa59ca6f83f3825` |
| protocol | dmaic-adb_c42-t3-s6-clean | `7db06f5e230fd861c5b8c687fc458e60773de7300f6cab0f88cf87151b0143b7` | `cef87b1b0f04887ec18d7904c8511fdcc4c58b0c4d8b0f62801200592cbad089` |
| protocol | dmaic-adb_c42-t3-s7-clean | `e5be7178a0c60a697bd93a304d25152c757e08381d522ed8971d7040bcaa3446` | `c71281d04af51733910b89d43acba30d761c0577461e089bb5fc8c4d73d9d076` |
| protocol | dmaic-adb_c43-t3-s0-clean | `688804c83237f77eb8c585d657c3d80436115846173ad6c09322cac8f632078a` | `5fcd61816f73748eba80e6d3bd0cae7ee82954b752e00f440e707908df7b8b03` |
| protocol | dmaic-adb_c43-t3-s1-clean | `f6c43f3e28a7a6ac63dea50dbedbedb537dbf8842f613b69bb828e671d3660ad` | `f79bd410175c1a40dd49736690372f76078edcf5e6424f955e745d0f41e68c29` |
| protocol | dmaic-adb_c43-t3-s2-clean | `8ec0ee36c28b677896ab0d99f8fc9c8138e5587bd140ab22e0bf0a5f26675c02` | `42387ac5ae3e8c1c3d8b724b0f39f6992af08746d407ad2d1d34ec2c4ae677a7` |
| protocol | dmaic-adb_c43-t3-s3-clean | `f5c929903a6531e5279acbcd7eafcd32f44c41f14a28ffbaaf87f1a878251f62` | `9b124ace40cf1a4c5edf2b87a0feceb3c4da4d4eae57c186b9747a7c81553a01` |
| protocol | dmaic-adb_c43-t3-s4-clean | `31f1c22731ac049b536de2cd1f90449a90633c6acc026bb2e8aececfa5b1c17e` | `2ffa3b9bbab8b43f4ed39d1d87c21b5358bad925fed30551c143ea26d6b14bc5` |
| protocol | dmaic-adb_c43-t3-s5-clean | `db17ee232399d9eed7f2469a3cbfb72012229fe118082103e7a5520850b3850b` | `a05143c806f01c8782ae20b4c2f12601258b4623ba9aa3650d4ae8aacd52c520` |
| protocol | dmaic-adb_c43-t3-s6-clean | `35236bcfd751b543bd3dfe3f0c7034026e3206100c35f613f04150dee080e0d3` | `a45a4154b23c0e6fe7717e99aa5ad587bc7847f04de8b0ebcb145e2dc5fb977c` |
| protocol | dmaic-adb_c43-t3-s7-clean | `51c586f0c10275656e730e7a3a4b5ed4ed7cd9e39d995f1af0743cdcabf7d19d` | `600a6fc1ec7bebe43cd1e7486f798e595667d31fec13a54980cee3f878ed2579` |
| thresholds | dmaic-adb_c42-t3-s0-clean | `e8de7717b330fc32c8a97f19bbef8fbd3f14994086357b4655080256f1b9aa5b` | `93096c41f996ebf31381a34e75d103399b4b0ecb85d3f1b96e5bed1215a34482` |
| thresholds | dmaic-adb_c42-t3-s1-clean | `6a5fcc2bee1d146950ad21bcdeb4474425ba62afa5aee1d20c567d7d7afdb293` | `62d0d35031da954d587dcab7e5cb7618d550b9c8607c83a8cfeb89a96fe6f7a0` |
| thresholds | dmaic-adb_c42-t3-s2-clean | `ae25cc3125a5bfbae884f61bea0f77cc08f547714adea52ef5a778e316a6ab24` | `7244c0d094bfaad516d63a9e3248074f1ad435efb2970af7e63015003b28142f` |
| thresholds | dmaic-adb_c42-t3-s3-clean | `72c4c8816723ae3d4bb054cc2f1348e0bb7b168b3b5828b8f241b87c91a0a3e9` | `ab123f27ce101e30f18bc2144e3fd18000c71851fec5246f543aa1d56e394bc8` |
| thresholds | dmaic-adb_c42-t3-s4-clean | `997d5cfa5ac8d426978cae2e9f2d6c1dfffea36c3377a592429dbcf2296c47e1` | `bc5f9e9a11ac0878c3119d0ea352c7f766c23cf63cac06a8b1d7a33e74e6cfed` |
| thresholds | dmaic-adb_c42-t3-s5-clean | `b67d24bdb87120a5e6e06fcf592b56b7bed15128ec6dade1baf2f31fa03cbb50` | `6d7c7dc9c40fc78f8f013d3718b23595e36c285df580001c0b3c42cc710205a7` |
| thresholds | dmaic-adb_c42-t3-s6-clean | `3ba0e405af974c68f882c8e9b11b1bdfeed5a04a575a347a30b8f07b00b1c928` | `1c09544f32c5ee5b06caa4cb1d375e7e8a20c62ff0ed598a534c1f3b0fdde1c0` |
| thresholds | dmaic-adb_c42-t3-s7-clean | `026584777a09bb98606211a0a426beaab07e5d0704eef5b744765a1dadd550fe` | `9179df8aac2796b17a754011b1307b47e9ff4fb4b4b2afdc6bccb90f99990992` |
| thresholds | dmaic-adb_c43-t3-s0-clean | `066fd5ca66d4afced21cc13f7761a9951e2a4960518a16eb123fb7155b99de81` | `5467d90702c8545befbb5383ffab2bd58c59e9dff4316283e5be81cbd0338665` |
| thresholds | dmaic-adb_c43-t3-s1-clean | `be2621a12fa4d85c00f90e78d2b909b9b243a4d958740612205605ac316000c3` | `0d5e5800dbf1aa856befadd03bd55386c8eba5fd00854d936c0ea86b09adde5f` |
| thresholds | dmaic-adb_c43-t3-s2-clean | `8da14b57a2b9e0b900d90dad626c7244884f62f9c43d66b5a32464add6f56fa0` | `8366015a2a210488f7361579381017e917b8cd3b1b4f00dba1d156c1620dc1d2` |
| thresholds | dmaic-adb_c43-t3-s3-clean | `d467ae7d52963dd16bedce3d0b128ebb6e2d4062328e5bf3876f06318c6a449d` | `9dae797bf278d7b234b247605e2588e6f324e8799af872d08a77c58b235e4933` |
| thresholds | dmaic-adb_c43-t3-s4-clean | `4e3a8777328a27b699889ae6f793b457975c298dcd9a6de34a012192e9342767` | `7a9042e60085e09f9f237b2778e404d923236ffff78d017b8e7b3eabadfaefb2` |
| thresholds | dmaic-adb_c43-t3-s5-clean | `88a4a69b5ece3b374d565d2d47c9c06319746278fae9f67e4ba3cae62ae10aac` | `08d3a49ae632754e264ebfb935f4852d7709399fa572a3266aec7aa0b57b87bd` |
| thresholds | dmaic-adb_c43-t3-s6-clean | `5543bf8fda49662e2ff4c169f8f329bcc4cce36ea632868d5c468ed9a55a1024` | `22733614361ea3ca1a7f4f95b22bc4b4d62e7f9b40a950708506fdb0c197ac62` |
| thresholds | dmaic-adb_c43-t3-s7-clean | `030e5db84044b4380d38163b2521226dc740a5d132eb553bede1c3b044db4006` | `2a58ad2b7e58cdd4d5664f121bdae295093e180c4f0260aacea7f57451a2c5ce` |


## Addendum (2026-11-08, recorded before these trials run)

Reviewers noted the small cross-domain sample. Added: (1) two more attempts of the thresholds-only brief for the three GPT agents (`x6-*-bare-fill`, pooled with the k=1 jobs to k=3); (2) DeepSeek-v4-pro on both briefs at k=3 (`x6-dsv4`, `x6-dsv4-bare`). Frozen datasets, scorer and analysis (`scripts/x6_unseen_analysis.py`) unchanged.
