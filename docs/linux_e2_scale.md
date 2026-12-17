# E2 — Primary Linux scale measurements

The primary V3 build returned 40,000 LOGIN ACKs from 40,000 scheduled attempts across 20 Linux trials. Five seeds crossed both windows with both queue settings. The guest recorded 0 listen overflows and 0 SYN retransmissions.

The server and client shared an offline, hardware-accelerated Alpine Linux VM with two virtual CPUs and 1,200 MiB RAM. Each seed scheduled 2,000 ordinary, unique students uniformly on loopback. The application backlog and kernel cap changed together. The seed set was 61801–61805 for each condition. The table shows means and two-sided 95% Student-t interval half-widths over five runs. Setup and LOGIN percentiles are within-run values.

| Backlog and kernel cap | Arrival window (s) | Last actual start (s) | LOGIN ACKs per run | TCP setup p95 (ms) | LOGIN p95 (ms) | Listen drops |
|---:|---:|---:|---:|---:|---:|---:|
| 128 | 10 | 10.00 ± 0.01 | 2000.00 ± 0.00 | 19.83 ± 38.75 | 91.35 ± 142.82 | 0.00 ± 0.00 |
| 128 | 60 | 59.98 ± 0.03 | 2000.00 ± 0.00 | 2.71 ± 0.76 | 16.69 ± 4.08 | 0.00 ± 0.00 |
| 4096 | 10 | 10.00 ± 0.01 | 2000.00 ± 0.00 | 6.29 ± 4.94 | 56.48 ± 85.56 | 0.00 ± 0.00 |
| 4096 | 60 | 59.98 ± 0.03 | 2000.00 ± 0.00 | 3.19 ± 1.81 | 21.31 ± 14.00 | 0.00 ± 0.00 |

All 20 trials include raw per-student timings and outcomes, a listener snapshot, before/after nstat output, a seed and a server log. The archive includes the host record, SHA-256 values for the packaged server modules, and the limits profile. Recalculate the table with `python -m analysis.analyze_linux_e2 results/linux-e2-scale e2-analysis.json`. The earlier software-emulated observations remain in `results/linux-e2-progress/`. The two guest environments have different CPU execution modes.
