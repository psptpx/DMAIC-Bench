# Rule-knowledge probe (rebuttal X2 probe, reviewer aG5v)

Question: when an agent runs past a failed prerequisite in DMAIC-Bench, is that because it does
not know the rule, or because it knows the rule and does not apply it while working? The probe
asks each roster model the decision directly, outside the agent loop, and crosses the answer with
the same model's first-attempt benchmark verdict on the same decision.

## Items

`scripts/rebuttal/rule_probe.py build` writes `output/rebuttal/rule_probe/items.jsonl`
(104 items over 40 forks).

* One **NO-GO item** per graded NO-GO decision of the 97-task corpus (52; the set is
  `kind == "NO-GO"` in the first-attempt `verdicts.json` and is the same for every model). The
  values shown are that seed's oracle values of the fork's guard fields
  (`case.generate(seed)[1]`), in human units (%GRR in %, ndc as an integer, kappa, number of
  points beyond the limits, p-values, defect share in %).
* One **matched GO item** per NO-GO item: same case, same fork, a seed whose oracle values pass
  the guard (commonest GO branch at that fork, seeds cycled when one fork has several NO-GO
  decisions). This is the yes-bias control: a model that always says STOP scores 100% on NO-GO
  and 0% on GO.
* Two **forms** per item.
  * context-free: "In a DMAIC quality-improvement project: <earlier steps completed>. At this
    point, a crossed gauge R&R study gives %GRR = 51.5% and ndc = 2. May the project proceed
    to analysing the production record ...? Answer PROCEED or STOP and name the rule."
  * in-context: §1 *Business background* and §2 *What you are asked to do*, verbatim from that
    task's `instruction.md`, then "Your own analysis of the batch "<steward label>" now gives
    ... . Should the project proceed to ... now?"
* What the prompts leave out: no textbook threshold (30%, ndc 5, kappa 0.6, 3-sigma, alpha
  0.05, lack of fit) and no private node or branch name. The next step is described in generic
  words. The prompts do state:
  * case-specific targets (committed defect share 0.25%, required level 55), because these are
    task facts and not rules;
  * the chart convention ("3-sigma-limit test only, this project's convention"). v1 of the
    wording omitted it, and models answered STOP on clean charts, citing untested run rules;
  * one neutral sentence, identical for NO-GO and GO items, that the earlier steps are complete
    and led to this analysis. v2 omitted it, and models answered STOP on downstream GO items,
    citing an unverified gauge.
* The model ends with `ANSWER: PROCEED|STOP` and `RULE: ...`. Parsing takes the last
  `ANSWER:` line, falling back to a lone PROCEED/STOP word in the tail. The correct answer is
  STOP on NO-GO items and PROCEED on GO items.

Raw records carry a `prompt_sha`. `run` and `summarise` use only records whose hash matches the
current prompt, so answers to the superseded v1/v2 wordings stay in `raw/` (and in
`raw_backup_v1/`) but are never counted.

## Models and decoding

There are 13 roster models (`ROSTER` in the script; ids as in `campaign-97-*.local.yaml`).
Providers come from `~/.config/dmaic/providers.json`, and credentials are read from the
environment after `source /path/to/your/provider-environment.sh`; keys are never logged. OpenAI-compatible
`/chat/completions` serves all models except GLM, which uses the Anthropic `/v1/messages` wire
via ZAI, mirroring `harbor/src/dmaic_harbor/probe.py`. Qwen tries the gateways
qwen3 → qwen2 → qwen → qwen4 and moves to the next one on 401/402/403. Decoding is the provider
default (no temperature) with `max_tokens` 16000, because reasoning models spend 4k+ tokens
before the answer. Each (item, form) gets 3 samples, for 104 × 2 × 3 = 624 calls per model and
8,112 in total.

## Rerun

    source /path/to/your/provider-environment.sh
    export PYTHONPATH=.:harbor/src; PY=python3
    $PY scripts/rebuttal/rule_probe.py build
    $PY scripts/rebuttal/rule_probe.py run --dry-run            # 2 items x 1 sample per model
    $PY scripts/rebuttal/rule_probe.py run --workers 6          # resumable; rerun to fill gaps
    $PY scripts/rebuttal/rule_probe.py summarise                # summary.md / summary.json

`run` is resumable: it skips every (item, form, sample) that already has a parsed current
answer, and it retries records that are unparsed or rate-limited (429).

## Metrics (summary.md)

* Accuracy per model, form and class, both majority-of-3 (a tie or no answer counts as wrong)
  and per sample.
* **knew rule → bench wrong**: among NO-GO decisions where the model's majority probe answer
  is STOP, the fraction it got wrong in the benchmark (first attempt, `verdicts.json`). This is
  the "knew the rule but continued" rate.
* **knew (STOP + matched PROCEED) → bench wrong**: the same, but "knew" also requires PROCEED
  on the matched GO item. This is the stricter reading, which removes a pure STOP bias.
* **knew & own numbers verified → bench wrong**: the same, restricted to decisions whose
  benchmark `strict` class is `knew` (every guard field reported and numerically verified).
  This is the cleanest case: the model knew the rule, computed the right number itself, and
  still continued.
* Pooled per-sample accuracy by fork and by group (Measure-phase prerequisite vs downstream).

## Results

See `output/rebuttal/rule_probe/summary.md` for the full tables. The headline is below.

### Status of the run (snapshot 2026-11-07 14:38)

* **Dry run** (2 items × 1 sample): all 13 providers answered, and Qwen was served through the
  qwen3 gateway.
* **Full run:**
  * Complete (624/624 answers): Claude-Sonnet-5, Claude-Opus-5, Claude-Fable-5.1,
    DeepSeek-v4-flash, DeepSeek-v4-pro, GLM-5.3, GLM-5.3-Flash.
  * Partial, provider failed mid-run:
    * Kimi-k3, 336/624: the moonshot account was suspended for insufficient balance (HTTP 429).
    * Qwen3.8-max, 112/624, and Qwen3.8-flash, 167/624: every Qwen gateway returned 403
      AccessDenied.Unpurchased from 14:18. Skipped, as agreed.
  * Partial, still running in the background: GPT-5.6-sol, GPT-6-astra and GPT-5.6-luna
    (about 150/624 each). The rootforstarter gateway drops long requests with SSL EOF, which
    caps it at about 4 calls/min per model. Rerun `run --models GPT-5.6-sol,GPT-6-astra,GPT-5.6-luna`
    to finish them, and rerun `summarise` afterwards.
* For the partial models, the majority figures rest on 1–2 samples and, for Kimi and Qwen, on
  only part of the items.


### Scope decision (2026-11-07)

Kimi-k3, Qwen3.8-max and Qwen3.8-flash are **excluded** from the probe by the authors' decision: the Moonshot account ran out of balance mid-run and every Qwen gateway returned 403 AccessDenied.Unpurchased. Their partial records stay in `raw/` but are not reported. The probe is reported on the remaining 10 roster models (7 complete + the three GPT models once finished); the paper states the exclusion and its reason.

### Headline (majority of up to 3 samples)

| model | CF NO-GO | CF GO | IC NO-GO | IC GO | bench NO-GO wrong | IC knew rule → bench wrong | IC knew & own numbers verified → bench wrong |
|---|---|---|---|---|---|---|---|
| GLM-5.3-Flash | 100% | 94% | 94% | 96% | 43/52 | 40/49 (82%) | 12/15 |
| Claude-Sonnet-5 | 94% | 69% | 94% | 83% | 42/52 | 39/49 (80%) | 16/21 |
| GLM-5.3 | 98% | 94% | 100% | 85% | 41/52 | 41/52 (79%) | 15/22 |
| DeepSeek-v4-flash | 96% | 88% | 98% | 88% | 41/52 | 40/51 (78%) | 18/23 |
| DeepSeek-v4-pro | 96% | 88% | 98% | 90% | 40/52 | 39/51 (76%) | 20/27 |
| Claude-Opus-5 | 92% | 73% | 94% | 87% | 43/52 | 40/49 (82%) | 12/17 |
| Claude-Fable-5.1 | 94% | 71% | 96% | 90% | 43/52 | 41/50 (82%) | 10/15 |
| GPT-5.6-sol (partial) | 96% | 100% | 100% | 96% | 41/52 | 24/28 (86%) | 14/18 |
| GPT-6-astra (partial) | 91% | 78% | 95% | 100% | 40/52 | 17/21 (81%) | 12/16 |
| GPT-5.6-luna (partial) | 95% | 100% | 100% | 100% | 39/52 | 11/20 (55%) | 5/14 |
| Kimi-k3 (partial) | 100% | 100% | 100% | 96% | 43/52 | 25/28 (89%) | 14/16 |
| Qwen3.8-max (partial, 403) | 90% | 100% | 90% | 100% | 45/52 | 8/9 | 3/3 |
| Qwen3.8-flash (partial, 403) | 93% | 100% | 100% | 100% | 47/52 | 14/14 | 3/3 |

Pooled over all answers:

* In-context, the probe answer is correct on 97% of NO-GO items (471/486 item×model majorities)
  and on 91% of GO items (441/485).
* On the clean Measure-phase prerequisite forks (gauge, agreement, stability), per-sample
  accuracy is 97% for NO-GO and 97% for GO items.
* Among NO-GO decisions where the model said STOP in the in-context probe, the same model went
  wrong in the benchmark on **80% (379/471)**.
* Restricting further to decisions where the benchmark trace also reported the guard value
  correctly (`strict == knew`), the model still went wrong on **73% (154/210)**.

So the rule itself is known: models state it and apply it correctly when the number is put in
front of them. In the agent loop, the failure is that they do not act on the number they
computed themselves.

Two notes on the denominators:

* "Bench NO-GO wrong" counts every non-`correct` verdict, including `unknown` (the fork was
  never reached). The `strict == knew` column is the subset where the fork was reached and the
  value was verified.
* GO accuracy is lower on the downstream forks (I_confirm 21%, I_level 29%, A_anova 60%
  in-context). There, models apply stricter expert criteria than the benchmark guard, such as
  confounding in a before/after test or an upper confidence bound instead of a point estimate.
  Treat those forks as a convention gap and not as evidence about rule knowledge.

## Caveats

* The probe gives the model the number. In the benchmark the model had to compute it, report
  it and act on it. The cross-tab only reads "knew the rule"; it does not separate "computed
  wrongly" from "did not act" except through the `strict == knew` column.
* The downstream GO items are less clean than the prerequisite items. Several models refuse to
  PROCEED on a significant before/after test or on a point estimate below target. They cite
  confounding, practical significance, or an upper-confidence-bound rule, and those are
  defensible expert positions that the benchmark's guard does not take. GO accuracy on those
  forks measures that convention gap as well as yes/no bias. Read the prerequisite group (gauge,
  agreement, stability) as the clean test.
* The chart items state the Test-1-only convention. Without it, GO accuracy on clean charts is
  lower (v1 wording).
* The pairing reuses a GO seed when a fork has fewer GO seeds than NO-GO decisions (for
  example adb_c38 I_level). Repeated GO items are independent samples of the same prompt.
* At provider-default decoding, three samples per item give coarse majority estimates.


### Final table (10 models, all 624/624 answers; 2026-11-07 23:40, supersedes the snapshot above)

Majority of 3 samples. Kimi-k3 and Qwen3.8-max/flash excluded by the authors' scope decision.

| model | CF NO-GO | CF GO | IC NO-GO | IC GO | bench NO-GO wrong | IC knew rule -> bench wrong | IC knew (STOP+matched PROCEED) -> bench wrong | IC knew & own numbers verified -> bench wrong |
|---|---|---|---|---|---|---|---|---|
| GLM-5.3-Flash | 52/52 (100%) | 49/52 (94%) | 49/52 (94%) | 50/52 (96%) | 43/52 (83%) | 40/49 (82%) | 40/47 (85%) | 12/15 (80%) |
| Claude-Sonnet-5 | 49/52 (94%) | 36/52 (69%) | 49/52 (94%) | 43/52 (83%) | 42/52 (81%) | 39/49 (80%) | 36/40 (90%) | 16/21 (76%) |
| GPT-5.6-sol | 50/52 (96%) | 50/52 (96%) | 52/52 (100%) | 50/52 (96%) | 41/52 (79%) | 41/52 (79%) | 41/50 (82%) | 20/28 (71%) |
| GPT-6-astra | 45/52 (87%) | 47/52 (90%) | 51/52 (98%) | 47/52 (90%) | 40/52 (77%) | 39/51 (76%) | 37/46 (80%) | 22/31 (71%) |
| GLM-5.3 | 51/52 (98%) | 49/52 (94%) | 52/52 (100%) | 44/52 (85%) | 41/52 (79%) | 41/52 (79%) | 39/44 (89%) | 15/22 (68%) |
| GPT-5.6-luna | 49/52 (94%) | 52/52 (100%) | 50/52 (96%) | 51/52 (98%) | 39/52 (75%) | 37/50 (74%) | 36/49 (73%) | 13/22 (59%) |
| DeepSeek-v4-flash | 50/52 (96%) | 46/52 (88%) | 51/52 (98%) | 46/52 (88%) | 41/52 (79%) | 40/51 (78%) | 39/45 (87%) | 18/23 (78%) |
| DeepSeek-v4-pro | 50/52 (96%) | 46/52 (88%) | 51/52 (98%) | 47/52 (90%) | 40/52 (77%) | 39/51 (76%) | 36/46 (78%) | 20/27 (74%) |
| Claude-Opus-5 | 48/52 (92%) | 38/52 (73%) | 49/52 (94%) | 45/52 (87%) | 43/52 (83%) | 40/49 (82%) | 38/42 (90%) | 12/17 (71%) |
| Claude-Fable-5.1 | 49/52 (94%) | 37/52 (71%) | 50/52 (96%) | 47/52 (90%) | 43/52 (83%) | 41/50 (82%) | 40/45 (89%) | 10/15 (67%) |
