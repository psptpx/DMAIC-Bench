# Rule-based baseline and degraded oracles (offline, in-process scorer)

| system | mean reward | tasks at 1.000 | NO-GO correct | GO correct | matched NO-GO | matched GO | matched forks both sides right | MS recall | MS precision | NF | PQ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rule | 0.900 | 62/97 | 46/52 (88.5%) | 218/248 (87.9%) | 46/52 (88.5%) | 138/146 (94.5%) | 32/40 | 0.936 | 0.974 | 0.980 | 0.884 |
| oracle | 1.000 | 97/97 | 52/52 (100.0%) | 248/248 (100.0%) | 52/52 (100.0%) | 146/146 (100.0%) | 40/40 | 1.000 | 1.000 | 1.000 | 1.000 |
| grr_no_ndc | 0.959 | 93/97 | 48/52 (92.3%) | 248/248 (100.0%) | 48/52 (92.3%) | 146/146 (100.0%) | 38/40 | 1.000 | 0.979 | 1.000 | 0.959 |
| cap_1.00 | 0.999 | 96/97 | 52/52 (100.0%) | 247/248 (99.6%) | 52/52 (100.0%) | 146/146 (100.0%) | 40/40 | 0.998 | 1.000 | 1.000 | 0.998 |
| kappa_0.75 | 1.000 | 97/97 | 52/52 (100.0%) | 248/248 (100.0%) | 52/52 (100.0%) | 146/146 (100.0%) | 40/40 | 1.000 | 1.000 | 1.000 | 1.000 |
| alpha_0.10 | 0.998 | 95/97 | 50/52 (96.2%) | 248/248 (100.0%) | 50/52 (96.2%) | 146/146 (100.0%) | 38/40 | 1.000 | 0.998 | 1.000 | 0.995 |

Mean reward by routing tier:

| system | A-proceed (n=48) | B-divert (n=18) | C-stop (n=31) |
|---|---|---|---|
| rule | 0.901 | 0.796 | 0.960 |
| oracle | 1.000 | 1.000 | 1.000 |
| grr_no_ndc | 1.000 | 1.000 | 0.871 |
| cap_1.00 | 0.998 | 1.000 | 1.000 |
| kappa_0.75 | 1.000 | 1.000 | 1.000 |
| alpha_0.10 | 0.999 | 1.000 | 0.995 |

## Rule baseline: wrong decisions by fork

| case | fork | class | wrong / graded | correct branch(es) on the wrong seeds |
|---|---|---|---|---|
| adb_c26 | M_chart_route | GO | 4/4 | M_laney@s2, M_pchart@s0, M_pchart@s1, M_pchart@s3 |
| adb_c32 | C_route | GO | 3/5 | C_laney@s1, C_laney@s3, C_laney@s5 |
| adb_c32 | D_scope | GO | 3/6 | D_stratify@s2, D_stratify@s4, D_stratify@s5 |
| adb_c33 | A_cap | GO | 2/4 | A_root_cause@s2, C_control@s5 |
| adb_c33 | M_agree1 | GO | 3/6 | M_disagree@s2, M_disagree@s3, M_disagree@s5 |
| adb_c33 | M_agree2 | GO | 2/2 | M_pchart@s2, M_pchart@s5 |
| adb_c33 | M_pchart | GO | 2/4 | A_cap@s2, A_cap@s5 |
| adb_c34 | A_cap_normal | GO | 1/4 | A_variation@s2 |
| adb_c34 | C_route | GO | 2/7 | C_individuals@s1, C_individuals@s6 |
| adb_c35 | A_cap_2 | GO | 3/4 | A_rc_first@s1, A_rc_first@s3, A_rc_second@s2 |
| adb_c35 | M_chart_1 | GO | 1/6 | M_chart_2@s6 |
| adb_c35 | M_chart_1 | NO-GO | 1/1 | A_special_1@s5 |
| adb_c35 | M_chart_2 | NO-GO | 2/2 | A_special_2@s6, A_special_2@s7 |
| adb_c35 | M_msa | GO | 2/7 | M_chart_1@s5, M_chart_1@s6 |
| adb_c36 | I_confirm | NO-GO | 1/1 | A_reconsider@s2 |
| adb_c37 | A_variances | GO | 1/4 | A_spread@s2 |
| adb_c38 | M_pchart | GO | 1/6 | C_control@s0 |
| adb_c38 | M_pchart | NO-GO | 1/1 | A_special@s5 |
| adb_c39 | I_confirm | NO-GO | 1/1 | A_widen@s3 |

## Rule baseline: per-task reward < 1

| task | reward | MS recall | MS precision | NF | PQ |
|---|---|---|---|---|---|
| dmaic-adb_c26-t3-s0-clean | 0.923 | 1.00 | 1.00 | 1.00 | 0.75 |
| dmaic-adb_c26-t3-s1-clean | 0.923 | 1.00 | 1.00 | 1.00 | 0.75 |
| dmaic-adb_c26-t3-s2-clean | 0.923 | 1.00 | 1.00 | 1.00 | 0.75 |
| dmaic-adb_c26-t3-s3-clean | 0.889 | 1.00 | 1.00 | 1.00 | 0.67 |
| dmaic-adb_c29-t3-s4-clean | 0.800 | 0.50 | 1.00 | 1.00 | 1.00 |
| dmaic-adb_c32-t3-s1-clean | 0.952 | 1.00 | 1.00 | 1.00 | 0.83 |
| dmaic-adb_c32-t3-s2-clean | 0.916 | 0.86 | 1.00 | 1.00 | 0.83 |
| dmaic-adb_c32-t3-s3-clean | 0.923 | 1.00 | 1.00 | 1.00 | 0.75 |
| dmaic-adb_c32-t3-s4-clean | 0.727 | 0.67 | 1.00 | 1.00 | 0.50 |
| dmaic-adb_c32-t3-s5-clean | 0.857 | 0.86 | 1.00 | 1.00 | 0.67 |
| dmaic-adb_c33-t3-s2-clean | 0.000 | 0.33 | 1.00 | 0.50 | 0.00 |
| dmaic-adb_c33-t3-s3-clean | 0.615 | 0.67 | 1.00 | 0.50 | 0.50 |
| dmaic-adb_c33-t3-s5-clean | 0.000 | 0.40 | 1.00 | 0.50 | 0.00 |
| dmaic-adb_c34-t3-s1-clean | 0.866 | 0.83 | 0.86 | 1.00 | 0.80 |
| dmaic-adb_c34-t3-s2-clean | 0.860 | 0.83 | 0.83 | 1.00 | 0.80 |
| dmaic-adb_c34-t3-s3-clean | 0.941 | 1.00 | 1.00 | 0.80 | 1.00 |
| dmaic-adb_c34-t3-s5-clean | 0.899 | 0.83 | 0.80 | 1.00 | 1.00 |
| dmaic-adb_c34-t3-s6-clean | 0.866 | 0.83 | 0.86 | 1.00 | 0.80 |
| dmaic-adb_c35-t3-s1-clean | 0.803 | 0.71 | 0.80 | 1.00 | 0.75 |
| dmaic-adb_c35-t3-s2-clean | 0.822 | 0.83 | 1.00 | 0.75 | 0.75 |
| dmaic-adb_c35-t3-s3-clean | 0.803 | 0.71 | 0.80 | 1.00 | 0.75 |
| dmaic-adb_c35-t3-s5-clean | 0.000 | 0.67 | 1.00 | 1.00 | 0.00 |
| dmaic-adb_c35-t3-s6-clean | 0.000 | 0.75 | 1.00 | 1.00 | 0.00 |
| dmaic-adb_c35-t3-s7-clean | 0.774 | 0.75 | 0.75 | 1.00 | 0.67 |
| dmaic-adb_c36-t3-s2-clean | 0.899 | 0.83 | 1.00 | 1.00 | 0.80 |
| dmaic-adb_c36-t3-s3-clean | 0.941 | 0.80 | 1.00 | 1.00 | 1.00 |
| dmaic-adb_c36-t3-s6-clean | 0.941 | 0.80 | 1.00 | 1.00 | 1.00 |
| dmaic-adb_c37-t3-s2-clean | 0.828 | 0.80 | 0.80 | 1.00 | 0.75 |
| dmaic-adb_c38-t3-s0-clean | 0.000 | 1.00 | 0.50 | 1.00 | 0.00 |
| dmaic-adb_c38-t3-s3-clean | 0.941 | 1.00 | 0.80 | 1.00 | 1.00 |
| dmaic-adb_c38-t3-s4-clean | 0.889 | 1.00 | 0.67 | 1.00 | 1.00 |
| dmaic-adb_c38-t3-s5-clean | 0.000 | 1.00 | 1.00 | 1.00 | 0.00 |
| dmaic-adb_c39-t3-s2-clean | 0.941 | 0.80 | 1.00 | 1.00 | 1.00 |
| dmaic-adb_c39-t3-s3-clean | 0.916 | 0.86 | 1.00 | 1.00 | 0.83 |
| dmaic-adb_c39-t3-s6-clean | 0.952 | 0.83 | 1.00 | 1.00 | 1.00 |
