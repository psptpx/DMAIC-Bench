# Completed reflection blind review

Counts are per arm. Differences are reflection minus neutral summary, in percentage points.
Case bootstrap draws preserve pairs and share weights across arms and models.

| Batch | Pairs / cases | Semantic: reflect / summary | Difference [95% CI] | Violations: reflect / summary | Difference [95% CI] |
|---|---:|---:|---:|---:|---:|
| Original batch 1 | 24 / 11 | 17 / 16 | +4.2 [-9.1, 20.0] | 3 / 4 | -4.2 [-20.0, 9.1] |
| Original batch 2 | 12 / 10 | 10 / 10 | +0.0 [-27.3, 21.4] | 2 / 1 | +8.3 [-16.7, 36.4] |
| Original combined | 36 / 11 | 27 / 26 | +2.8 [-12.8, 16.2] | 5 / 5 | +0.0 [-14.7, 15.8] |
| DeepSeek follow-up | 8 / 4 | 5 / 5 | +0.0 [0.0, 0.0] | 1 / 1 | +0.0 [0.0, 0.0] |

Original batches: 20,000 draws, Python random seed 20261113.
Follow-up: exact enumeration of all 4^4 ordered case draws.
Follow-up combined logged token increase under reflection: 34.4%.
A degenerate follow-up interval records agreement in these pairs; it does not establish population equivalence.
