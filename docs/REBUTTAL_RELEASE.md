# November rebuttal experiments

This release adds the experiments used in the November 2026 revision. The main
industrial evaluation remains the 97-task, 15-case corpus. The additional X6
and X7 cases are separate evaluations, and the expert audits are separate
samples. Their counts and weights should not be combined into one benchmark
score.

## Code and recorded results

| Experiment | Code or specification | Included results |
|---|---|---|
| In-context and context-free rule probes | `scripts/rebuttal/rule_probe.py`; [protocol and analysis](REBUTTAL_RULE_PROBE.md) | `output/rebuttal/rule_probe/`: items, response records and summaries |
| Conditional instructions, supplied diagnostics, reflection, neutral summary and advisory checks | [control specification](control_extension_prereg_2026-11-07.md); `harbor/tests/test_control_extension.py` | Frozen control manifests; `output/rebuttal/ag5v_followup/analysis.json` |
| Rule-correct supplied/self-computed evidence comparison | `output/rebuttal/ag5v_followup/analyze.py` | `output/rebuttal/ag5v_followup/analysis.json` |
| Deterministic baseline and transfer | `scripts/rebuttal/rule_baseline.py`, `rule_transfer.py`, `complexity.py` | Summaries in `output/rebuttal/rule_baseline/` and `output/rebuttal/complexity/` |
| Study-2 rescoring and equally weighted audit pairs | `scripts/study2_rescoring.py`; `scripts/rebuttal/make_followup_tables.py` | Existing frozen Study-2 records under `paper/blind_review_2026-09-19/` |
| X6: two additional cases | [specification](x6_unseen_cases_prereg_2026-11-07.md); `scripts/x6_unseen_analysis.py` | [X6 results](RESULT_X6_UNSEEN.md); final fork-level CSV in `output/rebuttal/revision_assets/` |
| X7: eight cases using public datasets | [integrated specification](x7_integrated_prereg_2026-11-08.md); `scripts/x7_analysis.py` | Final fork-level CSV and summary in `output/rebuttal/revision_assets/` |
| Reflection versus summary, blinded report assessment | `scripts/rebuttal/reflection_review.py` | `output/rebuttal/reflection_review/labels.json`: 88 ratings in three completed batches |
| DeepSeek cumulative completion-token control | `scripts/rebuttal/x4_budget_agent.py` | Provider-reported usage for the 16 reviewed follow-up runs in the frozen rating records |

The model-response JSONL preserves decoded response content. One record contains
Han characters escaped as JSON Unicode sequences; this is a transport-format
change, not a translation or a change to its answer. The public probe script
reads the included main-evaluation verdict extract from
`output/rebuttal/main_evaluation/verdicts.json`. Provider credentials remain
external to the repository.

## Reproduce the offline analyses

Use Python 3.12 with the exact scientific dependencies in `pyproject.toml`:

```bash
python -m pip install -e '.[dev]'
python -m pip install -e harbor
export PYTHONPATH=.:harbor/src

# Uses the included response records; makes no model API calls.
python scripts/rebuttal/rule_probe.py summarise

# Uses the frozen, de-identified labels; makes no model API calls.
python scripts/rebuttal/reflection_review.py

# Main Study-2 sample: different NO-GO and GO sampling weights.
mkdir -p paper/iclr
python scripts/study2_rescoring.py

# Also generates the separate, equally weighted paired-audit table.
python scripts/rebuttal/make_followup_tables.py --paper /tmp/dmaic-followup-tables
```

The Study-2 paired analysis uses 20 pairs from 10 of the 12 audited cases. It
keeps pairs together, assigns both sides equal weights and resamples the same
cases on both sides. It is distinct from the main evaluation's 40 equally
weighted forks and from the design-weighted estimates on the full audit.

To build the industrial dataset for the offline deterministic pipeline:

```bash
python -m dmaic_harbor.build --v2 --out harbor/datasets/dmaic-bench
python scripts/rebuttal/rule_baseline.py --systems rule
```

To build the thresholds-only X6 and X7 datasets:

```bash
export DMAIC_PILOT_DOMAINS=1 DMAIC_PILOT_BRIEF=thresholds
python -m dmaic_harbor.build --v2 --cases adb_c42,adb_c43 \
  --out harbor/datasets/x6-unseen-v1-bare
python -m dmaic_harbor.build --v2 \
  --cases adb_c45,adb_c47,adb_c48,adb_c49,adb_c50,adb_c51,adb_c52,adb_c54 \
  --out harbor/datasets/x7-thresholds
```

Set `DMAIC_PILOT_BRIEF=protocol` and choose a separate output directory for the
protocol briefs. The X7 specifications also record the verifier-base image
used in the original runs. Rebuilding an image requires the matching wheel
and the documented dependency pins.

## Completion-token control

The original reflection and summary runs had the same configured settings and
resource limits, without a cumulative token ceiling. Only the DeepSeek
follow-up used the added budget wrapper. Configure the Harbor agent import
as `x4_budget_agent:BudgetedTerminus2`, with `scripts/rebuttal` on `PYTHONPATH`,
and these agent kwargs:

```json
{"x4_completion_budget": 65536, "x4_budget_parameter": "max_tokens"}
```

The wrapper caps each request at the remaining completion budget and deducts
the provider-reported completion usage after each response. It serializes
accounting within a trial, disables automatic completion retries, and marks
usage as invalid if the call fails or the usage is missing or exceeds the
remaining budget. Reasoning tokens are included when the provider counts
them in completion usage. Prompt tokens are logged separately.

This is a common completion-token ceiling, not equal realized computation
or a cap on prompt-plus-completion usage. The reviewed reflection runs used
34.4% more logged prompt and completion tokens combined. Astra was not
included in this follow-up. The wrapper requires the Harbor orchestrator's
Terminus-2 agent and its LiteLLM dependency; they are optional orchestrator
dependencies, not dependencies of the in-container data steward.

## Evidence scope

The de-identified reflection records contain fixed categorical ratings and
the arm/case/checkpoint mapping after review completion. Personal review
links, reviewer identities and free-text notes are not distributed. Each
report received one rating; the submissions disclosed AI assistance without
details of its role. The original and additional-case batches remain
separate in the analysis.

Full industrial/control job archives, terminal recordings and the manuscript
source are not bundled. Analyses that read those inputs still require them,
including `ctl_compare.py`, the trace-matching portion of `analyze.py` and
the manuscript asset generator `make_revision_assets.py`. The latter accepts
`DMAIC_X7_REPO` for a separate X7 source checkout; by default it uses this
integrated repository. Fresh builds use the expanded method vocabulary;
reproducing a historical instruction control requires its frozen base task
packages. The overlay builder checks that base before changing a condition.

Historical preregistration hashes are retained as records of the original
freezes. The integrated X7 freeze supersedes the individual-domain instruction
vocabularies. Public packaging changes, portable paths and added documentation
do not revise the recorded experimental outputs. Third-party source data
retain their own terms; see [data notices](THIRD_PARTY_DATA.md).
