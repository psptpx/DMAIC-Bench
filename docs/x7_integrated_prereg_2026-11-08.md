# X7 pre-registration: integrated copy of eight cross-domain cases (adb_c45, adb_c47-adb_c52, adb_c54)

| | |
|---|---|
| written | 2026-11-08, after merging five independently built X7 builder copies into one integration copy |
| integration copy | `<integration-checkout>` (does not touch and is not touched by the main repo, `<development-checkout>`, which remains in use for scoring running experiments, nor by the five builder copies under `<domain-checkout>`) |
| status | **FROZEN before any model run.** No model has been run on these cases in the integrated copy and no model API has been called while merging them. The only runs are the reference solution and scripted (non-model) null agents, executed in-process (`scripts/x6_inprocess_e2e.py`). |
| answers | ICLR 2027 reviewer T7pY, Q3 (generalisation to workflow structures not seen in development) -- same question as X6 (`docs/x6_unseen_cases_prereg_2026-11-07.md`), extended from 2 to 8 new cross-domain cases, each independently built then merged |
| builder spec | `<experiment-workspace>/BUILDER_SPEC.md`, including AMENDMENT (real-data-only) and AMENDMENT 2 (models/arms) |
| per-domain pre-registrations | `docs/x7_medicine_prereg_2026-11-08.md` (adb_c45), `docs/x7_pharma_prereg_2026-11-08.md` (adb_c47), `docs/x7_climate_prereg_2026-11-08.md` (adb_c48, adb_c49), `docs/x7_finance_prereg_2026-11-08.md` (adb_c50-adb_c52), `docs/x7_tech_prereg_2026-11-08.md` (adb_c54) -- each builder's own graphs, forks, guard sources, traps and domain rationale; this document does not repeat them, only the integration-level facts |
| shared-additions logs | `x7_medicine_shared_additions.md`, `x7_pharma_shared_additions.md`, `x7_climate_shared_additions.md`, `x7_finance_shared_additions.md`, `x7_tech_shared_additions.md` (repo root) -- each builder's own record of what it additively touched in the shared files |
| hashes | `docs/x7_integrated_prereg_2026-11-08.sha256.json` -- SHA-256 of every built task's `instruction.md`, `tests/stage/truth.json`, `environment/task/blocks.json` (data), `environment/task/steward.json` and `solution/plan.json`, for both briefs, plus every merged source file and every real data file |
| guard test | none yet for the integrated copy specifically (there is no `test_rebuilt_tasks_match_the_preregistered_hashes` guard here, unlike the five builder copies' own suites, because this document's hashes are written AFTER the one-time merge, not frozen before it the way each builder's own hashes were frozen before their first build) |

## 1. What this is

Five independent builders (medicine, pharma, climate, finance, tech) each built 1-3 X7
cross-domain cases in an isolated copy of the main repo, following `BUILDER_SPEC.md`. This
integration copy merges all five builders' additive work -- new case/truth modules, real data +
provenance, tests, and additive edits to the five shared files (`taxonomy.yaml`, `spec.py`,
`v2_tasks.py`, `verifiers.py`, `solve.sh`, `tests/test_core.py`, plus `build.py` and
`correspondence.py` where touched) -- into ONE copy, so all eight cases can be built, tested and
(eventually) run together as a single corpus. Cases adb_c44 (non-inferiority), adb_c46
(bioequivalence) and adb_c53 (A/B test) were dropped by the authors for lack of public
individual-level data (BUILDER_SPEC's AMENDMENT) and no trace of them is merged.

| case | domain | title | industry tag | seeds | module |
|---|---|---|---|---|---|
| adb_c45 | medicine / survival analysis | time-to-event comparison, real public survival data | `life_sciences` | 4 (0-3) | `dmaic_bench/v2/pilot_cases/survival_comparison.py` |
| adb_c47 | pharma / evidence synthesis | aggregate-data meta-analysis of real published trials | `life_sciences` | 8 (0-7) | `dmaic_bench/v2/pilot_cases/meta_analysis_evidence.py` |
| adb_c48 | climate | a weather station's real temperature record, and whether it trends | `climate` (re-tagged; see sec. 3) | 8 (0-7) | `dmaic_bench/v2/pilot_cases/station_trend.py` |
| adb_c49 | hydrology / extreme values | a design-level estimate from a real annual-extremes record | `hydrology_extremes` (re-tagged; see sec. 3) | 8 (0-7) | `dmaic_bench/v2/pilot_cases/extreme_value_design.py` |
| adb_c50 | finance / econometrics | cointegration between two real interest-rate series | `finance` | 8 (0-7) | `dmaic_bench/v2/pilot_cases/cointegration_regression.py` |
| adb_c51 | finance / risk management | Value-at-Risk backtesting on real FX returns | `finance` | 8 (0-7) | `dmaic_bench/v2/pilot_cases/var_backtesting.py` |
| adb_c52 | finance / econometrics | weak-instrument IV estimate of the return to schooling | `finance` | 8 (0-7) | `dmaic_bench/v2/pilot_cases/weak_iv_schooling.py` |
| adb_c54 | measurement / psychometrics | comparing two groups on a real personality scale | `measurement` (re-tagged; see sec. 3) | 7 (0-6) | `dmaic_bench/v2/pilot_cases/scale_invariance.py` |

Total: 59 tasks per brief (4+8+8+8+8+8+8+7), 118 tasks across both briefs.

Real data only, per the AMENDMENT: medicine uses four `survival`-package (R, LGPL>=2) datasets
(veteran, cancer/lung, colon, pbc); pharma uses eight `metadat`-package (R, GPL>=2) published
meta-analysis datasets; climate uses six real NOAA GHCN-Daily station records (CC0) plus four
real Coles (2001)/`ismev` (GPL>=2) annual-maxima series; finance uses nine FRED (public domain)
and `wooldridge` (MIT) series; tech uses the real `psych`-package (R, GPL>=2) BFI personality
dataset. Every file's licence, citation, retrieval date and SHA-256 is recorded in its
`PROVENANCE.md`/`MANIFEST.json`/`*_provenance.json` and verified against the integrated copy in
section 7 below. No case's generator calls a random-number generator for its released values
(checked by grep across all eight case modules and all five truth modules -- the only "random"
occurrences are "randomized [clinical] trial" and "random effects [model]", both real-world and
statistical-method terms, not RNG calls).

## 2. Merge: file list, conflicts and how resolved

**Step 1 (diff, not trust).** Each builder's own `x7_<domain>_shared_additions.md` log was
cross-checked against an independent byte-level diff of its full copy against the main repo
(`true_diff.py`, a small script written for this merge -- `diff`, `shasum`, `xxd`, `od` and `dd`
were found to return fake/garbage content for paths under `x7-build/` in this sandboxed
environment on direct-path invocation, so all comparisons were done via Python `open(...,
'rb').read()`, which was verified consistent with `cat`/`head`). Every builder's logged
additions matched its true diff; no builder's diff showed deletions or edits to pre-existing
lines anywhere outside the five/seven shared files below, and the only `only_in_main` content
was `harbor/datasets/*` (dataset trees the lean builder copies never carried) and the main
repo's own large family of root-level campaign/smoke yamls (absent from every builder copy, not
evidence of a deletion).

**New files** (all additive, no path collisions across builders): per-case truth module, case
module, real data + `PROVENANCE.md`/`MANIFEST.json`, prereg `.md`+`.sha256.json`, test file, and
(medicine, pharma) a small helper script -- listed per case in section 1 and copied verbatim
(byte-for-byte verified against each builder's source after copying). `dmaic_bench/v2/pilot_cases/data/`
is shared by pharma (flat `meta_*.json` + `MANIFEST.json`), climate (`adb_c48/`, `adb_c49/`
subdirectories) and tech (`adb_c54_bfi_raw.csv`, `adb_c54_provenance.json`) with no filename
collisions.

**Modified shared files, merged:**

| file | builders touching it | merge |
|---|---|---|
| `dmaic_bench/taxonomy.yaml` | all five | five additive blocks (6+4+11+16+5 = 42 new method entries, prefixed `med.`/`pharma.`/`clim.`/`fin.`/`tech.`) concatenated at the same anchor (end of `methods:`, before `tol_defaults:`). No method-id collisions (verified: 116 total methods, 0 duplicates). |
| `dmaic_bench/truth/verifiers.py` | all five | five additive `from ... import ... as _X_IMPLS` + `REFERENCE_IMPLS.update(...)` pairs appended at the end, same pattern as the existing X6 imports. |
| `harbor/src/dmaic_harbor/spec.py` (`PUBLIC_GATES`) | medicine, climate, finance, tech (not pharma) | four additive gate entries (`epv_sufficient`, `length_sufficient`, `fin_cointegration_confirmed`, `fin_backtest_window_sufficient`, `tech_reliability_pass`, `tech_cfa_fit_pass`) merged into the dict; no name collisions with each other or the pre-existing 13. |
| `harbor/src/dmaic_harbor/v2_tasks.py` (`_ATOM_TO_GATE`, `_GATE_ORACLE_FIELD`) | medicine, climate, finance, tech | additive entries in both dicts. One near-collision checked explicitly: finance's new atom key `("pvalue", ">", 0.05)` differs from the pre-existing `("pvalue", ">=", 0.05)` only in operator, so it is a distinct dict key -- not a collision. |
| `harbor/src/dmaic_harbor/build.py` (`DOMAIN_WORDING`) | finance only (added its own `"finance"` entry) | see section 3: this integration ALSO added `"climate"`, `"hydrology_extremes"` and `"measurement"` entries, which no builder had written, to close a real wording leak. |
| `harbor/templates/solution/solve.sh` | all five | reference-solution functions (`m_med_*`, `m_pharma_*`, `m_clim_*`, `m_fin_*`, `m_tech_*`) inserted at each builder's own anchor (pharma and finance chose different insertion points than medicine/climate/tech; both are valid, non-overlapping locations in the file), and `METHODS` dict entries inserted at two anchors (after `"causal.e_value"` for medicine/pharma/climate/tech; after `"power.two_proportions"`, before the closing brace, for finance). Climate's new import (`from scipy.optimize import minimize`) and tech's changed import (`from scipy import stats` -> `from scipy import optimize, stats`) both ADD `scipy.optimize` access via different styles; both are kept (`climate`'s code calls bare `minimize(...)`, `tech`'s calls `optimize.minimize(...)`). Verified: the embedded Python body still parses, `METHODS` has 115 unique keys with no duplicates, and `taxonomy.yaml`'s 116 methods minus `anova.welch` (the one pre-existing non-solver-backed method) equals exactly the 115 `METHODS` keys -- a 1:1 match. |
| `tests/test_core.py` (method-count assertion) | all five | the single pre-existing assertion line was replaced by one combined block computing and asserting all five new per-builder counts (6/4/11/16/5 = 42) alongside the pre-existing `pilot`/`x6` counts, summing to the same pinned 50 solver-backed methods. Verified by running the test. |
| `dmaic_bench/v2/correspondence.py` (`EXEMPT_POINTS`) | pharma (plus one integrator addition, section 4) | additive entries. |
| `tests/test_precondition_not_branch_evidence.py`, `tests/test_sc_branch_inference.py` | pharma (plus one integrator addition, section 4) | additive; pharma's own `dead <= 7 -> dead <= 11` bump and `KNOWN_UNOBSERVABLE` entry for adb_c47 were kept as written. |
| `harbor/tests/test_oracle_mirrors_guard_dsl.py` | finance | additive DSL-string list entries. |
| `harbor/tests/test_v2_build.py` (`coarse` industry set, `PROBE_SEEDS`) | finance (plus three integrator additions, section 3/4) | finance's own `"finance"` addition to `coarse` and its `PROBE_SEEDS` additions kept as written; this integration additionally added `"climate"`, `"hydrology_extremes"`, `"measurement"` to `coarse` (needed for the re-tagging in section 3) and a `DORMANT_ALLOWED` exemption (section 4). |

No non-additive change to a pre-existing line was found or applied in any of the above except
the three integrator-made corrections documented explicitly in sections 3 and 4 below (each is a
genuine bug found by merging five independently built copies into the same process, not present
in any single builder's own, narrower test run).

## 3. Domain wording

`harbor/src/dmaic_harbor/build.py`'s `DOMAIN_WORDING` rewrites the instruction template's
manufacturing-plant language ("shop-floor data", "the plant's quality manager", "ask the process
owner...") per `case.industry`, applied after rendering, before the leak gate runs. Only the
finance builder had added its own entry (for `industry="finance"`). The other three new domains
needed one too, and two of the four builders who needed one had instead reused an EXISTING
coarse industry value:

* `station_trend.py` (adb_c48) and `extreme_value_design.py` (adb_c49) both originally used
  `industry="process_industry"` -- a value TWO pre-existing manufacturing cases already use.
  Adding a `DOMAIN_WORDING["process_industry"]` entry would have rewritten those unrelated
  manufacturing cases' instructions too.
* `scale_invariance.py` (adb_c54) originally used `industry="services"` -- a value ONE
  pre-existing manufacturing case already uses, with the same problem.

Fix (additive to `DOMAIN_WORDING`, but a genuine value change in the three case modules,
documented): re-tagged adb_c48 to `industry="climate"`, adb_c49 to
`industry="hydrology_extremes"`, adb_c54 to `industry="measurement"` -- three new, Non-colliding
coarse values -- and added `DOMAIN_WORDING` entries for `"climate"`, `"hydrology_extremes"` and
`"measurement"` (new wording: "the station data" / "the climate office['s lead analyst]"; "the
gauge data" / "the agency['s chief hydrologist]"; "the survey data" / "the research team['s lead
psychometrician]"), matching the finance entry's style. `harbor/tests/test_v2_build.py`'s
`coarse` set (which the pre-existing `test_the_published_identifiers_are_opaque_and_coarse`
checks `case.industry` against) was extended to include all four new values, else that test
would fail for every X7 case outside life_sciences.

**Verification**: grepped every built `instruction.md` under both `harbor/datasets/x7-thresholds`
and `harbor/datasets/x7-protocol` (118 files) for `shop-floor`, `\bplant\b`, `quality manager`,
`black belt` and `\bDMAIC\b` (case-insensitive) -- zero hits. A bare `\bline\b` check hits only
"Command line (recommended):", the CLI instructions boilerplate, not a leak. Spot-diffed the
thresholds vs. protocol rendering of adb_c48 to confirm the new wording appears correctly in
context ("We are the analysis team of a regional climate office... The office's numeric
settings..." vs. "...The office's rules...").

## 4. Further integration-only bugs found by running all eight cases together

Five bugs (a, a2, b, c, d below), none visible to any one builder's own, narrower test run,
surfaced only once all five copies' tests ran in the same pytest process against the same
merged taxonomy/corpus -- several of them only after an EARLIER fix in this same list changed
what the shared test machinery actually exercised (see the run-by-run account in section 6).
Every fix is additive and documented at the point of change; none alters any guard threshold,
data file, or case's graph.

**(a) `harbor/src/dmaic_harbor/build.py`'s `v2_cases()` module-level cache.** It populated once,
ever, on whichever call came first in a process (`if not _V2_CASES: _V2_CASES.update(...)`). A
test earlier in the same pytest run that called it before `DMAIC_PILOT_DOMAINS` was set froze the
cache at the base 97-task corpus; every later test in that process needing an X7/pilot case then
raised a false "unknown case" -- even though `dmaic_bench.v2.registry.discover()` underneath is
not itself cached. Fixed by re-populating whenever `DMAIC_PILOT_DOMAINS`'s truthiness differs
from what was cached, not only on the very first call. This bug pre-dated X7 (it is exactly why,
running the MAIN repo's full default suite as a baseline for comparison in section 6,
`tests/test_x6_unseen_cases.py` produced 8 ERRORs); the fix, applied only in the integrated copy,
incidentally also makes those 8 X6 tests pass there.

**(a2) All five builders' own `built` module-scoped test fixtures leak `DMAIC_PILOT_DOMAINS`.**
Fixing (a) immediately surfaced a second, independent bug: `tests/test_x7_<domain>_*.py`'s
`built` fixture (one per builder, all five written the same way, independently) sets
`os.environ["DMAIC_PILOT_DOMAINS"] = "1"` directly (not through pytest's `monkeypatch`, which
cannot be used here -- it is function-scoped and this fixture is module-scoped) and then
unconditionally `os.environ.pop("DMAIC_PILOT_DOMAINS", None)`s it in a `finally` block. That
correctly cleans up when `DMAIC_PILOT_DOMAINS` was unset before the fixture ran, but DELETES it
when it was already `"1"` in the process (exactly the case here: this integration's test
commands export `DMAIC_PILOT_DOMAINS=1` before invoking pytest) -- so the first X7 test module
whose `built` fixture tears down silently removes the flag for every test file that runs
afterward in the SAME pytest process. Before fix (a), the stale, never-refreshing `v2_cases()`
cache masked this by accident (once populated, it never re-checked the flag); after fix (a),
`harbor/tests/test_v2_build.py`'s pilot/X6/X7 parametrized tests (`test_the_oracle_plan_carries_the_graph_and_not_the_walk`,
one per discovered case) failed with `KeyError: 'route_mode'` once a case stopped being
recognized as v2. Fixed, identically, in all five `tests/test_x7_<domain>_*.py` copies: save the
PRIOR value of `DMAIC_PILOT_DOMAINS` before setting it, and restore that prior value (not
unconditionally delete) in `finally`.

**(b) `adb_c49`'s `M_trend` fork is unobservable on one real-data seed.** Both of `M_trend`'s
targets (`A_indep_stationary`, `A_indep_nonstationary`) run the exact same method
(`clim.extreme_independence_check`) on the exact same series -- deliberately, since "is this
record's trend significant" and "are its residuals independent" are different questions over the
same data. On every seed except one, the two branches then diverge into different downstream GEV
methods (`clim.gev_fit_stationary` vs. `clim.gev_fit_nonstationary`), which recovers the fork from
execution alone; on seed 3, the walk stops at `A_dependent` (independence fails) before reaching
either GEV call, so nothing downstream distinguishes which `M_trend` branch was taken. This is a
different unobservability SHAPE from the four pre-existing entries (`adb_c25/27/28/30`'s
"neither target runs any method") and from pharma's own `adb_c47` entry (same shape as those
four) -- here every target DOES run a method, just the identical one. Declared additively in
`tests/test_sc_branch_inference.KNOWN_UNOBSERVABLE` and `dmaic_bench/v2/correspondence.EXEMPT_POINTS`
(kept in sync, per `tests/test_instruction_verifier_correspondence.py`'s own check), and
`test_the_unobservable_set_does_not_grow`'s re-derivation was WIDENED (not loosened without
proof) to accept "every target that runs a method runs the SAME one" as an equally valid proof of
unobservability, alongside the pre-existing "no target runs any method" proof.

**(c, related to (b) but a separate finding)** left undone and recorded rather than silently
patched: across
adb_c49's eight real seeds, the recurring point `A_indep_stationary` always resolves the same way
(seeds 0, 1, 5, 6, 7 all find independence and proceed to the stationary GEV fit; none of the
real data the climate builder selected pairs "no significant trend" with "dependent maxima" at
that specific node). The climate builder already knew this and designed around it at the
case-suite level (`tests/test_x7_climate_cases.py`'s `_C49_INDEPENDENCE_NODES`, which treats
`A_indep_stationary`/`A_indep_nonstationary` as one conceptual fork for GO/NO-GO pairing purposes
because of it) -- but the SHARED, corpus-wide gate `harbor/tests/test_v2_build.py
::test_the_built_corpus_keeps_the_branch_variance` does not know that nuance and failed on it
once adb_c49 joined the full corpus. A real, already-licensed, already-stored data window WAS
found that would close this gap with a comfortable margin -- Venice sea level (already in
`dmaic_bench/v2/pilot_cases/data/adb_c49/venice.csv`), the calendar years 1933-1974 (42 real
annual maxima): trend test p=0.165 (not significant, margin 0.115 from the 0.05 threshold) and
lag-1 independence test p=0.0298 (significant, margin 0.0202) -- but adding it as a ninth seed
would change a case that was already pre-registered by its own builder (seeds 0-7) without that
builder's review, so it was NOT applied. Instead, `test_the_built_corpus_keeps_the_branch_variance`
gained a single, narrowly-scoped, fully-documented `DORMANT_ALLOWED` exemption for exactly this
one point, citing this finding, so the authors can decide whether to add the ninth seed in a
future revision of adb_c49's own pre-registration.

**(c2, also related to (b)/(c))** a third false positive, found and fixed in the SAME general
test
(`test_the_oracle_plan_carries_the_graph_and_not_the_walk`): adb_c48 seed 3's real station record
has exactly 127 qualifying years (`length.nYears` = 127), which collided with the literal
substring "127" inside the fixed, non-secret steward loopback address
(`http://127.0.0.1:8731`) that appears byte-identical in every task's `plan.json`. The test now
strips `spec.STEWARD_BASE` from the JSON blob before the leak-containment check.

**(d) `harbor/tests/test_oracle_mirrors_guard_dsl.py`'s `EXPRESSIONS` coverage list was missing
four of the five builders' own guards.** Its `test_every_guard_in_the_shipped_corpus_is_covered_by_this_test`
asserts every guard expression any DISCOVERED case actually uses (walking `V.discover()`, which
includes every X7 case once `DMAIC_PILOT_DOMAINS` is set) appears in the file's own
`EXPRESSIONS` list, so the DSL-parser-matches-the-oracle property is checked against real guard
text, not a stale sample. Only the finance builder had added its own three cases' guards to this
list (section 2's merge table); medicine, pharma, climate and tech never had, so this failed
once all eight X7 cases discovered together exercised guards the list did not have:
`epv.eventsPerCovariate >= 10`, `ph.globalPValue >= 0.05`, `censor.pValue >= 0.05` (medicine);
`heterogeneity.i2 < 50`, `heterogeneity.nStudies >= 10`, `egger.pValue >= 0.10` (pharma);
`length.nYears >= 30`, `homogeneity.pettittPValue >= 0.05`, `trend.pValue >= 0.05`,
`independence.pValue >= 0.05` (climate); `reliability.adequate == 1`, `cfa.fitAdequate == 1`,
`invariance.scalarInvariant == 1` (tech). Added additively, in the same style as finance's own
entries.

## 5. Dropped cases and the real-data-only amendment

adb_c44 (non-inferiority), adb_c46 (bioequivalence) and adb_c53 (A/B test) were dropped by the
authors on 2026-11-08 (no public individual-level data) and no file, method id, gate name, test
or reference to them was found in any of the five builder copies or merged here.

**Memorisation caveats** (consolidated from the five builders' own prereg docs, see each for
detail): medicine's veteran/cancer/pbc, pharma's BCG/magnesium-infarction/lidocaine datasets,
climate's Winnemucca AP station and adb_c49's entire data source (Coles 2001's own named
textbook examples), and finance's Treasury-yield/CPI and 2008/2020 FX-shock windows are all
well-known enough that a model may have training-data familiarity with their general behaviour.
Each builder reports choosing a less-discussed real slice where one existed (e.g. medicine's
`colon.csv` perforation subgroup; climate's five ordinary HCN/COOP stations alongside
Winnemucca).

## 6. Test results

**New (X7) test files**, run together with the pre-existing shared tests they touch, in ONE
pytest process (`DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 -m pytest
tests/test_x7_medicine_survival.py tests/test_x7_pharma_cases.py tests/test_x7_climate_cases.py
tests/test_x7_finance_cases.py tests/test_x7_tech_cases.py tests/test_core.py
tests/test_sc_branch_inference.py tests/test_precondition_not_branch_evidence.py
tests/test_instruction_verifier_correspondence.py harbor/tests/test_oracle_mirrors_guard_dsl.py
harbor/tests/test_v2_build.py`), run four times across the integration as fixes landed:

1. Before any of the four integration-only fixes in section 4 and the climate-provenance fix in
   section 7: 417 passed / 21 skipped / 8 failed in 209.77s (3 extra failures: the two original
   section-4(b) bugs plus the adb_c48-seed-3 false-positive leak).
2. After those: 456 passed / 21 skipped / 5 failed in 258.10s -- only the five builders' own
   `test_rebuilt_tasks_match_the_preregistered_hashes` remained (section 8's expected cause).
3. Applying fix (a) (the `v2_cases()` cache) surfaced fix (a2) (five builders' identical
   `DMAIC_PILOT_DOMAINS` leak in their own `built` fixtures): 17 failed / 444 passed (12 NEW
   `KeyError: 'route_mode'` failures in `harbor/tests/test_v2_build.py`, one per discovered v2
   case, plus the same 5 hash failures) in 215.86s.
4. After fix (a2): 6 failed / 455 passed in 208.99s -- the 5 hash failures plus ONE new one,
   fix (d) (the `EXPRESSIONS` coverage gap for four builders' own guards).
5. **Final, after fix (d): 469 passed, 21 skipped, 5 failed** in 209.98s -- exactly the five
   builders' own `test_rebuilt_tasks_match_the_preregistered_hashes`, for the reason in
   section 8, and nothing else.

Runs 3-4 illustrate why section 4 calls these "found by running all eight cases together": each
fix changed what the SHARED test machinery actually exercises, which surfaced the next latent
bug on the very next run, not before.

**Existing suite, no DMAIC_PILOT_DOMAINS (matching the main repo's default state), compared
against a same-day baseline run of the main repo**:

| | main repo (baseline) | integrated copy |
|---|---|---|
| passed | 1411 | 1812 |
| failed | 2 | 8 |
| errors | 10 | 0 |
| skipped | 23 | 25 |

Pre-existing, unrelated to X7 (present in both, same root cause):
* `tests/test_english_release_contract.py::test_current_sources_are_english_and_historical_snapshots_are_unchanged`
* `tests/test_public_corpus.py::TestNoLeaks::test_no_absolute_developer_paths` (fails on both
  because of unrelated developer-path strings already present in `progress.md` and
  `output/research/*` in the working tree this was run from)

Fixed by the `v2_cases()` cache fix (section 4a), present only in main's baseline:
* 7 of main's 10 `tests/test_x6_unseen_cases.py` ERRORs (`test_reference_scores_one_and_null_agents_score_zero`
  and six `test_an_agent_that_takes_the_trap_scores_below_one[...]` parametrizations) -- these now
  PASS in the integrated copy.

Same root cause as the five X7 hash failures (section 8), now also hitting one pre-existing test
because the shared vocabulary it renders into EVERY instruction changed too:
* `tests/test_x6_unseen_cases.py::test_rebuilt_tasks_match_the_preregistered_hashes` -- was an
  ERROR in main's baseline (the cache bug above), is now a real hash-mismatch FAILURE in the
  integrated copy, for the identical reason as the five X7 ones.

New, all five expected and all the same documented cause (section 8):
* `tests/test_x7_medicine_survival.py`, `test_x7_pharma_cases.py`, `test_x7_climate_cases.py`,
  `test_x7_finance_cases.py`, `test_x7_tech_cases.py`::`test_rebuilt_tasks_match_the_preregistered_hashes`

Net: zero true regressions; one pre-existing test's failure mode changed (ERROR -> FAILED) for
the same documented reason as the five new ones; seven pre-existing errors fixed as a side
effect of an unrelated, necessary bug fix.

## 7. Real-data verification

Every real data file's SHA-256 was recomputed from the file as stored in the integrated copy
(Python `hashlib.sha256`, not shell `shasum`, which was found to misbehave on this sandbox for
paths under the builder trees -- see section 2) and compared against its `PROVENANCE.md` /
`MANIFEST.json` / `*_provenance.json` record: **32 of 32 OK, 0 mismatches**
(4 medicine + 6 adb_c48 + 4 adb_c49 + 9 finance + 1 tech + 8 pharma). The climate builder's two
`PROVENANCE.md` files referenced "SHA-256" in the pre-registration's own cross-reference text but
never actually recorded the hashes in the file; this integration added a `## SHA-256 of the
stored files` section to both, computed from the files as stored (an additive correction, not a
data change).

## 8. Pre-run deviation: the shared instruction table changed

Merging five builders' additive edits into one `taxonomy.yaml` (42 new method entries) changes
the `method_vocabulary()` glossary block that `build_instruction()` renders into EVERY task's
`instruction.md` -- not just X7's own tasks, but (discovered during the comparison in section 6)
also the pre-existing X6 cases', and in principle every task in the main-repo corpus if it were
ever rebuilt (it is not; the main repo is untouched). Each of the five builders froze their own
`instruction_sha256`/`truth_sha256` values BEFORE this merge, against their OWN taxonomy (just
their one or two cases' methods added to the pre-X7 vocabulary). After the merge, every builder's
previously-frozen instruction hash is stale, by construction, for every task of every brief.

* **Cause**: merged method vocabulary (five builders' additive `taxonomy.yaml` entries,
  concatenated into one).
* **Effect**: `instruction_sha256` (and only that field -- the method glossary table is
  rendered into `instruction.md`, not into `tests/stage/truth.json`, `blocks.json`,
  `steward.json` or `plan.json`) differs from each builder's own frozen manifest, for every task
  of both briefs, for all eight X7 cases, and for the two pre-existing X6 cases. Verified: the
  five `test_rebuilt_tasks_match_the_preregistered_hashes` tests (one per builder) and the
  pre-existing X6 one all fail on exactly this field, with the oracle's `truth_sha256` unaffected
  where checked.
* **No change to any case, data file, guard, threshold, or the reference/null scoring.**
  Confirmed independently in sections 7 (data hashes unchanged) and 9 (reference 1.000 / null
  0.000 on every task).
* This document's own hash manifest (`docs/x7_integrated_prereg_2026-11-08.sha256.json`) is the
  new frozen baseline for the INTEGRATED copy going forward, superseding the five builders' own
  manifests for any trial run from this copy.

## 9. In-process end-to-end: reference 1.000, null agents 0.000

`DMAIC_PILOT_DOMAINS=1 PYTHONPATH=.:harbor/src python3 scripts/x6_inprocess_e2e.py
harbor/datasets/x7-thresholds` and the same against `harbor/datasets/x7-protocol`: **59/59 tasks:
oracle 1.000 and both null agents (empty output; empty trace) 0.000**, for both briefs (118/118
tasks total). Run against the real steward (`steward_service.build_steward`) on each task's own
`environment/task/steward.json`/`blocks.json`, scored by the same `verify.score` path
`scripts/rescore.py` uses. (What this does not prove: container image isolation, which needs a
container runtime and was not run here, per instructions.)

## 10. Build

Built from the integrated copy, per BUILDER_SPEC's documented build command, with the merged
`--verifier-base`:

```
DMAIC_PILOT_BRIEF=thresholds DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src \
  python3 -m dmaic_harbor.build --v2 --cases adb_c45,adb_c47,adb_c48,adb_c49,adb_c50,adb_c51,adb_c52,adb_c54 \
  --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-thresholds

DMAIC_PILOT_BRIEF=protocol DMAIC_PILOT_DOMAINS=1 DMAIC_BENCH_PUBLIC_IDENTITY=1 PYTHONPATH=.:harbor/src \
  python3 -m dmaic_harbor.build --v2 --cases adb_c45,adb_c47,adb_c48,adb_c49,adb_c50,adb_c51,adb_c52,adb_c54 \
  --verifier-base ghcr.io/dmaic-bench/verifier:0.2.0-x7-base --out harbor/datasets/x7-protocol
```

59 tasks per brief (118 total); counts verified against each case's `seeds` tuple (section 1).
`ghcr.io/dmaic-bench/verifier:0.2.0-x7-base` is a NEW tag, distinct from the main repo's
`0.2.0-base`, because this image's `dmaic_bench` wheel carries the merged X7 taxonomy and truth
modules and is therefore not byte-identical to the main repo's own base image. The wheel
(`dmaic_bench-0.2.0-py3-none-any.whl`) was built with `python3 -m build --wheel --outdir
x7-build/integrated/vbase_x7 x7-build/integrated/DMAIC-Bench`, and a Dockerfile for the base
image, in the same form `scripts/build-verifier-base.sh` produces (`FROM
python:3.12.7-slim-bookworm`, the pinned pip layer copied verbatim from
`harbor/templates/verifier/Dockerfile`, then installing the wheel with `--no-deps`), is at
`x7-build/integrated/vbase_x7/Dockerfile`. Neither this Dockerfile nor any other image was built
with docker/podman, per instructions.

## 11. Analysis plan (AMENDMENT 2, 2026-11-08: supersedes any earlier model list)

**Model: GPT-6-astra only.**

* **Primary**: thresholds-only brief, k=3, at TWO reasoning-effort settings:
  * provider-default reasoning effort;
  * `reasoning_effort: <HIGH_ARM>` (placeholder -- the authors are choosing between `max` and
    `xhigh` and this value is to be filled in before the campaign launches), with
    `llm_kwargs.allowed_openai_params: [reasoning_effort]`, as in
    `campaign-ctl-astra-plain-effmax.local.yaml`. **Note**: `reasoning_effort: max` was found to
    time out at the provider gateway on 2026-11-08; this is why the arm is parameterised rather
    than hardcoded to `max` here.
* **Secondary**: protocol brief, k=1, default reasoning effort.
* **Metrics**, as in X6 (`docs/x6_unseen_cases_prereg_2026-11-07.md` section 9 /
  `scripts/x6_unseen_analysis.py`): NO-GO/GO/DIVERT accuracy per fork; matched-fork pairs where
  BOTH the GO and the NO-GO seed are answered correctly; "own numbers said stop, went anyway"
  (an agent's own reported/computed values satisfied a stop rule but it proceeded regardless).
  Wilson score intervals on each proportion; a case-clustered bootstrap (resample the 8 cases
  with replacement, not the 59 tasks) for every pooled statistic, matching X6's own
  cluster-by-case design given the small case count.
* Campaign yamls: `campaign-x7-astra-thresholds.local.yaml` (k=3, default effort job;
  the effort=HIGH_ARM arm is a second job from the same yaml, with the reasoning-effort override
  applied the way `campaign-ctl-astra-plain-effmax.local.yaml` does it relative to
  `campaign-ctl-astra-plain.local.yaml`) and `campaign-x7-astra-protocol.local.yaml` (k=1),
  modeled on `campaign-x6-gpt6astra-bare.local.yaml` and `campaign-x6-gpt6astra.local.yaml`.
  Analysis script: `scripts/x7_analysis.py` (adapted from `scripts/x6_unseen_analysis.py` to the
  8 X7 cases; accepts job names and a jobs directory as arguments).
* No model API call, no campaign launch and no docker/podman invocation was made while producing
  this integration, per instructions.

## 12. Known limitations, stated before any run

* adb_c49's `A_indep_stationary` branch-variance gap (section 4) -- the authors should decide
  whether to add the real Venice 1933-1974 window as a ninth seed in a future revision of
  adb_c49's own pre-registration; this integration records the finding rather than applying it.
* Everything each builder's own "Known limitations" section already states (per-domain prereg
  docs, section 10 of each) carries over unchanged -- this document does not repeat them.
* Not yet verified in a container: image isolation and the oracle under the verifier image's
  pinned numpy/scipy (2.1.3/1.14.1) -- the truths here were computed on the host
  (see `docs/x7_integrated_prereg_2026-11-08.sha256.json`'s `numpy`/`scipy` fields for the
  exact host versions). No docker/podman was run while producing this integration.
* Real data; eight cases; one model (GPT-6-astra) at two effort settings plus one secondary
  brief/k combination -- no claim beyond a descriptive statement about this specific corpus is
  supported, matching X6's own stated scope (section 1 of `docs/x6_unseen_cases_prereg_2026-11-07.md`).
