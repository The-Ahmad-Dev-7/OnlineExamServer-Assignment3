# Timer validation and failed workload review

This follow-up preserves the 128 passing smoke runs, the excluded incomplete E8 attempt and all 20 original Windows scale runs. The original workload and database reports retain their recorded classifications. New trials use a separate results directory and do not enter the historical statistics.

## What the 926 timer flags mean

The failing staged per-save trial used the same persisted server deadline throughout the run. Its `exam.json` records start `1797318316.8895447`, end `1797318351.8895447`, and a 15-second grace period. The startup event records 34,998 ms remaining roughly 1–2 ms after exam creation. `ExamClock.remaining_ms()` reads that fixed deadline against the host wall clock, and `accepting()` applies the same deadline plus grace. Neither accepts a client time. The archived server logs have one startup event and no recorded clock reset. They do not independently prove that the host wall clock never stepped.

During LOGIN, SAVE and SUBMIT, the service can create the reply with `remaining_ms` before the connection handler waits for its SQLite commit. With per-save flushing, the writer performs one durable transaction per write. Waiting for that serialized writer and for response delivery makes the countdown sample older on arrival.

The original load generator estimated the deadline by adding the sampled remaining time to its monotonic receipt time. It then compared each estimate to its stored estimate with a 2-second tolerance. Changes in queue and transport delay could move that estimate by seconds with no change to the exam deadline. The historical request CSV contains wall-clock RPC start, total elapsed time (including retries), attempt count and outcome. It does not contain the raw countdown or attempt-level response timestamp. The evidence supports a timing-measurement defect, with a known source of sample age on the server. It cannot establish the reason for each of the 926 flags or certify that wall-clock adjustment is impossible.

The same trial had an independent workload failure. There were 921 successful SAVE and 1,410 successful SUBMIT RPCs taking more than two seconds, a peak sampled store queue of 998, and 2,222 BUSY responses. Student `s00511` exhausted eight attempts on a SAVE that began 3.808 s before the deadline and lasted 4.622 s. There were 415 first SUBMIT starts after the deadline. The start window was 7.816 s, and all 2,000 SUBMIT ACKs arrived over 8.197 s from the first start. The final ACK arrived about 3.213 s after the server deadline. The grace period explains how every submission could still be stored. The verifier found zero lost ACKed saves or submissions and zero duplicates. The workload failure therefore stands independently of the timer flags.

## All eight historical workload failures

Counts below are application evidence. Rate-limit and BUSY counters count responses, which can include several retries by one student. A failed TCP connection attempt is separate from a refused LOGIN request.

| Configuration | Observed failure | Probable root cause | Supporting evidence | Required correction or follow-up |
|---|---|---|---|---|
| E1 V3, 1,000 | 607 timer flags. All 1,000 students logged in and submitted. | Variable SAVE queue/response delay biased the receipt-time estimator. The delayed SAVE tail itself was real. | 310 successful SAVEs exceeded 2 s, SAVE p99 4,038.976 ms, sampled queue peak 483, zero give-ups. A fresh original repeat passed. | Use bounded timer observations and retain the failed run. Repeat and investigate the variable writer latency. |
| E2 10 s, backlog 128 | Two LOGIN give-ups, 1,998 of 2,000 logins. | Shared-source application LOGIN limit under burst pressure. | 97 rate-limit responses, zero failed TCP connect attempts, and no BUSY responses. | Size and document the shared-source LOGIN budget for the intended population. Retain backlog 128 as a separate condition for transport tests. |
| E2 10 s, backlog 4,096 | Eight LOGIN give-ups, 1,992 of 2,000 logins. | Same application admission limit under a different listen configuration. | 179 rate-limit responses, zero failed TCP connects, and no BUSY responses. The separately configured shared-source budget passed with 2,000 logins. | Keep the guard enabled, use a justified per-run budget and repeat. Collect actual accept and SYN queue counters before attributing an effect to backlog. |
| E3 NODELAY off, group commit | 43 LOGIN give-ups and 1,957 submissions. | Three-second shared-source login burst saturated the configured admission budget. Setup failures also occurred. | 3,947 rate-limit responses, 392 failed connection attempts, zero BUSY responses, sampled writer queue peak 10. | Stage legitimate logins separately from the deadline spike and repeat the NODELAY pair on matched paths with packet traces. |
| E3 NODELAY off, per-save | 54 LOGIN and 10 SAVE give-ups, 290 timer flags, 1,946 submissions. | Shared-source admission pressure, durable write backlog and timing-estimator bias. The traces cannot isolate a NODELAY cause. | 3,253 rate-limit and 2,966 BUSY responses, writer queue peak 995, SAVE p99 5,531.977 ms and 381 failed connect attempts. | Separate login pressure, retain real operation failures, apply the timer correction and compare per-save against group commit under matched settings. |
| E3 NODELAY on, group commit | 53 LOGIN give-ups, 1,947 submissions. | Short shared-source login burst and connection retries. | 3,241 rate-limit responses, 774 failed connection attempts, no BUSY responses, sampled queue peak 17. The staged group-commit trial passed. | Keep staged login as a separately labeled configuration and measure network setup before attributing the retries to a TCP mechanism. |
| E3 NODELAY on, per-save | 398 LOGIN give-ups, 1,602 submissions. | Admission budget was the primary observed limit, with additional per-save write pressure. | 9,829 rate-limit responses, 92 failed connection attempts and sampled queue peak 514. Every recorded give-up was LOGIN. | Stage logins to test the deadline separately. Preserve the default configuration failure and evaluate flush choice using the full workload pass criteria. |
| E3 NODELAY on, per-save, staged login | 926 timer flags, one SAVE give-up, late starts. All 2,000 SUBMITs were stored and acknowledged. | Timing-estimator bias plus real durable-write saturation and retry exhaustion. | Zero rate-limit responses, 2,222 BUSY responses, queue peak 998, 7.816 s first-SUBMIT start span and 8.197 s through final ACK. | Correct the measurement and retain the workload failure. Use durable group commit for the tested local configuration, then repeat it. Keep per-save overload behavior visible. |

All eight had passing database checks. The raw source paths and the per-run flags are in the [15 December scale validation](windows_scale_validation.md) and `results/scale-20261215-115113/`.

## Minimal correction

The load generator now bounds the deadline using the successful attempt's monotonic send and receive times. A positive countdown is compatible with a deadline between request start plus the countdown and reply receipt plus the countdown, allowing one millisecond for integer truncation. A zero gives an upper bound. Compatible observations tighten the deadline interval. A new observation that conflicts with the established interval by more than the existing two-second tolerance still increments the inconsistency counter. The check uses the receipt timestamp before any connection-close wait and excludes time spent reconnecting or waiting before the successful attempt. Raw `timers.csv` records retain the evidence and per-sample verdict.

The existing request CSV still uses epoch seconds for cross-log alignment and a monotonic elapsed duration for latency. Timer intervals use only the client monotonic clock and the server's reported duration. The check can detect deadline shifts that exceed the timing uncertainty and tolerance. Long requests necessarily provide less information about when the server sampled its clock.

The server clock, ACK durability, retry limits and the independent workload PASS predicates remain as implemented. A delay that can explain a timer sample does not make a failed SAVE or late submission pass. The four new regression tests cover delayed responses, a genuine clock disagreement, premature zero, and a negative timer. The archived request statistics and timer counters were left intact.

For group review, consider refreshing the server's countdown just before encoding a durable reply so UI clients receive a fresher sample. Keep the client's delay-aware validation even if that change is made. For production clock integrity, decide how to detect host wall-clock steps without changing the persisted deadline on restart. That requires separate controlled validation. Keep per-save and group-commit policies distinct, and compare overload and SAVE tail behavior before changing any production limits.

Two fresh V1 trials at 2,000 clients each missed one LOGIN. Each missing student's LOGIN exhausted 16 attempts, following a successful TCP setup. Both trials recorded zero timer flags. The aggregate server rate-limit counters support shared-source admission as the likely explanation. The request CSV does not preserve each returned error code. Keep those trials failed and evaluate the shared-source admission budget against full-workload V1 traffic before claiming repeatable V1 completion.

## Laboratory and group work still required

- Genuine campus, broadband and mobile emulation, multi-source NAT workloads, packet traces, per-flow retransmissions/RTO/cwnd, effective accept/SYN backlog and overflow counts, endpoint TIME_WAIT expiry, receive-window behavior, and controlled TCP keep-alive versus heartbeat and dead-peer timing. The local results provide no substitute for those observations.
- Supervised isolated E7 under the instructor's lab plan. No attack-style tests were performed in this follow-up. [Instructor lab measurement checklist](instructor_lab_requirements.md)
- The group must review and approve the drafts, confirm the supplied names and roll numbers, provide the instructor and genuine work allocation, supply original Git and core-logic authorship evidence, sign contribution and ethics statements, and perform the live demo and individual viva. The AI declaration remains in [the contribution and ethics statement](contribution_and_ethics.md).

## Fresh validation and confidence intervals

Fresh Windows trials added 7 workload and database passes, 5 failed trials and 0 incomplete trials. Host available memory sampled every five seconds remained at or above 5.74 GiB. Old and new measurements are reported separately because timer handling and instrumentation changed.

The same-seed diagnostic replay of staged per-save produced 15,941 recorded countdown samples. Applying the former receipt-time calculation to those exact samples produced 1,743 flags. The delay-aware check produced 0 flags. The workload result remained FAIL with 857 give-ups and 16,786 server BUSY responses. This isolates the timing calculation on the new trace. The older trace lacks the per-reply values required to replay the original 926 observations exactly.

| Trial | Seed | Workload / DB | Old estimator flags | Current timer flags | Give-ups | Logins / submits | SAVE p99 ms | SUBMIT start / ACK span s |
|---|---:|---|---:|---:|---:|---|---:|---|
| v1_2000__a | 831102 | FAIL / PASS | 0 | 0 | 1 | 1,999 / 1,999 | 274.661 | 4.845 / — |
| v1_2000__b | 831106 | PASS / PASS | 0 | 0 | 0 | 2,000 / 2,000 | 90.768 | 4.812 / 4.839 |
| v1_2000__c | 831108 | FAIL / PASS | 0 | 0 | 1 | 1,999 / 1,999 | 89.393 | 4.827 / — |
| v3_2000__a | 831102 | PASS / PASS | 0 | 0 | 0 | 2,000 / 2,000 | 100.845 | 4.922 / 4.956 |
| v3_2000__b | 831106 | PASS / PASS | 0 | 0 | 0 | 2,000 / 2,000 | 123.392 | 4.794 / 4.813 |
| w10_bl4096_nat_budget__a | 831101 | PASS / PASS | 0 | 0 | 0 | 2,000 / 0 | — | — / — |
| w10_bl4096_nat_budget__b | 831105 | PASS / PASS | 0 | 0 | 0 | 2,000 / 0 | — | — / — |
| nd1_group_staged_login__a | 831100 | PASS / PASS | 0 | 0 | 0 | 2,000 / 2,000 | 260.601 | 4.810 / 4.832 |
| nd1_group_staged_login__b | 831104 | PASS / PASS | 0 | 0 | 0 | 2,000 / 2,000 | 97.387 | 4.815 / 4.831 |
| nd1_per-save_staged_login__a | 831103 | FAIL / PASS | 1,869 | 0 | 1,041 | 2,000 / 2,000 | 7,084.334 | 9.526 / 9.870 |
| nd1_per-save_staged_login__b | 831107 | FAIL / PASS | 1,605 | 0 | 681 | 2,000 / 2,000 | 6,730.781 | 10.106 / 10.357 |
| nd1_per-save_staged_login__replay | 741204 | FAIL / PASS | 1,743 | 0 | 857 | 2,000 / 2,000 | 7,115.170 | 8.940 / 9.343 |

Each confidence interval below uses passing trials with distinct seeds for the same configuration and version. Values are means ± two-sided 95% Student-t half-widths, with n in parentheses. One result has no estimable interval. Wide intervals with two repetitions reflect the small sample size. An average latency percentile is a mean of per-trial percentiles. All attempted outcomes remain in the table.

| Configuration | LOGIN p95 ms | SAVE p99 ms | Throughput req/s | Server RSS MiB |
|---|---:|---:|---:|---:|
| v1_2000 | 58.797 (1) | 90.768 (1) | 286.590 (1) | 157.000 (1) |
| v3_2000 | 96.079 ± 296.520 (2) | 112.118 ± 143.241 (2) | 286.238 ± 14.866 (2) | 181.550 ± 1.906 (2) |
| w10_bl4096_nat_budget | 60.864 ± 76.820 (2) | Unavailable | 200.175 ± 0.140 (2) | 25.850 ± 3.176 (2) |
| nd1_group_staged_login | 78.207 ± 103.560 (2) | 178.994 ± 1036.899 (2) | 528.030 ± 3.755 (2) | 181.200 ± 3.812 (2) |
| nd1_per-save_staged_login | Unavailable | Unavailable | Unavailable | Unavailable |

The full CSV includes mean and tail latencies, fairness, CPU, memory, handles, failed connects and the phase-specific submission spans. The replay shares the archived seed and is diagnostic. The independent seeds are distinct within each configuration. No inferential interval pools the old and new clients. Use the per-trial workload records to judge completion and the CSV to judge the precision of the measured outcomes.

### Updated model comparison

In the E1 steady observation window, each successful SAVE interval contributes its observed overlap to client-side occupancy. For reference, with 6 ms service (166.67 requests/s), ideal M/M/1 has no stationary solution when the measured arrival rate exceeds 166.67/s. The following observations show finite measured occupancy with batched durable writes and concurrent request handling. They falsify treating the assumed single-request service rate as the capacity of this configuration.

| Configuration | SAVE starts/s | Mean SAVE ms | Mean client-observed outstanding SAVEs |
|---|---:|---:|---:|
| v1_2000 | 249.500 (1) | 25.706 (1) | 6.425 (1) |
| v3_2000 | 251.100 ± 20.965 (2) | 33.862 ± 9.275 (2) | 8.506 ± 1.576 (2) |

The adjusted E2 trial targets 200 logins/s over 10 s and measures throughput of 200.175 ± 0.140 (2)/s across successful attempts. This is close to the paced offered load. No kernel queue occupancy was sampled. In E3, 2,000 submissions over five seconds implies a nominal offered rate of 400/s. A finite spike and measured start-to-ACK span cannot be interpreted as the sustained service rate. Keep the stated assumptions and outstanding SYN, TIME_WAIT and dead-peer comparisons.
