# Windows localhost scale validation

15 December 2026

The 15 December localhost campaign configured up to 2,000 E1 clients and recorded a sampled peak of 2,000 active server connections. E1 workload and database checks passed up to 2,000 clients on V1 and 2,000 on V3. Across E1–E3 there were 12 passing, 8 failed and 0 incomplete trials. The scale design uses single observations per configuration except for a targeted V3 1,000-client repeat. The single-host Windows workload is distinct from the shaped campus/broadband/mobile requirement. These results bound the tested scenarios and leave repeatability and deployment capacity open.

## Environment and procedure

Windows 10 build 19045, Intel Core i5-7300HQ, CPython 3.12.10, SQLite 3.49.1. The existing host record lists 15.89 GiB of OS-visible RAM. The runner checked available memory before each trial and used a bounded load-generator wait. Server and clients shared the same host and used 127.0.0.1. The runner created a dedicated port, database, manifest and outputs for each trial. Each tested configuration has its own manifest and independent workload and database reports. Matching V1/V3 configurations share a seed where they are paired. Historic smoke results are separate.

## Existing evidence recheck

128 archived trials were re-aggregated from raw requests, run manifests and verification reports. The historical minimum is five distinct seeds per tested configuration. These runs include 13,160 logins, 96,559 acknowledged saves and 10,760 submissions, with zero lost acknowledged saves, zero lost submissions, zero duplicates and zero timer inconsistencies. One historical incomplete E8 attempt remains excluded. E5's five crash/restart trials are preserved. E1 120-client SAVE p99 mean and 95% Student-t half-width were 76.794 ± 52.853 ms for V1 and 159.350 ± 261.991 ms for V3 (n=5 each). E5's recorded storage initialization was 4.28 ± 4.77 ms, and the first server sample containing RESUME processing was 0.961 ± 0.034 s after the restart event (n=5 each). The runner inserted three seconds of downtime. These server-side observations do not measure each student's interruption.

## Per-trial performance

| Exp | Configuration | Result | LOGIN | SUBMIT | LOGIN p95 ms | SAVE p99 ms | Requests/s | Jain | CPU % | RAM MiB | SUBMIT span s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | v1_100 | PASS | 100 | 100 | 539.86 | 79.76 | 14.36 | 0.992 | 7.4 | 31.1 | 4.733 |
| E1 | v1_1000 | PASS | 1,000 | 1,000 | 38.74 | 49.72 | 143.23 | 0.990 | 34.4 | 87.0 | 4.854 |
| E1 | v1_2000 | PASS | 2,000 | 2,000 | 39.83 | 80.34 | 286.25 | 0.991 | 95.3 | 149.8 | 4.833 |
| E1 | v1_500 | PASS | 500 | 500 | 37.83 | 50.10 | 71.22 | 0.989 | 13.9 | 49.8 | 4.789 |
| E1 | v3_100 | PASS | 100 | 100 | 35.05 | 40.62 | 14.42 | 0.991 | 10.7 | 32.4 | 4.711 |
| E1 | v3_1000 | FAIL | 1,000 | 1,000 | 49.32 | 4,038.98 | 143.36 | 0.990 | 34.2 | 104.6 | 4.853 |
| E1 | v3_1000_repeat | PASS | 1,000 | 1,000 | 43.24 | 71.06 | 143.46 | 0.990 | 57.3 | 104.8 | 4.822 |
| E1 | v3_2000 | PASS | 2,000 | 2,000 | 39.55 | 50.48 | 285.93 | 0.991 | 63.4 | 180.9 | 4.834 |
| E1 | v3_500 | PASS | 500 | 500 | 39.01 | 46.32 | 71.29 | 0.990 | 19.9 | 65.3 | 4.867 |
| E2 | w10_bl128 | FAIL | 1,998 | LOGIN only | 46.23 | — | 199.21 | — | 64.2 | 25.6 | — |
| E2 | w10_bl4096 | FAIL | 1,992 | LOGIN only | 37.61 | — | 199.66 | — | 33.6 | 25.6 | — |
| E2 | w10_bl4096_nat_budget | PASS | 2,000 | LOGIN only | 38.78 | — | 200.22 | — | 46.7 | 25.9 | — |
| E2 | w60_bl128 | PASS | 2,000 | LOGIN only | 36.45 | — | 33.38 | — | 25.5 | 25.6 | — |
| E2 | w60_bl4096 | PASS | 2,000 | LOGIN only | 34.50 | — | 33.38 | — | 23.8 | 26.4 | — |
| E3 | nd0_group | FAIL | 1,957 | 1,957 | 7,186.93 | 520.85 | 604.76 | 0.905 | 119.4 | 181.4 | — |
| E3 | nd0_per-save | FAIL | 1,946 | 1,946 | 7,787.98 | 5,531.98 | 507.52 | 0.898 | 120.7 | 181.3 | — |
| E3 | nd1_group | FAIL | 1,947 | 1,947 | 7,281.88 | 301.48 | 618.02 | 0.896 | 117.4 | 181.4 | — |
| E3 | nd1_group_staged_login | PASS | 2,000 | 2,000 | 45.35 | 56.92 | 527.84 | 0.960 | 75.6 | 181.6 | 4.817 |
| E3 | nd1_per-save | FAIL | 1,602 | 1,602 | 5,551.61 | 1,352.73 | 500.93 | 0.756 | 116.6 | 179.5 | — |
| E3 | nd1_per-save_staged_login | FAIL | 2,000 | 2,000 | 836.60 | 4,475.66 | 480.84 | 0.961 | 93.6 | 181.4 | 8.197 |

Latency percentiles and throughput use successful requests. A failed trial can still contain successful requests, whose metrics are diagnostic. CPU is peak server-process percentage of one logical CPU. RAM is peak resident working set. The SUBMIT span is first request start through final successful response. The CSV separately records the actual window of first application request starts. Jain measures SAVE ACK count equality across students. Scale cells do not meet the five independent repetitions requirement. See `results/scale-20261215-115113/scale-summary.csv` for means, p95/p99, retry and connection statistics, Windows handles and validation flags. A database pass establishes stored ACK consistency for that run, and the separate workload pass requires configured student completion and valid timers.

## Workload correctness and focused corrections for group review

- **E1 v1_100** — PASS, database PASS flag True, workload PASS flag True, 643 SAVE ACKs, 100 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v1_1000** — PASS, database PASS flag True, workload PASS flag True, 6,472 SAVE ACKs, 1,000 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v1_2000** — PASS, database PASS flag True, workload PASS flag True, 12,937 SAVE ACKs, 2,000 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v1_500** — PASS, database PASS flag True, workload PASS flag True, 3,155 SAVE ACKs, 500 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v3_100** — PASS, database PASS flag True, workload PASS flag True, 650 SAVE ACKs, 100 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v3_1000** — FAIL, database PASS flag True, workload PASS flag False, 6,431 SAVE ACKs, 1,000 SUBMIT ACKs, 607 timer inconsistencies.
- **E1 v3_1000_repeat** — PASS, database PASS flag True, workload PASS flag True, 6,398 SAVE ACKs, 1,000 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v3_2000** — PASS, database PASS flag True, workload PASS flag True, 12,976 SAVE ACKs, 2,000 SUBMIT ACKs, 0 timer inconsistencies.
- **E1 v3_500** — PASS, database PASS flag True, workload PASS flag True, 3,190 SAVE ACKs, 500 SUBMIT ACKs, 0 timer inconsistencies.
- **E2 w10_bl128** — FAIL, database PASS flag True, workload PASS flag False, 0 SAVE ACKs, 0 SUBMIT ACKs, 0 timer inconsistencies.
- **E2 w10_bl4096** — FAIL, database PASS flag True, workload PASS flag False, 0 SAVE ACKs, 0 SUBMIT ACKs, 0 timer inconsistencies.
- **E2 w10_bl4096_nat_budget** — PASS, database PASS flag True, workload PASS flag True, 0 SAVE ACKs, 0 SUBMIT ACKs, 0 timer inconsistencies.
- **E2 w60_bl128** — PASS, database PASS flag True, workload PASS flag True, 0 SAVE ACKs, 0 SUBMIT ACKs, 0 timer inconsistencies.
- **E2 w60_bl4096** — PASS, database PASS flag True, workload PASS flag True, 0 SAVE ACKs, 0 SUBMIT ACKs, 0 timer inconsistencies.
- **E3 nd0_group** — FAIL, database PASS flag True, workload PASS flag False, 5,982 SAVE ACKs, 1,957 SUBMIT ACKs, 0 timer inconsistencies.
- **E3 nd0_per-save** — FAIL, database PASS flag True, workload PASS flag False, 5,769 SAVE ACKs, 1,946 SUBMIT ACKs, 290 timer inconsistencies.
- **E3 nd1_group** — FAIL, database PASS flag True, workload PASS flag False, 5,770 SAVE ACKs, 1,947 SUBMIT ACKs, 0 timer inconsistencies.
- **E3 nd1_group_staged_login** — PASS, database PASS flag True, workload PASS flag True, 12,062 SAVE ACKs, 2,000 SUBMIT ACKs, 0 timer inconsistencies.
- **E3 nd1_per-save** — FAIL, database PASS flag True, workload PASS flag False, 5,479 SAVE ACKs, 1,602 SUBMIT ACKs, 0 timer inconsistencies.
- **E3 nd1_per-save_staged_login** — FAIL, database PASS flag True, workload PASS flag False, 12,107 SAVE ACKs, 2,000 SUBMIT ACKs, 926 timer inconsistencies.

- **Timer interpretation.** The server samples remaining time during request handling and can wait for a durable commit before replying. The client adds the sampled time to its local receipt time. Variable response delays can change this estimate even when the server deadline stays fixed. Compare the failures with request latency and instrument the time of sampling and reply before altering validation. For group review, consider sampling remaining time when the reply is ready and checking it against bounded round-trip uncertainty. Retain the existing failure classifications.
- **Timeout semantics.** V1's partial-read timeout is currently applied per receive call, while V3 enforces a fixed body-read timeout after reading its header. Review the intended frame and login deadlines as a group and add focused tests for those guarantees.
- **Durable mode.** The selectable `nosync` option is outside the durable ACK configuration. Preserve SQLite WAL durable settings for claims about F5.
- **Burst admission.** The original 10 s E2 settings offer 200 logins/s to one shared source. Server rate-limited responses are distinct from TCP connection failures. The diagnostic E2 trial increases only the per-run shared-source LOGIN budget. The diagnostic E3 trials stretch initial arrivals to 15 seconds and use a 35-second exam to observe the later deadline spike with less login contention. Interpret these as separately configured conditions.
- **Defensive review.** The current limits cover connections, pre-login IP admission and post-login session admission as well as in-flight and store queue limits. Existing unit tests cover application controls. E7 needs instructor-supervised evidence for legitimate-user impact and NAT side effects.

## Windows transport observations

- **Setup and listen backlog.** The raw `connects.csv` files and summary record setup latency and failed attempts. A configured backlog is an input. Effective queue occupancy, listen overflow and SYN queue drops remain unavailable.
- **Connection reuse and TIME_WAIT.** The earlier E4 captures show 120 persistent attempts compared with about 3,578–3,590 per-request attempts. The endpoint sampler observed up to 2,002 TIME_WAIT entries on the client-local side for E2-w60_bl128. The sampler groups `netstat -ano -p tcp` entries by trial port and endpoint. The sampling interval and retention of entries across trials prevent a duration or port-exhaustion inference. The host reported 16,384 dynamic IPv4 TCP ports starting at 49,152. Its host-wide TCP summary includes retransmissions from other traffic and cannot attribute them to any trial.
- **Nagle, TCP_NODELAY and buffers.** E3 and E8 measure application latency under different settings. The smoke E8 default and 65,536-byte send-buffer conditions include overlapping paper-latency confidence intervals. Packet timing, effective receive window and shaped large-paper transfer evidence are outstanding.
- **Keep-alive, heartbeats and congestion.** Configured server idle/read defaults are 60/10 s. Keep-alive tuning is platform-dependent. Application heartbeat traffic is present in the workload. Controlled dead-peer timing, NAT idle lifetime, per-flow congestion window and retransmission backoff remain unavailable here.
- **E6 and E7.** E6's Windows groups shared a localhost path. True heterogeneity, capture-based tuning and E7 require the instructor's lab. See [the measurement checklist](instructor_lab_requirements.md).

## Capacity model and measured comparison

The ideal M/M/1 reference assumes Poisson arrivals, one effective worker, exponential service, an unbounded queue and 6 ms service (μ = 166.67/s). At 66/s it predicts ρ = 0.396, W = 9.93 ms and L = 0.656. At 400/s it has no stationary result. This assumption does not model batched SQLite commits, multiple concurrent clients or a finite deadline burst.

The E1 steady-window comparison uses successful SAVE starts from 15–35 s after the first successful LOGIN request began. Client-observed occupancy comes from integrating the request intervals within the same 20 s window. It includes all client-observed round-trip time. The raw CSV fields preserve the comparison and the assumed model utilization.

| E1 configuration | SAVE starts/s | Observed mean ms | Observed in-flight SAVEs | Model mean ms | Model utilization |
|---|---:|---:|---:|---:|---:|
| v1_100 | 12.40 | 21.34 | 0.265 | 6.48 | 0.074 |
| v1_1000 | 124.15 | 21.42 | 2.655 | 23.52 | 0.745 |
| v1_2000 | 248.75 | 22.77 | 5.667 | Unstable | 1.493 |
| v1_500 | 62.25 | 21.14 | 1.317 | 9.58 | 0.373 |
| v3_100 | 12.50 | 19.40 | 0.242 | 6.49 | 0.075 |
| v3_1000_repeat | 124.45 | 22.13 | 2.755 | 23.69 | 0.747 |
| v3_2000 | 248.70 | 27.27 | 6.793 | Unstable | 1.492 |
| v3_500 | 62.30 | 21.63 | 1.348 | 9.58 | 0.374 |

Login offered rates are 33.33/s (2,000 in 60 s) and 200/s (2,000 in 10 s). At an assumed 0.5 ms in a queue, Little's Law gives illustrative mean occupancy 0.017 and 0.100 respectively. Queue residence times and overflow must be measured separately for each kernel queue. The illustrative SYN retransmission model gives 41.3 ms conditional mean at 2% independent attempt failure with its assumed retry ladder and 20 ms RTT. No matched Windows SYN-loss trace establishes those parameters. At 200 closes/s and 60 s retention the model projects 12,000 TIME_WAIT entries. If the observed Windows port range and assumed duration applied to one active-closing source IP and destination tuple, the conditional port limit would be roughly 273 closes/s. The sampled TIME_WAIT counts have no matched retention-time or steady churn measurement. The 110 s keep-alive and 25 s heartbeat estimates are illustrative. The server's actual heartbeat liveness uses the idle/read values and depends on message timing and effective OS socket options.

A paced run with variable request latency cannot identify a saturated service rate. The comparison bounds where the ideal model disagrees with these local measurements. Capacity calibration still needs measured service and waiting times, synchronized burst metrics, and the matched Linux transport observations.

## Technical verification follow-up

The former receipt-time estimator could flag delayed durable replies as deadline changes. The [timer validation and failed workload review](timer_validation_followup.md) distinguishes the timer defect from retry exhaustion and records the fresh confirmation trials. The original 20 trial classifications above and their logs are historical evidence.
