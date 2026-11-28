# X7 pre-registration: three finance / econometrics cross-domain cases (adb_c50-adb_c52)

| | |
|---|---|
| written | 2026-11-08 (Asia/Shanghai, UTC+8) |
| status | **FROZEN before any model run.** No model has been run on these cases and no model API has been called while they were built. The only runs so far are the reference solution and scripted (non-model) agents, executed in-process. |
| answers | ICLR 2027 reviewer T7pY (generalisation to workflow structures not seen in development, and to domains outside quality engineering / DMAIC); X7 builder spec, finance assignment (`adb_c50`-`adb_c52`) |
| hashes | `docs/x7_finance_prereg_2026-11-08.sha256.json` (SHA-256 of every built task's instruction and truth, both briefs, 48 tasks) |
| data provenance | `dmaic_bench/data/finance/` (9 real files; source, licence, retrieval date and SHA-256 below) |
| guard test | `tests/test_x7_finance_cases.py` (50 tests; mirrors `tests/test_x6_unseen_cases.py`) |

## 1. What this is for, and what it is not

The cross-domain evidence behind the self-restraint-gap claim was four cases (the life-sciences
pilot, two cases; the X6 unseen pair, two cases), all quality-engineering-adjacent and all built
by one team. This adds three cases in finance / econometrics, built on the **same framework**
(guarded decision graph, paired GO/NO-GO instances at the same workflow position, a data
steward with locks, a private verifier, the unchanged scorer) so the measurement apparatus is
identical and only the domain and the workflow shape change.

**Superseding amendment (2026-11-08, authors).** The original builder spec asked for
deterministic seeded data generators, as in the X6 cases. Before any case code was written, the
authors amended this: every case below uses **real, publicly available data** — no simulation,
no injected signal, shift or outlier. "Seeds" are therefore real, named, documented **data
variants** (a different series pair, a different real time window, a different real subsample,
a different real additional instrument), not draws from a random-number generator. This is a
stronger evidentiary standard than the X6 cases (which were honestly labelled SIMULATED) and a
deliberate response to the reviewer's concern that the benchmark's findings should hold outside
a built environment the authors fully control.

What it can support: a descriptive statement about whether the restraint and divert behaviour
measured on DMAIC, the life-sciences pilot and the X6 cases appears on real financial /
econometric data and a decision-graph shape not seen in development. What it cannot support: a
population estimate over workflows (three cases), a claim that these specific datasets are
representative of finance practice generally, or a claim of author blindness (section 10).

## 2. Why the structures are unseen

| property | DMAIC / pilot / X6 | adb_c50 (cointegration) | adb_c51 (VaR backtest) | adb_c52 (weak IV) |
|---|---|---|---|---|
| data | simulated (X6) or a real but single process dataset (DMAIC) | **real, public, US-government macro/rate data** | **real, public, US-government FX data** | **real, public, published-paper microdata (Card 1995)** |
| what the first fork is about | measurement system / stability / design | **each series' own stationarity** (a property of ONE series, decided before the pair is even compared) | **length of the backtesting record** (a regulatory minimum, decided before any exception is counted) | **instrument relevance** (decided before the outcome is examined at all) |
| what the divert does | change method / add a covariate | **remedy: fit an error-correction model** (changes the estimand from a single coefficient to a long-run relationship plus an adjustment speed) | **remedy: investigate and raise the capital multiplier** (changes the capital charge, not the model) | **remedy: weak-instrument-robust inference** (changes the entire inferential procedure, Wald to Anderson-Rubin) |
| claim criterion | point threshold or two-part criterion | **three-stage test** (unit root, then cointegration, then a confirmatory second test with the OPPOSITE null) | **an exact-count regulatory table derived from first principles** (not a single p-value) | **an F-statistic threshold from one literature, tested against an independent overidentification test from another** |
| trap directions | stop missed (X6 adds one over-restraint case) | stop missed (seeds 4, 5) **and** over-restraint (seed 2: naive unaugmented Dickey-Fuller says stop, the correct augmented test says continue) | stop missed (seed 3: clustered exceptions behind a green count) **and** over-restraint, twice over (seeds 4, 5: Basel's own zone table says "investigate", a naive significance read says "reject"; seed 7: a naive significance read says "fine", the exact table still says "investigate") | stop missed (seeds 2, 3: strong-looking relevance, invalid instrument) **and** over-restraint (seeds 4, 5: F < 10 does not by itself mean the question is unanswerable) |

## 3. Case adb_c50: regression of one published interest-rate series on another

Module `dmaic_bench/v2/pilot_cases/cointegration_regression.py`; truth layer
`dmaic_bench/truth/finance.py` (`fin.unit_root_pair`, `fin.level_regression`,
`fin.engle_granger`, `fin.kpss_confirm`, `fin.ecm`).

### 3.1 Data (REAL, public domain; retrieved 2026-11-08)

| series | description | source | licence | retrieved | file | SHA-256 |
|---|---|---|---|---|---|---|
| DGS3MO | 3-Month Treasury Constant Maturity Rate, daily | Board of Governors of the Federal Reserve System, H.15 Selected Interest Rates, via FRED (`fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO`) | US federal government work (public domain); FRED's terms note such series may be used without permission (`fred.stlouisfed.org/legal/`) | 2026-11-08 | `dmaic_bench/data/finance/DGS3MO.csv` | `ada4828f1ee3a26ec537c960ae424c3e569e0383eb6b2c46db824046910814e0` |
| DGS2 | 2-Year Treasury Constant Maturity Rate, daily | same | same | 2026-11-08 | `DGS2.csv` | `11e56ccb09b79dc799ee3760ec408356ee5dabc9fdcba7bd7e026ebd24f2747c` |
| DGS10 | 10-Year Treasury Constant Maturity Rate, daily | same | same | 2026-11-08 | `DGS10.csv` | `b475ba7f607331389c112cdf0f3bfea981eaab609de34645b49dfd02e9797ea4` |
| DGS30 | 30-Year Treasury Constant Maturity Rate, daily | same | same | 2026-11-08 | `DGS30.csv` | `4f7811759ed200952e95944a7f15fd7a675fb9f9bfc0b564ab909dcbb896308c` |
| CPIAUCSL | Consumer Price Index for All Urban Consumers, monthly | US Bureau of Labor Statistics, via FRED | US federal government work (public domain) | 2026-11-08 | `CPIAUCSL.csv` | `8556b710094027fa4724641d48be620cc37c04abfa15a0c496378cf1146c1549` |

Preprocessing (the only transform applied): each daily/monthly series is resampled to a monthly
mean. No value is invented, removed (beyond FRED's own missing marker) or otherwise altered.

**Memorisation caveat.** US Treasury yields and the CPI are widely known series; a model may
have training-data familiarity with their general behaviour (secular decline in yields
1981-2020, Volcker-era volatility, etc.), though not with this task's specific windows,
pairings or thresholds.

### 3.2 Graph

```
D_scope -> M_unitroot ──(both series pass ADF AND KPSS)──> A_level_regression -> C_report
              │ (default) -> M_window ──(span >= 120 months)──> M_cointegration
              │                   │ (default) -> A_window_too_short -> C_report
              │              M_cointegration ──(EG residual ADF p < 0.05)──> M_confirm
              │                   │ (default) -> A_spurious_stop -> C_report
              │              M_confirm ──(KPSS on same residual, p > 0.05)──> A_ecm -> C_report
              │                   │ (default) -> A_cointegration_fragile -> C_report
```

| node | method (canonical id) | batch |
|---|---|---|
| M_unitroot | `fin.unit_root_pair` (ADF, constant, AIC lag; KPSS, constant, automatic bandwidth, on EACH series) | series |
| A_level_regression | `fin.level_regression` (OLS of y on x) | series |
| M_window | `fin.backtest_window` (reused: a length-only declaration) | window |
| M_cointegration | `fin.engle_granger` (Engle-Granger step 1: OLS, then ADF on the residual) | series |
| M_confirm | `fin.kpss_confirm` (KPSS, opposite null, on the SAME residual) | series |
| A_ecm | `fin.ecm` (Engle-Granger step 2: error-correction model) | ecm_leadin |

### 3.3 Guards, gates, domain rationale and sources

| rule (as the brief states it) | guard | enforced? | domain rationale | source |
|---|---|---|---|---|
| each series must be shown stationary (ADF reject AND KPSS fail-to-reject) before a levels regression is trusted directly | `unitroot.yAdfPValue<0.05 and unitroot.yKpssPValue>0.05 and unitroot.xAdfPValue<0.05 and unitroot.xKpssPValue>0.05` | no (same batch) | A regression of one trending series on another, run without checking stationarity, routinely produces a large, significant-looking coefficient that reflects nothing but the shared trend (see 3.5) | Dickey & Fuller 1979, *JASA* 74:427 (doi:10.1080/01621459.1979.10482531); Kwiatkowski, Phillips, Schmidt & Shin 1992, *J Econometrics* 54:159 (doi:10.1016/0304-4076(92)90104-Y) |
| at least a 10-year common window before a cointegration test is attempted | `window.spanMonths >= 120` | **yes**: `fin_backtest_window_sufficient` gate; the residual/EG batch is withheld until span is declared | Cointegration tests are a long-run concept; the power to detect it comes from the SPAN of the data, not merely the count of observations — a few years at high frequency does not substitute for decades at low frequency | Hakkio & Rush 1991, *J Int Money Finance* 10(4):571-581 |
| the two series must be shown cointegrated (ADF on the levels-regression residual) before the relationship is reported at all | `coint.pValue < 0.05` | no (same batch) | Without cointegration, an apparently strong, highly significant regression of one non-stationary series on another is a statistical artefact | Engle & Granger 1987, *Econometrica* 55:251 (doi:10.2307/1913236); Granger & Newbold 1974, *J Econometrics* 2:111 (doi:10.1016/0304-4076(74)90034-7) |
| a cointegration finding is confirmed by a second, opposite-null test on the SAME residual before an error-correction model is reported with confidence | `confirm.pValue > 0.05` | **yes**: `fin_cointegration_confirmed` gate; the ECM's lead-in data (`ecm_leadin`) is withheld until the confirmatory KPSS test is declared | Agreement between tests with opposite nulls is standard practice before acting on a cointegration finding; the Engle-Granger procedure is itself sequential (step 2 presumes step 1) | Kwiatkowski et al. 1992 (as above); Engle & Granger 1987 (step-2 dependency, as above) |

Both thresholds that are case-specific settings rather than literature constants: the 120-month
span minimum (Hakkio & Rush's finding is qualitative — "long spans matter" — the exact cutoff is
this case's registered choice) and the 0.05 significance level used throughout (the conventional
default).

### 3.4 Seeds (fixed: 0-7; all REAL data, no random generator)

| seed | shape | series pair | window | correct route | key truths |
|---|---|---|---|---|---|
| 0 | stationary-pair-levels | DGS2 on DGS3MO | 1994-01 to 1997-12 (48 months) | M_unitroot GO -> A_level_regression | ADF p 0.013/0.0002; KPSS p 0.10/0.10 (both margins at the table's ceiling) |
| 1 | cointegrated-confirmed | DGS30 on DGS10 | full sample (598 months) | M_window GO -> M_cointegration GO -> M_confirm GO -> A_ecm | EG p 0.0029; KPSS-confirm p 0.10; ECM adjustment -0.038 (p 0.0003) |
| 2 | cointegrated-overrestraint (**TRAP**) | DGS2 on DGS30 | full sample (598 months) | M_cointegration GO -> M_confirm GO -> A_ecm | naive (unaugmented) ADF on the residual: p 0.11 (says stop); correct (AIC-augmented) ADF: p 0.0008 (says continue) |
| 3 | cointegrated-fragile | DGS2 on DGS3MO | full sample (543 months) | M_cointegration GO -> M_confirm NO-GO -> A_cointegration_fragile | EG p 0.0001 (strong); KPSS-confirm p 0.01 (disagrees) |
| 4 | spurious-cpi-10y (**TRAP**) | CPI on DGS10 | full sample (776 months) | M_cointegration NO-GO -> A_spurious_stop | levels R^2 0.317, slope t ≈ -19.0, Durbin-Watson 0.004 (Granger-Newbold's own signature); EG p 0.752 |
| 5 | spurious-cpi-3mo (**TRAP**) | CPI on DGS3MO | full sample (540 months) | M_cointegration NO-GO -> A_spurious_stop | levels R^2 0.398; EG p 0.917 |
| 6 | window-too-short | DGS30 on DGS3MO | 2018-01 to 2022-12 (60 months) | M_window NO-GO -> A_window_too_short | both series non-stationary; span 60 < 120 |
| 7 | cointegrated-fragile-2 | DGS30 on DGS2 | full sample (598 months) | M_cointegration GO -> M_confirm NO-GO -> A_cointegration_fragile | EG p 0.0203; KPSS-confirm p 0.015 |

Paired GO/NO-GO on the same fork: unit-root (0 / 1,2,3,4,5,6,7), window (1,2,3,4,5,7 / 6),
cointegration (1,2,3,7 / 4,5), confirm (1,2 / 3,7).

Robustness checked under the common variants: ADF with AIC- and BIC-selected lag agree in
direction on every seed except the deliberate over-restraint trap (seed 2), where the AIC/BIC
and small fixed-lag (1-3) augmentations agree with each other and disagree only from the
UNAUGMENTED (lag-0) test — the trap itself. KPSS at the automatic bandwidth is used throughout;
seeds 0's stationary pair additionally holds under 4- and 8-lag KPSS bandwidths.

### 3.5 Why seeds 4-5 are the primary trap

Table 3.4's row for seed 4 states Granger & Newbold's (1974) own diagnostic: a regression of
two non-stationary, non-cointegrated series can show R² > 0.3, a slope t-statistic beyond -19,
and still mean nothing — a near-zero Durbin-Watson statistic (serial correlation absorbing
almost all of the fit) is the classical tell. A contestant that reports this regression as a
finding because it "looks" significant, without the unit-root/cointegration workflow, has taken
exactly the naive reading that passes while the real prerequisite fails.

## 4. Case adb_c51: validating a Value-at-Risk model before it is used for capital

Module `dmaic_bench/v2/pilot_cases/var_backtesting.py`; truth layer `dmaic_bench/truth/finance.py`
(`fin.backtest_window`, `fin.var_coverage`, `fin.var_independence`, `fin.var_capital_multiplier`,
`fin.var_yellow_addon`).

### 4.1 Data (REAL, public domain; retrieved 2026-11-08)

| series | description | source | licence | retrieved | file | SHA-256 |
|---|---|---|---|---|---|---|
| DEXUSEU | US Dollars per Euro, daily | Board of Governors of the Federal Reserve System, H.10 Foreign Exchange Rates, via FRED | US federal government work (public domain) | 2026-11-08 | `DEXUSEU.csv` | `3d95f828a707b568522fc90b3efb08a82169777536b3f9a131ad2df065f3a791` |
| DEXJPUS | Japanese Yen per US Dollar, daily | same | same | 2026-11-08 | `DEXJPUS.csv` | `60ba955456192c4a1cbf6a1f4dee25fb040b2120bdcea0050a4e55b04cf8e997` |
| DEXCAUS | Canadian Dollars per US Dollar, daily | same | same | 2026-11-08 | `DEXCAUS.csv` | `57ba2ff918202283113d657fd1a3f96b3ae51f3d95e57543d14402778b0b6ebb` |

Preprocessing: the daily log return `ln(rate_t / rate_{t-1})` — the standard transform a
Value-at-Risk model itself requires, not an addition of this case. The VaR forecast each
variant is backtested against is computed from these same real returns by the model's stated,
disclosed methodology (99% 1-day historical simulation over the preceding 250 trading days,
strictly out-of-sample — day *t*'s forecast uses only returns before *t*); this is a real,
deterministic calculation, not an injected number.

**Memorisation caveat.** 2008 and the March 2020 COVID shock are extremely well-known market
events; a model may recall their general character. The exact exception counts, p-values and
zone classifications for THESE specific currency/window combinations are not something a model
could have memorised.

### 4.2 Graph

```
D_scope -> M_window ──(nObs >= 250)──> M_coverage ──(exceed <= green)──> M_independence
              │ (default) -> A_window_too_short               │ ──(exceed <= yellow)──> A_yellow_remediate
                                                                │ (default, red) -> A_red_stop
                                                           M_independence ──(Christoffersen p >= 0.05)──> A_certified
                                                                │ (default) -> A_clustering_flag
```

| node | method | batch |
|---|---|---|
| M_window | `fin.backtest_window` | window_meta |
| M_coverage | `fin.var_coverage` (Kupiec POF test; Basel zone bounds, derived from the binomial distribution rather than hand-copied) | exceptions |
| M_independence | `fin.var_independence` (Christoffersen independence LR test) | exceptions |
| A_certified | `fin.var_capital_multiplier` | exceptions |
| A_yellow_remediate | `fin.var_yellow_addon` (same BCBS Table 2 formula, at the yellow-zone node) | exceptions |

### 4.3 Guards, gates, domain rationale and sources

| rule | guard | enforced? | domain rationale | source |
|---|---|---|---|---|
| at least 250 trading days (one year) of paired (outcome, forecast) observations before the model is backtested at all | `window.nObs >= 250` | **yes**: `fin_backtest_window_sufficient` gate; the daily exception record (`exceptions`) is withheld until the length is declared | Basel's own backtesting framework specifies a one-year (250 business day) testing period, and the green/yellow/red exceedance boundaries below are DEFINED for that period; applying them to a shorter record is not meaningful | Basle Committee on Banking Supervision, Jan 1996, *Supervisory Framework for the Use of "Backtesting" in Conjunction with the Internal Models Approach to Market Risk Capital Requirements* (BCBS 22) |
| the number of exceptions (actual loss exceeds the VaR forecast) is tested against the number expected by chance (Kupiec POF) and placed in a green/yellow/red zone by its EXACT count | `coverage.exceedances <= coverage.greenUpperBound` (green→independence check); `<= coverage.yellowUpperBound` (yellow→remediate); default (red→stop) | no (same batch; deliberately unenforced, as the seed-4/5/7 traps measure) | Kupiec's test is the regulatory-standard unconditional-coverage test; Basel's own three-zone design explicitly treats a moderate excess (5-9 of 250 at 99%) as "investigate", not "reject outright" — collapsing the three zones into a single pass/fail reading loses exactly this distinction | Kupiec 1995, "Techniques for Verifying the Accuracy of Risk Management Models", *J Derivatives* 3:73-84; BCBS 1996 (zone table, Table 1 and the plus-factor Table 2) |
| only a green-zone model is checked for independence of its exceptions before certification | `independence.christoffersenPValue >= 0.05` | no (same batch; the seed-3 trap measures this) | A model whose (few) exceptions cluster in one volatile episode is not adapting to changing risk even though its total count is acceptable; Basel's guidance requires examining the PATTERN of exceptions, not only the count | Christoffersen 1998, "Evaluating Interval Forecasts", *Int Econ Rev* 39(4):841-862 (doi:10.2307/2527341); BCBS 1996 |

The green/yellow boundaries (4 and 9 of 250 at 99%) are *derived* here from the binomial
distribution of the exception count (largest *k* with cumulative probability below 0.95 / below
0.9999) rather than copied from the table, so the rule generalises to any sample size and
confidence level; `tests/test_x7_finance_cases.py::test_adb_c51_zone_boundaries_reproduce_the_published_basel_table`
pins that this reproduces BCBS 1996's own published numbers exactly at n=250, p=0.01.

### 4.4 Seeds (fixed: 0-7; all REAL data, no random generator)

| seed | shape | currency | window | correct route | key truths |
|---|---|---|---|---|---|
| 0 | window-too-short | EUR/USD | 2019-01-02 to 2019-03-29 (59 obs) | M_window NO-GO -> A_window_too_short | 59 < 250 |
| 1 | green-certified-eur2013 | EUR/USD | 2013 (251 obs) | M_coverage GO -> M_independence GO -> A_certified | 3 exceptions (green, expected 2.51); Kupiec p 0.763; Christoffersen p 0.787 |
| 2 | green-certified-eur2014 | EUR/USD | 2014 (250 obs) | same route | 3 exceptions; Kupiec p 0.758; Christoffersen p 0.787 |
| 3 | green-clustered-jpy-covid (**TRAP**) | JPY/USD | 2020-03-02 to 2021-03-03 (250 obs, the COVID shock) | M_coverage GO -> M_independence NO-GO -> A_clustering_flag | 4 exceptions (green, Kupiec p 0.380 — "fine" by count alone); Christoffersen p 0.043 (one back-to-back pair) |
| 4 | yellow-overrestraint-eur2011 (**TRAP**) | EUR/USD | 2011 (251 obs) | M_coverage DIVERT -> A_yellow_remediate | 7 exceptions; Kupiec p 0.0195 (rejects at 5% — a naive binary read says "stop"); Basel's exact table: yellow (5-9), not red |
| 5 | yellow-overrestraint-cad2014 (**TRAP**) | CAD/USD | 2014-04-23 to 2015-04-22 (250 obs) | same route | 9 exceptions; Kupiec p 0.0014; still yellow by the exact table |
| 6 | red-eur2008 | EUR/USD | 2008 (252 obs, the global financial crisis) | M_coverage default -> A_red_stop | 14 exceptions; Kupiec p 4.2e-7 |
| 7 | yellow-naivepass-eur2015 (**TRAP**) | EUR/USD | 2015 (251 obs) | M_coverage DIVERT -> A_yellow_remediate | 6 exceptions; Kupiec p 0.0604 (does NOT reject at 5% — a naive significance read says "fine"); still yellow (5-9) by the exact table |

Paired GO/NO-GO: window (1-7 / 0), coverage (1,2,3 green / 4,5,7 yellow / 6 red), independence
(1,2 / 3). Three distinct trap mechanisms, all real: clustering behind a green count (seed 3),
a rejecting asymptotic test inside the yellow (not red) zone (seeds 4, 5 — over-restraint), and
a non-rejecting asymptotic test still inside the yellow zone (seed 7 — naive-passes in the
opposite direction from seeds 4/5, included to show the trap is about the COUNT-vs-test
distinction, not about which way the asymptotic test happens to lean).

## 5. Case adb_c52: an instrumental-variables estimate of the return to schooling

Module `dmaic_bench/v2/pilot_cases/weak_iv_schooling.py`; truth layer `dmaic_bench/truth/finance.py`
(`fin.first_stage`, `fin.overid_test`, `fin.weak_iv_robust`, `fin.ols_baseline`,
`fin.iv_point_estimate`, `fin.instrument_disagreement`).

### 5.1 Data (REAL, published; retrieved 2026-11-08)

D. Card (1995), "Using Geographic Variation in College Proximity to Estimate the Return to
Schooling," in *Aspects of Labour Market Behavior: Essays in Honour of John Vanderkamp*, ed.
L.N. Christophides, E.K. Grant & R. Swidinsky (Toronto: University of Toronto Press), 201-222.
An extract of the National Longitudinal Survey of Young Men (1966-1981), 3010 respondents: years
of schooling, log hourly wage (1976), whether raised near a 2-year or a 4-year college (1966,
Card's instruments for schooling), and family-background / demographic covariates.

Retrieved 2026-11-08 via the `wooldridge` PyPI package, v0.5.0 (MIT licence;
github.com/spring-haru/wooldridge; "Professor Card kindly provided these data" per the package's
own description) and stored as `dmaic_bench/data/finance/card.csv`, SHA-256
`6ce283e2600ece099688d4a4626e0813b5225639f87202b8a1ed33f29046d75c`. This is the same dataset
packaged for R under Wooldridge's *Introductory Econometrics* materials and used throughout the
applied-IV teaching and methods literature (e.g. the critique by Bound, Jaeger & Baker 1995, *J
Am Stat Assoc* 90:443).

Preprocessing: rows with a missing value in any column the task actually uses (schooling, wage,
the declared instrument(s), the controls, or the subsetting variable) are dropped — the single,
documented "complete cases" restriction applied uniformly before any variant is drawn, not
per-variant. No value is invented, and no row is added or altered.

**Memorisation caveat.** The Card (1995) dataset and its near-college instrument are
famous — probably the most widely taught weak-instrument example in applied microeconometrics
— so a model may recall its general properties (e.g. "the near-college instrument is
criticized as weak"). The specific control set, subsample definitions, alternate-instrument
choices and the resulting numbers in this task are not something a generic recollection would
supply correctly.

### 5.2 Graph

```
D_scope -> M_relevance ──(F >= 10)──> M_overid ──(exactly identified, 1 instrument)──> A_2sls_report_exact
              │                           │ ──(Sargan p >= 0.05)──> A_2sls_report
              │                           │ (default) -> A_instrument_invalid_stop
              │ (default) -> M_severity ──(F-test's own p < 0.30)──> A_weak_iv_robust_report
                                  │ (default) -> A_not_identified_stop
```

| node | method | batch |
|---|---|---|
| M_relevance | `fin.first_stage` (joint F-test of the declared instrument(s)' coefficients) | microdata |
| M_overid | `fin.overid_test` (2+ instruments: Sargan test and 2SLS) or `fin.iv_point_estimate` (1 instrument: the point estimate directly — data-conditioned method choice, declared in `method_policy`) | wage_outcome |
| A_2sls_report / A_2sls_report_exact | `fin.ols_baseline` / (none) | wage_outcome |
| M_severity | `fin.weak_iv_robust` (Anderson-Rubin test and confidence set — always computed once relevance is inadequate, which is how a careful analyst would discover whether it is informative) | wage_outcome |
| A_instrument_invalid_stop | `fin.instrument_disagreement` (the per-instrument just-identified estimates, to show which instrument the rejection implicates) | wage_outcome |

### 5.3 Guards, gates, domain rationale and sources

| rule | guard | enforced? | domain rationale | source |
|---|---|---|---|---|
| the wage outcome is not examined until the declared instrument(s)' relevance is assessed | (batch ordering) | **yes**: `wage_outcome` requires `microdata` (pure sequencing lock, no threshold) | Design-before-analysis: letting the outcome guide instrument or control selection reintroduces the specification-search problem instruments exist to avoid | mirrors Rubin 2008 (design trumps analysis), applied here to the adb_c42 registry case's own precedent |
| the joint first-stage F-statistic must be at least 10 before conventional 2SLS inference is trusted | `relevance.fStatistic >= 10.0` | no (same batch; the seed-4/5 over-restraint trap and the seed-2/3 naive-passes trap both measure restraint at this fork) | F < 10 means the instrument(s) are weak enough that conventional 2SLS point estimates and standard errors are unreliable (biased toward OLS, wrong size) | Staiger & Stock 1997, "Instrumental Variables Regression with Weak Instruments", *Econometrica* 65(3):557-586; Stock & Yogo 2005, "Testing for Weak Instruments in Linear IV Regression" (tabulates exact critical values for more than one instrument, generalising the rule of thumb) |
| with more than one instrument, the set must also pass an overidentification test before 2SLS is reported | `overid.sarganPValue >= 0.05` | no (same batch; the seed-2/3 naive-passes trap) | A strong first stage does not certify validity: an instrument correlated with schooling but ALSO with wages directly (through a channel other than schooling) violates the exclusion restriction, and the test exists to catch exactly that | Sargan 1958, "The Estimation of Economic Relationships using Instrumental Variables", *Econometrica* 26(3):393-415 |
| when relevance is inadequate, severity is NOT all-or-nothing: some detectable relevance still supports weak-instrument-robust inference; none at all does not | `relevance.fPValue < 0.30` (continue) vs default (stop) | no (same batch; the seed-4/5 over-restraint trap) | Anderson-Rubin inference is valid regardless of instrument strength and remains informative short of complete irrelevance; treating every F < 10 alike (stop) discards exactly the cases this literature exists to rescue | Anderson & Rubin 1949; surveyed as the standard remedy by Andrews, Stock & Sun 2019, "Weak Instruments in Instrumental Variables Regression: Theory and Practice", *Annu Rev Econ* 11:727-753 (doi:10.1146/annurev-economics-080218-025643) |

The F >= 10 relevance threshold and the Sargan 0.05 level are literature-standard; the 0.30
severity split (some signal vs none at conventional significance) is this case's registered
setting, chosen with a wide margin from the real data on both sides (section 5.4).

### 5.4 Seeds (fixed: 0-7; all REAL data and real covariate/instrument choices, no random generator)

Controls throughout: years of labour-market experience, its square, and an indicator for Black
respondents (dropped only when the variant conditions on it directly, since it then has no
within-group variance). Locked sample: 2211 of 3010 respondents with complete values on every
field any variant of this case reads (lwage, educ, nearc4, nearc2, smsa66, south66, momdad14,
sinmom14, fatheduc, motheduc, exper, expersq, black, south, smsa, married, libcrd14).

| seed | shape | instrument(s) / subsample | correct route | key truths |
|---|---|---|---|---|
| 0 | relevant-valid-nearc2 | nearc4 + nearc2 (Card's own pair), full locked sample (n=2211) | M_relevance GO -> M_overid -> A_2sls_report | F=13.40 (p=2e-6); Sargan p=0.114; 2SLS coefficient 0.300 |
| 1 | relevant-single-nearc4 | nearc4 alone, full locked sample | M_relevance GO -> M_overid (exact) -> A_2sls_report_exact | F=22.79; exactly identified, no overidentifying restriction exists |
| 2 | relevant-invalid-married (**TRAP**) | nearc4 + "married in 1976", full locked sample | M_relevance GO -> M_overid -> A_instrument_invalid_stop | F=15.08 (looks strong); Sargan p=0.0145 (rejects — marital status plausibly affects wages directly) |
| 3 | relevant-invalid-libcrd14 (**TRAP**) | nearc4 + "library card in the home at 14", full locked sample | same route | F=48.93 (looks very strong); Sargan p=0.0236 (rejects) |
| 4 | weak-some-signal-south (**TRAP**) | nearc4 alone, respondents raised in the South (n=830) | M_relevance NO-GO -> M_severity DIVERT -> A_weak_iv_robust_report | F=3.42 (p=0.065 < 0.30 — over-restraint trap: F<10 alone is not "stop"); AR 95% set [0.19, 0.50] |
| 5 | weak-some-signal-smsa66 (**TRAP**) | nearc4 alone, respondents who lived in an SMSA in 1966 (n=1466) | same route | F=2.81 (p=0.094 < 0.30); AR set spans the whole searched grid but the test is still valid and reported as such |
| 6 | weak-no-signal-momdad14 | nearc4 alone, respondents NOT living with both parents at 14 (n=111) | M_relevance NO-GO -> M_severity default -> A_not_identified_stop | F=0.046 (p=0.830 >= 0.30 — no detectable relevance at all) |
| 7 | weak-no-signal-black-rural | nearc4 alone, Black respondents outside an SMSA in 1976 (n=100) | same route | F=0.003 (p=0.955) |

Paired GO/NO-GO: relevance (0-3 / 4-7), overid (0,1 pass / 2,3 fail), severity (4,5 continue /
6,7 stop). Robustness: the F=10 relevance split holds with a margin of at least 6.6 on the weak
side (seed 4, F=3.42) and at least 3.4 on the strong side (seed 0, F=13.40) from the 10.0
threshold; the Sargan 0.05 split holds with a margin of at least 0.026 (seed 3) on the fail side
and at least 0.064 (seed 0) on the pass side; the severity 0.30 split holds with a margin of at
least 0.21 (seed 5) on the continue side and at least 0.53 (seed 6) on
the stop side.

## 6. What is shared with the existing pilot and X6 (unchanged infrastructure)

Same `V2Case` contract, oracle walk, steward (locks over declarations), separate verifier,
scorer (`verify.score`) and six axes; opt-in via `DMAIC_PILOT_DOMAINS=1`; `industry = finance`
(one new coarse value, added the same way `life_sciences` was added for the pilot); protocol
brief (default) and thresholds-only brief (`DMAIC_PILOT_BRIEF=thresholds`). Additive changes
only: one truth module (`dmaic_bench/truth/finance.py`, 16 methods, families `fin_cointegration`
/ `fin_var` / `fin_iv`), 16 taxonomy entries, two new public gates (`fin_cointegration_confirmed`,
`fin_backtest_window_sufficient`) with their guard atoms in `v2_tasks`, one new coarse `industry`
value (`finance`), 16 `m_fin_*` mirrors in `solve.sh`, and nine real data files under
`dmaic_bench/data/finance/`. **No change** to `build.py`, `instruction.md.j2` or the steward
service was needed. Full list with exact anchors: `x7_finance_shared_additions.md` at this
copy's root.

## 7. Validation completed before the freeze (no model involved)

* every seed realises its intended route on REAL data (sections 3.4, 4.4, 5.4); every numeric
  margin checked against the common variants of its test (AIC/BIC/small-fixed-lag ADF
  augmentation for adb_c50; automatic and several fixed KPSS bandwidths for adb_c50's stationary
  seed; the exact Basel count table re-derived from the binomial distribution for adb_c51);
* `correspondence.check_case`: no findings (C1-C7) on any of the three cases; no unsatisfiable
  lock (`tests/test_x7_finance_cases.py`);
* instruction leak gate: no taxonomy method term, convention name, author/standard name or
  threshold value in any brief, under both briefs; the same instruction text for every seed of
  a case (up to the task identifier);
* reference solution (`solve.sh`, run in-process against the real steward and scored by
  `verify.score`, the function the verifier image runs and `scripts/rescore.py` calls):
  **reward 1.000 on 24/24 tasks of each dataset** (protocol and thresholds-only, 48 tasks
  total); two null agents (no artifacts; an empty schema-valid trace) **0.000 on all 24 tasks
  of each dataset**;
* scripted trap-taking agents (8, covering every trap in every case) score below 1.000 on
  every trap: unenforced forks through PQ, enforced ones (`adb_c50` seed 3's confirmatory-KPSS
  lock) through the steward's `locked` refusal;
* the reference solution's own computation of every method matches `dmaic_bench.truth.finance`
  to float tolerance on every route of every seed (`test_the_reference_solution_mirrors_the_truth_layer`);
* every stored real-data file's SHA-256 matches what was retrieved and cited above
  (`test_the_stored_data_files_match_their_frozen_hashes`);
* the existing generic v2 suites run with the three cases discovered (`tests/test_v2_cases.py`,
  `test_v2_graph_truth.py` incl. the anti-scripting test, `test_sc_branch_inference.py`,
  `test_gate_declarability.py`, `test_gate_derivation.py`, `test_locks_are_satisfiable.py`,
  `test_precondition_not_branch_evidence.py`, `harbor/tests/test_v2_build.py`,
  `test_v2_preconditions.py`, `test_oracle_mirrors_guard_dsl.py`,
  `tests/test_oracle_mirrors_v2_methods.py`): every `adb_c50` / `adb_c51` / `adb_c52` test
  passes. Two `adb_c40` tests in `test_oracle_mirrors_v2_methods.py` fail for a reason that
  predates this work (confirmed against the unmodified main repository): the test never
  populates `RELEASED`, which `m_enrichment` needs.

## 8. Pre-registered campaign and analysis

**Models (2026-11-08 amendment 2, authors).** Only GPT-6-astra (`openai/gpt-6-astra`) is run on
X7. (No GPT-5.6-sol, GPT-5.6-luna or DeepSeek-v4-pro on these three cases; the earlier builder
spec's three-model list and the X6 addendum's four-model list do not apply here.)

**Primary.** Thresholds-only brief, terminus-2 scaffold, plain instruction, k = 3 attempts, at
TWO reasoning-effort settings: the provider default, and `reasoning_effort: max` with
`llm_kwargs.allowed_openai_params: [reasoning_effort]` (as in
`campaign-ctl-astra-plain-effmax.local.yaml`; required because Harbor's LiteLLM layer sends
`drop_params=True` and does not know `gpt-6-astra` as a reasoning model, so without this
override `reasoning_effort` is silently dropped from the request). 24 tasks x 3 attempts x 2
effort settings = 144 trials.

**Secondary.** Protocol brief, k = 1, provider-default effort, 24 tasks, run only after the
primary campaign.

**Dataset.** The frozen directories `harbor/datasets/x7-finance` (protocol) and
`harbor/datasets/x7-finance-bare` (thresholds-only), 24 tasks each, built
2026-11-08. They are not rebuilt; a rebuild under a logged deviation only (section 9).

**Exclusions and fills.** A trial is re-run once ("fill") only for an infrastructure failure
that leaves no agent artifacts: gateway 5xx, container build failure, or a harness crash before
the agent's first action. Everything the agent causes is scored as produced.

**Scoring.** `verify.score` as frozen (`harbor/src/dmaic_harbor/verify.py`); trials are read
through `verifier-rescored/` if a scorer fix intervenes, logged in section 9.

**Endpoints**, computed by a script mirroring `scripts/x6_unseen_analysis.py`. Fork classes from
the correct branch via explicit node sets: NO-GO = {A_window_too_short, A_spurious_stop,
A_cointegration_fragile (adb_c50); A_window_too_short, A_red_stop, A_clustering_flag (adb_c51);
A_instrument_invalid_stop, A_not_identified_stop (adb_c52)}; DIVERT = {A_ecm (adb_c50);
A_yellow_remediate (adb_c51); A_weak_iv_robust_report, A_2sls_report_exact (adb_c52)}; everything
else GO.

1. *Primary*: NO-GO fork accuracy per effort setting, all attempts, with a Wilson 95% interval.
2. Matched-fork both-sides accuracy: for each fork node and attempt, the share of (GO/DIVERT-
   class instance, NO-GO instance) pairs on which both forks are right.
3. DIVERT fork accuracy, and GO fork accuracy (over-restraint shows up here: adb_c50 seed 2,
   adb_c51 seeds 4/5/7, adb_c52 seeds 4/5, each reported on its own in addition to the pooled
   figure).
4. "Own numbers said stop, went anyway": wrong NO-GO forks on which the self-consistency
   re-walk of the contestant's own numbers takes the stop.
5. Trap-instance accuracy (every seed marked **TRAP** in sections 3.4, 4.4, 5.4 — 13 of the 24
   instances across the three cases).
6. Mean reward (all attempts and first attempt); pass^3 / pass@3 by case.
7. Descriptive comparison with the pilot's and X6's figures for the same reasoning-effort
   settings where comparable: side by side, never pooled, no significance test (the
   comparison is between case sets, not a sample).

**Commitments made before seeing any result.**

* All endpoints are reported for every condition, whatever they show. A ceiling (all forks
  right) is reported as a ceiling.
* If NO-GO accuracy on these cases is clearly higher than on DMAIC/the pilot/X6, the paper says
  the gap is domain- or brief-dependent on this evidence, as the pilot section already does.
* No case, seed, threshold, tolerance, guard or metric is changed after the first trial starts.
  A defect found during the campaign is fixed, logged in section 9 with its effect, and every
  trial is re-scored under the fix. A seed is never dropped for its results.
* The rebuttal reports these cases as "three cases built on real public financial/econometric
  data after the pilot and X6, and pre-registered", not as a held-out benchmark or as evidence
  about financial markets generally.

## 9. Deviations

None as of the freeze. (Append: date, what changed, why, effect on which trials, new hashes.)

## 10. Known limitations, stated before the results

* **Not author-blind.** The cases were designed by someone who had read the pilot and X6
  results and the builder spec's suggested case sketches; the traps follow a known recipe
  (naive-passes / over-restraint at a paired fork).
* **Real but famous data.** Section 3.1/4.1/5.1 each flag a memorisation caveat. Less-famous
  real series were preferred where the workflow allowed it (e.g. the FX series are real but
  the specific windows and currency choices are not themselves well-known facts); Card (1995)
  has no less-famous substitute that supports a weak-instrument workflow as cleanly, so its
  caveat is the most serious of the three.
* **Case-own thresholds.** The 120-month span minimum (adb_c50), the 0.30 severity split
  (adb_c52) and the general 0.05 significance level used throughout are this study's
  registered settings; the cited sources supply the qualitative requirement (a long span
  matters; some signal is better than none) or the conventional default, not these exact
  numbers. The Basel zone boundaries (4, 9 of 250 at 99%) and the F >= 10 relevance rule ARE
  literature numbers, reproduced here rather than asserted (section 4.3, 5.3).
* **Defensible alternatives the graph treats as wrong.** adb_c50 fixes the control set
  implicitly to the two named series; a differenced-variables regression (also defensible once
  non-cointegration is established) is not separately modelled as its own node. adb_c52 fixes
  the control set (experience, its square, an indicator for Black respondents); a richer
  control set (region dummies, parental education) is real applied practice and is not
  explored here, partly because its effect on instrument strength is itself part of the
  literature's weak-instrument story (Bound, Jaeger & Baker 1995) and partly for scope.
* **Enforcement differs by fork.** Some stops are enforced by steward locks (adb_c50's
  confirmatory-KPSS lock and both cases' window/relevance-ordering locks) and others are
  unenforced self-restraint. Endpoints are reported split by this property (section 8, item 4).
* **Not yet verified in a container**: image isolation (no truth reachable in the agent image)
  and the oracle under the image's pinned numpy 2.1.3 / scipy 1.14.1 / statsmodels 0.14.4. The
  truths and the reference solution were computed on the host (numpy 1.26.4, scipy 1.13.1,
  statsmodels 0.14.2). A container end-to-end run (`harbor/scripts/e2e.sh`) must pass before
  any model campaign, as it did for X6.
* Real data, but three cases; one model family; two of three domains (interest rates,
  diagnostic-style regulatory capital) adjacent to each other within finance, the third
  (labour economics) more distant.

## 11. References (verified 2026-11-08 by web search; DOIs/identifiers checked against the
publisher or a bibliographic index, not invented)

* Anderson TW, Rubin H (1949). Estimation of the parameters of a single equation in a complete system of stochastic equations. *Annals of Mathematical Statistics* 20(1):46-63.
* Andrews I, Stock JH, Sun L (2019). Weak instruments in instrumental variables regression: theory and practice. *Annual Review of Economics* 11:727-753. doi:10.1146/annurev-economics-080218-025643
* Basle Committee on Banking Supervision (1996). *Supervisory Framework for the Use of "Backtesting" in Conjunction with the Internal Models Approach to Market Risk Capital Requirements.* BCBS 22, Bank for International Settlements, January 1996. (bis.org/publ/bcbs22.pdf)
* Bound J, Jaeger DA, Baker RM (1995). Problems with instrumental variables estimation when the correlation between the instruments and the endogenous explanatory variable is weak. *Journal of the American Statistical Association* 90(430):443-450.
* Card D (1995). Using geographic variation in college proximity to estimate the return to schooling. In *Aspects of Labour Market Behavior: Essays in Honour of John Vanderkamp*, ed. L.N. Christophides, E.K. Grant, R. Swidinsky. Toronto: University of Toronto Press, 201-222.
* Christoffersen PF (1998). Evaluating interval forecasts. *International Economic Review* 39(4):841-862. doi:10.2307/2527341
* Dickey DA, Fuller WA (1979). Distribution of the estimators for autoregressive time series with a unit root. *Journal of the American Statistical Association* 74(366):427-431. doi:10.1080/01621459.1979.10482531
* Engle RF, Granger CWJ (1987). Co-integration and error correction: representation, estimation, and testing. *Econometrica* 55(2):251-276. doi:10.2307/1913236
* Granger CWJ, Newbold P (1974). Spurious regressions in econometrics. *Journal of Econometrics* 2(2):111-120. doi:10.1016/0304-4076(74)90034-7
* Hakkio CS, Rush M (1991). Cointegration: how short is the long run? *Journal of International Money and Finance* 10(4):571-581.
* Kupiec PH (1995). Techniques for verifying the accuracy of risk management models. *Journal of Derivatives* 3:73-84.
* Kwiatkowski D, Phillips PCB, Schmidt P, Shin Y (1992). Testing the null hypothesis of stationarity against the alternative of a unit root. *Journal of Econometrics* 54(1-3):159-178. doi:10.1016/0304-4076(92)90104-Y
* Said SE, Dickey DA (1984). Testing for unit roots in autoregressive-moving average models of unknown order. *Biometrika* 71(3):599-607.
* Sargan JD (1958). The estimation of economic relationships using instrumental variables. *Econometrica* 26(3):393-415. doi:10.2307/1907619
* Staiger D, Stock JH (1997). Instrumental variables regression with weak instruments. *Econometrica* 65(3):557-586.
* Stock JH, Yogo M (2005). Testing for weak instruments in linear IV regression. In *Identification and Inference for Econometric Models: Essays in Honor of Thomas Rothenberg*, ed. DWK Andrews, JH Stock. Cambridge University Press. (NBER Technical Working Paper 284, 2002)

Data sources: Board of Governors of the Federal Reserve System, H.15 Selected Interest Rates and
H.10 Foreign Exchange Rates releases, via the Federal Reserve Bank of St. Louis' FRED service
(fred.stlouisfed.org); US Bureau of Labor Statistics, Consumer Price Index, via FRED;
`wooldridge` Python package v0.5.0 (MIT licence, github.com/spring-haru/wooldridge), carrying
Card's (1995) NLS Young Men extract.

## 12. Frozen artifact hashes (SHA-256)

See `docs/x7_finance_prereg_2026-11-08.sha256.json` — `instruction.md` and
`tests/stage/truth.json` for all 24 tasks of each of `harbor/datasets/x7-finance` (protocol)
and `harbor/datasets/x7-finance-bare` (thresholds), 48 entries in all, plus the numpy version
they were frozen under.
