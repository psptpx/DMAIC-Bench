# Public source datasets in the X7 extension

The original industrial corpus and the synthetic life-sciences and X6
extensions use seeded data generators. X7 additionally reads the public
source snapshots listed below. These snapshots retain their source terms;
the project's CC BY 4.0 notice does not relicense them.

| Source | Checked-in location | Attribution and source terms |
|---|---|---|
| NOAA GHCN-Daily station records | `dmaic_bench/v2/pilot_cases/data/adb_c48/` | [Station provenance](../dmaic_bench/v2/pilot_cases/data/adb_c48/PROVENANCE.md): public-domain NOAA data, station identifiers, retrieval URLs and record spans |
| R `ismev` extreme-value examples | `dmaic_bench/v2/pilot_cases/data/adb_c49/` | [Dataset provenance](../dmaic_bench/v2/pilot_cases/data/adb_c49/PROVENANCE.md): source package, citations and GPL source notice |
| R `survival` examples | `dmaic_bench/data/survival/` | [Dataset provenance](../dmaic_bench/data/survival/PROVENANCE.md): source tables, column mapping and LGPL source notice |
| R `metadat` meta-analysis examples | `dmaic_bench/v2/pilot_cases/data/meta_*.json` | [Source manifest](../dmaic_bench/v2/pilot_cases/data/MANIFEST.json): trial publications, package attribution, preprocessing and GPL source notice |
| R `psych` BFI example | `dmaic_bench/v2/pilot_cases/data/adb_c54_bfi_raw.csv` | [Source provenance](../dmaic_bench/v2/pilot_cases/data/adb_c54_provenance.json): package attribution, GPL source notice and public-domain IPIP item provenance |
| Public economic series and schooling example data | `dmaic_bench/data/finance/` | [Finance specification](x7_finance_prereg_2026-11-08.md) and the source notes in the three finance case modules record series identifiers, retrieval sources and transformations |

The frozen source manifests and case definitions identify transformations
applied to each dataset. The source data are provided for reproducibility of
those analytical tasks; they do not represent additional industrial cases
or an independent sample of expert judgements.
