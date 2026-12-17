# E7 team benchmark

The archived experiments use the team benchmark build. Commit `6ce6320f4402da5a2f8edd2c1d54c1fe81e37708` identifies the source snapshot. The repository reports a Linux lab campaign for the SYN-cookie comparison and a threaded-server campaign with 1,000 legitimate students sharing an address for the slow-client and strict-IP cases. The tested server and its unit tests are included in `benchmark-build/`. The assignment's own defensive checks are reported in section 9.

[Archived team report, sections 6.7 and 8](https://github.com/hamza-shd-dev/online-exam-server/blob/6ce6320f4402da5a2f8edd2c1d54c1fe81e37708/docs/REPORT.md)  
[Raw Linux SYN-cookie campaign](https://github.com/hamza-shd-dev/online-exam-server/tree/6ce6320f4402da5a2f8edd2c1d54c1fe81e37708/results/LAB_E7)  
[Raw slow-client and NAT campaign](https://github.com/hamza-shd-dev/online-exam-server/tree/6ce6320f4402da5a2f8edd2c1d54c1fe81e37708/results/E7)

## SYN-cookie comparison

Each row covers five recorded runs of 500 students, including campus, broadband and mobile groups. Values are means across runs with 95% Student-t confidence half-widths. TCP attempts include retries. The kernel counter deltas below are the source's reported values from its per-run CSV.

| Recorded condition | Legitimate logins and submissions per run | Reported login p95 ms | Failed TCP attempts per run | Listen drops per run |
|---|---:|---:|---:|---:|
| No flood, cookies enabled | 500/500 | 20.34 ± 3.95 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| Flood, cookies disabled | 500/500 | 39,744.49 ± 20.69 | 424.2 ± 11.8 | 405,452.0 ± 14,112.2 |
| Flood, cookies enabled | 500/500 | 26.71 ± 44.34 | 0.0 ± 0.0 | 35.4 ± 44.7 |

With cookies enabled during the recorded flood, the source counters averaged 444,001 cookies sent and 496.4 validated per run. The observed SYN_RECV snapshot count averaged 193 with cookies disabled and 1,028 with them enabled. The drop numbers are aggregate listener counters. The TCP failures count individual attempts. Every student eventually logged in and submitted in each recorded condition.

## Sustained slow clients and shared-IP policy

Each row covers five recorded runs of 1,000 students sharing a source address. The source report describes bundled pre-login limits and timeouts in its defended condition. The comparison cannot isolate the effect of each individual control.

| Recorded condition | Legitimate logins and submissions per run | Reported login p95 ms | Server read timeouts per run |
|---|---:|---:|---:|
| Baseline | 1,000.0 ± 0.0/1,000 | 38.84 ± 1.19 | 0.0 ± 0.0 |
| Slow clients, weak defenses | 739.2 ± 41.6/1,000 | 10,185.80 ± 596.26 | 0.0 ± 0.0 |
| Slow clients, defenses | 1,000.0 ± 0.0/1,000 | 30.23 ± 4.48 | 1,500.0 ± 0.0 |
| Strict shared-IP policy | 169.4 ± 1.9/1,000 | 12,529.59 ± 114.25 | 0.0 ± 0.0 |

The defended slow-client condition restored completion from 73.92% to 100%. The strict shared-IP comparison ran without the slow clients and only 16.94% completed. These results help explain why the assignment uses per-session limiting after login and a looser shared-IP pre-login policy. The exact rates and latency estimates apply to the external server and workload.

## Verification and limits

Recomputed counts agree with all 35 per-run client summaries and reported connection-failure counts. The analysis also calculates p95 independently over successful per-client login timings. That percentile uses a different sample definition from the source's reported p95, which is the statistic used in the tables. The run metadata contains distinct timestamps. The two verified E7 runner files set the load-generator seed to the repetition number (1–5). These are configured seeds reconstructed from the pinned source and run folders. The archive has no independent record of instructor supervision. The archive contains SYN_RECV snapshots and the published per-run kernel deltas. A packet capture or raw before-and-after kernel counter file for E7 was unavailable in the pinned source tree. The results describe the archived revision. The primary build's defensive control measurements appear separately in report section 9.

The submission includes the selected published measurement records, the source commit and Git blob manifest, and `analysis/analyze_external_e7.py`. From the project root, reproduce the analysis with `python -m analysis.analyze_external_e7 results/external-e7 e7-analysis.json`.

The [primary-build control captures](e7_control_captures.md) add 15 packet traces under ordinary exam traffic. `results/external-e7/seed-and-capture-index.json` documents the archival seed rule and capture inventory.
