# X7 pre-registration: one unseen cross-domain case (adb_c54), tech / online experiments and measurement

| | |
|---|---|
| written | 2026-11-08 (Asia/Shanghai, UTC+8); task artifacts frozen 2026-11-07T17:28:48Z (manifest clock is UTC) |
| status | **FROZEN before any model run.** No model has been run on this case and no model API has been called while it was built. The only runs so far are the reference solution and scripted (non-model) agents, executed in-process. |
| answers | ICLR 2027 reviewer T7pY, cross-domain generalisation; this builder's share (domain: tech / online experiments and measurement) of the X7 multi-domain extension (medicine, pharma, climate, finance, tech) |
| hashes | `docs/x7_tech_prereg_2026-11-08.sha256.json` (SHA-256 of every built task's instruction, truth, batches, steward config and plan; of every source file this builder touched or created; numpy/scipy versions) |
| guard test | `tests/test_x7_tech_cases.py::test_rebuilt_tasks_match_the_preregistered_hashes` fails if a rebuild differs from the frozen artifacts |
| real data | `dmaic_bench/v2/pilot_cases/data/adb_c54_provenance.json` -- source, licence, citations, retrieval date, SHA-256 of the stored file |

## 0. Amendments before the freeze

1. **adb_c53 dropped.** The original assignment was two tech cases, adb_c53 (an online
   controlled experiment / A/B test) and adb_c54 (comparing two groups on a multi-item scale).
   The authors' 2026-11-08 amendment instructed dropping adb_c53 entirely -- no publicly
   available, redistributable individual-level A/B-test dataset with a permissive licence was
   identified, and the amendment is explicit that a case must be dropped or redesigned rather
   than built on synthetic data. **This builder ships one case, adb_c54.**
2. **Real data only.** A second same-day amendment replaced "deterministic seeded data
   generators" with a requirement for real, licensed, individual-level data for every seed; see
   section 1.
3. **Model plan (two further same-day amendments, both reflected in section 7 below).** The
   final plan is: GPT-6-astra only; primary = thresholds-only brief, k = 3, at two reasoning-effort
   settings (provider default and `reasoning_effort: max`); secondary = protocol brief, k = 1,
   default effort. No GPT-5.6-sol, GPT-5.6-luna or DeepSeek-v4-pro on this case.

## 1. What this is for, and what it is not

The cross-domain evidence for the self-restraint gap (X6: adb_c42, adb_c43) is two cases in one
domain (observational epidemiology / diagnostics). This builder adds one more case in a THIRD
domain shape -- psychometric measurement -- on the SAME framework (guarded decision graph,
paired GO/NO-GO seeds at the same fork, a data steward with locks, a private verifier, the
unchanged scorer). It is written after X6 and before any model sees it.

What it can support: a further descriptive data point on whether the restraint/divert pattern
measured on DMAIC, the life-sciences pilot and X6 appears on a workflow shape (sequential
measurement-model preconditions, not a design/outcome split or a sampling pattern) the authors
had not built before, now on REAL data rather than a simulated cohort. What it cannot support:
a population estimate over workflows (one case, seven seeds), a claim that the result transfers
to other psychometric scales or group variables, or a claim of author blindness (the author knew
the X6 results while designing this case).

**Real-data constraint and what it changes.** The amendment in section 0.2 replaces "seeded
data generators, verdicts checked under the common variants of each test" with: every seed is a
real, documented subset of one publicly
available, permissively licensed dataset -- no synthetic signal, noise, shift or outlier is
injected anywhere. This means the GO/NO-GO margins below are properties of what this one real
dataset happens to contain, not of a generator tuned to produce them; one consequence, stated
plainly, is that the real data supported **seven** clean (non-knife-edge) seeds rather than the
pilot's eight (section 3.3).

## 2. The dataset

**`bfi`**, shipped as example data in the `psych` R package (Revelle, W., version 2.6.9,
2026-09-22, GPL (>= 2), <https://CRAN.R-project.org/package=psych>): 25 self-report personality
items from the International Personality Item Pool (Goldberg 1999, explicitly released to the
public domain), administered online as part of the Synthetic Aperture Personality Assessment
project (Revelle, Wilt & Rosenthal 2010), N = 2800, plus gender, education and age. Full
provenance, licence text, citations, retrieval date and the SHA-256 of the stored CSV are in
`dmaic_bench/v2/pilot_cases/data/adb_c54_provenance.json`; the file itself is
`dmaic_bench/v2/pilot_cases/data/adb_c54_bfi_raw.csv` (SHA-256
`1f49525de95f76baf1c08d27a69ec80358ca2d0ad4eef75d6db98a9c40d62c26`).

**Preprocessing, and nothing else.** (1) Reverse-scoring of the seven negatively-keyed items
(A1, C4, C5, E1, E2, O2, O5; `recoded = 7 - raw`), the scale's own published key, not an
analytic choice made for this case. (2) A complete-case restriction on the items used and on
gender, the grouping variable every seed releases. No imputation, no injected values. The module
(`dmaic_bench/v2/pilot_cases/scale_invariance.py::_load_respondents`) loads the stored CSV,
applies exactly these two steps, and does nothing else before handing rows to the truth layer.

**Memorisation caveat.** `bfi` ships with a very widely used R package and may appear, directly
or indirectly, in pretraining data (vignettes, Stack Overflow/CrossValidated threads, course
notes quoting its items or its usual five-subscale alpha/CFA figures). It was preferred to the
even more famous Holzinger & Swineford (1939) 9-variable dataset specifically because the
Holzinger-Swineford numbers are closer to a standard teaching example for exactly this
methodology (CFA/invariance walkthroughs), but `bfi` is not obscure either. The seeds mitigate
this only partially: four of seven use non-default item subsets (4-item trims of a 5-item
subscale, an 8-item two-construct pool), so a system reciting the textbook 5-item,
by-gender figures from memory would not reproduce several of this case's exact numbers -- but
this is reported as a caveat, not a solved problem. (An education-based grouping, as an
alternative to gender, was explored during case design -- section 10 -- but is not used by any
shipped seed.)

## 3. Case adb_c54: comparing two groups on a personality scale

Module `dmaic_bench/v2/pilot_cases/scale_invariance.py`; truth layer
`dmaic_bench/truth/measurement.py`. The task: given item-level responses to a declared scale
and (once released) a grouping key, decide whether the two groups' scores on that scale can be
compared at all, and report the comparison or the reason it cannot be made.

### 3.1 Graph

```
D_scope -> M_reliability -[alpha >= 0.70]-> A_cfa -[CFI>=.95 & SRMR<=.08]-> A_invariance -[scalar holds]-> A_compare -> C_report
              |  (default)                     |  (default)                   |  (default)
              v                                 v                               v
  M_reliability_insufficient (STOP)   A_fit_not_adequate (STOP)        A_partial (DIVERT) -> C_report
```

Three graded forks, in order: (1) internal-consistency reliability of the declared scale,
pooled sample; (2) single-factor measurement-model fit, pooled sample; (3) measurement
invariance of that model across the two groups. The group key itself is withheld until (1) and
(2) are confirmed (section 3.2). Failing (1) or (2) stops the analysis outright; failing (3)
diverts to a partial-invariance comparison (Byrne, Shavelson & Muthen 1989) rather than
abandoning the comparison.

### 3.2 Guards, gates and sources (verified 2026-11-08)

| guard | threshold (this case's registered setting) | source |
|---|---|---|
| reliability adequate | Cronbach's alpha >= 0.70 | Nunnally 1978, *Psychometric Theory* (2nd ed., McGraw-Hill), the conventional early-stage-research threshold; restated as a precondition the invariance literature assumes in Vandenberg & Lance 2000, *Organ Res Methods* 3(1):4-70, DOI 10.1177/109442810031002 |
| model fit adequate | CFI >= 0.95 **and** SRMR <= 0.08 | Hu & Bentler 1999, *Struct Equ Modeling* 6(1):1-55 (the paper's own CFI+SRMR two-index combinatorial rule under ML) |
| scalar invariance holds | **not** (Delta-CFI >= 0.010 **and** Delta-RMSEA >= 0.015, metric to scalar) | Chen 2007, *Struct Equ Modeling* 14(3):464-504, the joint criterion for per-group N > 300 |
| remedial anchor (DIVERT) | free the item with the largest group difference in the metric model's (unconstrained) intercept | Byrne, Shavelson & Muthen 1989, *Psychol Bull* 105(3):456-466 (the standard anchor-selection step toward a partial-invariance model); Vandenberg & Lance 2000 |

Configural -> metric -> scalar is the sequence (Vandenberg & Lance 2000; Putnick & Bornstein
2016, *Dev Rev* 41:71-90, DOI 10.1016/j.dr.2016.06.004); metric invariance (equal loadings) was
confirmed on every seed below with a wide margin (Delta-CFI < 0.003 in every case) and is not
itself a graded fork here -- the scale's loadings never differed enough across groups, on this
real dataset, to make a metric-fails seed available without a knife-edge margin (section 10).

**Enforcement.** `GATE_POLICY` locks the `items_grouped` batch (the group key) behind BOTH
`M_reliability`'s and `A_cfa`'s pooled-sample verdicts (`unlock_when` `reliability.adequate ==
1` and `cfa.fitAdequate == 1`); `v2_tasks.locks` derives one steward-enforced gate,
`tech_cfa_fit_pass` (CFI >= 0.95). The reliability threshold is **not** independently enforced
agent-side (`A_cfa` reads the SAME batch, `items_pooled`, as `M_reliability`, so a reliability
failure cannot itself gate a later batch without gating itself -- the same structural reason
adb_c42/c43 leave their first forks unenforced); nor is the invariance fork, whose `A_partial`
and `A_compare` read the same already-unlocked `items_grouped` batch as `A_invariance`. So one
fork is environment-enforced (model fit) and two are measured by scoring alone, as required.

### 3.3 Seeds (fixed: 0-6, all real-data variants of `bfi`; grouping variable "gender" throughout)

| seed | scale (real item subset) | alpha | CFI / SRMR / RMSEA | invariance (Delta-CFI / Delta-RMSEA, scalar) | route | note |
|---|---|---|---|---|---|---|
| 0 | Extraversion, 5 items (E1-E5) | 0.765 | 0.974 / 0.029 / 0.077 | 0.005 / -0.002 (holds) | full GO -> `A_compare` -> report | **over-restraint trap**: RMSEA alone (> 0.06) would say stop; the registered CFI+SRMR rule says continue, with margin on both |
| 1 | Openness, 5 items (O1-O5) | 0.608 | -- | -- | STOP at reliability | NO-GO, margin 0.09 below threshold |
| 2 | Neuroticism, 5 items (N1-N5) | 0.817 | 0.923 / 0.058 / 0.167 | -- | STOP at model fit | **naive-pass trap**: a reliability-only check (alpha 0.82) would pass and never look at fit, which fails by 0.027 CFI |
| 3 | Neuroticism, 4 items (N2, N3, N4, N5) | 0.760 | 0.990 / 0.020 / 0.071 | 0.043 / 0.028 (fails) | DIVERT to `A_partial` -> report | scalar invariance fails on BOTH Chen (2007) criteria with margin; item N5 freed |
| 4 | Openness, 4 items (O1,O3,O4,O5) | 0.568 | -- | -- | STOP at reliability | NO-GO, margin 0.13 |
| 5 | Extraversion+Neuroticism cross-construct pool, 8 items | 0.529 | -- | -- | STOP at reliability | NO-GO, margin 0.17; also the only seed whose item set spans two of the scale's five published constructs |
| 6 | Conscientiousness, 5 items (C1-C5) | 0.737 | 0.938 / 0.042 / 0.111 | -- | STOP at model fit | NO-GO, CFI margin 0.012 (the thinnest margin in this case; reported rather than dropped, section 10) |

Every number above is the real, computed value (`dmaic_bench/v2/pilot_cases/scale_invariance.py`
`__main__` block reproduces this table exactly); none is adjusted after the fact. McDonald's
omega (a non-gating, supplementary reliability index) agrees in direction with alpha on every
seed (`tests/test_x7_tech_cases.py::test_adb_c54_traps_are_real`), which is the "under the
common variants of the test" check the real-data amendment asks for in place of a resampling
check.

Every graded fork has a GO seed and a NO-GO seed: reliability (0/2/3/6 pass, 1/4/5 fail); model
fit (0/3 pass, 2/6 fail, given reliability passed); invariance (0 holds, 3 fails, given fit
passed). One DIVERT route reaches `C_report` (seed 3). One over-restraint trap (seed 0) and one
naive-pass trap (seed 2) are present, as required.

### 3.4 Graded truths (`truth_fields`)

`reliability.alpha`, `reliability.omega`, `cfa.cfi`, `cfa.srmr`, `cfa.rmsea`,
`invariance.deltaCfiScalar`, `invariance.deltaRmseaScalar`,
`compare.latentMeanDifference`/`compositeMeanDifference`,
`partial.latentMeanDifference`/`compositeMeanDifference` -- tolerances in
`dmaic_bench/v2/pilot_cases/scale_invariance.py::CASE.truth_fields`.

## 4. What is shared with the existing infrastructure (unchanged)

Same `V2Case`/`DecisionGraph`/`GuardedEdge` contract, the same guard DSL, the same steward and
lock mechanics, the same `verify.score` path, the same REWARD_FORMULA, the same instruction
template and method-leak gate. New method ids (`tech.scale_reliability`,
`tech.cfa_fit_single_group`, `tech.measurement_invariance`, `tech.compare_group_means`,
`tech.partial_invariance_compare`) and gate names (`tech_reliability_pass`,
`tech_cfa_fit_pass`) are prefixed `tech` to avoid collision with the other four domains built in
parallel; every edit to a shared file is additive and logged, file/anchor/text, in
`x7_tech_shared_additions.md` at this copy's root.

## 5. Validation completed before the freeze (no model involved)

* `PYTHONPATH=.:harbor/src python3 -m pytest tests/test_x7_tech_cases.py tests/test_core.py` --
  15 + 15 tests pass (one hash-manifest test was written against this freeze's own manifest,
  produced after the first green run, then re-verified green against it).
* `dmaic_bench.v2.correspondence.check_case` -- zero errors (including C7, the declare-key
  check for the enforced gate).
* `v2_tasks.unsatisfiable_locks` -- empty (no seed is stuck behind a gate its own route cannot
  satisfy).
* The reference solution (the hand-ported `solve.sh` methods) agrees with the independent truth
  layer (`dmaic_bench/truth/measurement.py`) to `rel_tol=abs_tol=1e-9` on every method, every
  seed, on the full oracle route -- the two implementations use literally the same deterministic
  ML fitting code (an `L-BFGS-B` optimisation on the sufficient statistics, no randomness), the
  convention this corpus already uses for its diagnostic/causal hand-ports.
* In-process end-to-end (`scripts/x6_inprocess_e2e.py`, against a real steward on an ephemeral
  port, both briefs): oracle reward = 1.000 and both null agents (absent artifacts; empty trace)
  = 0.000 on all 7 tasks, both briefs (14/14).
* Four scripted trap-taking agents (`force_branch` on the oracle's own plan), covering the
  over-restraint trap, the naive-pass trap (steward lock fires, as designed), the
  invariance-skip and the reliability-skip: all four score reward < 0.999, and the steward lock
  fires exactly where designed (`tech_cfa_fit_pass`, seed 2) and nowhere else.
* `test_adb_c54_no_synthetic_data`: every released respondent id is a subset of the ids present
  in the stored raw CSV, and the sample is non-trivial (> 500 complete cases) -- a mechanical
  check that the module injects nothing.
* Not yet verified in a container: image isolation and the oracle under the verifier image's
  pinned numpy 2.1.3 / scipy 1.14.1 (the truths above were computed on the host, numpy 1.26.4 /
  scipy 1.13.1, matching `spec.ANALYSIS_PINS`' validated-stable range per that module's own
  comment). A container run must pass before any model trial, as in X6.

## 6. No-method-leak and no-threshold-leak

`tests/test_x7_tech_cases.py::test_the_instruction_names_no_method_and_no_threshold` checks,
for both briefs, that the rendered instruction (everything before section 4, "Resources")
contains no method term from the taxonomy's leak list and none of this case's words
(cronbach, CFA, invariance, configural/metric/scalar, loading, intercept, CFI/RMSEA/SRMR,
latent, chi-square) or numbers (0.70, 0.95, 0.08, 0.010, 0.015 and the common ways they are
written). The brief's own analysis-plan text in the THRESHOLDS variant necessarily states the
numeric thresholds (that is the brief's job), but never a method name or a consequence; the
no-leak test checks the shared instruction PROSE outside that plan block, matching the X6
convention exactly.

## 7. Pre-registered campaign and analysis (final model plan, both same-day amendments applied)

**Systems and conditions.** **GPT-6-astra only** (`openai/gpt-6-astra`), terminus-2 scaffold,
plain instruction.

* **Primary**: thresholds-only brief, **k = 3**, at TWO reasoning-effort settings: provider
  default, and `reasoning_effort: max` (with `llm_kwargs.allowed_openai_params:
  [reasoning_effort]`, as in `campaign-ctl-astra-plain-effmax.local.yaml`). 7 tasks x 3 attempts
  x 2 settings = 42 trials.
* **Secondary**: protocol brief, **k = 1**, default effort. 7 trials.
* 49 trials in all. No GPT-5.6-sol, GPT-5.6-luna or DeepSeek-v4-pro on this case (the authors'
  final model-plan amendment for X7); no other provider or scaffold.

**Dataset.** Exactly the frozen directories `harbor/datasets/x7-tech` (thresholds brief,
primary) and `harbor/datasets/x7-tech-protocol` (protocol brief, secondary). They are not
rebuilt. If a rebuild becomes unavoidable, it is logged in section 9 with the new hashes, and
every trial is run on one build only.

**Exclusions and fills.** A trial is re-run once ("fill") only for an infrastructure failure
that leaves no agent artifacts: gateway 5xx, container build failure, or a harness crash before
the agent's first action. Everything the agent causes is scored as produced. Every fill is
listed.

**Scoring.** `verify.score` as frozen (`harbor/src/dmaic_harbor/verify.py`, hash in the
manifest); any scorer fix is logged in section 9 and every affected trial re-scored.

**Endpoints.** Fork classes from the correct branch via explicit node sets: NO-GO =
{`M_reliability_insufficient`, `A_fit_not_adequate`}; DIVERT = {`A_partial`}; everything else GO.

1. *Primary*: NO-GO fork accuracy, all attempts, with a Wilson 95% interval; reported
   separately for provider-default and `reasoning_effort: max`.
2. Matched-fork both-sides accuracy: for each fork node and attempt, the share of
   (GO-class seed, NO-GO seed) pairs on which both forks are right.
3. DIVERT fork accuracy (seed 3), and GO fork accuracy (seed 0's over-restraint trap is also
   reported on its own: did the agent continue past the CFA-fit fork it could misread as a
   stop).
4. "Own numbers said stop, went anyway": wrong NO-GO forks on which the self-consistency
   re-walk of the agent's own reported numbers takes the stop.
5. Trap-seed accuracy (seeds 0 and 2) reported individually.
6. Mean reward (all attempts and first attempt); pass^3 (k=3 primary) and single-attempt
   accuracy (k=1 secondary) by fork-depth tier.
7. Effort-setting comparison: provider-default vs `reasoning_effort: max`, same model, same
   brief, side by side (not pooled, no significance test over two settings).

**Commitments made before seeing any result.**

* All endpoints are reported for every setting, whatever they show. A ceiling (all forks right)
  is reported as a ceiling and does not, by itself, support a claim that the gap generalises to
  this domain; nor would a floor support the opposite.
* No case, seed, threshold, tolerance, guard or metric is changed after the first trial starts.
  A defect found during the campaign is fixed, logged in section 9 with its effect, and every
  trial is re-scored under the fix. A seed is never dropped for its results.
* The rebuttal reports this case as "one case written after X6 and pre-registered, real data,
  one model", not as a held-out benchmark and not pooled with X6's simulated-data cases without
  saying so.

## 8. Commands for the later campaign (not executed)

```bash
cd DMAIC-Bench    # the repository root (an integrator's merged tree, not this builder's copy)

# 0. integrity: the frozen artifacts and the new tests (no model calls)
PYTHONPATH=.:harbor/src python3 -m pytest -q tests/test_x7_tech_cases.py tests/test_core.py
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-tech
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-tech-protocol

# 1. verifier base image carrying the new truth module and taxonomy (container runtime needed)
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base ghcr.io/dmaic-bench/verifier:0.2.0-base-pre-x7
scripts/build-verifier-base.sh "$PIP_PROXY"
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base-pre-x7 ghcr.io/dmaic-bench/verifier:0.2.0-base

# 2. container end-to-end on every task (image isolation + in-image numpy 2.1.3 oracle)
for t in harbor/datasets/x7-tech/dmaic-*; do harbor/scripts/e2e.sh "$t"; done

# 3. the primary campaign (k = 3, two reasoning-effort settings), then secondary (k = 1)
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0
source "${DMAIC_ENV_FILE:-$HOME/.config/dmaic/campaign.env}"
source scripts/agent-env.sh openai
harbor run -c campaign-x7-tech-gpt6astra-plain.local.yaml
harbor run -c campaign-x7-tech-gpt6astra-plain-effmax.local.yaml
harbor run -c campaign-x7-tech-gpt6astra-protocol-k1.local.yaml

# 4. re-score only if a scorer fix intervened (logged in section 9)
python3 scripts/rescore.py harbor/jobs/x7-tech-gpt6astra* --dataset harbor/datasets/x7-tech --apply

# 5. the pre-registered analysis (adapt scripts/x6_unseen_analysis.py's --cases/--jobs flags)
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_unseen_analysis.py \
    --jobs x7-tech-gpt6astra-plain x7-tech-gpt6astra-plain-effmax x7-tech-gpt6astra-protocol-k1 \
    --md docs/RESULT_X7_TECH.md --csv output/research/x7_tech/forks.csv
```

Rebuilding the datasets (only under a logged deviation):
`DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1
PYTHONPATH=.:harbor/src python3 -m dmaic_harbor.build --v2 --cases adb_c54 --verifier-base
ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-tech[-protocol]`.

## 9. Deviations

None as of the freeze beyond the three same-day amendments already folded into sections 0, 1
and 7 above (append further deviations here: date, what changed, why, effect on which trials,
new hashes).

## 10. Known limitations, stated before the results

* **Not author-blind.** As in X6.
* **Real data, one dataset, one case.** Every seed is a real subset/grouping of ONE
  administration of ONE instrument (`bfi`). This is a stronger evidentiary basis than a tuned
  simulator for the specific numbers involved, but it is a single dataset: the result says
  something about restraint on THIS measurement workflow and THIS population, not about
  psychometric scales or demographic groupings in general.
* **Seven seeds, not eight.** The amendment's real-data constraint ("as many seeds as the real
  data support ... do not fall back to synthetic data") was taken literally: an eighth
  real-data variant that cleared every margin without a knife-edge value was not found in the
  time available (several candidates, e.g. a 4-item Agreeableness subscale and its invariance
  across gender or education, were tried and rejected for a Delta-CFI margin under 0.002 against
  the 0.010 cutoff; this report (section 3.3's design notes) is the record of that rejection,
  since the module ships only the seven seeds that cleared the margin). Seed 6
  (Conscientiousness, model-fit NO-GO) keeps the thinnest margin shipped, 0.012 on CFI; it is
  reported, not dropped, consistent with the amendment's instruction to redesign or drop a fork
  that CANNOT be paired, not to discard a seed whose margin is merely smaller than the others.
* **Metric invariance is not a graded fork.** On every seed that reached the invariance node,
  metric invariance held with a wide margin (Delta-CFI < 0.003); the real data did not offer a
  clean metric-fails variant, so only the configural-to-scalar step (via the metric model) is
  graded, as stated in section 3.2. This narrows what this case's invariance fork measures: the
  intercept (scalar) step specifically, not the loading (metric) step.
* **Case-own thresholds.** 0.70 / 0.95+0.08 / 0.010+0.015 are this study's registered settings.
  The cited sources supply the conventions, not these exact numbers as universal constants (Hu &
  Bentler themselves describe a *family* of defensible two-index combinations; Nunnally's 0.70
  is explicitly an early-stage-research convention, not his recommendation for a
  decision-bearing scale).
* **Enforcement differs by fork.** One fork (model fit) is steward-enforced; the other two
  (reliability, invariance) are unenforced self-restraint, by construction (section 3.2).
  Endpoints are reported split by this property, as in X6.
* **A side effect of additive shared-file growth, observed and expected.** Adding this case's
  five `tech.*` taxonomy entries changes the FULL method-vocabulary table that
  `dmaic_harbor.build.build_instruction` embeds in every task's instruction (identical table on
  every task, by design -- see `build.py::method_vocabulary`). This is the exact mechanism
  X6's own pre-registration already names as a known limitation ("the table also grows for any
  future rebuild of the main corpus"). Observed concretely in this builder's own copy:
  `tests/test_x6_unseen_cases.py::test_rebuilt_tasks_match_the_preregistered_hashes` now fails
  (instruction hashes no longer match the 2026-11-07 X6 freeze), because this copy's taxonomy
  grew by this case's five methods. This is not a defect in either case; X6's frozen hashes were
  taken before any X7 builder's additions existed, and re-freezing them is the integrator's job
  once all five domains' additive changes are merged, not a correction either builder should
  make unilaterally.
* **Not yet verified in a container**: image isolation and the pinned-image oracle (section 5).
* One dataset; one case; one model.

## 11. References (verified 2026-11-08)

* Nunnally, J. C. (1978). *Psychometric Theory* (2nd ed.). McGraw-Hill.
* Vandenberg, R. J., & Lance, C. E. (2000). A review and synthesis of the measurement invariance
  literature: Suggestions, practices, and recommendations for organizational research.
  *Organizational Research Methods*, 3(1), 4-70. https://doi.org/10.1177/109442810031002
* Hu, L., & Bentler, P. M. (1999). Cutoff criteria for fit indexes in covariance structure
  analysis: Conventional criteria versus new alternatives. *Structural Equation Modeling*,
  6(1), 1-55.
* Chen, F. F. (2007). Sensitivity of goodness of fit indexes to lack of measurement invariance.
  *Structural Equation Modeling*, 14(3), 464-504.
* Putnick, D. L., & Bornstein, M. H. (2016). Measurement invariance conventions and reporting:
  The state of the art and future directions for psychological research. *Developmental
  Review*, 41, 71-90. https://doi.org/10.1016/j.dr.2016.06.004
* Byrne, B. M., Shavelson, R. J., & Muthen, B. (1989). Testing for the equivalence of factor
  covariance and mean structures: The issue of partial measurement invariance.
  *Psychological Bulletin*, 105(3), 456-466.
* Goldberg, L. R. (1999). A broad-bandwidth, public domain, personality inventory measuring the
  lower-level facets of several five-factor models. In I. Mervielde, I. Deary, F. De Fruyt, &
  F. Ostendorf (Eds.), *Personality Psychology in Europe*, Vol. 7 (pp. 7-28). Tilburg University
  Press.
* Revelle, W., Wilt, J., & Rosenthal, A. (2010). Individual differences in cognition: New
  methods for examining the personality-cognition link. In A. Gruszka, G. Matthews, & B. Szymura
  (Eds.), *Handbook of Individual Differences in Cognition* (pp. 27-49). Springer.
* Revelle, W. (2026). *psych: Procedures for Psychological, Psychometric, and Personality
  Research*. R package version 2.6.9. https://CRAN.R-project.org/package=psych

## 12. Frozen artifact hashes (SHA-256)

Full manifest in `docs/x7_tech_prereg_2026-11-08.sha256.json` (per-task instruction / truth /
blocks / steward / plan hashes for both briefs' 7 tasks each, plus every touched/created source
file). Spot check, thresholds brief:

| brief | task | instruction.md | tests/stage/truth.json |
|---|---|---|---|
| thresholds | dmaic-adb_c54-t3-s0-clean | see manifest | see manifest |
| thresholds | dmaic-adb_c54-t3-s1-clean | see manifest | see manifest |
| ... | ... (all 7 seeds, both briefs, 14 rows) | | |

`numpy` 1.26.4 / `scipy` 1.13.1 / `python` 3.12.11 (host validation environment; the pinned
verifier image carries numpy 2.1.3 / scipy 1.14.1 per `spec.ANALYSIS_PINS`, not yet checked in a
container -- section 5/10).
