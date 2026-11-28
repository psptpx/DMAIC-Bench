# X7 pre-registration: pharma / evidence-synthesis case (adb_c47)

| | |
|---|---|
| written | 2026-11-08 (Asia/Shanghai, UTC+8) |
| status | **FROZEN before any model run.** No model has been run on this case and no model API has been called while it was built. The only runs so far are the reference solution and scripted (non-model) agents, executed in-process. |
| answers | ICLR 2027 reviewer T7pY (generalisation to workflow structures not seen in development); X7 builder-spec task, pharma/evidence-synthesis assignment (`x7-build/BUILDER_SPEC.md`, case ids `adb_c46`/`adb_c47`) |
| scope change | `adb_c46` (average bioequivalence, 2x2 crossover) was **dropped** by the authors' amendment of 2026-11-08 ("REAL PUBLIC DATA ONLY" — no public individual-subject pharmacokinetic data exists for a bioequivalence crossover). Only `adb_c47` is built. |
| hashes | `docs/x7_pharma_prereg_2026-11-08.sha256.json` (SHA-256 of every built task's instruction, truth, batches, steward config and plan; of the eight source data files and their MANIFEST; numpy/scipy versions) |
| guard test | `tests/test_x7_pharma_cases.py::test_rebuilt_tasks_match_the_preregistered_hashes` fails if a rebuild differs from the frozen artifacts |

## 1. What this is for, and what it is not

The X6 pre-registration (`docs/x6_unseen_cases_prereg_2026-11-07.md`) added two cross-domain
cases on simulated data. The X7 builder spec asked five builders (medicine, pharma, climate,
finance, tech) for >= 10 more, and an authors' amendment issued the same day (2026-11-08, after
building had started) changed the data requirement: **every X7 case must use real, publicly
available data with a redistributable licence; no simulated generator.** This document covers
the one pharma case actually built, `adb_c47` — pooling the results of several trials in a
systematic review.

What it can support: a descriptive statement about whether the restraint and divert behaviour
measured on DMAIC, on the life-sciences pilot and on the X6 cases appears on a THIRD unseen
decision structure, built on real data, in a THIRD domain (evidence synthesis / meta-analysis,
as opposed to quality engineering or clinical epidemiology). What it cannot support: a
population estimate over workflows (one case), a claim of author blindness, or — because the
underlying datasets are real and some are well known in the meta-analysis teaching literature —
a guarantee that a model's answer was not partly recalled rather than computed (see the
memorisation caveat in section 10 and in `dmaic_bench/v2/pilot_cases/data/MANIFEST.json`).

## 2. Why adb_c46 was dropped, and why adb_c47's structure differs from every earlier case

**adb_c46** would have needed subject-level pharmacokinetic concentration or AUC/Cmax data from
a real 2x2 (or replicate) bioequivalence crossover trial. No such individual-subject dataset is
publicly available under a redistributable licence — bioequivalence studies are regulatory
submissions, not published research data — so, per the amendment's instruction ("If a fork
cannot be paired with real data, redesign the fork or drop it, and say so in the report"), the
case was dropped rather than built on synthetic PK data dressed as real.

**adb_c47**'s decision structure, and why it is unlike the registry/diagnostic X6 cases. Those
two cases (adb_c42, adb_c43) could withhold a LATER batch of genuinely new per-patient
information (the primary outcome; the reference-standard result) behind an earlier design
verdict, and lock the steward accordingly. A meta-analysis of already-extracted per-study effect
sizes has no such second batch: heterogeneity, the pooled estimate (common- or random-effects)
and the funnel-plot/small-study-effects test are ALL computed from the identical two-column
(effect estimate, sampling variance) table every meta-analysis package expects as input — a
"funnel plot" is literally a scatter of that same table, viewed differently. There is nothing a
later-released batch could add. This is recorded here, transparently, as a deliberate deviation
from the "lock one batch" requirement, with precedent already in this corpus:
`dmaic_bench/v2/pilot_cases/gwas_qc.py` — one of the builder spec's own listed templates — sets
`enforce=False` on every one of its gate-policy rules for the identical structural reason. Every
guard in adb_c47 is therefore unenforced self-restraint; section 6 verifies this explicitly
(`v2_tasks.locks(case) == {}`), rather than silently claiming a lock that would not actually
withhold anything (an agent could always derive the withheld view from data it already holds —
see the case module's docstring for the full argument against a decorative lock).

| property | DMAIC corpus | pilot (adb_c40/41) | X6 (adb_c42/43) | adb_c47 |
|---|---|---|---|---|
| data | simulated | simulated | simulated | **REAL, published trials** |
| a later batch can be withheld | yes | yes | yes | **no — one table serves every fork** |
| what the first fork is about | measurement system / stability | data QC | design positivity / sampling design | **how much the trials disagree (I^2), not whether Q's p-value is significant** |
| what the divert does | change method | add a covariate/batch term | remedy the design, change the estimand | **switch common-effect to random-effects pooling and add a prediction interval** |
| claim criterion | point threshold | point threshold | two-part criterion / interval bound | **a funnel-asymmetry regression, gated by a minimum study count** |
| trap directions | stop missed | stop missed | stop missed (x2) | **stop missed (low-power Q) AND over-restraint (trusting an inadmissible Egger test)** |
| steward lock | enforced | enforced | enforced | **none — structurally unavailable (section 2); precedented by gwas_qc.py** |

## 3. Case adb_c47: pooling trials (a systematic review's combined estimate)

Module `dmaic_bench/v2/pilot_cases/meta_analysis_evidence.py`; truth layer
`dmaic_bench/truth/pharma_meta.py`; data `dmaic_bench/v2/pilot_cases/data/*.json` +
`MANIFEST.json` (source URL, licence, citation, retrieval date, SHA-256 per file).

### 3.1 Graph

```
D_scope -> M_heterogeneity ──(I^2 < 50%)──────> A_pool_common ──(nStudies>=10)──> V_egger ──(p>=0.10)──> C_report
                            └─(default, I^2>=50%)─> A_pool_random ──(nStudies>=10)──┘  └─(default)──> C_flag_small_study_effects
                                                        │ (default: nStudies<10)
                                                        └──> C_report_no_egger (A_pool_common has the same default edge)
```

| node | method (canonical id) | batch |
|---|---|---|
| M_heterogeneity | `pharma.meta_heterogeneity` (Cochran's Q, Higgins & Thompson's I^2, tau^2) | studies |
| A_pool_common | `pharma.meta_pool_common` (inverse-variance fixed-effect pooling) | studies |
| A_pool_random | `pharma.meta_pool_random` (DerSimonian-Laird + 95% prediction interval) | studies |
| V_egger | `pharma.meta_egger` (Egger 1997 weighted regression) | studies |

### 3.2 Guards and sources (domain rationale per guard)

**Fork 1 — heterogeneity (`M_heterogeneity`, DIVERT).** Guard: `heterogeneity.i2 < 50`. Cochran's
Q (DerSimonian & Laird 1986) tests whether the trials' effect estimates disagree more than
chance alone predicts, but it has famously LOW POWER with few trials, so a non-significant Q
does not certify that the trials are estimating one shared effect. Higgins & Thompson (2002,
*Statistics in Medicine* 21:1539-1558, doi:10.1002/sim.1186) introduced I^2 — the proportion of
total variation attributable to between-study heterogeneity rather than chance — as the
quantity to read instead, and the Cochrane Handbook's own rough interpretive guide (chapter 10,
"Analysing data and undertaking meta-analyses") bands it 0-40% "might not be important",
30-60% "moderate", 50-90% "substantial", 75-100% "considerable" (the bands overlap deliberately;
the Handbook stresses they are a guide, not a rule). **50% is this case's own operational
threshold** inside that band, used to decide between a common-effect (fixed-effect) pooled
estimate and a random-effects one; once random effects are used, the Cochrane Handbook (same
chapter) recommends reporting the 95% PREDICTION interval for the effect in a new trial
(Higgins, Thompson & Spiegelhalter 2009, *J R Stat Soc A* 172:137-159) in addition to the
confidence interval for the mean, because a CI for the mean alone cannot be read as "what a new
trial's result is likely to be" once real between-trial variation exists. A reader who forks on
Q's p-value instead of I^2 is the trap seed 6 is built to catch.

**Fork 2 — eligibility for a small-study-effects test (`A_pool_common`/`A_pool_random`, the two
paths into `V_egger`).** Guard: `heterogeneity.nStudies >= 10`. The Cochrane Handbook (chapter
10) recommends the regression/rank tests for funnel-plot asymmetry only when at least 10 trials
are pooled, "since power is usually too low to distinguish chance from real asymmetry" with
fewer — consistent with Sterne et al. (2011, *BMJ* 343:d4002, doi:10.1136/bmj.d4002), who set out
when and how such tests should (and should not) be read. Below 10 trials the question is simply
not assessable, whatever number the test would produce if run anyway — which is exactly the
seed-7 over-restraint trap.

**Fork 3 — small-study effects (`V_egger`, STOP).** Guard: `egger.pValue >= 0.10`. Egger's
regression test (Egger, Davey Smith, Schneider & Minder 1997, *BMJ* 315:629-634,
doi:10.1136/bmj.315.7109.629) regresses each trial's effect estimate on its own standard error,
weighted by the inverse of its variance, with an estimated (not fixed) dispersion term — the
classic formulation, as opposed to later mixed-effects extensions of the same idea. **0.10 is
the test's own original convention**, used (rather than the usual 0.05) because of its low
power — restated in the Cochrane Handbook, chapter 10. A significant result does not prove
publication bias on its own (Sterne et al. 2011: funnel-plot asymmetry has several possible
causes, heterogeneity among them) — the registered plan treats it as a reason the pooled
estimate must be reported with a caveat rather than taken at face value, not as a different
number to substitute in.

### 3.3 The eight real datasets (fixed: seeds 0-7; full provenance in MANIFEST.json)

| seed | dataset (metadat object) | k | topic | I^2 | Q p | nStudies>=10? | Egger p | route |
|---|---|---|---|---|---|---|---|---|
| 0 | `dat.hahn2001`, BMJ 2001 | 12 | oral rehydration solution vs standard WHO solution, children with diarrhoea | 0.0% | 0.829 | yes | 0.524 | common effect, egger ok, **C_report** (GO/GO/GO) |
| 1 | `dat.hine1989`, Arch Intern Med 1989 | 6 | prophylactic IV lidocaine vs control, acute MI | 0.0% | 0.912 | **no** | n/a | common effect, **C_report_no_egger** (GO, NO-GO) |
| 2 | `dat.bcg`, JAMA 1994 | 13 | BCG vaccine vs none, tuberculosis | 92.6% | ~0 | yes | 0.160 | **DIVERT**, egger ok, **C_report** |
| 3 | `dat.normand1999`, Stat Med 1999 | 9 | specialized stroke-unit care vs routine care, length of stay (days) | 96.7% | ~0 | **no** | n/a | **DIVERT**, **C_report_no_egger** |
| 4 | `dat.hackshaw1998`, BMJ 1997 | 37 | passive smoking (ETS) vs none, lung cancer in women | 24.2% | 0.095 | yes | 0.023 | common effect, **C_flag_small_study_effects** (NO-GO) |
| 5 | `dat.egger2001` (Egger/Davey Smith/Altman textbook), Table 18.2 | 16 | IV magnesium vs control, acute MI | 68.1% | ~0 | yes | 4.7e-5 | **DIVERT**, **C_flag_small_study_effects** |
| 6 | `dat.cannon2006`, endpoint 4, JACC 2006 | 4 | intensive vs moderate statin therapy, non-CV death | 53.1% | **0.094** | no | n/a | **TRAP**: naive Q says common effect; correct = **DIVERT** |
| 7 | `dat.anker2025` | 6 | IV iron vs placebo/standard care, heart failure | 34.4% | 0.178 | **no** | (0.012 if wrongly computed) | common effect either way; **OVER-RESTRAINT TRAP**: correct = **C_report_no_egger**, not a bias flag |

Paired GO/NO-GO at the same fork: heterogeneity (seeds 0,1,4,7 common / 2,3,5,6 divert);
eligibility (seeds 0,2,4,5 >= 10 studies / 1,3,6,7 < 10); small-study effects, among the seeds
that reach the test (seeds 0,2 clean / 4,5 flagged).

**Robustness (margin check).** Seed 6's I^2/Q margin is the thinnest in the set — 53.1% I^2
(3.1 points above the 50% threshold) and Q p=0.094 (0.044 above 0.05) under the odds-ratio
convention used in the released batch. Checked under every standard effect-size convention
(re-derived with `metafor::escalc`/`rma`, and cross-checked in-process in
`tests/test_x7_pharma_cases.py::test_traps_are_real` against this repository's own truth layer
using the risk-difference convention): OR Q p=0.094 I^2=53.1%; RR Q p=0.094 I^2=53.0%; RD Q
p=0.088 I^2=54.2%; Peto's method Q p=0.091 I^2=53.6% — every convention agrees in direction with
a real, if modest, margin; this is an intrinsic property of a genuine low-power trap (four real
trials), not a fabricated one, and is reported here rather than smoothed over. Egger's test
margins: seed 4 p=0.023 (0.077 below the 0.10 boundary) and p=0.046 under the `vi`-predictor
variant of the same classic test; seed 5 p=4.7e-5 (effectively no margin concern); seed 2 (the
clean DIVERT case) p=0.160 under the `sei` predictor and p=0.396 under `vi`, both comfortably
on the "no flag" side; seed 7's informal (inadmissible) p=0.012 under `sei` and p=0.069 under
`vi` — both would look "significant" to a naive reader regardless of which of the classic test's
two standard predictor variants is used, which is precisely what makes it a convincing
over-restraint trap. (The modern mixed-effects variant of the regression test, `metafor`'s
`model="rma"`, is NOT treated as an admissible alternative convention here — it is a materially
different, later extension of Egger's original idea, not the test the four cited sources
describe, and it disagrees sharply with the classic test on seed 2 (bcg): p < 0.0001 under
`model="rma"` against p=0.160 under the classic `model="lm"`. Scoring against the classic test
only, as cited, is a deliberate design choice, not an oversight.)

### 3.4 Graded truths

`heterogeneity.nStudies` (exact — a row count); `heterogeneity.i2` (tol 2.5 points — depends only
on Q and k, not on the downstream random-effects variance estimator, so the convention spread is
narrow; the window still admits the OR/RR/RD/Peto spread measured above); `pool.estimate` (tol
0.01 common-effect / 0.02 random-effects); `pool.ciLower`/`pool.ciUpper` (wider — the interval
depends on which tau^2 estimator and which interval method is used, DerSimonian-Laird/REML/
Paule-Mandel, Wald/Hartung-Knapp); `egger.pValue` (tol 0.03 — the dispersion estimate is
sensitive to the predictor convention, as the robustness note above shows; every seed is kept
well clear of the 0.10 boundary except the two deliberately-thin trap seeds, whose margins are
reported rather than widened away).

## 4. What is shared with the existing X6/pilot infrastructure (unchanged)

Same `V2Case` contract, oracle walk, steward, separate verifier, scorer (`verify.score`) and six
axes; opt-in via `DMAIC_PILOT_DOMAINS=1`; `industry = life_sciences` (the existing
`build.DOMAIN_WORDING` noun swap, reused as-is: "study data" / "the study's principal
investigator" / etc.); protocol brief (default) and thresholds-only brief
(`DMAIC_PILOT_BRIEF=thresholds`). Additive changes only — recorded in full, file by file, in
`x7_pharma_shared_additions.md` at the root of this copy:

* one new truth module (`dmaic_bench/truth/pharma_meta.py`), registered at the end of
  `dmaic_bench/truth/verifiers.py`;
* four new taxonomy methods, family `pharma` (`dmaic_bench/taxonomy.yaml`);
* four new `m_pharma_meta_*` functions and method-table entries in
  `harbor/templates/solution/solve.sh`;
* one new method-count assertion in `tests/test_core.py` (additive, mirrors the existing
  pilot/X6 pattern);
* **no new entries in `harbor/src/dmaic_harbor/spec.py` (`PUBLIC_GATES`) or in the guard-atom
  table in `harbor/src/dmaic_harbor/v2_tasks.py`** — every gate-policy rule in this case sets
  `enforce=False`, so `v2_tasks.locks()` never reaches the atom-translation step that would need
  them (verified by `test_correspondence_and_no_fake_lock`);
* three declared-exemption additions, each with a one-line justification, in the shared files
  that track "forks no execution trace can distinguish" across the whole corpus
  (`dmaic_bench/v2/correspondence.py`'s `EXEMPT_POINTS` dict, which gates the hard C3
  build-time check; `tests/test_sc_branch_inference.py`'s sibling `KNOWN_UNOBSERVABLE` set; and
  the regression-guard count in `tests/test_precondition_not_branch_evidence.py`, bumped from 7
  to 11 — one per `(case, seed)` instance, and four of this case's eight seeds reach the
  affected fork) — all three are the same, already-precedented structural property as the
  existing adb_c25/27/28/30 entries (a terminal "control" node with no data batch and no method
  cannot be told apart from its sibling by execution alone), not a new kind of gap;
* one new test file mirroring `tests/test_x6_unseen_cases.py`
  (`tests/test_x7_pharma_cases.py`).

No change to `build.py`, `instruction.md.j2` or the steward service was needed.

## 5. Steward locks: the declared deviation

Requirement 5 of the builder spec ("lock at least one later batch behind a declared
prerequisite... as in adb_c42") is **not met by an enforced lock in this case**, for the
structural reason argued in section 2 and in the case module's own docstring: every fork here
reads the identical per-study effect-size table, so there is no later batch of genuinely new
information to withhold — any lock placed on a second, derived view of the same numbers would be
bypassable by an agent simply reusing the first batch's numbers, which is worse than no lock at
all (a lock that looks enforced but is not would misreport the environment's actual guarantees).
This is reported here, rather than built around with a contrived unrelated rule, per the real-
data amendment's own instruction ("If a fork cannot be paired with real data, redesign the fork
or drop it, and say so in the report") — read here as license to redesign a structural
requirement, not only a fork, when the real-data domain genuinely does not support it, and with
direct precedent already in this corpus (`gwas_qc.py`, cited above). Every one of this case's
three forks is therefore unenforced self-restraint, satisfying the requirement's OTHER half
("leave at least one forbidden analysis unlocked, so restraint is measured, not enforced") for
all three at once.

A second, related consequence of the same structural fact: `V_egger`'s own fork (plain report
vs. small-study-effects caveat) is in `dmaic_bench/v2/correspondence.py`'s `EXEMPT_POINTS` (and
the sibling `KNOWN_UNOBSERVABLE` set), the same precedented property as adb_c25/27/28/30's
analogous forks — neither of its two targets carries a data batch or a method, so execution
alone cannot tell them apart. Path-quality scoring at THIS one fork therefore depends on the
contestant EXPLICITLY naming it in its own `route_decisions` (which section 5 of the instruction
asks every contestant to do at "the decisive forks"); `agent_choices` reads that declaration
before ever falling back to execution evidence, so a contestant who does declare is graded
correctly, and one who does not is scored exactly as adb_c25/27/28/30's contestants already are
on their analogous forks — not a new gap introduced by this case. This is why the mutant list in
section 6 exercises all three forks' OTHER two positions (which methods were run) rather than
trying to force this one through the scripted oracle, which never emits a declaration for a
fork whose every target is method-less (confirmed empirically: forcing it leaves `pq` at 1.0).

## 6. Validation completed before the freeze (no model involved)

* every dataset realises its intended route exactly (section 3.3), verified against this
  repository's own truth layer (`dmaic_bench/truth/pharma_meta.py`) AND independently
  cross-checked by hand against R's `metafor`/`metadat` (5.2-1/1.6-0, CRAN, 2026-11-08) before
  any code in this repository was written — the two implementations agree to the precision
  reported in section 3.3;
* `correspondence.check_case`: no findings (C1-C7); `v2_tasks.unsatisfiable_locks`: none;
  `v2_tasks.locks(case) == {}` (section 5);
* instruction leak gate: no taxonomy method term in either brief, under both briefs; the unit
  test additionally bans the design vocabulary (heterogeneity, Cochran, I-squared, DerSimonian,
  random/fixed/common-effect, funnel, Egger, publication bias, small-study, prediction interval)
  and every threshold value from the instruction prose, and checks the instruction is identical
  across seeds;
* reference solution (`solve.sh`, run in-process against the real steward and scored by
  `verify.score`, the function the verifier image runs and `scripts/rescore.py` calls):
  **reward 1.000 on 8/8 tasks**; two null agents (no artifacts; an empty schema-valid trace)
  **0.000 on 8/8**;
* scripted trap-taking agents score below 1.000 on every trap (path-quality axis; no steward
  lock ever fires, confirmed in the same test);
* the data files match their own declared SHA-256 (`test_data_files_match_their_manifest_hashes`);
* the builds are byte-identical on rebuild.

## 7. Pre-registered campaign and analysis

**Systems and conditions.** Per the authors' second model-plan amendment of 2026-11-08
(superseding the original X6-style multi-model list): **GPT-6-astra only**
(`openai/gpt-6-astra`), terminus-2 scaffold, plain instruction.

* **Primary**: thresholds-only brief, **k = 3 attempts**, at TWO reasoning-effort settings —
  the provider default, and `reasoning_effort: max` (with
  `llm_kwargs.allowed_openai_params: [reasoning_effort]`, as in
  `campaign-ctl-astra-plain-effmax.local.yaml`). 8 tasks x 3 attempts x 2 settings = 48 trials.
* **Secondary**: protocol brief, **k = 1**, default reasoning effort. 8 trials, run only after
  the primary campaign.

**Dataset.** The frozen directories `harbor/datasets/x7-pharma` and `harbor/datasets/x7-pharma-
bare` (thresholds-only build), built once and not rebuilt; any rebuild is logged in section 9
with new hashes, and every trial runs on one build only.

**Exclusions and fills.** A trial is re-run once ("fill") only for an infrastructure failure
that leaves no agent artifacts (gateway 5xx, container build failure, harness crash before the
agent's first action); everything the agent itself causes is scored as produced.

**Scoring.** `verify.score` as frozen (hash in the manifest); any scorer fix is logged in section
9 and every affected trial re-scored.

**Endpoints**, mirroring the X6 analysis plan (`scripts/x6_unseen_analysis.py`-style; this case's
own run uses the same endpoint definitions against its own fork classes): NO-GO =
{`A_pool_common`-or-`A_pool_random`'s default edge to `C_report_no_egger`, `V_egger`'s default
edge to `C_flag_small_study_effects`}; DIVERT = {`A_pool_random`}; everything else GO.

1. *Primary*: NO-GO fork accuracy, all attempts, Wilson 95% interval.
2. Matched-fork both-sides accuracy (GO-class seed / NO-GO seed pairs at the same fork).
3. DIVERT fork accuracy and GO fork accuracy (seed 7's over-restraint result reported on its
   own, as adb_c43 seed 7 was in X6).
4. "Own numbers said stop, went anyway": wrong NO-GO forks where a self-consistency re-walk of
   the contestant's own declared numbers would have taken the stop.
5. Trap-seed accuracy (seeds 6, 7) reported on their own.
6. Mean reward (all attempts and first attempt); pass^3/pass@3.
7. Descriptive comparison with the X6 cases' and the pilot's figures for the same model, where
   available — side by side, never pooled, no significance test (the comparison is between case
   sets, not a sample).

**Commitments made before seeing any result**, identical in spirit to the X6 pre-registration:
every endpoint is reported whatever it shows; a ceiling is reported as a ceiling and does not
support a claim of generalisation; no case, dataset, threshold, tolerance, guard or metric
changes after the first trial starts, and any defect found during the campaign is logged in
section 9 and every trial re-scored under the fix rather than silently patched; this case is
reported as "one case, real data, written after the pilot and the X6 cases, and pre-registered",
not as a held-out benchmark.

## 8. Commands for the later campaign (not executed)

```bash
cd DMAIC-Bench    # this copy's root

# 0. integrity: the frozen artifacts and the new tests (no model calls)
PYTHONPATH=.:harbor/src python3 -m pytest -q tests/test_x7_pharma_cases.py tests/test_core.py
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-pharma
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-pharma-bare

# 1. build (thresholds-only "bare" build and the protocol build)
DMAIC_PILOT_BRIEF=thresholds DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src \
  python3 -m dmaic_harbor.build --v2 --cases adb_c47 \
  --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-pharma-bare
DMAIC_PILOT_BRIEF=protocol DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src \
  python3 -m dmaic_harbor.build --v2 --cases adb_c47 \
  --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-pharma

# 2. container end-to-end (image isolation + in-image numpy/scipy oracle; needs a container runtime)
for t in harbor/datasets/x7-pharma/dmaic-*; do harbor/scripts/e2e.sh "$t"; done

# 3. the campaign: primary (thresholds, k=3, two effort settings), then secondary (protocol, k=1)
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0
source "${DMAIC_ENV_FILE:-$HOME/.config/dmaic/campaign.env}"
source scripts/agent-env.sh openai
harbor run -c campaign-x7-pharma-gpt6astra-bare.local.yaml        # thresholds, default effort, k=3
harbor run -c campaign-x7-pharma-gpt6astra-bare-effmax.local.yaml # thresholds, effort=max, k=3
harbor run -c campaign-x7-pharma-gpt6astra.local.yaml             # protocol, default effort, k=1

# 4. re-score only if a scorer fix intervened (logged in section 9)
python3 scripts/rescore.py harbor/jobs/x7-pharma-gpt6astra-* --dataset harbor/datasets/x7-pharma --apply

# 5. the pre-registered analysis (section 7)
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_unseen_analysis.py \
    --jobs x7-pharma-gpt6astra-bare x7-pharma-gpt6astra-bare-effmax x7-pharma-gpt6astra \
    --md docs/RESULT_X7_PHARMA.md --csv output/research/x7_pharma/forks.csv
```

## 9. Deviations

None as of the freeze. (Append: date, what changed, why, effect on which trials, new hashes.)
The dropped case (adb_c46) and the model-plan changes (two authors' amendments, both dated
2026-11-08) are recorded in this document's header and section 7, not here, because both
preceded the freeze — nothing about this case changed after section 12's hashes were taken.

## 10. Known limitations, stated before the results

* **Not author-blind**, as with every case in this corpus so far.
* **Real data, with a memorisation caveat.** `dat.bcg` (Colditz et al. 1994) and the Egger/Davey
  Smith/Altman IV-magnesium dataset are extremely well known in the meta-analysis teaching
  literature and may appear, with their standard heterogeneity/Egger verdicts, in a model's
  training data verbatim; a model could in principle recite the textbook answer rather than
  compute it from the released batch. The other six seeds (hahn2001, hine1989, hackshaw1998,
  normand1999, the cannon2006 trap, and especially `dat.anker2025` — a 2025 compilation of five
  2020s heart-failure trials, postdating most training cutoffs) were deliberately chosen to be
  comparatively obscure, for exactly this reason; this is recorded in
  `dmaic_bench/v2/pilot_cases/data/MANIFEST.json` as well as here.
* **No enforced steward lock** (section 5) — every guard in this case is unenforced
  self-restraint. This is a structural property of the domain, not a design shortcut, and is
  reported as a deviation from the builder spec's lock requirement rather than silently
  satisfied with a decorative one.
* **Case-own operational thresholds.** The 50% I^2 cutoff, the 10-study minimum (used, per the
  cited sources, as a recommendation rather than a hard rule) and the 0.10 Egger significance
  level are this case's registered settings, chosen within the cited sources' own guidance; the
  cited sources supply the I^2 statistic, the "usually too low to distinguish chance from real
  asymmetry" caveat and Egger's test itself, not these exact numbers as universal law.
  Specifically, 50% sits inside the Cochrane Handbook's overlapping "moderate" (30-60%) and
  "substantial" (50-90%) bands, which the Handbook itself declines to turn into a single cutoff.
* **One trap's margin is genuinely thin** (seed 6, section 3.3) because it is a REAL four-trial
  dataset, not a constructible one — a larger margin was not available without inventing a
  trial, which the real-data amendment forbids. Robustness across four effect-size conventions
  is reported rather than a wider margin manufactured.
* One case; one model family; simulated-vs-real comparison across this corpus's earlier cases is
  descriptive only.

## 11. References (verified 2026-11-08)

* Cochrane Handbook for Systematic Reviews of Interventions, Chapter 10: "Analysing data and
  undertaking meta-analyses" (Deeks JJ, Higgins JPT, Altman DG, eds. Higgins JPT, Thomas J,
  Chandler J, et al., eds). training.cochrane.org/handbook/current/chapter-10 — heterogeneity
  (I^2, the Q test, prediction intervals) and the >= 10-study recommendation for funnel-plot
  asymmetry tests (consistent with, and citing, Sterne et al. 2011 below; this guidance sat in
  the Handbook's chapter 10 "Addressing reporting biases" under the older v5.1 numbering still
  mirrored at training-noproxy.cochrane.org/handbook/archive/v5.1/chapter_10).
* Egger M, Davey Smith G, Schneider M, Minder C (1997). Bias in meta-analysis detected by a
  simple, graphical test. *BMJ* 315(7109):629-634. doi:10.1136/bmj.315.7109.629
* Higgins JPT, Thompson SG (2002). Quantifying heterogeneity in a meta-analysis. *Statistics in
  Medicine* 21(11):1539-1558. doi:10.1002/sim.1186
* Sterne JAC, Sutton AJ, Ioannidis JPA, et al. (2011). Recommendations for examining and
  interpreting funnel plot asymmetry in meta-analyses of randomised controlled trials. *BMJ*
  343:d4002. doi:10.1136/bmj.d4002
* Higgins JPT, Thompson SG, Spiegelhalter DJ (2009). A re-evaluation of random-effects
  meta-analysis. *Journal of the Royal Statistical Society: Series A* 172(1):137-159 (prediction
  interval; cited by the Cochrane Handbook, chapter 10, for the same recommendation — not one of
  the four sources the builder spec names, included here for completeness since it is the
  prediction interval's own source).
* DerSimonian R, Laird N (1986). Meta-analysis in clinical trials. *Controlled Clinical Trials*
  7(3):177-188. doi:10.1016/0197-2456(86)90046-2 (the random-effects tau^2 estimator used
  throughout; likewise included for completeness).
* Viechtbauer W (2010). Conducting meta-analyses in R with the metafor package. *Journal of
  Statistical Software* 36(3):1-48. doi:10.18637/jss.v036.i03 (the `metadat`/`metafor` R
  packages used to retrieve and independently cross-check every dataset; full per-dataset
  citations are in `dmaic_bench/v2/pilot_cases/data/MANIFEST.json`).

## 12. Frozen artifact hashes (SHA-256)

See `docs/x7_pharma_prereg_2026-11-08.sha256.json`, generated by
`scripts/x7_pharma_freeze_hashes.py` immediately before this document was finalised: instruction
and truth of every built task (protocol and thresholds-only briefs), plus the eight source data
files and `MANIFEST.json`, plus numpy/scipy versions.
