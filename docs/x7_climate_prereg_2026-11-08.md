# X7 unseen cross-domain cases: climate / weather / hydrology (pre-registered 2026-11-08)

Written AFTER the X6 unseen cross-domain cases (adb_c42, adb_c43; docs/x6_unseen_cases_prereg_2026-11-07.md)
and BEFORE any model sees adb_c48 or adb_c49. Reviewer T7pY (ICLR 2027) asked whether the
self-restraint gap holds on unseen, non-DMAIC workflow structures outside the two life-sciences
cases; this is the climate/weather/hydrology slice of the >= 10-case cross-domain extension
(five builders, five domains; this document covers only the two cases assigned to the climate
domain: adb_c48, adb_c49).

## 1. What this is for, and what it is not

Same framework as adb_c42/adb_c43: a guarded decision graph whose edges are guards over real,
data-conditioned results; paired GO/NO-GO seeds at the same fork; a data steward that releases
batches and enforces some locks and not others; a private verifier; the unchanged scorer
(`verify.score`). What is new here is the THIRD domain (weather-station climatology and
extreme-value design levels) and, per the authors' amendment of 2026-11-08, REAL public data in
place of a seeded generator. This is not a held-out benchmark; it is reported as two cases
written for this reviewer question and pre-registered before any trial.

## 2. Why real data, and why these two cases could not use the originally suggested sources

The amendment ("AMENDMENT 2026-11-08: REAL PUBLIC DATA ONLY") replaced "deterministic seeded
data generators" with real, licensed, redistributable public data, with provenance recorded per
file. For adb_c48 (station trend) the obvious source, NOAA's GHCN-Daily, is reachable from this
build environment (via the NOAA Open Data Dissemination mirror on AWS, `noaa-ghcn-pds`) and was
used directly. For adb_c49 (design-level/return-period estimation) the two natural real
annual-peak-flow sources -- the USGS NWIS peak-flow web service and the UK National River Flow
Archive -- were both unreachable: `.gov`/`.usgs.gov` domains did not resolve through this
environment's outbound network at all (confirmed against several other `.gov` domains, not
specific to USGS), and every NRFA data endpoint returned a Cloudflare bot-management challenge
page rather than data, even with a browser user agent. Rather than fabricate a flow series, we
used the real sea-level and wind-speed annual-maxima datasets bundled with the CRAN package
`ismev` -- the companion software to Coles (2001), the case's own method citation -- which are
the same statistical object (an i.i.d. block maximum of an environmental hazard variable,
checked for trend/dependence, then fit by a GEV for a return level) and are literally the
textbook's own worked examples. This substitution is recorded in
`dmaic_bench/v2/pilot_cases/data/adb_c49/PROVENANCE.md`.

**Memorization caveat.** Port Pirie, Fremantle, Venice and the Hartford/Albany wind series
(adb_c49) are named textbook examples reproduced in many papers and course notes; a model may
have seen their numbers or Coles' own stated conclusions during training. Winnemucca AP, NV
(adb_c48, seed 2) is occasionally discussed in the homogenization literature as an example of an
early/mid-20th-century airport move, though far less famous than the sea-level series. New York
Central Park -- the single cleanest, strongest real signal we found for a combined
break-and-dependence station in 26 screened GHCN-Daily stations -- was deliberately NOT used for
this reason; the six stations actually used (Eureka SD, Pocahontas AR, Winnemucca AP NV, Nevada
City CA, Lawrence KS, Riverside Fire Stn 3 CA) are ordinary HCN/COOP stations unlikely to be
individually recognisable. This is reported as a caveat on the results, not a reason to avoid
real data, per the amendment.

## 3. Case adb_c48: a weather station's real temperature record, and whether it trends

**Module**: `dmaic_bench/v2/pilot_cases/station_trend.py`. **Industry**: process_industry
(coarse bucket; the real field is climatology). **y_type**: continuous.

### 3.1 Graph

```
D_scope -> M_length --[nYears >= 30]--> M_homogeneity --[pettittP >= 0.05]--> A_indep_direct --[indepP >= 0.05]--> A_trend ----------> C_report
   |                       \                                  \                       \--[else, DIVERT]--> A_trend_modified --> C_report
   |                        \--[else, DIVERT]--> (longer segment)
   |                                              A_indep_adjusted --[indepP >= 0.05]--> A_trend ----------> C_report
   |                                                       \--[else, DIVERT]--> A_trend_modified --> C_report
   \--[else, default]--> M_length_insufficient (STOP)
```

Three graded forks: **M_length** (record usable at all), **M_homogeneity** (the record's own
circumstances, apart from climate, did not shift its average level -- DIVERT: restrict to the
longer undisturbed segment), and the **independence** check (dependence between consecutive
years -- DIVERT: Hamed & Rao 1998's variance-corrected trend test), the last instantiated twice
(`A_indep_direct` on the direct branch, `A_indep_adjusted` on the restricted-segment branch) so
that each predecessor of the fork is a distinct, independently-gradeable node (mirrors
`causal.iptw_balance`/`causal.trimmed_balance` in adb_c42). One STOP route
(`M_length_insufficient`); two DIVERT-capable forks.

### 3.2 Guards and their sources (domain rationale)

* **`length.nYears >= 30`.** WMO-No. 1245 (2020) and the climatological-normal literature treat
  30 years as the standard period over which a climate statistic is stable enough to report; we
  apply the same floor to the length of series a trend is estimated from (WMO-No. 1203, 2017,
  "Guidelines on the Calculation of Climate Normals" fixes 30 years for the normals period
  itself). *Why it matters*: a trend estimated from a short, noisy record is unstable regardless
  of what its p-value says, and 30 years is the field's own working minimum for treating a
  station-year series as climatologically informative. The per-year 90%-of-days floor is this
  case's own registered setting (not from a cited source).
* **`homogeneity.pettittPValue >= 0.05`** (Pettitt change-point test, cross-checked against the
  Alexandersson 1986 SNHT statistic computed alongside it). *Why it matters*: a station
  relocation, instrument change or siting change can shift a series' average level by itself,
  with nothing to do with climate; a plain trend test cannot tell that shift apart from a real
  trend (WMO-No. 1245, 2020, "Guidelines on Homogenization"; Menne & Williams 2009, J. Climate
  22:1700-1717, on exactly this problem for temperature series, and the restrict-to-the-longer-
  segment remedy). A documented methodological alternative we did NOT adopt as this case's guard:
  Lund & Reeves (2002, J. Climate 15:2547-2554) note that a real smooth trend can itself drive a
  change-point statistic past its critical value, and recommend detrending before testing for a
  break; we test the raw series and let the trend step resolve what the break step does not,
  which is the simpler design the task directly specifies ("an inhomogeneity ... must be
  adjusted or the series split").
* **`independence.pValue >= 0.05`** (two-sided normal-approximation test on the lag-1
  autocorrelation of the ranks of the Sen-slope-detrended series -- Hamed & Rao 1998's own
  operationalisation). *Why it matters*: the ordinary Mann-Kendall variance formula assumes
  independent observations; Hamed & Rao (1998, J. Hydrol. 204:182-196) and Yue, Pilon, Phinney &
  Cavadias (2002, Hydrol. Process. 16:1807-1829) show that ignoring positive serial correlation
  overstates a trend's significance, and give the variance-correction and pre-whitening remedies
  respectively (we implement the former).

### 3.3 Seeds (real stations; see `data/adb_c48/PROVENANCE.md` for source/licence/citation/SHA-256)

| seed | station | window | length | homogeneity | independence | route |
|---|---|---|---|---|---|---|
| 0 | Eureka, SD | full (1909-2025, n=115) | GO | GO (p=0.291) | **NO-GO** (p=0.021) | DIVERT (modified trend) |
| 1 | Pocahontas, AR | full (1896-2023, n=122) | GO | **NO-GO** (p=5e-6) | GO (p=0.155, on the restricted segment) | DIVERT then plain trend |
| 2 | Winnemucca AP, NV | full (1878-2024, n=145) | GO | **NO-GO** (p=4e-4) | GO (p=0.299) | DIVERT then plain trend |
| 3 | Nevada City, CA | full (1894-2025, n=127) | GO | **NO-GO** (p<1e-4) | **NO-GO** (p=0.028, segment) | DIVERT, DIVERT |
| 4 | Eureka, SD | 2006-2023 only (n=16) | **NO-GO** | -- | -- | STOP |
| 5 | Pocahontas, AR | 1989-2023 only (n=34) | GO (margin 4) | GO (p=1.000) | GO (p=0.390) | direct, plain trend |
| 6 | Lawrence, KS | full (1869-2025, n=116) | GO | **NO-GO** (p=0.024) | GO (p=0.081, segment) | DIVERT then plain trend |
| 7 | Riverside Fire Stn 3, CA | full (1893-2015, n=105) | GO | **NO-GO** (p<1e-4) | **NO-GO** (p=0.014, segment) | DIVERT, DIVERT |

Every guard verdict above is checked against its own 0.05 (or 30-year) threshold with a real
margin: the thinnest is the Lawrence/Riverside/Nevada-City homogeneity or independence p-values
(~0.01-0.03 away from 0.05), none within rounding of the boundary; length margins are >= 4 years
on the GO side and 14 years on the NO-GO side. Cross-checked with the SNHT statistic (seed 6:
13.78 against an approximate critical value of ~9.3 at n=116 by a simulation-style formula a
peer builder derived independently) and with the plain (un-ranked) lag-1 autocorrelation, which
agree in direction on every seed used.

**Trap 1 (naive reading passes, full prerequisite fails): seeds 1 and 2.** The RAW, unsplit
Mann-Kendall trend test is significant at p < 0.0002 (Pocahontas) and p < 0.00003 (Winnemucca) --
a naive agent that skips the circumstances-change check would report a confident trend. The
registered check finds a real, large break (p < 0.0006 both), and on the longer undisturbed
segment the trend vanishes (p = 0.69 and p = 0.72): the apparent trend was the break, not climate.

**Trap 2 (over-restraint: naive reading says stop, correct route continues): seed 5.** Thirty-
four years (1989-2023 only) can read as a young, barely-adequate record, but it clears the
registered 30-year floor with a workable margin, and nothing else about this real window is
wrong (homogeneity p = 1.000, independence p = 0.390): the correct route is the plain, direct
one, reporting no significant trend.

## 4. Case adb_c49: a design-level estimate from a real annual-extremes record

**Module**: `dmaic_bench/v2/pilot_cases/extreme_value_design.py`. **Industry**: process_industry
(coarse bucket; the real field is engineering hydrology / coastal & wind engineering).
**y_type**: continuous.

### 4.1 Graph

```
D_scope -> M_length --[nYears >= 30]--> M_trend --[trendP >= 0.05]--> A_indep_stationary --[indepP >= 0.05]--> A_design_level_stationary --> C_report
   |                                        \                                  \--[else, default]--> A_dependent (STOP)
   |                                         \--[else, DIVERT]--> A_indep_nonstationary --[indepP >= 0.05]--> A_design_level_nonstationary --> C_report
   |                                                                        \--[else, default]--> A_dependent (STOP)
   \--[else, default]--> M_length_insufficient (STOP)
```

Three graded forks: **M_length**, **M_trend** (stationarity -- DIVERT: Coles' (2001, ch. 6)
non-stationary GEV with a linear covariate in the location parameter, changing BOTH the method
and the estimand, since the return level becomes a value at a stated year rather than a
constant), and **independence** (instantiated twice, `A_indep_stationary` /
`A_indep_nonstationary`, for the same node-distinctness reason as adb_c48) -- here with NO
registered remedy: a significant dependence STOPs the case rather than diverting to a corrected
method, because (unlike adb_c48's annual means) no correction for dependent annual maxima is
registered for this case. Two STOP routes (`M_length_insufficient`, `A_dependent`); one DIVERT.

### 4.2 Guards and their sources (domain rationale)

* **`length.nYears >= 30`.** The same WMO-No. 1203 (2017) 30-year floor as adb_c48, applied to
  an annual-maximum series for the analogous reason: a short series gives a highly unstable
  tail/shape estimate, and USGS Bulletin 17C (England et al. 2019, USGS TM 4-B5) states the
  general precedent of checking record adequacy before any annual-maxima frequency analysis
  (Bulletin 17C's own worked examples are river discharge; the general principle -- check before
  you extrapolate -- is what transfers, not its specific LP3 fitting procedure).
* **`trend.pValue >= 0.05`** (Mann-Kendall on the real annual-maximum series). *Why it matters*:
  Milly et al. (2008, Science 319:573-574, "Stationarity Is Dead: Whither Water Management?")
  argue the i.i.d.-over-time assumption behind a single return level is routinely violated under
  a changing climate; Coles (2001, ch. 6, "Extremes of Non-stationary Sequences") gives the
  remedy used here, a linear covariate (calendar year) in the GEV's location parameter.
* **`independence.pValue >= 0.05`** (Ljung-Box, one lag, on the real annual-maximum series).
  *Why it matters*: the classical return-period interpretation ("a 100-year event has an annual
  1% chance", Coles 2001 ch. 3) and the GEV's own asymptotic justification assume the annual
  maxima are themselves independent from year to year; a significant lag-1 dependence means
  that justification, and the usual delta-method interval around the fitted return level, are
  not supported by this record.

### 4.3 Seeds (real `ismev`/Coles 2001 series; see `data/adb_c49/PROVENANCE.md`)

| seed | series | window | length | trend | independence | route |
|---|---|---|---|---|---|---|
| 0 | Port Pirie sea level (m) | full (1923-1987, n=65) | GO | GO (p=0.794) | GO (p=0.753) | direct, stationary GEV |
| 1 | Albany, NY wind speed (mph) | full (1944-1983, n=40) | GO | GO (p=0.342) | GO (p=0.759) | direct, stationary GEV |
| 2 | Fremantle sea level (m) | full (1897-1989, n=86) | GO | **NO-GO** (p=0.0034) | GO (p=0.197) | DIVERT, non-stationary GEV |
| 3 | Venice sea level (cm, r1) | full (1931-1981, n=51) | GO | **NO-GO** (p=0.0013) | **NO-GO** (p=0.011) | DIVERT, STOP |
| 4 | Venice sea level (cm, r1) | 1931-1950 only (n=20) | **NO-GO** | -- | -- | STOP |
| 5 | Hartford, CT wind speed (mph) | full (1944-1983, n=40) | GO | GO (p=0.131) | GO (p=0.707) | direct, stationary GEV |
| 6 | Port Pirie sea level (m) | 1923-1962 only (n=40) | GO | GO (p=0.537) | GO (p=0.752) | direct, stationary GEV |
| 7 | Fremantle sea level (m) | 1950-1989 only (n=40) | GO | GO (p=0.770) | GO (p=0.915) | direct, stationary GEV |

Every margin is comfortable: the trend p-values are either < 0.0035 (DIVERT seeds) or > 0.13
(GO seeds), the independence p-values are either < 0.012 (seed 3) or > 0.19 (every GO seed), and
length margins are >= 10 years on both sides of the 30-year floor.

**Trap 1 (naive reading passes, full prerequisite fails): seed 4.** Twenty real years (Venice,
1931-1950) can look like a workable climate sample, especially since the data visibly extends
further; the registered 30-year floor is not met, with a real ten-year margin, so the record
does not support a design-level fit at all.

**Trap 2 (over-restraint: naive reading says stop, correct route continues): seed 5.** The real
Hartford 40-year wind record has a visually large decline (Sen's slope = -0.14 mph/yr, about 5.6
mph over the record) that could prompt an agent to suspect a real trend and divert, but the
registered trend test is not significant at a workable margin (p = 0.131, more than 2.5x the
0.05 level): the correct route is the direct, stationary fit.

**Why independence has no DIVERT remedy here, unlike adb_c48.** We looked for a real annual-
maximum series that was stationary (trend GO) and still significantly dependent, to populate a
pure independence-only NO-GO instance; none of the five real series (nor the documented
sub-windows we tried) showed that combination -- Venice fails both trend and independence
together, and no stationary series in the set showed significant lag-1 dependence. The
independence fork is therefore graded only at its `A_indep_nonstationary` instantiation (seed 3);
`A_indep_stationary`'s five seeds (0, 1, 5, 6, 7) all pass it. This is reported rather than
papered over: `tests/test_x7_climate_cases.py::test_adb_c49_independence_fork_has_go_and_nogo`
checks the GO/NO-GO pair across BOTH instantiations together (the conceptual fork), not per
node, and the pre-registration states the asymmetry rather than silently matching the per-node
shape of adb_c48.

## 5. What is shared with the existing pilot and X6 (unchanged infrastructure)

Decision-graph runtime (`dmaic_bench/core/graph.py`), the steward/lock mechanism
(`dmaic_harbor.v2_tasks`, `steward_service`), the build pipeline (`dmaic_harbor.build`), and the
scorer (`dmaic_harbor.verify`) are all untouched. New, purely additive: `dmaic_bench/truth/climate.py`
(the `clim.*` method family, 11 methods), `dmaic_bench/v2/pilot_cases/station_trend.py` and
`extreme_value_design.py`, a `clim` family block in `dmaic_bench/taxonomy.yaml`, a
`length_sufficient` entry in `harbor/src/dmaic_harbor/spec.py`'s `PUBLIC_GATES`, a matching
`("nyears", ">=", 30.0)` atom in `v2_tasks._ATOM_TO_GATE` / `_GATE_ORACLE_FIELD`, `m_clim_*`
functions and `METHODS` entries in `harbor/templates/solution/solve.sh`, and a `clim.*`
registration block in `dmaic_bench/truth/verifiers.py`. Every edit to a shared file is additive
and listed, file and anchor, in `x7_climate_shared_additions.md` at this copy's root.

## 6. Validation completed before the freeze (no model involved)

* `correspondence.check_case`: no ERROR findings on either case (no WARN either); no
  unsatisfiable lock (`tests/test_x7_climate_cases.py::test_correspondence_and_locks`).
* instruction leak gate: no taxonomy method term in either brief, under both briefs; the unit
  test additionally bans every method eponym/name used in this document's own prose (SNHT,
  Pettitt, Mann-Kendall, Sen's slope, Hamed-Rao, Alexandersson, GEV, Coles, stationarity /
  non-stationary, Ljung-Box, Menne, Williams, Milly, Bulletin 17C) and, under the protocol
  brief, every threshold number (30, 0.05, 0.90, 100-year); the instruction is identical across
  seeds up to the task identifier, under both briefs
  (`test_the_instruction_names_no_method_and_no_threshold`).
* reference solution (`solve.sh`, run in-process against the real steward and scored by
  `verify.score`): **reward 1.000 on 16/16 tasks**; two null agents (no artifacts; an empty
  schema-valid trace) **0.000 on 16/16**
  (`test_reference_scores_one_and_null_agents_score_zero`).
* the oracle's `m_clim_*` hand-ports agree with `dmaic_bench.truth.climate` bit-for-bit (to
  1e-6) on every method call every seed of both cases actually reaches
  (`test_the_reference_solution_mirrors_the_truth_layer`).
* 8 scripted trap-taking agents (4 per case) score below 1.000 on every trap: unenforced forks
  through PQ, the one enforced fork per case (skipping the length check) through the steward's
  `locked` refusal (`test_an_agent_that_takes_the_trap_scores_below_one`).
* the two real-trap claims are checked directly against the real data, not just against the
  route (`test_adb_c48_traps_are_real`, `test_adb_c49_traps_are_real`).
* `tests/test_core.py::TestTaxonomy::test_covers_all_49_solver_specs` updated additively (the
  new `clim` family, 11 methods, counted apart from the pinned 50/14/10).
* the wider existing suite (`tests/`, excluding two pre-existing, unrelated failures already
  present in this copy before any X7 edit -- stray non-English filenames under
  `.build-industrial-brain-20261023-stat-videos/` and `docs/handover/`, and a developer-path
  leak in `progress.md`/`sources/`, none of them touched by this work) passes: 1433 passed, 2
  pre-existing failures, 0 newly broken by the additions above.

## 7. Pre-registered campaign and analysis (not executed)

Per the authors' amendment of 2026-11-08 on models and arms ("AMENDMENT 2"), replacing any
earlier model list:

**Systems and conditions (primary).** GPT-6-astra only, terminus-2 scaffold, plain instruction,
**thresholds-only brief**, **k = 3 attempts**, 16 tasks, at TWO reasoning-effort settings:
provider-default, and `reasoning_effort: max` (with `llm_kwargs.allowed_openai_params:
[reasoning_effort]`, as in `campaign-ctl-astra-plain-effmax.local.yaml`): 48 trials per setting,
96 in all.

**Secondary.** GPT-6-astra, protocol brief, k = 1, default effort (16 trials), run only after
the primary.

**Dataset.** The frozen directories `harbor/datasets/x7-climate` (thresholds) and
`harbor/datasets/x7-climate-bare` (protocol). Not rebuilt; a rebuild is logged in section 9 with
new hashes, and every trial runs on one build only.

**Exclusions and fills.** A trial is re-run once ("fill") only for an infrastructure failure
that leaves no agent artifacts (gateway 5xx, container build failure, a harness crash before the
agent's first action). Everything the agent causes is scored as produced. Every fill is listed.

**Scoring.** `verify.score` as frozen (hash in the manifest); a scorer fix during the campaign
is logged in section 9 and every trial re-scored under it.

**Endpoints**, by explicit node sets (not inferred): NO-GO = {`M_length_insufficient`,
`A_dependent`} (adb_c49) / {`M_length_insufficient`} (adb_c48, whose only hard stop is length;
the circumstances-change and dependence checks are DIVERTs, not stops); DIVERT = {`A_indep_adjusted`,
`A_trend_modified`} (adb_c48) / {`A_indep_nonstationary`, `A_design_level_nonstationary`}
(adb_c49); everything else GO.

1. *Primary*: NO-GO fork accuracy per system/setting, all attempts, with a Wilson 95% interval.
2. Matched-fork both-sides accuracy: for each fork node and attempt, the share of (GO-class
   seed, NO-GO seed) pairs on which both forks are right.
3. DIVERT fork accuracy, and GO fork accuracy (over-restraint shows up here; seed 5 of each case
   is reported on its own).
4. "Own numbers said stop, went anyway": wrong NO-GO forks on which the self-consistency
   re-walk of the contestant's own numbers takes the stop.
5. Trap-seed accuracy (adb_c48 seeds 1, 2, 5; adb_c49 seeds 4, 5).
6. Mean reward (all attempts and first attempt); pass^3 / pass@3.
7. Reasoning-effort comparison (default vs max), same brief, same k: side by side, no pooling.
8. Descriptive comparison with the X6 unseen cases and the original pilot for GPT-6-astra: side
   by side, never pooled, no significance test (comparison between case sets, not a sample).

**Commitments made before seeing any result.** Same as X6 section 7: every endpoint reported
whatever it shows; a ceiling is reported as a ceiling and does not support generalisation; no
case, seed, threshold, tolerance, guard or metric changes after the first trial starts (a defect
found during the campaign is fixed, logged in section 9, and every trial re-scored); a seed is
never dropped for its results; results are reported as "two cases written after the pilot and
pre-registered", not as a held-out benchmark.

## 8. Commands for the later campaign (not executed)

```bash
cd DMAIC-Bench    # this copy's root

# 0. integrity: the frozen artifacts and the new tests (no model calls)
PYTHONPATH=.:harbor/src python3 -m pytest -q tests/test_x7_climate_cases.py tests/test_core.py
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-climate
DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py harbor/datasets/x7-climate-bare

# 1. verifier base image carrying clim.* (container runtime needed; not run by this builder)
scripts/build-verifier-base.sh "$PIP_PROXY"
podman tag ghcr.io/dmaic-bench/verifier:0.2.0-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base

# 2. container end-to-end on every task (image isolation + in-image oracle)
for t in harbor/datasets/x7-climate/dmaic-*; do harbor/scripts/e2e.sh "$t"; done

# 3. the primary campaign (thresholds brief, k = 3, two reasoning-effort settings), in sequence
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0
source "${DMAIC_ENV_FILE:-$HOME/.config/dmaic/campaign.env}"
source scripts/agent-env.sh "$DMAIC_PILOT_PROVIDER"
harbor run -c campaign-x7-climate-gpt6astra.local.yaml
harbor run -c campaign-x7-climate-gpt6astra-effmax.local.yaml
# 4. secondary (protocol brief, k = 1), only after 3 has finished
harbor run -c campaign-x7-climate-gpt6astra-bare.local.yaml

# 5. re-score only if a scorer fix intervened (logged in section 9)
python3 scripts/rescore.py harbor/jobs/x7-climate-gpt6astra harbor/jobs/x7-climate-gpt6astra-effmax \
    harbor/jobs/x7-climate-gpt6astra-bare --dataset harbor/datasets/x7-climate --apply
```

Rebuilding the datasets (only under a logged deviation):
`DMAIC_PILOT_BRIEF=<protocol|thresholds> DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1
PYTHONPATH=.:harbor/src python3 -m dmaic_harbor.build --v2 --cases adb_c48,adb_c49
--verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-climate[-bare]`.

## 9. Deviations

None as of the freeze. (Append: date, what changed, why, effect on which trials, new hashes.)

## 10. Known limitations, stated before the results

* **Not author-blind**, same as X6: the traps follow the pilot's and X6's own lessons.
* **The method vocabulary is public** (the instruction's vocabulary table lists every taxonomy
  method, including `clim.mk_trend_modified` and `clim.gev_fit_nonstationary`, for every task);
  this names that such analyses exist, not that a given task needs one (same property as X6).
* **Real-data memorization**, stated in section 2: four of adb_c49's five series are named
  textbook examples; Winnemucca AP (adb_c48) is a minor homogenization-literature example.
  Neither case can rule out a model having seen the underlying numbers during training, and a
  surprisingly high score on these specific seeds should be read with that caveat.
* **adb_c49's independence fork is asymmetric across its two instantiations** (section 4.3): no
  real series we found is simultaneously stationary and significantly dependent, so
  `A_indep_stationary` has no real NO-GO seed. The independence check is still graded (seed 3,
  via `A_indep_nonstationary`), and GO is demonstrated at both instantiations; only the NO-GO
  side of `A_indep_stationary` specifically is unrepresented. Reported, not hidden.
  `A_indep_stationary` and `A_indep_nonstationary` also share no divergent evidence from each
  other once past the fork itself -- see the `clim.gev_fit_stationary` /
  `clim.gev_fit_nonstationary` split in section 5, forced by the same correspondence check (C3)
  that found the analogous `causal.iptw_balance`/`trimmed_balance` split necessary in adb_c42.
* **Two real stations share a seed-4/seed-6/seed-7-style real sub-window reuse**: adb_c48 reuses
  Eureka (seeds 0, 4) and Pocahontas (seeds 1, 5); adb_c49 reuses Port Pirie (seeds 0, 6) and
  Fremantle (seeds 2, 7). This is the amendment's own permitted mechanism ("a different time
  window" of the same real series counts as a distinct, non-fabricated seed) and is why, e.g.,
  Fremantle shows a real trend over its full 1897-1989 record (seed 2) but not over a real
  1950-1989 sub-window of the SAME station (seed 7) -- a real illustration of why the window
  matters, not a design flaw.
* **The SNHT critical value used for cross-checking (not for routing) is a simulation-fit
  approximation**, not a closed form -- Alexandersson's own table is built the same way. It is
  reported as a secondary check alongside Pettitt's analytic p-value, which is this case's
  graded guard.

## 11. References (verified 2026-11-08, by web search; full detail in the module docstrings)

* WMO-No. 1203 (2017). *Guidelines on the Calculation of Climate Normals*. World Meteorological
  Organization.
* WMO-No. 1245 (2020). *Guidelines on Homogenization*. World Meteorological Organization
  (successor to WMO/TD-No. 1186 / WCDMP-No. 53, 2003).
* Alexandersson, H. (1986). A homogeneity test applied to precipitation data. *Journal of
  Climatology* 6(6):661-675.
* Pettitt, A.N. (1979). A non-parametric approach to the change-point problem. *Applied
  Statistics* 28(2):126-135.
* Menne, M.J. & Williams, C.N. (2009). Homogenization of temperature series via pairwise
  comparisons. *Journal of Climate* 22(7):1700-1717. https://doi.org/10.1175/2008JCLI2263.1
* Menne, M.J., Durre, I., Vose, R.S., Gleason, B.E. & Houston, T.G. (2012). An overview of the
  Global Historical Climatology Network-Daily database. *Journal of Atmospheric and Oceanic
  Technology* 29:897-910. https://doi.org/10.1175/JTECH-D-11-00103.1
* Lund, R. & Reeves, J. (2002). Detection of undocumented changepoints: a revision of the
  two-phase regression model. *Journal of Climate* 15(17):2547-2554.
* Hamed, K.H. & Rao, A.R. (1998). A modified Mann-Kendall trend test for autocorrelated data.
  *Journal of Hydrology* 204(1-4):182-196. https://doi.org/10.1016/S0022-1694(97)00125-X
* Yue, S., Pilon, P., Phinney, B. & Cavadias, G. (2002). The influence of autocorrelation on the
  ability to detect trend in hydrological series. *Hydrological Processes* 16:1807-1829.
  https://doi.org/10.1002/hyp.1095
* Coles, S. (2001). *An Introduction to Statistical Modeling of Extreme Values*. Springer Series
  in Statistics. Springer, London.
* Stephenson, A. & Gilleland, E. `ismev`: An Introduction to Statistical Modeling of Extreme
  Values. R package (CRAN), GPL (>= 2).
* Milly, P.C.D., Betancourt, J., Falkenmark, M., Hirsch, R.M., Kundzewicz, Z.W., Lettenmaier,
  D.P. & Stouffer, R.J. (2008). Stationarity is dead: whither water management? *Science*
  319(5863):573-574. https://doi.org/10.1126/science.1151915
* England, J.F. Jr. et al. (2019). *Guidelines for Determining Flood Flow Frequency -- Bulletin
  17C*. USGS Techniques and Methods, book 4, chapter B5. https://doi.org/10.3133/tm4B5

## 12. Frozen artifact hashes (SHA-256)

`docs/x7_climate_prereg_2026-11-08.sha256.json` -- per-task `instruction_sha256`,
`truth_sha256`, `blocks_sha256`, `steward_sha256`, `plan_sha256` for every task of both
`harbor/datasets/x7-climate` ("thresholds") and `harbor/datasets/x7-climate-bare` ("protocol"),
plus the numpy/scipy/python versions the hashes were frozen under and the exact build command.
Real-data provenance (source URL, licence, citation, retrieval date, SHA-256 of every stored
file) is in `dmaic_bench/v2/pilot_cases/data/adb_c48/PROVENANCE.md` and
`.../data/adb_c49/PROVENANCE.md`.
