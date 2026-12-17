# Experimental evidence and analytical comparisons

## Provenance and interpretation

Existing folders E1-E6 and E8 contain earlier preliminary measurements collected before workload completion was independently validated. Their raw logs and artifacts are preserved. The old one-repetition tables show a confidence-interval half-width of 0.0; this is not a valid confidence interval. Treat those rows as descriptive observations only.

The combined corrected summary is `results/completion-20261214-155952/combined-final/`. It combines the corrected E1 seed with four new seeds per V1/V3 and client-count cell; it combines the two corrected E2/E3/E4/E6/E8 seeds with distinct local top-ups. E1, E2, E3, E4, and E6 have five passing trials per configuration. E8 has five or six. The combined tables pair every included metric row with a post-correction manifest and passing workload and database reports. The summary includes 128 passing trials across corrected E1, E2, E3, E4, E6, and E8 plus the unchanged five-run E5 campaign. It records and excludes one incomplete E8 trial that has no final workload/database reports. E2 is login-only by design; E6 is local without Linux traffic shaping.

The five E5 repetitions in `results/final-20261213-213704/E5` remain unchanged. Each has a post-correction run manifest, passing workload report, and passing database verification. They were collected before the later Windows V1 shutdown fix; E5 used the V3 server, so that V1 shutdown correction does not alter their measurements.

The four-client V1 localhost confirmation in `results/v1-shutdown-confirm-20261213-220828` was collected after the Windows shutdown fix. It is functional smoke evidence, not a performance trial. No E7 or Linux network experiment was run.

## Preliminary experiment observations

| Experiment | Preserved observation | Repetitions | Interpretation and limits |
|---|---:|---:|---|
| E1, V1 vs V3 at 120 clients | SAVE p99: V1 36.09 ms; V3 34.84 ms | 1 each | Descriptive only; this small one-host run does not establish a scalability advantage. |
| E2, 10 s burst | LOGIN p95: backlog 128 = 23.71 ms; backlog 4096 = 33.61 ms. Connection setup p95 = 1.15 and 1.20 ms respectively; recorded connect failures = 0%. | 1 each | No run-specific listen overflow or SYN-queue measurements are recorded; these numbers do not show that a larger backlog is better. |
| E3, NODELAY on | SAVE p99: per-save flush 9.39 ms; group flush 34.60 ms | 1 each | The observed direction is not the expected simple group-commit benefit. Do not infer causation from this single repetition. |
| E4, connection mode | Connect attempts: persistent 120; per-request/client-close 3,587; per-request/server-close 3,586. Recorded connect failures = 0%. | 1 each | Connection churn is visible, but the table has no per-run peak TIME_WAIT measurement. |
| E5, earlier single run | SAVE p99 3,486.02 ms; lost acknowledged answers 0; duplicate rows 0 | 1 | Preliminary only; use the five-repetition post-correction dataset below for the recovery result. |
| E6, local heterogeneous labels | SAVE p95 35.27 ms; SAVE p99 42.29 ms | 1 | The groups were run locally without Linux traffic shaping. This is not evidence for the specified lab/hostel/mobile paths. |
| E7, security | No result table or run evidence | 0 | Pending instructor-supervised isolated Linux laboratory work. |
| E8, TCP tuning | GET_PAPER p95: NODELAY off/default buffers 5.89 ms; NODELAY on/default buffers 8.28 ms | 1 each | Single-repetition local observations; no causal or cross-network conclusion. |

The preliminary values are transcribed from the preserved results tables. The corresponding graphs remain in their experiment folders:

- E1: ![Preliminary E1 SAVE p99 comparison](../results/E1/bar_SAVE_p99_ms.png)
- E2: ![Preliminary E2 connection setup histogram](../results/E2/w10_bl128/rep0/setup_hist.png)
- E3: ![Preliminary E3 SAVE p99 comparison](../results/E3/bar_SAVE_p99_ms.png)
- E4: ![Preliminary E4 persistent connection trace](../results/E4/persistent/rep0/server/timeseries.png)
- E6: ![Preliminary E6 SAVE p99 comparison](../results/E6/bar_SAVE_p99_ms.png)
- E8: ![Preliminary E8 SAVE p99 comparison](../results/E8/bar_SAVE_p99_ms.png)

These figures do not gain statistical support from being plotted. Their source tables have one repetition each.

## Latest post-correction E1 campaign

The combined corrected E1 campaign includes eight configurations: V1 and V3 at 30, 50, 60, and 120 configured students, each with five passing seed-distinct repetitions. All 40 workload and database reports pass. Every configured student logged in and submitted; no lost ACKs or duplicates were reported. The confidence intervals below are two-sided 95% Student-t intervals.

| 120-client configuration | LOGIN p95 (ms) | SAVE p99 (ms) | Mean request latency (ms) | Throughput (req/s) | LOGIN to final SUBMIT (s) | DB / workload |
|---|---:|---:|---:|---:|---:|---|
| V1 | 130.394 +/- 73.540 (n=5) | 76.794 +/- 52.853 (n=5) | 23.174 +/- 2.294 (n=5) | 17.128 +/- 0.226 (n=5) | 58.490 +/- 1.202 (n=4) | PASS / PASS |
| V3 | 39.150 +/- 6.681 (n=5) | 159.350 +/- 261.991 (n=5) | 26.130 +/- 12.146 (n=5) | 17.146 +/- 0.237 (n=5) | 58.917 +/- 0.582 (n=4) | PASS / PASS |

The login-to-final-submit interval is available for four runs per server because the earlier corrected raw files predate that metric. Similar successful-request throughput and broad latency intervals do not identify a stable concurrency-model winner. The graph covers all eight client counts and displays the combined confidence intervals:

![Combined corrected E1 SAVE p99 by configured clients](figures/audit_e1_save_p99.png)

## Post-correction local smoke E2, E3, E4, E6, and E8

The combined data provide five passing repetitions per configuration for E2, E3, E4, and E6, and five or six for E8. All included workload and database reports pass. E2 has 120 unique successful logins per run and no submissions expected. E3, E4, E6, and E8 have 120 unique successful logins and submissions per included run, with no gave-ups, timer inconsistencies, recovery errors, lost acknowledged answers, or duplicates. Intervals are two-sided 95% Student-t intervals; available `n` is shown where a metric was absent from earlier raw files.

| Experiment/configuration | Selected metric | Mean +/- 95% t half-width | Important scope limit |
|---|---|---:|---|
| E2, w10/backlog128 | LOGIN p95 | 39.181 +/- 8.110 ms (n=5) | Login-only; no queue counters. |
| E2, w10/backlog4096 | LOGIN p95 | 36.134 +/- 2.343 ms (n=5) | Same-host result; no backlog effect claimed. |
| E2, w60/backlog128 | LOGIN p95 | 32.702 +/- 6.205 ms (n=5) | Login-only; no queue counters. |
| E2, w60/backlog4096 | LOGIN p95 | 43.280 +/- 22.909 ms (n=5) | Same-host; no backlog effect claimed. |
| E3, NODELAY on/per-save | SAVE p99 | 39.991 +/- 55.556 ms (n=5) | Interval overlaps alternatives. |
| E3, NODELAY on/group | SAVE p99 | 63.069 +/- 28.043 ms (n=5) | No supported flush ranking. |
| E3, NODELAY off/per-save | SAVE p99 | 91.930 +/- 171.622 ms (n=5) | Very broad interval. |
| E3, NODELAY off/group | SAVE p99 | 58.286 +/- 12.965 ms (n=5) | No causal conclusion. |
| E4, persistent | Connect attempts; SAVE p99 | 120; 45.089 +/- 9.496 ms (n=5) | TCP state metrics remain host-wide. |
| E4, per-request/client closes | Connect attempts; SAVE p99 | 3,589.600 +/- 28.897; 229.749 +/- 350.351 ms (n=5) | About 29.9x persistent connects. |
| E4, per-request/server closes | Connect attempts; SAVE p99 | 3,577.800 +/- 91.294; 511.060 +/- 1,205.131 ms (n=5) | About 29.8x persistent connects; broad tail interval. |
| E6, local three-group labels | SAVE p99 | 71.602 +/- 40.733 ms (n=5) | Localhost without `tc`; not a path test. |
| E8, NODELAY off/default send buffer | GET_PAPER p95 | 7.130 +/- 3.691 ms (n=6) | Local paper transfer only. |
| E8, NODELAY off/65,536-byte send buffer | GET_PAPER p95 | 8.835 +/- 4.009 ms (n=6) | Interval overlaps default. |
| E8, NODELAY on/default send buffer | GET_PAPER p95 | 6.313 +/- 2.441 ms (n=6) | No tuning effect established. |
| E8, NODELAY on/65,536-byte send buffer | GET_PAPER p95 | 7.289 +/- 4.510 ms (n=5) | No tuning effect established. |

E2 successful-request throughput averaged about 12.110 requests/s for 10 s arrival windows and 2.021 requests/s for 60 s windows, consistent with configured pacing rather than capacity saturation. E3 throughput was 42.565-42.687 requests/s. The `submission_spike_completion_s` metric is available only in the three new top-up repetitions for each E3 configuration; their configuration means range from 4.710 to 4.739 s. Older E3 raw files do not contain that field. This is 120-client local smoke evidence, not an estimate at the assignment target.

E4 averages 3,578-3,590 connection attempts in the per-request cases versus 120 in persistent mode. This shows churn in the tested workload, not endpoint-specific TIME_WAIT. E6's three labels were simulated on one Windows host without `tc`. E8 changes the accepted server socket's send buffer (`SO_SNDBUF`), not its receive buffer. No result here verifies Linux queue behavior or emulated link performance.

- E2 graph: ![Combined E2 LOGIN p95 by backlog and arrival window](figures/audit_e2_login_p95.png)
- E3 graph: ![Combined E3 SAVE p99 by NODELAY and flush settings](figures/audit_e3_save_p99.png)
- E4 graph: ![Combined E4 run-scoped connection attempts by mode](figures/audit_e4_connect_attempts.png)
- E6 graph: ![Combined local E6 SAVE p99](figures/audit_e6_local_save_p99.png)
- E8 graph: ![Combined E8 GET_PAPER p95 by TCP settings](figures/audit_e8_paper_p95.png)

The report figures were regenerated from the combined passing trials. They show the mean and 95% Student-t half-width; source run plots and raw files remain intact. A partially completed E8 attempt without a workload report and database verification is excluded from all five/six-run estimates.

## Post-correction E5: five repetitions

Configuration: E5 crash/recovery, 120 configured students per repetition, five seeds, group flush, restart during the exam. Every repetition reports 120 unique successful logins and 120 unique successful submissions. All five database verification reports and workload reports pass; each reports zero lost acknowledged answers, zero duplicate rows, zero gave-up requests, zero timer inconsistencies, zero lost-on-resume records, and no recovery errors.

| Metric | Mean | 95% Student-t CI half-width | n |
|---|---:|---:|---:|
| SAVE p99 latency | 3,207.707 ms | 497.528 ms | 5 |
| Connection failure rate | 10.785% | 1.824 percentage points | 5 |
| Jain fairness of SAVE ACK counts | 0.9950 | 0.0010 | 5 |
| Measured successful-request throughput | 35.417 requests/s | 1.275 requests/s | 5 |
| First successful LOGIN to final successful SUBMIT response | 69.921 s | 2.405 s | 5 |
| Lost acknowledged answers | 0 | 0 | 5 |
| Duplicate answer/submission rows | 0 | 0 | 5 |

The large SAVE p99 and connection-failure rate are material findings, not values to smooth away. The run is a recovery test, and the p99 includes the restart interruption. These results show recovery correctness under this tested workload; they do not show that the deadline latency target was met or that the service sustains 2,000 students.

![Five post-correction E5 repetitions with means and 95% confidence bands](figures/e5_post_correction_five_reps.png)

## Post-correction V1 localhost shutdown confirmation

Output: results/v1-shutdown-confirm-20261213-220828. The run used V1 on 127.0.0.1, four configured clients, a four-second exam clock, and a fresh run database.

| Check | Observed |
|---|---:|
| Configured students | 4 |
| Unique successful logins | 4 |
| Unique successful submissions | 4 |
| Successful SAVE ACKs recorded | 20 |
| Lost acknowledged answers / duplicates | 0 / 0 |
| Gave-up requests / timer inconsistencies | 0 / 0 |
| Database verification | PASS |
| Workload completion validation | PASS |
| Server shutdown | exit 0; final server summary exists |

This validates the corrected V1 shutdown and report path at small scale. It is not an E1 repetition and must not be used as an E1 performance measurement or confidence interval.

## Analytical capacity model

The preserved model output at results/capacity_model.txt uses service time S = 6 ms, one modeled worker, steady arrival rate λ = 66 requests/s, deadline rate 400 requests/s, 2% independent SYN-attempt loss, a 0.5 ms queue residence assumption, a 60 s TIME_WAIT estimate, and the displayed keep-alive/heartbeat values.

| Model item | Calculation | Prediction | Measurement comparison |
|---|---|---:|---|
| M/M/1 steady state | μ = 1/S = 166.7 requests/s; ρ = λ/μ = 0.396; W = 1/(μ−λ) | Mean response 9.93 ms; L = λW ≈ 0.66 requests | No experiment matches the same one-worker, stationary 66 requests/s assumptions and reports a directly comparable mean. Do not compute a percent error. |
| Deadline spike | λ = 400 requests/s > μ = 166.7 requests/s | Unbounded M/M/1 queue is unstable | E3 is a 120-client local test and does not establish a 400 requests/s arrival rate. |
| Login occupancy illustration | L = λW; 2,000/60 = 33.3/s or 2,000/10 = 200/s; W assumed 0.5 ms | Mean occupancy ≈ 0.017 or 0.10; rounded queue-slot illustration is 1 | E2 records local login and connect latency, but no matching SYN/accept queue occupancy or listen-overflow counter. |
| SYN-attempt loss | Independent attempt-loss probability p = 0.02 and the model retry ladder | Expected successful setup delay 41.3 ms; all-attempt failure probability 6.40×10⁻¹¹ | No Linux netem 2% loss measurement or packet capture is present. Windows E2 setup p95 is not a matched comparison. |
| TIME_WAIT | 200 new connections/s × 60 s | About 12,000 sockets on the active-closing side; approximate single-IP rate limit 28,232/60 ≈ 471/s | E4 records connection-attempt totals but not comparable endpoint-specific TIME_WAIT at 200/s. The Windows snapshot is host-wide and includes unrelated programs. |
| Dead-peer detection | Keep-alive: 60 + 10×5; application heartbeat: 15 + 10 | Approx. 110 s vs 25 s | The current experiments do not record a matched detection-time measurement. |

These calculations are reference models. The implementation has bounded queues, overload shedding, asynchronous request handling, and a single SQLite writer; the experiments use bursts and restarts. The model is therefore not a capacity guarantee. No numeric prediction-versus-measurement error is reported where measurement definitions or operating conditions differ.

## Evidence still pending

- Linux-specific path shaping and endpoint-scoped TCP queue/TIME_WAIT evidence: pending instructor-supervised lab work.
- E7 SYN-flood, slow-client, and NAT policy security results: pending instructor-supervised isolated lab work.
- Assignment-scale E1 ramp, 2,000-client trials, and additional course-approved full-scale configurations remain pending; current repetitions are smoke-scale.
- Matched capacity-model runs, Linux path shaping/TCP counters, packet captures, and a controlled dead-peer detection comparison remain pending.
- The group must confirm that the recorded experimental host profile applies to every cited run.

See `../docs/submission_checklist.md` for the current group completion checklist.

## Windows scale campaign on 15 December 2026

See [Windows scale validation](windows_scale_validation.md) for the separate E1–E3 scale observations and validation flags. The companion evidence folder contains per-run configurations, raw request and server logs, independent workload and database checks, and an independently re-aggregated historical evidence check. The five E5 runs in the archived data were read for recovery timings and preserved.

## Final ordinary workload evidence

The [final local verification](final_local_verification.md) records effective settings, seed equivalence, completed and passing repetitions, timed deadline outcomes, and confidence intervals. The final campaign retains all original and fresh outcomes separately. Windows authenticated idle closure is recorded in final-idle-20261215/idle.csv. The planned Linux and instructor-supervised measurements remain outside these Windows results.
