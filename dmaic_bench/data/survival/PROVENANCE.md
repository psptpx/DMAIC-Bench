# Provenance — real public survival datasets used by adb_c45

All four files are individual-patient data shipped with R's `survival` package (Terry M.
Therneau), mirrored as CSV by the Rdatasets project. No row, column or value in these files was
generated, altered or injected by this benchmark; only documented, standard preprocessing
(dropping a locked column into a later batch, log-transforming a skewed biomarker, dummy-coding
a categorical factor, subsetting by a recorded covariate) is applied, and only inside the case
code, never in the stored file.

## Licence
R package `survival`, CRAN: **LGPL (>= 2)**. <https://cran.r-project.org/package=survival>
(checked 2026-11-07). The Rdatasets aggregator (github.com/vincentarelbundock/Rdatasets, code
itself GPL-3) republishes the package's data as CSV with the original documentation; its README
states the maintainer made a good-faith effort on per-dataset licensing but, for data that
predates modern licensing practice, could not always find a definitive statement and believes
the files are freely redistributable. We rely on the `survival` package's own LGPL (>= 2) grant,
which covers its bundled datasets, and reproduce the original citations below for attribution.

## Retrieval
Retrieved 2026-11-07 (UTC) from:
`https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/master/csv/survival/<name>.csv`

| file | rows | SHA-256 |
|---|---|---|
| `veteran.csv`  | 137 | `3fba5cb9b15a10ab94d54e28b54d2c39d95c27b0fcff1c57aee0eb7edfd93950` |
| `cancer.csv`   | 228 | `4045e3fee76936bb8bd9312243d7b81b36ed224a12800fcef12e8a361883cfb6` |
| `colon.csv`    | 1858 | `6f3472a64f696e3195daa198f054180c3e4c66408f7fb8c548c6f4c7b8f898ee` |
| `pbc.csv`      | 418 | `797ea9b6abfec34297ef07f361a2e0bfdd90c3c2def180adf8547ea30e75b613` |

(`cancer.csv` is the 228-row, 10-column NCCTG lung-cancer dataset that the R package calls
`lung`; Rdatasets stores it under the filename `cancer.csv` — a real filename trap we caught by
downloading and inspecting both `lung.csv`, which is an unrelated 30-row file, and `cancer.csv`.)

## Datasets and citations

- **`veteran.csv`** — Veterans' Administration Lung Cancer Trial: 137 men with advanced
  inoperable lung cancer, randomised to a standard vs. a test chemotherapy (`trt`), with
  `celltype`, `karno` (Karnofsky performance score), `diagtime`, `age`, `prior` therapy, `time`
  (days) and `status` (1 = dead, 0 = censored). Source: Kalbfleisch JD, Prentice RL, *The
  Statistical Analysis of Failure Time Data*, Wiley, 1980. This is the dataset R's own
  `survival` package documentation and the `timedep` vignette (Therneau, Crowson & Atkinson)
  use as the worked example of a Schoenfeld-residual-detected proportional-hazards violation
  (the `karno` covariate).
- **`cancer.csv`** (`lung`) — North Central Cancer Treatment Group lung-cancer data: 228
  patients, `age`, `sex` (1 = male, 2 = female), ECOG performance status (`ph.ecog`),
  physician- and patient-rated Karnofsky scores, `meal.cal`, `wt.loss`, `time` (days), `status`
  (1 = censored, 2 = dead). Source: Loprinzi CL, Laurie JA, Wieand HS, et al. "Prospective
  evaluation of prognostic variables from patient-completed questionnaires. North Central Cancer
  Treatment Group." *Journal of Clinical Oncology* 1994;12(3):601-607.
- **`colon.csv`** — colon-cancer adjuvant chemotherapy trial: 1858 rows = 2 records per patient
  (929 patients) via `etype` (1 = recurrence, 2 = death), arms `rx` in {Observation, Levamisole,
  Levamisole+5-FU}, plus `sex`, `age`, `obstruct`, `perfor` (bowel perforation at surgery),
  `adhere`, `differ`, `extent`, `surg`, `node4`, `nodes`. Source: Moertel CG, Fleming TR,
  Macdonald JS, et al. "Levamisole and fluorouracil for adjuvant therapy of resected colon
  carcinoma." *New England Journal of Medicine* 1990;322(6):352-358; Laurie JA, Moertel CG,
  Fleming TR, et al. *Journal of Clinical Oncology* 1989;7:1447-1456.
- **`pbc.csv`** — Mayo Clinic primary biliary cirrhosis trial: 418 patients, 312 randomised to
  D-penicillamine vs. placebo (`trt` = 1/2) and 106 additional, non-randomised patients followed
  for survival only (`trt` = NA) — a distinction the dataset's own documentation states
  explicitly. Covariates include `age`, `bili` (serum bilirubin), `albumin`, `edema`, `stage`,
  etc.; `time` (days), `status` (0 = censored, 1 = transplant, 2 = dead). Source: Fleming TR,
  Harrington DP, *Counting Processes and Survival Analysis*, Wiley, 1991 (the standard citation
  used by the `survival` package for this dataset; Therneau & Grambsch, *Modeling Survival
  Data*, Springer, 2000, use the same data with the same `log(bili)` transform this case
  applies). Original trial: Dickson ER, Grambsch PM, Fleming TR, Fisher LD, Langworthy A.
  "Prognosis in primary biliary cirrhosis: model for decision making." *Hepatology*
  1989;10(1):1-7.

## Memorisation caveat
`veteran`, `cancer`/`lung` and `pbc` are textbook-famous teaching datasets (they ship with the R
`survival` package itself and appear in Therneau & Grambsch's book and many courses), so a large
language model may have memorised facts or even fitted values about them from training data
rather than deriving them from the batches this task actually releases. `colon.csv`'s
`perfor == 1` (bowel-perforation) subgroup used for the low-events-per-variable route is a much
less-discussed slice of a less-famous dataset and is a better test of genuine computation. This
caveat is repeated in the pre-registration.
