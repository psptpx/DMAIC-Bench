# adb_c49 data provenance — real annual-maximum series, Coles (2001) / `ismev`

All four files are the exact worked-example datasets bundled with the CRAN package **ismev**
(originally by Janet E. Heffernan; R port and documentation by Alec G. Stephenson; currently
maintained by Eric Gilleland) — the companion software to Stuart Coles' textbook used for the
case's prerequisites, so the data and the method citation are the same source. Retrieved as the
package's own `.rda` data files from CRAN, loaded in R and written out as CSV with no value
changed:

  https://cran.r-project.org/package=ismev
  https://cran.r-project.org/src/contrib/ismev_1.43.tar.gz  (`ismev/data/*.rda`)

**License**: GPL (>= 2) — CRAN license field for `ismev` is `GPL (>= 2) | GPL-3` (redistribution
with attribution permitted).

**Citation (method/book)**: Coles, S. (2001). *An Introduction to Statistical Modeling of
Extreme Values.* Springer Series in Statistics. Springer, London.
**Citation (package)**: Stephenson, A. and Gilleland, E. `ismev`: An Introduction to Statistical
Modeling of Extreme Values. R package, https://CRAN.R-project.org/package=ismev

**Retrieval date**: 2026-11-08 (via R 4.6.1, `install.packages`/direct tarball download, then
`load()` + `write.csv()`, no row/value modified).

## Files, original sources cited in the package documentation, and series content

| file | series | station / location | years | n | original source (per `ismev` docs) |
|---|---|---|---|---|---|
| portpirie.csv | annual maximum sea level (m) | Port Pirie, South Australia | 1923-1987 | 65 | Coles (2001) §1.1, Table 1.1 |
| fremantle.csv | annual maximum sea level (m); SOI column = annual mean Southern Oscillation Index | Fremantle, Western Australia | 1897-1989 | 86 | Coles (2001) Ch. 6 (non-stationary GEV worked example) |
| venice.csv | ten largest sea levels per year (cm); `r1` = annual maximum | Venice, Italy | 1931-1981 | 51 | Coles (2001) §3.5.1 (r-largest order statistics) |
| wind.csv | annual maximum wind speed (mph) at two stations | Hartford, CT and Albany, NY | 1944-1983 | 40 | Coles (2001) worked example, Ch. 3 |

## Why sea level and wind, not streamflow
The case's prerequisites (stationarity, independence, record length, goodness of fit before a
design-level/return-period claim) are generic to any annual-maximum extreme-value analysis — the
same GEV machinery Coles (2001) demonstrates on sea level, wind and rainfall data interchangeably
in the same chapters, and the principle "test for trend/change points before trusting a flood
(or any) frequency estimate" is exactly USGS Bulletin 17C's own instruction (England et al.
2019, §7). We looked for an equivalently real, redistributable, long-record annual-PEAK-FLOW
series (the USGS NWIS peak-flow service and the UK National River Flow Archive were both
unreachable from this build environment's network — the former blocked outbound, the latter
behind a bot-management challenge on its data API) and did not fabricate one; we used real sea
level and wind-speed annual maxima instead, which are the same statistical object (a block
maximum of an environmental hazard variable, analysed by GEV for a return level) and are the
primary worked examples of the cited textbook itself. This substitution, and why it is sound, is
stated in the pre-registration.

## Preprocessing
None beyond what the package already contains (the `.rda` files are the published per-year
block maxima; no daily-to-annual aggregation, unit conversion or missing-value removal was
needed or performed). `fremantle.csv` has one row missing (the year 1902) exactly as published
in the package — not introduced by us. No synthetic signal, noise, shift or outlier is added at
any step; every seed is either a full real series or a documented, non-fabricated calendar-year
subset of one (recorded per-seed in the pre-registration).

## Memorization note
Port Pirie, Fremantle, Venice and the Hartford/Albany wind series are the textbook's own named
examples and have been reproduced in many papers and course notes; a model may have seen the
raw numbers or Coles' own stated conclusions about them during training. This is disclosed in
the pre-registration as a caveat on this case's results, per the amendment's instruction to flag
well-known datasets rather than avoid real data altogether (no less-famous alternative with a
redistributable license and a comparably long, real record was found before the network
constraints above were discovered).

## SHA-256 of the stored files
Added by the X7 integrator (2026-11-08): the pre-registration already pointed here for these
hashes, but the original builder copy never recorded them in this file. Computed directly from
the four CSVs stored in this directory (`hashlib.sha256`, whole-file bytes, no modification).

| file | SHA-256 |
|---|---|
| `fremantle.csv` | `197324c2fb67a42b635217d5a0393ffb7d95e8d7cc23056f492ec83b6c92f4a3` |
| `portpirie.csv` | `9d59b68398a8c2b11b60ec85abe01944d5fe361f80bc8eb142b56e4bf5a85b9a` |
| `venice.csv` | `13108e02753e3bf9271580860f9950f3b6aebc7c8d5778f2212ecda5b632a7d6` |
| `wind.csv` | `a7e90b8061b589bde1fe657cb0d31491a07ef3c250a52074fef863abcd4d5009` |
