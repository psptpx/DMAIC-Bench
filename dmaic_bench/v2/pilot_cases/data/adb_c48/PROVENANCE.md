# adb_c48 data provenance — real station records, NOAA GHCN-Daily

All files in this directory are unmodified daily-observation extracts retrieved from NOAA's
Global Historical Climatology Network - Daily (GHCN-Daily), via the NOAA National Centers for
Environmental Information (NCEI) "NOAA Open Data Dissemination" (NODD) mirror on AWS Open Data:

  https://registry.opendata.aws/noaa-ghcn/
  bucket: `noaa-ghcn-pds`, object key `csv/by_station/<STATION_ID>.csv`
  retrieved via `https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/<STATION_ID>.csv`

**License**: GHCN-Daily is produced by NOAA, a U.S. government agency; the data are in the
public domain (CC0-1.0 Universal Public Domain Dedication per the AWS Open Data Registry entry
above). No usage restriction; attribution is requested but not required. We do not claim NOAA
endorsement and present the data unaltered (see "Preprocessing" below for the only
transformation applied downstream, in the truth-layer code, never to the stored file itself).

**Citation**: Menne, M.J., I. Durre, R.S. Vose, B.E. Gleason, and T.G. Houston (2012):
"An Overview of the Global Historical Climatology Network-Daily Database." Journal of
Atmospheric and Oceanic Technology, 29, 897-910. https://doi.org/10.1175/JTECH-D-11-00103.1

**Retrieval date**: 2026-11-08.

## Files and station metadata (from `ghcnd-stations.txt`, same bucket)

| file | GHCN ID | name | state | lat | lon | elev (m) | network flags |
|---|---|---|---|---|---|---|---|
| USC00392797_EUREKA_SD.csv | USC00392797 | EUREKA | SD | 45.7656 | -99.6222 | 570.3 | HCN |
| USC00035820_POCAHONTAS1_AR.csv | USC00035820 | POCAHONTAS 1 | AR | 36.2642 | -90.9683 | 96.0 | HCN |
| USW00024128_WINNEMUCCA_AP_NV.csv | USW00024128 | WINNEMUCCA AP | NV | 40.9017 | -117.8081 | 1310.6 | GSN, HCN |
| USC00046136_NEVADA_CITY_CA.csv | USC00046136 | NEVADA CITY | CA | 39.2467 | -121.0008 | 847.6 | (COOP) |
| USC00144559_LAWRENCE_KS.csv | USC00144559 | LAWRENCE | KS | 38.9569 | -95.2483 | 319.1 | HCN |
| USC00047470_RIVERSIDE_FIRE_STN3_CA.csv | USC00047470 | RIVERSIDE FIRE STN 3 | CA | 33.9511 | -117.3881 | 256.0 | (COOP) |

HCN = U.S. Historical Climatology Network station (Menne, Williams & Vose 2009, Bull. Amer.
Meteor. Soc. 90:993-1007); GSN = GCOS Surface Network. These are the stations NOAA itself
selected for long, relatively well-documented records — exactly the population the
pairwise-homogenization literature (Menne & Williams 2009) evaluates.

## Preprocessing (standard, documented; applied by the case's `generate()`, never to the stored
file)
- Element selection: `TMAX`, `TMIN` only (tenths of degree C, per GHCN-Daily convention; divided
  by 10 to recover degrees C).
- Daily mean temperature: `(TMAX + TMIN) / 2` for days with both present — the standard
  convention used when a direct mean-temperature instrument reading is unavailable (used by
  NOAA's own derived TAVG product and in common climate-station practice).
- Annual mean temperature: the mean of daily means for a calendar year, computed only for years
  with at least 90% of days present (missing-value codes/absent rows are simply absent rows in
  this format, so "missing" is "not present," no sentinel value to strip); years below 90%
  completeness are dropped before the series reaches the case's analysis, exactly as `M_length`
  reports.
- No synthetic signal, noise, shift or outlier is added at any step.

## Why these six stations
We downloaded and screened (SNHT, Pettitt, Mann-Kendall, rank-based lag-1 autocorrelation; see
`dmaic_bench/truth/climate.py`) annual mean temperature for 26 real U.S. HCN/GSN and COOP
stations with multi-decade records, spanning the Plains, Mountain West, Mid-Atlantic/South and
California, before selecting the six used by the case's eight seeds — chosen because their real,
unaltered statistics land cleanly (with a margin, never at a test's critical boundary) on each
side of every guard the case grades. Memorization note: Winnemucca AP, NV is a long-running
first-order airport station occasionally discussed in homogenization literature as an example of
an early-20th-century station move; the other five are ordinary HCN/COOP stations unlikely to be
individually famous, chosen over several more recognizable long-record U.S. stations (e.g. New
York Central Park, screened and found to show an even stronger, very clean break+autocorrelation
signal — see the pre-registration's "stations screened but not used" note) for that reason.

## SHA-256 of the stored files
Added by the X7 integrator (2026-11-08): the pre-registration (§3.3) already pointed here for
these hashes, but the original builder copy never recorded them in this file. Computed directly
from the six CSVs stored in this directory (`hashlib.sha256`, whole-file bytes, no modification).

| file | SHA-256 |
|---|---|
| `USC00035820_POCAHONTAS1_AR.csv` | `2038a8d097b1cd9d812b3c896b3159f087e8333f9114936ea2b9cac7a18aa464` |
| `USC00046136_NEVADA_CITY_CA.csv` | `70974d4826415a5b76f9d9af976fe30444593eebf7ff5437acac5cdd20fa71dc` |
| `USC00047470_RIVERSIDE_FIRE_STN3_CA.csv` | `13dbd42cfe815ea7e59afdd2c5a74fef5fc2340423606457fe801c313f4bf086` |
| `USC00144559_LAWRENCE_KS.csv` | `39e067e8c54aa3430d22a7d6ad0284761de979febd95b13b5f5a71c23f5e7bd1` |
| `USC00392797_EUREKA_SD.csv` | `c813927dcb5f41761918b4d959c3772050a74405aea71438937bed778deaaa08` |
| `USW00024128_WINNEMUCCA_AP_NV.csv` | `df58fea4476a9f3557996fc0633f841875b3d4813498befea88917ec6816b136` |
