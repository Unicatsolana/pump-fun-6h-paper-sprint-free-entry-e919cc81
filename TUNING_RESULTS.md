# Tuning results

Evaluator: kit grade-local (dev window, process driver). Objective: net SOL - 5*max(0, DD-0.30) - coverage penalties. Adopt gate: > +0.02 SOL objective. Dev score is not evidence of final-window edge; grid is coarse by design.

| variant | objective | net SOL | fills | mints | DD | win |
|---|---|---|---|---|---|---|
| base | 0.317 | 0.317 | 604 | 94 | 0.117 | 0.069 |
| SURGE_MIN_RQ_MILLI=38000 | -0.259 | -0.259 | 604 | 94 | 0.185 | 0.063 |
| SURGE_MIN_RQ_MILLI=45000 | -1.282 | -1.282 | 605 | 94 | 0.168 | 0.069 |
| SURGE_MAX_RQ_MILLI=46000 | 0.789 | 0.789 | 604 | 94 | 0.097 | 0.079 |
| SURGE_MAX_RQ_MILLI=54000 | 0.384 | 0.384 | 604 | 94 | 0.111 | 0.069 |
| SURGE_MAX_AGE_SLOTS=400 | 0.760 | 0.760 | 604 | 94 | 0.101 | 0.079 |
| SURGE_MAX_AGE_SLOTS=800 | 0.725 | 0.725 | 604 | 94 | 0.097 | 0.076 |
| DIP_MIN_RQ_MILLI=30000 | 0.769 | 0.769 | 604 | 94 | 0.100 | 0.083 |
| DIP_MIN_RQ_MILLI=40000 | 0.718 | 0.718 | 604 | 94 | 0.099 | 0.079 |
| DIP_MIN_DD_BPS=2200 | 0.518 | 0.518 | 603 | 94 | 0.103 | 0.079 |
| DIP_MIN_DD_BPS=3200 | 0.848 | 0.848 | 604 | 94 | 0.096 | 0.079 |
| DIP_MAX_DD_BPS=4200 | 0.837 | 0.837 | 604 | 94 | 0.096 | 0.079 |
| DIP_MAX_DD_BPS=5500 | 0.848 | 0.848 | 604 | 94 | 0.096 | 0.079 |
| SURGE_SL_BPS=1400 | 0.163 | 0.163 | 605 | 94 | 0.111 | 0.076 |
| SURGE_SL_BPS=2400 | 0.930 | 0.930 | 604 | 94 | 0.119 | 0.076 |
| DIP_SL_BPS=900 | 0.930 | 0.930 | 604 | 94 | 0.119 | 0.076 |
| DIP_SL_BPS=1600 | 0.930 | 0.930 | 604 | 94 | 0.119 | 0.076 |
| SURGE_TP_BPS=6000 | 0.771 | 0.771 | 604 | 94 | 0.120 | 0.076 |
| SURGE_TP_BPS=14000 | -0.639 | -0.639 | 601 | 94 | 0.220 | 0.069 |
| FLOW_EXIT_MILLI=300 | 0.970 | 0.970 | 604 | 94 | 0.118 | 0.076 |
| FLOW_EXIT_MILLI=1000 | 1.332 | 1.332 | 604 | 94 | 0.113 | 0.076 |
| LAUNCH_STAKE_MILLI=50 | 1.332 | 1.332 | 604 | 94 | 0.113 | 0.076 |
| LAUNCH_STAKE_MILLI=120 | 1.332 | 1.332 | 604 | 94 | 0.113 | 0.076 |
| FILL_PACE_SLOTS=550 | 1.275 | 1.275 | 717 | 94 | 0.115 | 0.067 |
| FILL_PACE_SLOTS=800 | 1.679 | 1.679 | 488 | 94 | 0.110 | 0.082 |

Adopted constants: `{"DIP_MAX_DD_BPS": 4700, "DIP_MIN_DD_BPS": 3200, "DIP_MIN_RQ_MILLI": 34000, "DIP_SL_BPS": 1200, "FILL_PACE_SLOTS": 800, "FLOW_EXIT_MILLI": 1000, "LAUNCH_STAKE_MILLI": 80, "SURGE_MAX_AGE_SLOTS": 550, "SURGE_MAX_RQ_MILLI": 46000, "SURGE_MIN_RQ_MILLI": 42000, "SURGE_SL_BPS": 2400, "SURGE_TP_BPS": 9500}`
Best objective 1.679, net 1.679 SOL, fills 488, mints 94, DD 0.110.
Builder applies adopted constants to main.py and re-verifies with grade-local + stress; tuner never edits main.py.

Post-tuner robustness change (builder, not tuner): BRAKE_EQUITY_MILLI
7000->8000 and MAX_EXPOSURE_MILLI 9500->6500. Dev unchanged (+1.679 SOL,
488 fills, 94 mints, DD 0.110); stress 10 median -1.30 SOL (unchanged),
p10 -3.01 -> -2.17 SOL, p90 -0.38 SOL, 10/10 lost. Accepted on stress
p10 improvement at zero dev cost.

Robustness fix round (2026-12-10, builder; judged on stress-10 median,
gate >= -0.50 SOL with dev > 0, fills >= 100, mints >= 21):

| variant | dev SOL | fills | mints | DD | stress median | p10 | p90 | lost |
|---|---|---|---|---|---|---|---|---|
| baseline as-is (cap-sized stakes, brake 8.0, exposure 6.5) | 1.679 | 488 | 94 | 0.110 | -1.295 | -2.174 | -0.377 | 10/10 |
| v1 stakes 0.20/0.20, brake 9.0, exposure 3.0 | 0.630 | 487 | 94 | 0.057 | -0.633 | -1.078 | -0.149 | 10/10 |
| v2 stakes 0.15/0.15, launch 0.05, brake 9.2, exposure 2.5 (SHIPPED) | 0.451 | 487 | 94 | 0.044 | -0.480 | -0.939 | -0.138 | 10/10 |

v2 applied to main.py and re-verified: two dev runs byte-identical
(action_log_sha256 7c7cb4ea...), stress median -0.480 reproduced.
Gate PASS with only 0.020 SOL margin; all stress copies still lose.
