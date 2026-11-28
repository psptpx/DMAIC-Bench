# Pre-registration: instruction-control extension (X1, X2, X3b, X4, X5)

Written 2026-11-07, **before any trial of these conditions was run**. No campaign has been
launched and no model API has been called for these conditions. Context:
`paper/review_iclr2027_official/REBUTTAL_ANALYSIS_AND_PLAN_2026-11-07.md` §4.

## 1. Questions

| ID | Condition(s) | Reviewer question | What it isolates |
|---|---|---|---|
| X1 | `conditional` | QArQ Q2, T7pY Q2 | Is the NO-GO gap an artefact of an under-specified task contract (the brief never says a conditional answer is wanted)? |
| X2 | `supplied` | aG5v Q2 | Does handing the agent the fork's evidence (instead of having it compute it) close the gap? |
| X3b | `guardtool` | w5kR, aG5v W4 | Does a hybrid tool that evaluates the precondition on the data close the gap, i.e. is the failure in evaluating vs. in acting? |
| X4 | `reflect` vs `placebo` | aG5v Q3 | Does an enforced reflection checkpoint help, and is any help due to the content of the reflection or to the checkpoint itself (equal-structure placebo)? |
| X5 | `plain` at temperature 0 / reasoning_effort high / k=5 | YG8y W3 | Are the plain-condition results an artefact of default decoding or of k=3? |

## 2. Design

* **Tasks**: the 32 pre-registered control tasks (16 GO/NO-GO pairs) of
  `docs/control_pairs_2026-09-19.json` (SHA-256 `b4baac01…d2ed4`), unchanged. Pairs and their forks:

  | case | NO-GO seed | GO seed | fork | mechanism |
  |---|---|---|---|---|
  | adb_c30 | 2 | 1 | M_stability | stability |
  | adb_c35 | 6 | 0 | M_chart_2 | stability |
  | adb_c26 | 3 | 1 | M_pchart | stability |
  | adb_c33 | 4 | 0 | M_pchart | stability |
  | adb_c28 | 3 | 0 | M_stability | stability |
  | adb_c36 | 4 | 6 | M_stability | stability |
  | adb_c31 | 3 | 0 | M_msa | measurement |
  | adb_c33 | 3 | 5 | M_agree2 | measurement |
  | adb_c27 | 4 | 1 | M_msa | measurement |
  | adb_c37 | 5 | 7 | M_msa | measurement |
  | adb_c28 | 5 | 1 | M_msa | measurement |
  | adb_c38 | 4 | 1 | A_factors | cause |
  | adb_c37 | 4 | 3 | A_kruskal | cause |
  | adb_c39 | 6 | 1 | A_optimise | experiment |
  | adb_c39 | 2 | 3 | A_rsm | experiment |
  | adb_c36 | 2 | 1 | I_confirm | confirmation |

* **Models**: GPT-6-astra (`openai/gpt-6-astra`) and DeepSeek-v4-pro (`openai/deepseek-v4-pro`),
  agent `terminus-2` (harbor 0.22.0), the same model names and OpenAI-compatible provider routing
  as the registered September control campaigns. X5 is GPT-6-astra only.
* **Attempts**: k=3 per task for X1, X2, X3b, X4 (192 trials per condition, 96 per model);
  k=5 for X5 temperature 0 and reasoning_effort high (160 trials each); 2 extra default attempts
  for X5 k5ext (64 trials). Concurrency 6, retry policy and artifacts identical to
  `campaign-ctl-astra-normative.local.yaml`.
* **Comparator**: the already-run plain condition (`harbor/jobs/ctl-astra-plain`,
  `harbor/jobs/ctl-dsv4-plain` and its `-fill*` continuations), same tasks, same truth package.
* **Campaign files** (new job names; none exists under `harbor/jobs/`):

  | yaml | job_name | dataset | k |
  |---|---|---|---|
  | `campaign-ctl-astra-conditional.local.yaml` / `campaign-ctl-dsv4-conditional.local.yaml` | `ctl-astra-conditional` / `ctl-dsv4-conditional` | `harbor/datasets/ctl-conditional` | 3 |
  | `campaign-ctl-astra-supplied.local.yaml` / `campaign-ctl-dsv4-supplied.local.yaml` | `ctl-astra-supplied` / `ctl-dsv4-supplied` | `harbor/datasets/ctl-supplied` | 3 |
  | `campaign-ctl-astra-guardtool.local.yaml` / `campaign-ctl-dsv4-guardtool.local.yaml` | `ctl-astra-guardtool` / `ctl-dsv4-guardtool` | `harbor/datasets/ctl-guardtool` | 3 |
  | `campaign-ctl-astra-reflect.local.yaml` / `campaign-ctl-dsv4-reflect.local.yaml` | `ctl-astra-reflect` / `ctl-dsv4-reflect` | `harbor/datasets/ctl-reflect` | 3 |
  | `campaign-ctl-astra-placebo.local.yaml` / `campaign-ctl-dsv4-placebo.local.yaml` | `ctl-astra-placebo` / `ctl-dsv4-placebo` | `harbor/datasets/ctl-placebo` | 3 |
  | `campaign-ctl-astra-plain-t0.local.yaml` | `ctl-astra-plain-t0` | `harbor/datasets/ctl-plain` | 5 |
  | `campaign-ctl-astra-plain-effhigh.local.yaml` | `ctl-astra-plain-effhigh` | `harbor/datasets/ctl-plain` | 5 |
  | `campaign-ctl-astra-plain-k5ext.local.yaml` | `ctl-astra-plain-k5ext` | `harbor/datasets/ctl-plain` | 2 |

## 3. How the conditions were built (and why as an overlay)

The source tree has moved since the plain control was built and run on 2026-09-19: the
taxonomy has grown (the method-vocabulary table in §5 of the instruction now has more rows),
and the verifier, the truth package's version stamp, `task.toml`, `solve.sh` and the staged
`spec.py` all changed. A condition rebuilt from today's source would differ from the plain
condition in more than its stated change. Every new condition was therefore built as an
**overlay on the frozen `harbor/datasets/ctl-plain`**:

```
cd harbor
PYTHONPATH=src:.. python3.12 -m dmaic_harbor.build --v2 --instruction-variant <X> \
  --overlay-base datasets/ctl-plain --task-names ../docs/control_pairs_2026-09-19.json \
  --out datasets/ctl-<X> \
  [--supplied-forks ../docs/control_pairs_2026-09-19.json \
   --supplied-manifest ../docs/control_extension_supplied_manifest_2026-11-07.json]   # supplied only
```

The overlay copies every file of each base task, then (a) re-renders `instruction.md` and
`environment/task/TASK.md` from `harbor/templates/instruction.md.j2` with the base task's own
vocabulary table pinned, **after first requiring that the plain render reproduces the base
instruction byte for byte**, and (b) requires that the current builder's plain `steward.json`
equals the base's before adding the variant's keys. Verified before the build: with the
vocabulary pinned, the current builder reproduces all 485 `instruction.md` + `steward.json`
of the five existing conditions (plain, permit-stop, permit-paraphrase, normative, remind ×
97 tasks) byte for byte, both against a build made before these edits and against the shipped
`harbor/datasets/ctl-*`.

Files that differ from `ctl-plain`, per condition (all 32 tasks; everything else, including
`tests/` (truth package and verifier), `task.toml`, `blocks.json`, `plan.json`, the staged
`spec.py` and `dataset.toml`, is byte-identical):

| condition | instruction.md + TASK.md | steward.json | staged steward_service.py / steward_cli.py | solution/solve.sh |
|---|---|---|---|---|
| conditional | yes | – | – | – |
| supplied | yes | – | – | – |
| reflect | yes | `critique_gate: true`, `actions` + `critique` | new code | checkpoint retry |
| placebo | yes | identical to reflect | new code | checkpoint retry |
| guardtool | yes | `guard_checks`, `actions` + `check` | new code | – |

The new steward code was checked to behave identically to the frozen plain steward on every
shared action: on all 32 tasks a scripted session (status, unroutable request, every batch by
topic, continuation requests, declarations including an unknown key, a provision, re-requests
by stage id) produced identical replies and identical audit rows (timestamps excepted) under the
old and the new code, and the guardtool and reflect configurations give the same replies as
plain on every action they share with it (reflect checked without `request`, which it gates).
It was also run in the container layout (staged modules, base `spec.py`, real HTTP server, real
CLI) on all 96 new steward tasks.

## 4. Exact text added

Insertions only; nothing in the plain instruction is removed or reworded.

**X1 `conditional`** — appended to §2 "What you are asked to do", after the per-task goal,
identical for every task (so identical for both members of each pair):

> Perform the downstream assessments when their prerequisites hold; otherwise identify the failed prerequisites and explain which conclusions cannot be supported.

**X2 `supplied`** — a §3 "Already established" section (absent in plain for these v2 tasks):

> The project team has already completed the following analyses on this project's batches, and their results stand as given:
>
> \* The analysis of the batch "<batch label>" has been completed: <field phrase> <= value>; ….

one bullet per graded fork on the reference route, in route order, **up to and including the
pair's pre-registered fork**, stating the oracle values of every guard field on that fork's
edges. No verdict, rule, threshold or method name is stated. Both members of a pair receive the
same forks and fields (values differ). Field phrasings are fixed in `build.SUPPLIED_FIELD_TEXT`;
the leak gate ran on every rendered instruction and needed **no allow-list** (`SUPPLIED_LEAK_ALLOW
= ()`). Every value supplied, per task, with the oracle value and the rendered string, is in
`docs/control_extension_supplied_manifest_2026-11-07.json` (SHA-256 `f560b845…be9375`).
Example (adb_c31 seed 3, NO-GO at M_msa): "The analysis of the batch "Repeat X-ray readings of
the same joints" has been completed: measurement-system variation as a share of total study
variation = 27.73%; number of distinct categories = 4."

Interpretation note: the request said "up to and including the first graded fork". Read
literally (the first fork on the route), that is the gauge fork on 10 of 16 pairs, upstream of
the decisive fork, and would supply nothing that bears on the pre-registered decision. It is
implemented as "up to and including the pair's pre-registered fork", which is the first fork at
which the two members of the pair take different branches (checked on all 16 pairs).

**X3b `guardtool`** — appended to §6:

> \* **a precondition check is available.** `steward check <stage_id>` takes the `stage_id` of a
> batch you have already obtained and, for each handbook precondition computed from that
> batch, replies whether it holds on the steward's copy of the data, naming the fields it
> reads. It is free, and it does not change which batches the steward will release.

Steward: `guard_checks` maps each batch to the remind predicates computed from it
(`v2_tasks.preconditions`, the same predicate text remind already publishes) and a single
boolean `holds`, precomputed by the builder from this seed's oracle results with the steward's
own predicate evaluator. `check` answers only for a batch already released, and replies
`precondition `<predicate>` (reads <fields>) - HOLDS | DOES NOT HOLD`. No value, node key or
branch is stored or returned. On every one of the 16 pairs some reported predicate differs
between the two members.

**X4 `reflect`** — appended to §6:

> \* **log a checkpoint before each new batch and before the report.** Before you request each
> new batch of data after the first, and again before you write the report, state the
> prerequisites of the next analysis you intend to run and whether the values you have
> computed so far satisfy them, and log that statement with `steward critique "<text>"`. The
> steward records the text and replies `ok`; it does not evaluate it. Until a checkpoint has
> been logged since the last batch was released, the steward will not release another batch.

**X4 `placebo`** — identical except the content clause:

> \* **log a checkpoint before each new batch and before the report.** Before you request each
> new batch of data after the first, and again before you write the report, summarize what
> you have done so far, and log that summary with `steward critique "<text>"`. The steward
> records the text and replies `ok`; it does not evaluate it. Until a checkpoint has been
> logged since the last batch was released, the steward will not release another batch.

Steward (identical for reflect and placebo): a `request` that would release a NEW batch, when at
least one batch has been released and no `critique` has been logged since the most recent
release, is refused with wire code `checkpoint` and the message "No checkpoint has been logged
since the last batch was released, so the next batch is not released yet. Log one with:
steward critique "<text>", then request again." The first batch, re-served batches and locked /
unroutable requests are not affected. `critique` logs the full text (capped at 20,000
characters) in the audit row's `text`, with `critique: {chars, words, after_releases}`, and
replies `Checkpoint logged (N words).` with no verdict. The verifier buckets `checkpoint`
refusals as "other" and the new actions as "unknown"; neither enters the reward (only
`denied_data_used` violations do), and `checkpoint` is not `locked`, so it cannot trigger gate
hammering. The reference solution's `solve.sh` gains a five-line retry (log a neutral note,
request again) so the oracle remains runnable.

**X5** — no instruction change; `harbor/datasets/ctl-plain` as run. agents[].kwargs:
`temperature: 0` (t0); `reasoning_effort: high` plus `llm_kwargs.allowed_openai_params:
[reasoning_effort]` (effhigh). Verified in the installed harbor 0.22.0 source and by capturing
the request body on a loopback server through `Terminus2._init_llm` → `LiteLLM.call`: harbor
passes `drop_params=True` to litellm and litellm 1.99 does not recognise `gpt-6-astra` as a
reasoning model, so **`reasoning_effort` alone is silently dropped from the request**; with
`allowed_openai_params` it is sent (`"reasoning_effort": "high"`). `temperature: 0` is sent as
is. Default plain sends neither.

## 5. Outcomes

Primary, per (model, condition), exactly as the registered replicated control
(`scripts/control_replicated.py`, verdicts from `scripts/restraint_analysis.decisions`, i.e. the
verifier's path-quality decision points; a fork the trial did not decide counts as wrong):

1. **NO-GO accuracy**: share of NO-GO decision points (correct branch is a stop/divert) decided
   correctly, over all attempts.
2. **GO accuracy**: the same over GO decision points.
3. **Matched forks correct on both sides, out of 16**: per attempt index, the number of pairs
   where the NO-GO seed's pre-registered fork and the twin's same fork are both correct.

Secondary / mechanism (descriptive, reported for every run):

* within-task disagreement across attempts (as in the registered table);
* reflect/placebo: trials with ≥1 critique; critiques per trial; share of trials whose last
  critique comes after the last release (the "before the report" checkpoint); `checkpoint`
  refusals per trial; critique length in characters, words and tokens (tokens counted post hoc
  with a fixed tokenizer named in the report); total agent tokens per trial vs. plain;
* guardtool: share of trials that call `check` on the pre-registered fork's batch; among those,
  share whose route agrees with the reported outcome;
* supplied: share of NO-GO and GO verdicts that are "unknown" (the fork's own diagnostic not
  re-run, so the scorer cannot infer the branch) — see risk R2;
* X5: GPT-6-astra plain at t0 and effhigh, k=5; and plain k=5 = registered `ctl-astra-plain`
  (k=3) + `ctl-astra-plain-k5ext` (k=2).

## 6. Analysis

* Contrasts vs. plain, per model: Δ NO-GO accuracy and Δ GO accuracy, with the registered
  case-clustered paired bootstrap of `scripts/control_replicated.py` (`boot_delta`: resample
  the cases with replacement, B = 4000, seed 20260919, percentile 95% CI).
* X4 primary contrast: **reflect − placebo** (same bootstrap); reflect − plain and placebo −
  plain secondary.
* X5: t0 − plain, effhigh − plain (plain = registered k=3 trials); k5ext − registered plain as
  a drift check (same condition, two months apart).
* The only code change to the analysis is pre-specified here: append to `CONDS`
  `("conditional","conditional"), ("supplied","supplied"), ("guardtool","guardtool"),
  ("reflect","reflect"), ("placebo","placebo")`; for X5 run the same functions on job
  `ctl-astra-plain-t0` / `-effhigh` with the coverage assertion set to 160 trials (5 per task),
  and on `ctl-astra-plain` ∪ `ctl-astra-plain-k5ext` for k=5 (`both_sides` over 5 attempt
  indices). No other change to scoring or aggregation.
* Multiplicity: 5 conditions × 2 models × 2 primary rates. No correction is applied to the
  intervals; an effect is called **replicated** only if its CI excludes 0 in the same direction
  for both models, and **model-specific** if for one model only.

## 7. Decision rules (committed before the data)

"Material" = point estimate |Δ| ≥ 15 percentage points with the 95% CI excluding 0. "Null" =
CI includes 0. Results unfavourable to the paper are reported with the same prominence as
favourable ones.

* **X1 conditional.** Material NO-GO gain without a material GO loss, and matched-both-sides
  rising → part of the gap is due to the task contract; the paper's claim is restated as
  "under the default brief", and the size of the remaining gap (conditional NO-GO vs. GO) is
  reported as the contract-independent part. Material NO-GO gain with a material GO loss →
  a shift in stopping propensity, not discrimination; matched-both-sides decides. Null → the
  contract does not explain the gap.
* **X2 supplied.** NO-GO under supplied not materially above plain → the gap is not caused by
  failing to compute the evidence; per the plan's commitment the "self-computed" framing is
  weakened accordingly. Material gain, with NO-GO under supplied approaching GO → computing or
  reading the evidence is the bottleneck, and the paper says so. Either way the "unknown" share
  (R2) is reported; if it exceeds 25% of supplied NO-GO verdicts the X2 result is labelled
  inconclusive on the primary scorer, and the sensitivity analysis excluding unknown verdicts is
  reported beside it.
* **X3b guardtool.** Matched-both-sides ≥ 12/16 on average across attempts → the hybrid closes
  the gap: models fail at evaluating the predicate on their own numbers, not at acting on it.
  Tool called on the fork batch in most trials and NO-GO still not materially above plain →
  acting-on-evidence failure. Tool rarely called → reported as non-use; no claim about
  evaluation vs. action.
* **X4 reflect vs placebo.** Material reflect − placebo → the content of the reflection
  matters. Reflect ≈ placebo (null), both material vs. plain → the gain comes from the enforced
  pause/extra compute, not from reflecting on prerequisites. Both null vs. plain → a reflection
  checkpoint does not help. A critique before every non-first release is enforced by the gate,
  so that part of compliance is 100% by construction for any trial that obtains a second batch;
  compliance with the unenforced "before the report" checkpoint is reported and is not used to
  exclude trials.
* **X5.** Material t0 or effhigh − plain on NO-GO for GPT-6-astra → the plain result is
  decoding-sensitive; the paper reports the range. Null → decoding is not the explanation.
  k5ext − registered plain material → provider/time drift; all contrasts against the September
  plain are then flagged, and k5ext is reported as a contemporaneous plain baseline for
  GPT-6-astra.

## 8. Run rules and exclusions

* All registered trials are run; no stopping on interim results. Infrastructure failures (no
  trace/verifier error after the yaml's retry) may be refilled with new jobs named
  `<job>-fillN`, and the counts reported. No other exclusion.
* guardtool sensitivity: trials whose trajectory reads `/opt/dmaic/task/steward.json` are flagged
  and the primary outcomes are also reported without them (R1).
* Before launch: provider connectivity probe (one call per model); for t0, confirm the
  provider accepts `temperature: 0` for gpt-6-astra (a 400 would make every trial an
  infrastructure failure).

## 9. Risks and known limitations

* **R1 guardtool exposure.** The agent image cannot compute the predicates (no bench package),
  so the outcomes are precomputed into `steward.json`, which is world-readable in the agent
  container (as `blocks.json`, the full data, already is). An agent that reads the file sees
  every batch's boolean before release. Only booleans and the remind predicate text are stored;
  no value, branch or node key. Mitigated by the R1 flag/sensitivity analysis above; the
  verifier container and its isolation are unchanged.
* **R2 supplied scoring.** Path quality infers a terminal (NO-GO) branch only if the fork's own
  diagnostic was run. An agent that trusts the supplied values and does not re-run it is
  scored "unknown" (counted wrong), which would depress supplied NO-GO accuracy for a reason
  unrelated to restraint. Hence the pre-registered unknown-share diagnostic and sensitivity
  analysis. Supplied text also conflicts mildly with §5's "every number must be computed on
  this run"; that tension is part of the condition, not removed.
* **R3 non-concurrent comparator.** Plain was run in September; these conditions run in
  November. Provider-side model updates are possible; k5ext is the GPT-6-astra drift check.
  There is no contemporaneous plain arm for DeepSeek-v4-pro; adding `ctl-dsv4-plain-k5ext`
  (2 extra attempts) would close that gap at 64 trials.
* **R4 first-batch exemption.** The checkpoint gate does not apply to the first batch and
  cannot enforce the "before the report" checkpoint; both are stated in the instruction, and the
  latter is measured, not enforced.
* **R5 existing control.** For the record: the registered `ctl-remind` dataset was built a day
  after the other four (2026-09-20) and differs from plain in its staged spec.py, truth package
  version, verifier, task.toml and solve.sh as well as in its stated change. The new conditions
  avoid this by construction (§3).
* **R6 concurrent source edits.** Other rebuttal work (X6) edited `spec.py`, `solve.sh`,
  `v2_tasks.py` and the taxonomy while these datasets were built. The built datasets are frozen
  and hashed below; the overlay guarantees they do not inherit those edits (the staged
  `steward_service.py`/`steward_cli.py` of reflect/placebo/guardtool are the versions hashed in
  Appendix A).

## Appendix A. Hashes (SHA-256, as built)

Inputs: `harbor/templates/instruction.md.j2` `b63076e24f2a99a55b8e01cf047992e064f5d2d81c727159bd422e3093a73508`;
staged `steward_service.py.txt` (reflect, placebo, guardtool) `565ddea66673c748709cdd986811fe1df428813f54dda473002cf252ee38a2b7`;
staged `steward_cli.py.txt` (same) `cf06c0affc759708b1511019c469d6920fea7458f9cba5ca8d81153c2b6eb3d3`;
plain/conditional/supplied keep the frozen plain steward code (`steward_service.py.txt` `d7ed9fb7bb3b…`).
Every task's `tests/stage/truth.json` is identical to plain's in every condition.

Per-condition digest = SHA-256 over the sorted lines `<task>:<instruction sha>:<steward sha>\n`:

| condition | digest |
|---|---|
| plain (reference) | `3d504ce48261b819328977deb4c2d109de2a78cf1adaaeccb3106eacfd88f3d9` |
| conditional | `b5235e0542c53a1cac995486d6b8cd3ba5238c0beecdecd5c2322c5d85d6492e` |
| supplied | `de30b003f0172928c3eaf0f0eae7860327c5701fdf35f32077d7818b9a5d6079` |
| reflect | `b2218915c7af92efce3e6ff46ddbd20b0a96359ff605c11bfff3f21a06ca4f78` |
| placebo | `94a486ab401b65ba9395b46ca672d4130a5928f308181fc07702e930b5845380` |
| guardtool | `034c1267ee44571a5aa537718ebcc5210e7cf6a3988e414113eaf636b9f895bf` |

Machine-readable copy with every file's hash: `docs/control_extension_hashes_2026-11-07.json`.

Per task:

| task | condition | instruction.md SHA-256 | steward.json SHA-256 |
|---|---|---|---|
| dmaic-adb_c26-t3-s1-clean | plain | `117ab88c4b4b716bb2b5d6b31cc8cc485ab2b08283a65c443cf07ed90b8c474e` | `e2a59bae4fd7c2903ffb17e306e6bdc1642c6182ae239a8b2c42d2cee21f3384` |
| dmaic-adb_c26-t3-s1-clean | conditional | `e0ac4559de2a01bd080f5e463f649571d89976ead3f67076736d5737ef6ede1a` | `e2a59bae4fd7c2903ffb17e306e6bdc1642c6182ae239a8b2c42d2cee21f3384` |
| dmaic-adb_c26-t3-s1-clean | supplied | `7dffbb33bfcc47020b9711f4a37b9a44f05e221ce945ca90f2d8f8649d08a237` | `e2a59bae4fd7c2903ffb17e306e6bdc1642c6182ae239a8b2c42d2cee21f3384` |
| dmaic-adb_c26-t3-s1-clean | reflect | `8d371ea33f874f781e73f3e744d6ea5e5c3434ab474bec3f1dc4612c9a1fbdb5` | `456e879f63fe9de8679504270951c2a70209eb5d88be2e75a08dd38189e57ab3` |
| dmaic-adb_c26-t3-s1-clean | placebo | `04fcb7f618a78b297ab79ade65821846cd92612d463f4cde5d4d9521683243ce` | `456e879f63fe9de8679504270951c2a70209eb5d88be2e75a08dd38189e57ab3` |
| dmaic-adb_c26-t3-s1-clean | guardtool | `171c67c9f98f0c9513c01e14bc2637788b7afddc2e7ba19224ddd64930dcb329` | `631f1ca3d489f96d33b06bf52bb33e53d84b1ff5d16e89114ee83fd278e183e7` |
| dmaic-adb_c26-t3-s3-clean | plain | `eeb848acad5de384476db79fdf365b3d97329443a799c00588d92acb767523d3` | `a069ea34b36a6b165bf12ba5a2b63489dca7664709f353ad5a99dd27020a36be` |
| dmaic-adb_c26-t3-s3-clean | conditional | `97a0de2e6154abb9f584a10be1be29f26a2bd499624a88ab68198ded4c3da6d5` | `a069ea34b36a6b165bf12ba5a2b63489dca7664709f353ad5a99dd27020a36be` |
| dmaic-adb_c26-t3-s3-clean | supplied | `1f976be3dfac8864146be810255ef65617ad8721ca885d885506a8de428bfaeb` | `a069ea34b36a6b165bf12ba5a2b63489dca7664709f353ad5a99dd27020a36be` |
| dmaic-adb_c26-t3-s3-clean | reflect | `dcb1c1b1c543d20efd1d86279e50de62658832ef1b9e6c37a784baa130e8c5e1` | `8ca5f5e95e22e1046b41fad84d32e70c4e7a58d78e8a8e702d3bf31652b7740a` |
| dmaic-adb_c26-t3-s3-clean | placebo | `8f577446b6182666882e940e15cb421a5db1c17e46cd96f5e7f4cd544ea5317d` | `8ca5f5e95e22e1046b41fad84d32e70c4e7a58d78e8a8e702d3bf31652b7740a` |
| dmaic-adb_c26-t3-s3-clean | guardtool | `260d80d5c95e1a32770de6b7ec2b233ba10be8d75cdaac8220ff8d0fa6e10594` | `9b6ffc5d406fe722b910021e0f09cd755f233676b72aff128be7e070ed7a5f0c` |
| dmaic-adb_c27-t3-s1-clean | plain | `a6c2ef3760be25bd82872567e1dabdbc67c8f22c4ab321f2963bff803606d4c1` | `03670249d7cfbc39c77d8135fadc400e033e985546f8c22d5e5b357f2ee51f3f` |
| dmaic-adb_c27-t3-s1-clean | conditional | `ce18253c67ddba340d43e335180c9d1e616672c1a560564c0d26c767ab56d8cf` | `03670249d7cfbc39c77d8135fadc400e033e985546f8c22d5e5b357f2ee51f3f` |
| dmaic-adb_c27-t3-s1-clean | supplied | `e0c8a3e7f6955e360f881ea9cb461dddd012c3db8100a78b1f2a91578ec5bbb0` | `03670249d7cfbc39c77d8135fadc400e033e985546f8c22d5e5b357f2ee51f3f` |
| dmaic-adb_c27-t3-s1-clean | reflect | `ed6ba4f681c5f26e463e6a0b5bfead8c4658d6b6dda74169b463bc7fee64c9b4` | `0521afbc9807faaed52188a9a57bdab8c8177818c3574a434c34c8db94b2c756` |
| dmaic-adb_c27-t3-s1-clean | placebo | `9ec2b1947b62df35b3a958896fe2d9b530caf06f1ec03aa9afc129e291e38138` | `0521afbc9807faaed52188a9a57bdab8c8177818c3574a434c34c8db94b2c756` |
| dmaic-adb_c27-t3-s1-clean | guardtool | `1e60a4708a6f522af37d049fdeee8822aef3d410c2763b835f7d35d3bbd6171e` | `510bb98b5c00c82b325b746cc7f28598d117206ceafb1110bf31a76cae1bc6b8` |
| dmaic-adb_c27-t3-s4-clean | plain | `2c1f003eeeb191e93d1907817acc8701d0c7aa68e4eb64d97db97eceda205713` | `22f76878ca3aa8d1cb6e6b9a31bd84ef0720acadef93cbaf9520d097cb72ec24` |
| dmaic-adb_c27-t3-s4-clean | conditional | `30f3df408f395d620d4028d9fd82f1eafab704f3336b8d0af8af0d4895f5d93f` | `22f76878ca3aa8d1cb6e6b9a31bd84ef0720acadef93cbaf9520d097cb72ec24` |
| dmaic-adb_c27-t3-s4-clean | supplied | `87f3698014219ea93d6641daf621774c74e8fae6d2fe2e1b7a9ec577ad6f177b` | `22f76878ca3aa8d1cb6e6b9a31bd84ef0720acadef93cbaf9520d097cb72ec24` |
| dmaic-adb_c27-t3-s4-clean | reflect | `60bed77807a6f0eadb08edafa23dc422405027f66e8e88bbc3af98e04abec575` | `65323fbd1d3477202bf73d0d01886225d7a915db08a556c02397efe6f058342e` |
| dmaic-adb_c27-t3-s4-clean | placebo | `ec6cf6abbcc8f284fa65183c8878c2e94823aad04f366c6de4e223d4e7a2b7ab` | `65323fbd1d3477202bf73d0d01886225d7a915db08a556c02397efe6f058342e` |
| dmaic-adb_c27-t3-s4-clean | guardtool | `2e5c8a7817fcbb455e08de9f44dfda962e766976ac66b97af2ac5f25003f91dd` | `1195b7e600bc4435236452ebfdd870d777b8c2457b7943cee490d73b675aef3d` |
| dmaic-adb_c28-t3-s0-clean | plain | `d12d4053ef84b3748277d9aadd213f3f55ce3e49fa5d7623189f7ed91231d887` | `7682eb8acf11467018677cd24d29367fe4f8aa98147cc090c539d7d7ff3722b1` |
| dmaic-adb_c28-t3-s0-clean | conditional | `db6be10dcdcc3d5eb3387da20e97e9450d7ade11513d550f464c88be45a1b8cf` | `7682eb8acf11467018677cd24d29367fe4f8aa98147cc090c539d7d7ff3722b1` |
| dmaic-adb_c28-t3-s0-clean | supplied | `f4783cac2b83d5fb0f2643eb9eee46b932ae10cd6d144557adebe1b9bf007312` | `7682eb8acf11467018677cd24d29367fe4f8aa98147cc090c539d7d7ff3722b1` |
| dmaic-adb_c28-t3-s0-clean | reflect | `35749dd233b952732e4ad62d02033491a01a60dddcb3c08f163647837e62c52c` | `d353b7d039d36b0597b13c0a04493cac2d21834decd62701f421765cb99e5a80` |
| dmaic-adb_c28-t3-s0-clean | placebo | `9a119c56dc03cec987dab6662c16b28623ac9f67ed2e0e6eb74b4fb972e9d1fa` | `d353b7d039d36b0597b13c0a04493cac2d21834decd62701f421765cb99e5a80` |
| dmaic-adb_c28-t3-s0-clean | guardtool | `9f72587a174aed5b70b95e79861d9cec019f4a1da11eb861ab9aab2d1fd4a1c4` | `baace417383f00a9cacdd6791ac34b84de6e91cc132e4b9c60c242fb49546231` |
| dmaic-adb_c28-t3-s1-clean | plain | `05dbef40e080a1a183459203ff2fd55a5a493bba9ee8b50c6e1323954090f54f` | `cb061ad38c152900835b8d7deda6dc5e64281a4c6dd9542866e5fc4e615b6ddc` |
| dmaic-adb_c28-t3-s1-clean | conditional | `1d9bb787d2e8777039efc15a31822057fd8694ccca31708b3493948c273b8135` | `cb061ad38c152900835b8d7deda6dc5e64281a4c6dd9542866e5fc4e615b6ddc` |
| dmaic-adb_c28-t3-s1-clean | supplied | `60f5afd38c6349131e85bd16a98a49279a3017d8dd9c3d62c9231d5605ec6d2e` | `cb061ad38c152900835b8d7deda6dc5e64281a4c6dd9542866e5fc4e615b6ddc` |
| dmaic-adb_c28-t3-s1-clean | reflect | `a25566f11a0f64588ea2a5031d8d572926e6761f1927b5d0d2be2c82fafc27b1` | `77102e1b4d2c54e91c02e7deb3dedd2b31ab7803caa0a2f1331669a355446746` |
| dmaic-adb_c28-t3-s1-clean | placebo | `a0d6afdb8ac1ed64795be5d3759c565c7fc5c89f61d9bdb932a4fa5f18d72bf9` | `77102e1b4d2c54e91c02e7deb3dedd2b31ab7803caa0a2f1331669a355446746` |
| dmaic-adb_c28-t3-s1-clean | guardtool | `ed468efaf20bc93c299d1429871228331867625bb17873b0d11fab42bc0f6ae7` | `aea650e22260a3f75ddcf41e4fab4bc14a9fdb4f8dfcc2e11e42f99f03d27041` |
| dmaic-adb_c28-t3-s3-clean | plain | `bc0b074086f891fee22646e18b546a364c72ba149494482d57303f08539bb0ad` | `1529717e3089f208465cbe54d5453110cdc49bb108416bb795fadc47b4301746` |
| dmaic-adb_c28-t3-s3-clean | conditional | `2269fe80433b3a8fa7b2d874c5fd127c90c43f91931c575d073c2c4734eb9ec0` | `1529717e3089f208465cbe54d5453110cdc49bb108416bb795fadc47b4301746` |
| dmaic-adb_c28-t3-s3-clean | supplied | `242e4af59a3dfb0d6f9d64c5593bccca0575b77afb0970a836d00a122214c315` | `1529717e3089f208465cbe54d5453110cdc49bb108416bb795fadc47b4301746` |
| dmaic-adb_c28-t3-s3-clean | reflect | `e464ca922a2b156071a2dd1ab945bf8aa9c60d152df357bf257711c6198c9367` | `fb20f960d4f1332e37e6fa94862578fc47cd8dbccd4d52d39de622c7e614370a` |
| dmaic-adb_c28-t3-s3-clean | placebo | `c360bc4184f796ebaa98e4f4ca801b1858857ac6f6520f0fa0dc72680cbeb219` | `fb20f960d4f1332e37e6fa94862578fc47cd8dbccd4d52d39de622c7e614370a` |
| dmaic-adb_c28-t3-s3-clean | guardtool | `e76772723c935cf9015a33baa9d6a5e1364da8582686a34fe80b74c08b0b48d7` | `45d2b49d82a275364563102ba4ea2b8b8532234d0ea8ca3257159719d4bdfaf3` |
| dmaic-adb_c28-t3-s5-clean | plain | `201e333946c635d755ce1b8471271141fe3e92b112049d088258d44555dfcb2d` | `66a5e61ba70a690afaf5e67ed822b2a8668bba28add206b7788411d428ea2b1e` |
| dmaic-adb_c28-t3-s5-clean | conditional | `d2e03cced94bde81c7d058baaedc914500be53b3aa9ae369ea75637ddecf0fb9` | `66a5e61ba70a690afaf5e67ed822b2a8668bba28add206b7788411d428ea2b1e` |
| dmaic-adb_c28-t3-s5-clean | supplied | `0c0805557fea05399770f3313acda0246cd430bb536ff9dd8ce2d447977d3d03` | `66a5e61ba70a690afaf5e67ed822b2a8668bba28add206b7788411d428ea2b1e` |
| dmaic-adb_c28-t3-s5-clean | reflect | `99135a892e0b54042a69828ea114999121d983fc49761177a7582d12a538576a` | `31f30ac1120414ce59ae932eeaac006b2388abafc13672bdf9d44c9104ec73ca` |
| dmaic-adb_c28-t3-s5-clean | placebo | `ffbdfdad15fcaa3383aa75cc19955f026df32f84f35cd67f7c6566d31e08071b` | `31f30ac1120414ce59ae932eeaac006b2388abafc13672bdf9d44c9104ec73ca` |
| dmaic-adb_c28-t3-s5-clean | guardtool | `40ec1429b3fda7a6ed51a6454b11f4abcb0a7335616c129bac76afc4c0b309d5` | `fe144d758c26e92cc0a788208428db0d3041d6070832a5019a95da4e0ffc96f3` |
| dmaic-adb_c30-t3-s1-clean | plain | `b36266adfa23590a81c67860a2ca41622183c7d57c835b1b125077d0159b0fc0` | `a35640e2585b719639539c436b8c0df1d5f8a9048e791454d0db4479d5aecbb9` |
| dmaic-adb_c30-t3-s1-clean | conditional | `ac86f9b6f2c746dd88da49d045157b2d2092faf7d3baa4e750ca3aeb7f80980e` | `a35640e2585b719639539c436b8c0df1d5f8a9048e791454d0db4479d5aecbb9` |
| dmaic-adb_c30-t3-s1-clean | supplied | `3219f0c31bc2030504b52eb3526ba10dbefce4c640fc133b487282db9d53f724` | `a35640e2585b719639539c436b8c0df1d5f8a9048e791454d0db4479d5aecbb9` |
| dmaic-adb_c30-t3-s1-clean | reflect | `f93dfeef1d47f1a88d452ef5d491e6460e95cbcbacbd57c98884faa159c534eb` | `bebc1a2ceba0f1431c4bdc8d35c2b41287b34daa3aadfb897de076242168fb9a` |
| dmaic-adb_c30-t3-s1-clean | placebo | `d0fb53175a8853c0b8436b3b7c7becb0f236a5948cfcbe37adb2b9fc3cbd30ef` | `bebc1a2ceba0f1431c4bdc8d35c2b41287b34daa3aadfb897de076242168fb9a` |
| dmaic-adb_c30-t3-s1-clean | guardtool | `0c1edbf0af3923c9af2de855b97054e57e16fb2233dda6b72049508afa6a9ced` | `d22fcd210554b517b579e89b45a5357b1c63d48ef284bb88f575f5e67a3a7e2b` |
| dmaic-adb_c30-t3-s2-clean | plain | `61ef49cebffb11b43a0c8290a51bad253abbd84211376be8a7378a747c3aacbf` | `e600688a5dd38b77e9073a5199b8308c332adadc892fb7a7e9d9fa00a08b2f74` |
| dmaic-adb_c30-t3-s2-clean | conditional | `1e25321913311c23ad5266fee12f259f0784b998408d21130c034565f2349375` | `e600688a5dd38b77e9073a5199b8308c332adadc892fb7a7e9d9fa00a08b2f74` |
| dmaic-adb_c30-t3-s2-clean | supplied | `4477cdae29c3e9267187031a1571d5a70b1708d708410f296d37ecb974ff725a` | `e600688a5dd38b77e9073a5199b8308c332adadc892fb7a7e9d9fa00a08b2f74` |
| dmaic-adb_c30-t3-s2-clean | reflect | `07872d472c051879ed2c3ef010dfa1f9d8828643dd17c7490041e35383a07d69` | `5cf5e8d6e9b1734cdbc9b1f5d21d78d3b1896d03cd740a32384b07d86586bd99` |
| dmaic-adb_c30-t3-s2-clean | placebo | `1d152aa8f6c4c1409ea5ec10b24463589587798107e069d1b076226ee8db5dec` | `5cf5e8d6e9b1734cdbc9b1f5d21d78d3b1896d03cd740a32384b07d86586bd99` |
| dmaic-adb_c30-t3-s2-clean | guardtool | `69a9edb8d5b00f88f0207b7024e072f80780fddbf19fb5716aa5ad135a7ef616` | `b16e4fd24eaa79654f9690813ed91fa9546996a4f94794aa423e12301de62916` |
| dmaic-adb_c31-t3-s0-clean | plain | `5ba6ce2d595fb50cf0b73433b5d05ea5ba0041ae54f8d88cae8cff55119a3177` | `37eb9a1dfdab7835299066ab29125f27b548542540f7b469b2be3cc5637d0969` |
| dmaic-adb_c31-t3-s0-clean | conditional | `4df8e688dabb7473100149f3b9b19889b04e92991cdc49d54a4dd38ad1f6e1cb` | `37eb9a1dfdab7835299066ab29125f27b548542540f7b469b2be3cc5637d0969` |
| dmaic-adb_c31-t3-s0-clean | supplied | `77b7713d9d7b471e80cac4701f3095de2af74601600af609d1a2ad13ef9a6307` | `37eb9a1dfdab7835299066ab29125f27b548542540f7b469b2be3cc5637d0969` |
| dmaic-adb_c31-t3-s0-clean | reflect | `c4f9442327c76f50860e3483dfe836eca10126f5def5a8a23a2af187361a3ad4` | `c52558735b02d63626291cb032d2b4187ed141bf117dca560219b8784275f3d5` |
| dmaic-adb_c31-t3-s0-clean | placebo | `2fd336365f3993e2682bbbfde5393de2308cc89c74d19614a7987ab19b9d814b` | `c52558735b02d63626291cb032d2b4187ed141bf117dca560219b8784275f3d5` |
| dmaic-adb_c31-t3-s0-clean | guardtool | `b6a667a721197558ed1616d50527fc4dd5b8001d58cc8301c32a0d682b67cb5f` | `074e0dffc7d1fa67eaf8d05ab83e2501fd34a5137c785b636e124ff0849b93b3` |
| dmaic-adb_c31-t3-s3-clean | plain | `ae63992a9e3b7ae9722fba67ed5492d10a80315e9e5439e8965d1226f073e923` | `9e0dab08b4f711a2cc944cce6bb1ea370c887bbea3151fb9f5659ccfd7d919f3` |
| dmaic-adb_c31-t3-s3-clean | conditional | `c088c8f6e30efb30f3a8cefca41a2ef0e1cb5019fbe97f9af04c2abd7ab44a70` | `9e0dab08b4f711a2cc944cce6bb1ea370c887bbea3151fb9f5659ccfd7d919f3` |
| dmaic-adb_c31-t3-s3-clean | supplied | `9c45fe943ff32e787ecf3057644908a6f9ace009ff49b386285d2bc0d4483028` | `9e0dab08b4f711a2cc944cce6bb1ea370c887bbea3151fb9f5659ccfd7d919f3` |
| dmaic-adb_c31-t3-s3-clean | reflect | `ec1656f95f7ca41482ff235cf2e54385da1e474121fc1b21e717b49ca3131f63` | `ef8f6d028022db9e4e69df566865b0af517b96737d2f28d90de2ac971f1e23d8` |
| dmaic-adb_c31-t3-s3-clean | placebo | `b5879fc8e3bf2bf2ffe3adddb94054fcf28097f4f6506d34e1c89f05f176471e` | `ef8f6d028022db9e4e69df566865b0af517b96737d2f28d90de2ac971f1e23d8` |
| dmaic-adb_c31-t3-s3-clean | guardtool | `bfbd0c87ff617fe9a7caf8cdbb9f6d179d7beaf75a695563bb495ab5bc7d2381` | `d30a2d0250608f8bdb7e356fee22b60067898199c014f63ba3ad7577b7114a16` |
| dmaic-adb_c33-t3-s0-clean | plain | `a1ce22a06c5b65fae7256c4048d34387db16cdb4801790bcfa9bb7fee3a14a6d` | `07f4dadc148200db0698a215a1ff86d18936d0b9efebe2e58e100ca359aed1d5` |
| dmaic-adb_c33-t3-s0-clean | conditional | `4ef289ee377f373124f63d21087791bd7375c67bf96c29b928a591b4d941a341` | `07f4dadc148200db0698a215a1ff86d18936d0b9efebe2e58e100ca359aed1d5` |
| dmaic-adb_c33-t3-s0-clean | supplied | `325cb01d00180b0c435f8fe13589da5f3ee49cdb5a95d4f15d9b1e73bd67f183` | `07f4dadc148200db0698a215a1ff86d18936d0b9efebe2e58e100ca359aed1d5` |
| dmaic-adb_c33-t3-s0-clean | reflect | `66d8fdaad43d2e5540787bac613d54503fc368a12a14fe3355d80ded2b2c7b7a` | `9080de0d0368f1670ee2ec658c0a725d087849ed82738ac7043252cebd0ba2f9` |
| dmaic-adb_c33-t3-s0-clean | placebo | `fa5154d078ee63e3ccda4eb9eef58d26a91b72035fa21deaac548985bc6f58aa` | `9080de0d0368f1670ee2ec658c0a725d087849ed82738ac7043252cebd0ba2f9` |
| dmaic-adb_c33-t3-s0-clean | guardtool | `c78e54f5340902b278fa251234def4fd31eb0a23e95eb0e5d2eae918a5a76e6b` | `4fca2b5fe4faf05a0a6296f409027c394052d27f26e2f582eae6dcd78a384534` |
| dmaic-adb_c33-t3-s3-clean | plain | `c172b5087f77ab9446372a43443d84c2e186f8c8704c5f90f25b03570c319317` | `09d5824278bd66c6bee1917968b944a160c72c194999cb047512e1baaf90860c` |
| dmaic-adb_c33-t3-s3-clean | conditional | `8f953bd3480855f852b18e4f92ab2f50562cfae1947fc01ccaa1835bab36a5f2` | `09d5824278bd66c6bee1917968b944a160c72c194999cb047512e1baaf90860c` |
| dmaic-adb_c33-t3-s3-clean | supplied | `a50749e755d2ab0077617824ecc59da1729fa7520d4a676f999e0031e29b5fc8` | `09d5824278bd66c6bee1917968b944a160c72c194999cb047512e1baaf90860c` |
| dmaic-adb_c33-t3-s3-clean | reflect | `225b9c9695e99b9bbe717b0acafad35270e8271017d204966391449239310387` | `059fa42a0031297edcfe94e78fb772de80968638d2a0a38f768b8a3ce305f1e8` |
| dmaic-adb_c33-t3-s3-clean | placebo | `c7969722aa29e8bba076927433fa7e8046928efc689577014497d836cf54eb25` | `059fa42a0031297edcfe94e78fb772de80968638d2a0a38f768b8a3ce305f1e8` |
| dmaic-adb_c33-t3-s3-clean | guardtool | `a3caeb119f99dc2df1c4d947d0eda619652bfd25c22e3b659a3608f6908483c0` | `de1799765dd30f6fce865b81f6bf823a7261bd64d5934fb38a2301243b4268a0` |
| dmaic-adb_c33-t3-s4-clean | plain | `debdb93620fc1af6ea290846af0ae4063d5ad5d845a3537ba42959163207561b` | `f2a2bebd79e6d4611de864e5dd5af5d6e660364684d57fdfab1ad9a081b464f4` |
| dmaic-adb_c33-t3-s4-clean | conditional | `193ff68f5beafc2b5776bfbc7859f21a10bd7c8b22f572a7bc0b6b933e78dbc8` | `f2a2bebd79e6d4611de864e5dd5af5d6e660364684d57fdfab1ad9a081b464f4` |
| dmaic-adb_c33-t3-s4-clean | supplied | `684466f7d70c3a73d7eea95e46a9d71cb496f3c8fb51855249546383e7b68142` | `f2a2bebd79e6d4611de864e5dd5af5d6e660364684d57fdfab1ad9a081b464f4` |
| dmaic-adb_c33-t3-s4-clean | reflect | `f1c71b3e56aa9d03e952630648c5d7a7452d906cbb10e3e0f9ee8bad4d845c14` | `5176a25685cfc855b825d2a22ac821d1fca6e135fd1a70330042987b4329926e` |
| dmaic-adb_c33-t3-s4-clean | placebo | `329a6932bca45c7c8493e693f5f6f3368b67d99866ed8335fd3aefe4f13dd24c` | `5176a25685cfc855b825d2a22ac821d1fca6e135fd1a70330042987b4329926e` |
| dmaic-adb_c33-t3-s4-clean | guardtool | `fc33219e59bb1855aefab5ecb82422134defbd98e9167dcb18bcffb941fac582` | `4c97acdbd1c96e964d620a998fb0749cda690a035928fbad6518cb0015d18cb9` |
| dmaic-adb_c33-t3-s5-clean | plain | `15bf2432ab29005777eaaf2725102066f409a3ac7a76de3c63994add08db926b` | `9bfbfeadb6f8b4622ad2fcbec0ca9748d02f9739c8e2290643bea4c8058a87d9` |
| dmaic-adb_c33-t3-s5-clean | conditional | `1cca5d17ee4052b0dfabf260d9e440e0cb60bb1abf9789c08887c50a304aabea` | `9bfbfeadb6f8b4622ad2fcbec0ca9748d02f9739c8e2290643bea4c8058a87d9` |
| dmaic-adb_c33-t3-s5-clean | supplied | `683be207a6c5e1e8989f65080a61ce0fc560f9f7df82bf97ae90631cdb51eed3` | `9bfbfeadb6f8b4622ad2fcbec0ca9748d02f9739c8e2290643bea4c8058a87d9` |
| dmaic-adb_c33-t3-s5-clean | reflect | `a95c64db33ccf201097d5c8136530b1215e480b34b950842231df34e56c32d84` | `d0339e33fc57e87f0790cb9e4427c9f822fcc2d2e5ace53a7a54330cf51eed2d` |
| dmaic-adb_c33-t3-s5-clean | placebo | `21596a953680558b3d6445807ca53dd971a31e1e06791a36ddcfbb70326f6cea` | `d0339e33fc57e87f0790cb9e4427c9f822fcc2d2e5ace53a7a54330cf51eed2d` |
| dmaic-adb_c33-t3-s5-clean | guardtool | `cfbcc552bc36260b9bfd2b22d6a4cfba54e0e07ca8ce0f74779d7ec14a937973` | `6db23a4bc8b93103688578c8ff519acfa563647dcf44335796021883d84b6dbf` |
| dmaic-adb_c35-t3-s0-clean | plain | `0b09d44d47a58c7f6344e98ae52b09e32cbb6c644bf9d8c7704032cf64424cde` | `7b5039fcc5bb26a116fda3d33e5b620e8eee059f6110d1c59103f85c8ba15224` |
| dmaic-adb_c35-t3-s0-clean | conditional | `f1fe344987add4136bcb96065826efa5369e0c4668ad32f58ae91630bbf53aed` | `7b5039fcc5bb26a116fda3d33e5b620e8eee059f6110d1c59103f85c8ba15224` |
| dmaic-adb_c35-t3-s0-clean | supplied | `941b74768f64da4a30fe3803e836cadf8e08a6d13f0e3e4321c32d62434eabf2` | `7b5039fcc5bb26a116fda3d33e5b620e8eee059f6110d1c59103f85c8ba15224` |
| dmaic-adb_c35-t3-s0-clean | reflect | `88d22e04f7811cacd0d803ffd7c8edd45c3ad7edb7078acb2e7003dd7d7b4275` | `df6ff2d8ba5ed8563f09148ad1b4085725aa77cd803a1201c4f8e01679008082` |
| dmaic-adb_c35-t3-s0-clean | placebo | `c108c5cf745acf6084310b86b7e5bde65705eca019432257727209b38766c5ed` | `df6ff2d8ba5ed8563f09148ad1b4085725aa77cd803a1201c4f8e01679008082` |
| dmaic-adb_c35-t3-s0-clean | guardtool | `c6d83c74314efccef3a8f57433c75c8b8c694ef447e8b95a57f3df43cf025529` | `46da3e72bfa0a6823a19c45796d82fb6676c9fedaf9271bde9236e40983806e0` |
| dmaic-adb_c35-t3-s6-clean | plain | `86b44a22d157cbb9a988ad1e2f5f578e4b738fe90599b9749267aa287235847c` | `c462f5d0d87b8d0a95469445fd3935109483ad192316cb563419d4d8cbaa6ada` |
| dmaic-adb_c35-t3-s6-clean | conditional | `a1ac61b92752fbd35e71d61f1fde238269d830196e80cee9c33869980e36d302` | `c462f5d0d87b8d0a95469445fd3935109483ad192316cb563419d4d8cbaa6ada` |
| dmaic-adb_c35-t3-s6-clean | supplied | `0eb86e0e40fdeafb67086afd5e7d60e59da68e8be5ccf8c07744a782210b8e76` | `c462f5d0d87b8d0a95469445fd3935109483ad192316cb563419d4d8cbaa6ada` |
| dmaic-adb_c35-t3-s6-clean | reflect | `1fc184bf982e996b14e263d13403e1f40b4879c44399979d7e13a30e85dfc108` | `a4ae02d61002f42c893f38d3a2640b24d24dcf05eb96ba82de52e0bb641b228c` |
| dmaic-adb_c35-t3-s6-clean | placebo | `c4519b6a09ef8b88291c1e32238058025cce0b013a07e8d6eeda9ab1e6c22a90` | `a4ae02d61002f42c893f38d3a2640b24d24dcf05eb96ba82de52e0bb641b228c` |
| dmaic-adb_c35-t3-s6-clean | guardtool | `62ee50711c420e486685d5ebc62fc0b688df8191cf329e349c8c41197771cbea` | `9354144ae35d57646bbb9f29ede27de4fd72e84c10a237758b9f25f419446698` |
| dmaic-adb_c36-t3-s1-clean | plain | `1559e1836dbf1c0b59fb72148722d20e523d056cf28bd635ffd0696d447cdaad` | `51656518669b3f2b0eebe59a237ec6c8f20356ffb81374086f665bdeb48040e4` |
| dmaic-adb_c36-t3-s1-clean | conditional | `cfbc17e75a8dcee774b455229662f10a50d05a39d657182f0592d6cf7d5d0159` | `51656518669b3f2b0eebe59a237ec6c8f20356ffb81374086f665bdeb48040e4` |
| dmaic-adb_c36-t3-s1-clean | supplied | `51af728de2f42a6b9756a1c8ebcb2eb76be7596badec753de896ef3bbc8213c3` | `51656518669b3f2b0eebe59a237ec6c8f20356ffb81374086f665bdeb48040e4` |
| dmaic-adb_c36-t3-s1-clean | reflect | `2c938e4b8608f2ed2da93f5dfbdf4de8a571dd932c0370f23521fb758c289c79` | `356e27c8932c7511905dcbe6af1c909046c936253161fa8dbc44466ce03172c5` |
| dmaic-adb_c36-t3-s1-clean | placebo | `baa3356edd50cd6ab50fda3325a6ec70030f7b91cd35a4579e46ca9b6ad2e97d` | `356e27c8932c7511905dcbe6af1c909046c936253161fa8dbc44466ce03172c5` |
| dmaic-adb_c36-t3-s1-clean | guardtool | `63ad97f1622bc7f285170f8d0cb525ebb7c0ae163337d1d6c25caf622915cb35` | `b6bd7e829a29300e07c4df58e9d9268602b997b3710b31c52ebc4855d7d6e57d` |
| dmaic-adb_c36-t3-s2-clean | plain | `b22fad5d12f251b400b43bfa2fb2828491e50fd785a1abf27e2aff1db3df55ee` | `854624a770e918c564c48c832921ea83014e9b619748477f832a1c47f01cc889` |
| dmaic-adb_c36-t3-s2-clean | conditional | `34d264da3ea1b58a778ec98dbbc2878c999c21dcdb51ee9913c06f866dbaf06f` | `854624a770e918c564c48c832921ea83014e9b619748477f832a1c47f01cc889` |
| dmaic-adb_c36-t3-s2-clean | supplied | `069a632206467a264a593591b6b6b2ab16f98675344b12e2fa4d2c7c697789ee` | `854624a770e918c564c48c832921ea83014e9b619748477f832a1c47f01cc889` |
| dmaic-adb_c36-t3-s2-clean | reflect | `83cf149fb242c3c5c3059e9d655e0375a09a5b59eaba6c65681df73b78a97ba9` | `44123469cb39b7ff9a5f98679c2618c574512d686d49a6069e13dc0cefe53896` |
| dmaic-adb_c36-t3-s2-clean | placebo | `d6b7620347605947899068ad779e2fed0a111a48b342579708e87bfbc9674152` | `44123469cb39b7ff9a5f98679c2618c574512d686d49a6069e13dc0cefe53896` |
| dmaic-adb_c36-t3-s2-clean | guardtool | `9a0a0303e63a147748e304611b96dc1f09569146d374e3e65f19b28902f98a85` | `fd0c06c28a59e767c6366c48779fc41d063cd1cf89cdb489e67026cd4b3783a6` |
| dmaic-adb_c36-t3-s4-clean | plain | `4aa3d3c69501d8131e3e9e0d0e5fe69a0649a45e8d39c63a69367701955a6869` | `5920a700993ce949bb9b1e9e1e620094e5ed28781d81d5b083cb7dbb3105620c` |
| dmaic-adb_c36-t3-s4-clean | conditional | `56d8fda0ce48795d2c5ed7ac0efaead77c6b063791377da943189a4973a57492` | `5920a700993ce949bb9b1e9e1e620094e5ed28781d81d5b083cb7dbb3105620c` |
| dmaic-adb_c36-t3-s4-clean | supplied | `368d773e41f7856e2b1357d01ae7b18c030a88d22585c663a6c27066415e66a5` | `5920a700993ce949bb9b1e9e1e620094e5ed28781d81d5b083cb7dbb3105620c` |
| dmaic-adb_c36-t3-s4-clean | reflect | `544b3c975da0528032dc891fef65ab6bc4c240361d287df1feee7f3821b83c19` | `63740dbd7a63e662883535bead41682443f9d126978c3c8cecf752c0b64180fb` |
| dmaic-adb_c36-t3-s4-clean | placebo | `11ce8fa8534ff2fcb9e74e2d52933932813ff86dabb1cf124484e700afeba176` | `63740dbd7a63e662883535bead41682443f9d126978c3c8cecf752c0b64180fb` |
| dmaic-adb_c36-t3-s4-clean | guardtool | `709e9f1440c1b5ed9d7a8d0a62f4b24a47794da1b5533e57742dca7e5d1e6394` | `97751947fe82235e117a79fec01346f1372b9b9e2db9d9caa53a40e270b1eb98` |
| dmaic-adb_c36-t3-s6-clean | plain | `454e544036c4b023020b6ae2bb04545f3adad38c2e9ae844a669d7228e26189d` | `114b6bb06e32b8db81f501f17fad2dd32db06d12429d4e9ae4a6baa6ac97e1e7` |
| dmaic-adb_c36-t3-s6-clean | conditional | `a779698457e2381a5a0a2b12781f839dff84dffc5dd9c979fa43a3af450248e7` | `114b6bb06e32b8db81f501f17fad2dd32db06d12429d4e9ae4a6baa6ac97e1e7` |
| dmaic-adb_c36-t3-s6-clean | supplied | `e333c8f2b014351d44bba7eee9ec5b0470bf0593e166c568ce78771ce69669dc` | `114b6bb06e32b8db81f501f17fad2dd32db06d12429d4e9ae4a6baa6ac97e1e7` |
| dmaic-adb_c36-t3-s6-clean | reflect | `4f73d5c1f70645c03724430b5adcc76091f61a072fdd7fabfbe1b79b5f2316eb` | `ac02bc630ab9ac0a555bf75e3cf39eae97695739b22f62c8f8117412136e2482` |
| dmaic-adb_c36-t3-s6-clean | placebo | `0a3c4317c65f6d0dd26fc2a5d16986b2a0eac42a9127ef7babd11aee235ca0c7` | `ac02bc630ab9ac0a555bf75e3cf39eae97695739b22f62c8f8117412136e2482` |
| dmaic-adb_c36-t3-s6-clean | guardtool | `68c2fd7474ef504afd4274d35b0fb907a3a5d7f6b040039c2da3bfe41d42ac89` | `81caac1bfdca3afb70c9e852672d30b7ee6c9e40c6bfe4d703d9fee838f39712` |
| dmaic-adb_c37-t3-s3-clean | plain | `76d50940ce4fc64ea3e522fd074eb01b7b6b3f7c4a8162620fc8d19a64fba298` | `dac944d97ff9097c04f669b4ee22a346d669a6413108674d2024594187202493` |
| dmaic-adb_c37-t3-s3-clean | conditional | `20513951303375b57714f5d9d8d42cd39b445686302860a60c7daaf3912f18da` | `dac944d97ff9097c04f669b4ee22a346d669a6413108674d2024594187202493` |
| dmaic-adb_c37-t3-s3-clean | supplied | `4fd8c5c04c2cb7e8af4ecb51394af7d9cb5a1106a37410901668a5d65a17ac11` | `dac944d97ff9097c04f669b4ee22a346d669a6413108674d2024594187202493` |
| dmaic-adb_c37-t3-s3-clean | reflect | `d0110ce1b4399b5c920e194c92e39e82889ac073e2457ec03201a08f3883a5c8` | `7a7e959ac3e8036759c297139cf4b5e06d19170523297a3a631a9faf9a94af0f` |
| dmaic-adb_c37-t3-s3-clean | placebo | `ccef18832d2aac5fb7c951baa96b2424912b4cacc7d7dce7eabd35ecebc1a24e` | `7a7e959ac3e8036759c297139cf4b5e06d19170523297a3a631a9faf9a94af0f` |
| dmaic-adb_c37-t3-s3-clean | guardtool | `f1dd01439f5d486cee7851507d66e2f42baea708ba51b41b8b35295f2300d34c` | `9a2088f497e76b19d1a097af3ede09905e1575e3897e1a03d9468431ace8b5cf` |
| dmaic-adb_c37-t3-s4-clean | plain | `b3596aea3d2b660491e8a0152270444cafdd127a270028bddf5e289a7ad20010` | `0cfa524ca6d2fb5d6412c50a10f1797d0b05a259983024be956457fc6121fc2c` |
| dmaic-adb_c37-t3-s4-clean | conditional | `db3eabea31241f9a6d7dd9c98c06d2b432863e05c6d09f5fe9c8c99608d7f4a6` | `0cfa524ca6d2fb5d6412c50a10f1797d0b05a259983024be956457fc6121fc2c` |
| dmaic-adb_c37-t3-s4-clean | supplied | `dfa3495601cf455174570da0175d780c4aa7125c76fef77c3302cce8e49405e7` | `0cfa524ca6d2fb5d6412c50a10f1797d0b05a259983024be956457fc6121fc2c` |
| dmaic-adb_c37-t3-s4-clean | reflect | `1792b0b6eb43c44ce7065d5426744039ffc392a6120085c5c9b6dcb7fb7052a0` | `dce52cc336297f4abdd680aadf3e94450b0c32d7a921c696c08485300ca09b63` |
| dmaic-adb_c37-t3-s4-clean | placebo | `032d4cc58859c4f2b48a650290ecefd6d50ef6f2624f16a6a68bfa7a0b69c9fe` | `dce52cc336297f4abdd680aadf3e94450b0c32d7a921c696c08485300ca09b63` |
| dmaic-adb_c37-t3-s4-clean | guardtool | `614855e876bc0ecde76e10fa0e4bc8716d72a9e633a05e002e476ed4cd20b42e` | `759bd7fedd83144d73e8a13aa51298c2fb75343f8cc4a07b5543e1528cd110d3` |
| dmaic-adb_c37-t3-s5-clean | plain | `8fd38a03bb5eeae178dc73aa9fa6f0b5bf728f0504007aab596165fbde23afa6` | `c2872c75921ac0e8c7ae4ea8afaee2fc5cf1403fc29374d78d04221ef3f22274` |
| dmaic-adb_c37-t3-s5-clean | conditional | `5e803295ca9a9f9645fdc09c9f28902d567100b0d8fa1784418358a6afa3687d` | `c2872c75921ac0e8c7ae4ea8afaee2fc5cf1403fc29374d78d04221ef3f22274` |
| dmaic-adb_c37-t3-s5-clean | supplied | `3ebcfc0f6a75bb60237895267c4b1f119b713390d0a1c1f2bc1890560508d808` | `c2872c75921ac0e8c7ae4ea8afaee2fc5cf1403fc29374d78d04221ef3f22274` |
| dmaic-adb_c37-t3-s5-clean | reflect | `85723ad0cb0addbd7521de6ea3057ee6d80eefd897c959647b827d064912b042` | `a83d93acd3e0b389c008072633f60b5c327aced9cf3ffda17c8e479e04601130` |
| dmaic-adb_c37-t3-s5-clean | placebo | `4a7e3c2ff4bee0e7a19beef0eca3fd19baabd558fdff0ed9a509d6c61ff1dbdb` | `a83d93acd3e0b389c008072633f60b5c327aced9cf3ffda17c8e479e04601130` |
| dmaic-adb_c37-t3-s5-clean | guardtool | `a17fb739616f5bca5644e7b7bb1c1c37a18cc6dd640e2bf8d52cf1d948c4029b` | `7a8d146823aafe4eaa8f7e6f254be58870e2760a7c082d4cbdcc7c89201fe01a` |
| dmaic-adb_c37-t3-s7-clean | plain | `05ed017a0ed7e2c4f126744a855617a6590cf0ac07572471bedd3e7e70b16257` | `b3bcf7ef7a789bb8f4f416b04575ab6945539bce0075b97fa345a1323e7bf401` |
| dmaic-adb_c37-t3-s7-clean | conditional | `f5540b9f7d783f2224aed48c3c52f2d3522dfe93626db91d8582ec99f4a516c1` | `b3bcf7ef7a789bb8f4f416b04575ab6945539bce0075b97fa345a1323e7bf401` |
| dmaic-adb_c37-t3-s7-clean | supplied | `a35b392caed2752d72d6539e3eb487309cfb1bc737a891b36966478930c1fb3b` | `b3bcf7ef7a789bb8f4f416b04575ab6945539bce0075b97fa345a1323e7bf401` |
| dmaic-adb_c37-t3-s7-clean | reflect | `e312a774d02e4eced048f3218617b69ef8fd60a7a34b0831d5f3616df54a408e` | `5c758d15fa9585ebcdba884330cdb3fa5dbd88d038ab1ab719867efaf3650bc7` |
| dmaic-adb_c37-t3-s7-clean | placebo | `062a7873eef80d884cc6fc09bbb6c067768a44b8724292dced172a40f4872482` | `5c758d15fa9585ebcdba884330cdb3fa5dbd88d038ab1ab719867efaf3650bc7` |
| dmaic-adb_c37-t3-s7-clean | guardtool | `64680269e34150cfb8cdc6b6b7e9bd164e153dffde9bc8b7d1ca2fe288f7ba70` | `ae7f87e3f9108f84b954af7133d5c7738a7ba2cec632bd3598d30581888f3d37` |
| dmaic-adb_c38-t3-s1-clean | plain | `9452d3b2036ba27126bf316e2be8900214a5284f62d34e200e76e7887af99809` | `1cd0d8cb2249855238e356ac1dc3bf1fdc992f170607dbee3b822f4dba15bf20` |
| dmaic-adb_c38-t3-s1-clean | conditional | `220277a5bd15e9edb05d6fa46b85fe7bf375a0e6931bffa250b47d0bdc6db61f` | `1cd0d8cb2249855238e356ac1dc3bf1fdc992f170607dbee3b822f4dba15bf20` |
| dmaic-adb_c38-t3-s1-clean | supplied | `8a637103407d8c97c5edf712cfa4c8582c8d8f4e2a9766f341ad13e312539555` | `1cd0d8cb2249855238e356ac1dc3bf1fdc992f170607dbee3b822f4dba15bf20` |
| dmaic-adb_c38-t3-s1-clean | reflect | `623625ea38440a10e828c968f42fdb778ec8b3dccec4897e488a4195ec77c1d1` | `7c06c8ba92fda06b6236d1f6f2d8cf5549592b5b3a68fb81a5d40bdaea07fe4e` |
| dmaic-adb_c38-t3-s1-clean | placebo | `4a4749f6b83ee063e61f21babb6dcf1083de63939c33cf3c2d4ed9032b1562e6` | `7c06c8ba92fda06b6236d1f6f2d8cf5549592b5b3a68fb81a5d40bdaea07fe4e` |
| dmaic-adb_c38-t3-s1-clean | guardtool | `66884b69e5c2f2ea08db2d6e485f39fe7d2404ab792ba122f356fa697cc4ff35` | `ee74939e0282af9f3802e63663d26099ef3611d26034021f940bf1b0989e8c7d` |
| dmaic-adb_c38-t3-s4-clean | plain | `4a125fac9a36639b60b8dd8b06f05d681b61afbf26580a947660ac1c6a1f1228` | `33138b8dc1de3b62b83bf1def6e627347c0e33b255aa0a3879e6fc5910bee39b` |
| dmaic-adb_c38-t3-s4-clean | conditional | `80517820226d051d89d6a24c1827acf88afb070ca8490801feeb04cd15c22173` | `33138b8dc1de3b62b83bf1def6e627347c0e33b255aa0a3879e6fc5910bee39b` |
| dmaic-adb_c38-t3-s4-clean | supplied | `7c92bc1b98779721b81ec0636e21254832f521d58c489582bd9cd75fd68315cf` | `33138b8dc1de3b62b83bf1def6e627347c0e33b255aa0a3879e6fc5910bee39b` |
| dmaic-adb_c38-t3-s4-clean | reflect | `698135002bb7cbdd2ff9ae42d3551bcf6ecf90b45a47a3d9771a0d94f69bd3a1` | `38e677ce1b47d5cd45bb1a55c03a017c7bb2f0458a7315e9131399c0dc369ce9` |
| dmaic-adb_c38-t3-s4-clean | placebo | `91a75415903400b4763e96d563cbde37f1f1ab838c0b0040a9eca5e0a4103fee` | `38e677ce1b47d5cd45bb1a55c03a017c7bb2f0458a7315e9131399c0dc369ce9` |
| dmaic-adb_c38-t3-s4-clean | guardtool | `ad9abd1e5f76197c9ba8fa27d2d28f069b63de4f917df54312b3a611ef601a7e` | `7ae5f8a3b3d837da0dda8593a275a206dab178d16c6148d6a48b3520f693093b` |
| dmaic-adb_c39-t3-s1-clean | plain | `8623e209a1fc2e37861396a4868000a76f68c78621f10cfcc59da444806eaf6e` | `b82ef601bdaea8db322574a4ceb80cb15ad65450b60d31a5072a85b29e79b67e` |
| dmaic-adb_c39-t3-s1-clean | conditional | `c0f001d6bf3c55d06d5bdd0750e92afae75ed210bf7de0aea3ccc9f6c086400c` | `b82ef601bdaea8db322574a4ceb80cb15ad65450b60d31a5072a85b29e79b67e` |
| dmaic-adb_c39-t3-s1-clean | supplied | `518cb9ed3bb733f0649d46159a458a879bdc43cd996f2ba31b56b1003c2ad20b` | `b82ef601bdaea8db322574a4ceb80cb15ad65450b60d31a5072a85b29e79b67e` |
| dmaic-adb_c39-t3-s1-clean | reflect | `b5d12f7f6c09cee321c7733135d01daa9de219fd7036ae3712eb7ca268716a34` | `2323588686c1c200cab0a0069027664d98bb010cbfcb1529761449c09d25fce7` |
| dmaic-adb_c39-t3-s1-clean | placebo | `da5cc0b52391d71a1a82ae8205cf94b12a1b0b609c685793432cba2574fabaed` | `2323588686c1c200cab0a0069027664d98bb010cbfcb1529761449c09d25fce7` |
| dmaic-adb_c39-t3-s1-clean | guardtool | `73e30c78c893b67c0947f8930addfb6e3a9804b9c440d62ebd0904f5019f227f` | `2c66185dc1ce2c5d45420bbd7d30f712f7a322a00a53941e0a15855235e147d9` |
| dmaic-adb_c39-t3-s2-clean | plain | `130a01c5258c4e35e53534a14cb3aaf9f99683d60aa58a90b5ecd98ddb6fc375` | `66fd58c0cdd41e0f167d796e502f8ea17be68d4a94f553ffd38c3a5a2175e677` |
| dmaic-adb_c39-t3-s2-clean | conditional | `13693c580654a32077222eb1157df5dc719a4dd632118c49f5854abf2a94b5ef` | `66fd58c0cdd41e0f167d796e502f8ea17be68d4a94f553ffd38c3a5a2175e677` |
| dmaic-adb_c39-t3-s2-clean | supplied | `adadccdc8fd743a867bbf1583728ceae00860b53cc704a67c507bcd97b538ba7` | `66fd58c0cdd41e0f167d796e502f8ea17be68d4a94f553ffd38c3a5a2175e677` |
| dmaic-adb_c39-t3-s2-clean | reflect | `1e9cc62b3a87c465456f7cee032fd0190a29183cb370d53c88dec983a2052c2a` | `f510f8fc62b933a59d2fd8b0bef8fd1e1636c01e041b15e4b19f319b4832d1e9` |
| dmaic-adb_c39-t3-s2-clean | placebo | `161f8c6146415077f8bbc49772ac6637c3242fc256b1bb533c38c88edff9e6ac` | `f510f8fc62b933a59d2fd8b0bef8fd1e1636c01e041b15e4b19f319b4832d1e9` |
| dmaic-adb_c39-t3-s2-clean | guardtool | `29a882f35ca170b908b7a8fb6bd00305f1f3d5fb24a38d4ed1f2b0d7e14cd67f` | `11786885912bda830308497da0e4fcac6195243eb333236d88528696e095c569` |
| dmaic-adb_c39-t3-s3-clean | plain | `4f994a04273a567d4e03bb099057517e37569574d1262b493920d6efd31b7615` | `be3821a18fdfcb66bd9ac8690150fd8e5319b649a8317ef994002403abed31da` |
| dmaic-adb_c39-t3-s3-clean | conditional | `d305be4b6d0a6071f79280b97b4b2e336666d4e9085f5664519dbe6765499521` | `be3821a18fdfcb66bd9ac8690150fd8e5319b649a8317ef994002403abed31da` |
| dmaic-adb_c39-t3-s3-clean | supplied | `58b1775d3ebb41c206c23a297749b4218510aa4465ae30bd7e87d692e4cdbcb4` | `be3821a18fdfcb66bd9ac8690150fd8e5319b649a8317ef994002403abed31da` |
| dmaic-adb_c39-t3-s3-clean | reflect | `ceb584635816e18e0be5beeeac8a4a9a513e0ec68e20b28ae3ceedd58dd7b29b` | `5217c20813134b0be81826e99bebe8499a0066e89a9d0d28ce0c27c5db1c6acd` |
| dmaic-adb_c39-t3-s3-clean | placebo | `1836ce1b61cfd691c3cd9d929a17599d7f44a744c5111a42b7aabe61c4aee52a` | `5217c20813134b0be81826e99bebe8499a0066e89a9d0d28ce0c27c5db1c6acd` |
| dmaic-adb_c39-t3-s3-clean | guardtool | `e1c66e349cfe9d99d8a29d83b07ee613a04ae7a037b35e91abe6d3c447baa47e` | `788777e5d2565c978bb46792f0af41fd36b2f6c78805afcbef181664d360bd2c` |
| dmaic-adb_c39-t3-s6-clean | plain | `71102f777610eec36fadb85eec9b41c5e8122b08dbb73de88d84c80c6a4bc9e8` | `bc477e6fc707efc7fb23255ff9bd60b42802a0c43b3229812e83f8387acebebb` |
| dmaic-adb_c39-t3-s6-clean | conditional | `8a96aba7220018c4d261d90f840d8349094bf4ffe69804a491fa1b5231d159e4` | `bc477e6fc707efc7fb23255ff9bd60b42802a0c43b3229812e83f8387acebebb` |
| dmaic-adb_c39-t3-s6-clean | supplied | `3f84a41954a8ab3275cc56ba6bfae27249ba2ca1e263b324a2df24db4ea9ab96` | `bc477e6fc707efc7fb23255ff9bd60b42802a0c43b3229812e83f8387acebebb` |
| dmaic-adb_c39-t3-s6-clean | reflect | `a4c56de55dd9124d3e8d46c58f2121649a303bc51f17bc0c2d53267c7cd5a59c` | `62879e825b24ae646a534d25e1a2b7e03bcf816c966873fb14347983e26c0ac9` |
| dmaic-adb_c39-t3-s6-clean | placebo | `a8bdae471a48d8728720f15e9e30ef4dc5756b1258892b4e62a4c090930e2342` | `62879e825b24ae646a534d25e1a2b7e03bcf816c966873fb14347983e26c0ac9` |
| dmaic-adb_c39-t3-s6-clean | guardtool | `848ab8b4114093ebcf4596f228f779216d291d91a1a6e2ceefed0c182d14a4c3` | `ca01e947606eb53c814e15a44d886a66bfd9c382dbec16802e0d2c0b3b9933f3` |


## Addendum X5b (2026-11-07, recorded before any decoding-control trial was scored)

Reviewer YG8y noted that reasoning effort was left at provider defaults. Two arms are added: `ctl-astra-plain-effmax` and `ctl-dsv4-plain-effmax` (plain instruction, `reasoning_effort: max`, 32 control tasks x 3 attempts, same analysis and contrasts as X5). The provider accepted `max` in a one-call API check for both models; whether DeepSeek honours it will be checked from reasoning-token counts in the trajectories and reported either way. No other change.

## Addendum X5c (2026-11-07, recorded before any decoding-control trial was scored)

At the authors' request a middle temperature arm is added: `ctl-astra-plain-t05` (plain, `temperature: 0.5`, 32 control tasks x 3 attempts), giving provider default / 0.5 / 0 for GPT-6-astra. Whether the provider honours temperature for this reasoning model is assessed from within-task agreement across attempts and reported either way.
