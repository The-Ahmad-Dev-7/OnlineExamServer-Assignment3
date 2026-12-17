# Laboratory report — Online examination over TCP

**Group members:** Muhammad Abdullah ([registration ID omitted]) · Saim Bashir ([registration ID omitted]) · Muhammad Ahmad ([registration ID omitted])

## Experimental findings

The primary submission compares a threaded server (V1) with an asyncio server (V3). Windows loopback supplied the repeated 2,000-student scale trials. The offline Alpine Linux guest supplied the shaped-path, kernel and socket measurements. The archived team benchmark build and its tests are included in `benchmark-build/`.

| Experiment | Observation | Evidence in the submission |
|---|---|---|
| E1. Concurrency | Both models served 2,000 clients in five Windows trials each. V3 used about 8,004 fewer handles and 27 MiB more peak memory on average. | `docs/final_local_verification.md` |
| E2. Start burst | At 2,000 simultaneous arrivals the archived Linux listener averaged 6,589 overflows with both limits at 128 and zero with both at 4,096. The 10-second archived Linux runs recorded zero overflows at all three settings. | `docs/companion_e2_evidence.md` and `results/companion-e2/` |
| E3. Deadline | Group commit met the submission-start and acknowledgement targets in 10/10 trials. Per-save commit met both in 0/10. | `docs/final_local_verification.md` |
| E4. Connection churn | With 20 available ephemeral ports, 20 of 24 consecutive client-close connections succeeded in each of five Linux namespaces. The active closer held TIME_WAIT. | `docs/linux_measurements.md` |
| E5. Recovery | All 120 students completed each of five recovery trials. Verification found zero lost acknowledged answers or duplicates. | `results/final-20261213-213704/E5/` |
| E6. Mixed paths | All 200 mixed-path transactions completed across 20 trials. On default buffers with TCP_NODELAY, average paper transfer time was 321 ms on campus and 804 ms on mobile. | `docs/linux_measurements.md` and packet captures |
| E7. Defensive controls | At the archived benchmark's tested load, enabling SYN cookies reduced mean per-run login p95 from 39.74 s to 26.71 ms. With slow clients present, the defended configuration completed 1,000 of 1,000 legitimate sessions per repetition. | `docs/external_e7_benchmark.md` and `results/external-e7/` |
| E8. TCP tuning | Five workload seeds crossed two TCP_NODELAY settings with default or 64 KiB requested buffers. Per-cohort timings and fairness are reported with the transport observations. | `docs/linux_measurements.md` and `results/linux-measurements/` |

## Primary-build Linux E2 measurements

The primary V3 build returned 40,000 LOGIN ACKs from 40,000 scheduled attempts across 20 Linux trials. Five seeds crossed both windows with both queue settings. The guest recorded 0 listen overflows and 0 SYN retransmissions.

The server and client shared an offline, hardware-accelerated Alpine Linux VM with two virtual CPUs and 1,200 MiB RAM. Each seed scheduled 2,000 ordinary, unique students uniformly on loopback. The application backlog and kernel cap changed together. The seed set was 61801–61805 for each condition. The table shows means and two-sided 95% Student-t interval half-widths over five runs. Setup and LOGIN percentiles are within-run values.

| Backlog and kernel cap | Arrival window (s) | Last actual start (s) | LOGIN ACKs per run | TCP setup p95 (ms) | LOGIN p95 (ms) | Listen drops |
|---:|---:|---:|---:|---:|---:|---:|
| 128 | 10 | 10.00 ± 0.01 | 2000.00 ± 0.00 | 19.83 ± 38.75 | 91.35 ± 142.82 | 0.00 ± 0.00 |
| 128 | 60 | 59.98 ± 0.03 | 2000.00 ± 0.00 | 2.71 ± 0.76 | 16.69 ± 4.08 | 0.00 ± 0.00 |
| 4096 | 10 | 10.00 ± 0.01 | 2000.00 ± 0.00 | 6.29 ± 4.94 | 56.48 ± 85.56 | 0.00 ± 0.00 |
| 4096 | 60 | 59.98 ± 0.03 | 2000.00 ± 0.00 | 3.19 ± 1.81 | 21.31 ± 14.00 | 0.00 ± 0.00 |

## E7 capture record

On the primary build, 15 seeded ordinary-traffic trials yielded 240 submissions from 240 students and 480 captured SYN or SYN-ACK packets across three cookie policies. Each policy used seeds 51701–51705. Per seed, 16 ordinary students logged in and submitted an exam. A loopback filter captured SYN and SYN-ACK packets, retaining handshake headers. Kernel counters bracket each workload. Cookie issuance and validation come from these counters. Mean LOGIN time is averaged across seeds with a two-sided 95% Student-t interval.

| Linux cookie policy | Submissions | SYN and SYN-ACK packets | Cookies issued / validated | Mean LOGIN ms (95% CI half-width) |
|---|---:|---:|---:|---:|
| Disabled | 80/80 | 160 | 0 / 0 | 8.45 ± 0.64 |
| Fallback | 80/80 | 160 | 0 / 0 | 8.41 ± 0.43 |
| Always | 80/80 | 160 | 80 / 80 | 8.19 ± 0.22 |

The team archive supplies the separate 35 under-load and control trials. Both archived E7 runners pass the repetition number as the load-generator seed. Repetitions 1–5 therefore map to configured seeds 1–5. The raw per-run summaries contain the repetition IDs. The capture index records the two verified runner blobs.

## Verification and reproducibility

The primary implementation passed 48 tests and the benchmark revision passed 62. See `docs/linux_e2_scale.md` and `docs/e7_control_captures.md` for the analysis commands. The checked raw data are under `results/linux-e2-scale/` and `results/linux-e7-control/`. The nine preliminary observations from the earlier software-emulated guest are retained separately under `results/linux-e2-progress/`. The archived under-load trials have application and kernel evidence. Fresh packet captures cover the primary-build ordinary-traffic controls.
