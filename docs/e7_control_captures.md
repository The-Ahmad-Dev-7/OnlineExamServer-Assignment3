# E7 — Primary Linux control captures

On the primary build, 15 seeded ordinary-traffic trials yielded 240 submissions from 240 students and 480 captured SYN or SYN-ACK packets across three cookie policies.

Each policy used seeds 51701–51705. Per seed, 16 ordinary students logged in and submitted an exam. A loopback filter captured SYN and SYN-ACK packets, retaining handshake headers. Kernel counters bracket each workload. Cookie issuance and validation come from these counters. Mean LOGIN time is averaged across seeds with a two-sided 95% Student-t interval.

| Linux cookie policy | Submissions | SYN and SYN-ACK packets | Cookies issued / validated | Mean LOGIN ms (95% CI half-width) |
|---|---:|---:|---:|---:|
| Disabled | 80/80 | 160 | 0 / 0 | 8.45 ± 0.64 |
| Fallback | 80/80 | 160 | 0 / 0 | 8.41 ± 0.43 |
| Always | 80/80 | 160 | 80 / 80 | 8.19 ± 0.22 |

The primary-build control captures establish normal handshake behavior. The archived team campaign records the under-load comparisons in `docs/external_e7_benchmark.md`. A search of the 16 reachable repository revisions found captures under LAB_E2 and LAB_NAGLE. The archived E7 records contain kernel deltas, socket snapshots and application records.

Recalculate the per-trial handshake counts with `python -m analysis.analyze_e7_handshakes results/linux-e7-control e7-analysis.json`. Each trial includes the capture, its acquisition log, the student records and the raw before/after kernel counters. The analysis records each capture’s SHA-256 hash.
