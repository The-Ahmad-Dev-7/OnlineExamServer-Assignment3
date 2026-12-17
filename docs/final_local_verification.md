# Final local verification and lab boundary

## Configurations and equivalence

The handout requires five independent repetitions per configuration. The final localhost campaign fixes server and load-generator settings per cell, varies seeds, and runs one trial at a time. In-flight trials and failed workloads are retained. Failed complete trials count as attempted repetitions and are shown separately from successful repetitions used in performance confidence intervals.

| Area | Configurations requiring the final count |
|---|---|
| E1 | V1 and V3 at 100, 500, 1,000 and 2,000 clients. Both 2,000-client cells use the same explicit shared-source LOGIN profile. |
| E2 | 2,000 logins in 10 s and 60 s, each with backlog 128 and 4,096 and the same shared-source budget. The 10 s / 4,096 cell can reuse two timer-corrected Windows trials after matching load, effective limits and settings. The default-budget historical runs remain diagnostics. |
| E3 | Four 2,000-client staged-login cells, crossing NODELAY with group and per-save flush. NODELAY-off includes the existing split-write mode. Two earlier staged group-commit NODELAY-on passes can be reused after matching conditions. The default three-second-login cells remain separate admission-pressure observations. |
| E4 | Three existing repeated smoke cells cover persistent and both per-request closer choices. Reuse those original independent local repetitions and the separate existing Windows endpoint snapshots. The required matched Linux state expiry and ephemeral-port exhaustion remain a separate condition. |
| E5 | Five prior validated Windows recovery repetitions at 120 clients meet the local repetition count. Archive recovery and ACK evidence remain valid for that exact crash and reconnect workload. |
| E6 | Five earlier Windows local repetitions cover only the unshaped client-group condition. Genuine simultaneous campus, broadband and mobile paths and controlled dead-peer detection require a lab series of at least five seeds per approved configuration. |
| E7 | No supervised repetition is available. The instructor sets the authorized conditions and evidence windows. See [the E7 evidence procedure](E7_supervised_evidence.md). |
| E8 | Four repeated local smoke NODELAY/buffer cells already meet the local count. The handout does not prescribe a 2,000-client count for E8. Shaped receiver-window and congestion measurements are still required. |

The final campaign seeds are in each manifest. The comparison tool matches model, workload flags, effective server settings and numeric limits. It ignores fresh paths and ports and excludes duplicate seeds. The previous load-generator timer implementation scheduled submissions differently. Older runs remain useful historical comparisons without pooling them into the newer confidence intervals.

## Corrections and interpretation

Two earlier V1 failures each exhausted LOGIN retries for one student despite successful TCP setup. The server had 73 and 75 rate-limit responses and no workload timer errors. Shared-source admission is the supported explanation, with individual LOGIN reply codes unavailable in the archived logs. The new profile changes only the per-source LOGIN token budget. Its 250 tokens/s can accommodate the 200 logins/s average with a larger burst allowance for jitter. The per-session, pre-login connection, global request and storage limits are retained. The profile applies to this targeted shared-source workload and is not a universal production setting.

The per-save comparison performs a FULL synchronous SQLite commit for each queued write. The archived staged replay recorded 13,945 commits for 13,945 writes and 16,786 BUSY responses. The single writer can fall behind when concurrent saves and submissions exceed its commit rate. Durable group commit batches writes while waiting for COMMIT before sending the ACK. It is the operational correction for the tested workload. Per-save remains a valid experiment condition with its original durability semantics. A per-save workload failure is evidence of a performance limit, even when the database verifier passes.

With NODELAY enabled, the five fresh per-save trials had a mean sampled peak store queue of 509.4 and a mean SAVE p99 of 878.118 ms. The five matched group-commit trials averaged 18.4 and 103.053 ms respectively. The elapsed submission-start means were 5.456 s and 4.818 s. Both per-save configurations completed the workload in the fresh trials and missed the required five-second submission-start window in every trial. Both durable group-commit configurations met the window in all five matched trials.

Windows idle tests use an authenticated client sending normal HEARTBEAT messages, then observe EOF after the client stops sending messages. This measures application-level idle closure. A reachable client host remains able to answer kernel TCP probes, so the run cannot measure a blackholed path, a dead host or NAT idle time.

## Lab availability and outstanding measurements

The recorded host probe shows Windows 10, CPython 3.12.10 and SQLite 3.49.1. The WSL enumeration returned access denied. Docker, tc, ss, nstat and tcpdump were unavailable. The lab namespace and classroom supervision cannot be supplied by these localhost experiments.

Pending evidence includes per-run Linux accept/SYN queue occupancy and overflow, configured limits and retry traces, endpoint TIME_WAIT expiry and port reuse, effective buffers and receive-window traces, RTT/retransmission/cwnd under shaped loss, keep-alive versus heartbeat on half-open connections, real campus/broadband/mobile emulation, and instructor-run E7. See [lab measurement requirements](instructor_lab_requirements.md). Group ownership, signatures, Git contribution records and the live demo/viva also remain group responsibilities.

## Measured results and remaining repetitions

Three interrupted V3 1,000-client attempts are preserved under `results/final-local-20261215/interrupted/` and excluded from the completed-trial inventory. The additional V1 1,000-client repetition was run with a new seed after one completed workload failure; both outcomes remain in the data.

The final Windows campaign recorded 77 fresh trials: 76 passed, 1 failed and 0 remained incomplete. Database checks passed in 77 trials. The workload logs recorded 0 timer inconsistencies. Peak sampled active server connections were 2,000. Available host memory stayed at or above 6.67 GiB.

| Experiment | Configuration | Matched older passes | Complete | Passing | Failed | Incomplete | Complete runs needed | Passing runs needed | E3 deadline met |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | v1_100 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v1_500 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v1_1000 | 0 | 6 | 5 | 1 | 0 | 0 | 0 |  |
| E1 | v1_2000_shared | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v3_100 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v3_500 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v3_1000 | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E1 | v3_2000_shared | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E2 | w10_bl128_shared | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E2 | w10_bl4096_shared | 2 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E2 | w60_bl128_shared | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E2 | w60_bl4096_shared | 0 | 5 | 5 | 0 | 0 | 0 | 0 |  |
| E3 | nd1_per-save_staged_login | 0 | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| E3 | nd1_group_staged_login | 2 | 5 | 5 | 0 | 0 | 0 | 0 | 5 |
| E3 | nd0_per-save_staged_login | 0 | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| E3 | nd0_group_staged_login | 0 | 5 | 5 | 0 | 0 | 0 | 0 | 5 |

The two remaining-count columns distinguish the five independent trials from the separate target of five successful trials usable for performance intervals. A failed configuration may still be well characterized as a failure. The E3 deadline column also requires first SUBMIT starts within five seconds, all ACKs within ten seconds and zero lost submissions. An available interval is a Student-t half-width on the mean of the seed-level observations.

| Local scenario | SAVE p99 (ms) | LOGIN p95 (ms) | Submission completion (s) |
|---|---:|---:|---:|
| v1_2000_shared | 49.33 ± 10.049 (n=5) | 44.32 ± 8.8 (n=5) | 4.841 ± 0.024 (n=5) |
| v3_2000_shared | 48.795 ± 6.151 (n=5) | 39.484 ± 2.51 (n=5) | 4.841 ± 0.024 (n=5) |
| w10_bl4096_shared | unavailable | 162.225 ± 322.197 (n=5) | unavailable |
| nd1_group_staged_login | 103.053 ± 112.328 (n=5) | 55.639 ± 26.866 (n=5) | 4.841 ± 0.013 (n=5) |
| nd1_per-save_staged_login | 878.118 ± 357.139 (n=5) | 207.743 ± 138.913 (n=5) | 5.582 ± 0.406 (n=5) |

### Paired E1 comparison

At each shared seed, the paired difference is V3 minus V1. The confidence intervals use only seeds for which both workloads passed. These are Windows process handles, not Linux file descriptors.

| Clients | Metric | Mean difference | 95% half-width | Pairs |
|---:|---|---:|---:|---:|
| 100 | SAVE_p99_ms | -117.158 | 326.164 | 5 |
| 100 | measured_throughput_rps | -0.027 | 0.049 | 5 |
| 100 | peak_cpu_pct | -0.9 | 7.451 | 5 |
| 100 | peak_rss_mb | 4.38 | 2.968 | 5 |
| 100 | peak_handles | -392.4 | 7.376 | 5 |
| 500 | SAVE_p99_ms | -492.464 | 1370.666 | 5 |
| 500 | measured_throughput_rps | 0.102 | 0.377 | 5 |
| 500 | peak_cpu_pct | -2.16 | 15.27 | 5 |
| 500 | peak_rss_mb | 9.16 | 4.622 | 5 |
| 500 | peak_handles | -2025.4 | 93.418 | 5 |
| 1000 | SAVE_p99_ms | 1676.626 | 5337.464 | 4 |
| 1000 | measured_throughput_rps | -12.204 | 38.392 | 4 |
| 1000 | peak_cpu_pct | 4.925 | 8.992 | 4 |
| 1000 | peak_rss_mb | 16.975 | 2.202 | 4 |
| 1000 | peak_handles | -3995.75 | 2.386 | 4 |
| 2000 | SAVE_p99_ms | -0.536 | 14.175 | 5 |
| 2000 | measured_throughput_rps | -0.123 | 0.105 | 5 |
| 2000 | peak_cpu_pct | -23.82 | 24.949 | 5 |
| 2000 | peak_rss_mb | 27.42 | 4.682 | 5 |
| 2000 | peak_handles | -8003.6 | 2.42 | 5 |

Across 10 comparable group trials, 0 first SUBMIT requests began after the fixed server deadline. This wall-clock check is distinct from the five-second relative start span.

Across 10 comparable per-save trials, 287 first SUBMIT requests began after the fixed server deadline. This wall-clock check is distinct from the five-second relative start span.

Group commit remains the operational choice for the tested deadline profile. A per-save workload may finish correctly and still miss the five-second start span. The historical backlog and failed workloads remain evidence alongside any improved successful fresh runs.

## Authenticated idle closure

20 of 20 Windows loopback observations recorded application idle EOF after successful LOGIN and repeated HEARTBEATs. These observations do not reproduce a half-open network failure.

| Model | TCP keep-alive setting | Mean seconds after last ACK ± 95% half-width | n |
|---|---|---:|---:|
| v1 | 0 | 2.009 ± 0.01 | 5 |
| v1 | 1 | 2.009 ± 0.011 | 5 |
| v3 | 0 | 2.006 ± 0.011 | 5 |
| v3 | 1 | 2.006 ± 0.011 | 5 |

### Reproduction

The per-trial JSON files can be passed to the ordinary experiment runner after assigning a fresh output directory and a free localhost port. Run python -m experiments.final_local_campaign with a fresh results root to reproduce the campaign. Run python -m analysis.final_local_summary with the campaign root to regenerate its inventory and intervals. Run python -m experiments.idle_probe --out with a fresh results root for the Windows idle observations.
