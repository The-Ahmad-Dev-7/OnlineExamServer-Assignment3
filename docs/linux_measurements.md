### Linux transport measurements

The project also ran on Alpine Linux 6.12.122 under QEMU software emulation with two virtual CPUs, 1,200 MiB guest RAM, a memory-backed database and no external network adapter. Three network namespaces shared the V3 exam server. HTB and netem shaped both directions to the assignment's suggested rates, delays, jitter and loss. Each trial used five campus, three hostel and two mobile clients. Five workload seeds crossed two TCP_NODELAY settings with default buffers or requested 64 KiB buffers at both ends. Kernel random loss was not seeded. Each student logged in, fetched a 64 KiB paper, saved, sent a heartbeat and submitted.

200/200 student transactions completed across the 20 trials. Database checks found every completed student's answer and submission. Four PCAPs contain 11,151 TCP packet observations. The table uses TCP_NODELAY on with default buffers and gives the mean of the five per-run cohort means with 95% Student-t half-widths. Jain's index uses paper goodput within each cohort.

| Path | Paper transfer ms | SAVE ms | Jain paper goodput |
|---|---:|---:|---:|
| Lab | 321.18 ± 91.16 | 295.83 ± 120.67 | 0.853 |
| Hostel | 392.54 ± 165.52 | 139.22 ± 34.52 | 0.947 |
| Mobile | 804.16 ± 243.92 | 161.35 ± 18.19 | 0.968 |

With tcp_fin_timeout at 10 s, the mean last-seen/first-absent TIME_WAIT observations were 63.3/64.3 s. At 60 s the observations were 60.8/61.8 s. Each setting used five closes by each endpoint. With a 20-port ephemeral range, 20–20 of 24 consecutive client-close connections succeeded across five fresh namespaces.

The 60 s application idle deadline returned after 60.7 s on average. With Linux keepalive set to 60/10/5 and no application deadline, the kernel reported timeout after 113.8 s. Each condition used five established streams during the same emulated path outage.

In the 2 × 2 backlog/somaxconn check, each configuration used five runs of 32 ordinary connections. Linux limited the effective backlog to the lower of the two settings and recorded 0 listen overflows. The isolated setup-delay probe yielded 0.25 s → 1.08 s, 1.40 s → 2.06 s, 3.40 s → 4.12 s for interruption duration and mean connect time. The supplement records kernel counters, socket states, buffer comparisons and resource limits.

### Cookie-policy baseline

With ordinary loopback exam traffic, 80/80 submissions succeeded in Linux fallback-cookie mode and 80/80 in always-cookie mode. Kernel counter deltas showed 0/0 cookies sent and validated in fallback mode and 80/80 in always-cookie mode. Each mode used five seeds. The SYN-flood and sustained slow-client comparisons remain open. With one idle pre-login connection present, 80/80 legitimate submissions completed. The server closed the idle connection in each of five trials, with mean observed EOF at 10.03 s. The mean of the five post-connect login timings was 40.0 ms in the fallback baseline and 43.0 ms with one idle client.

### Full tuning comparison

| NODELAY | Requested buffer | Path | Paper ms | SAVE ms |
|---:|---:|---|---:|---:|
| 0 | 0 | lab | 398.89 ± 232.86 | 283.25 ± 109.53 |
| 0 | 0 | hostel | 362.74 ± 103.78 | 168.48 ± 64.45 |
| 0 | 0 | mobile | 834.91 ± 94.32 | 286.34 ± 251.45 |
| 0 | 65536 | lab | 350.11 ± 94.62 | 269.97 ± 105.58 |
| 0 | 65536 | hostel | 369.46 ± 109.28 | 196.24 ± 112.09 |
| 0 | 65536 | mobile | 838.08 ± 314.94 | 223.96 ± 162.49 |
| 1 | 0 | lab | 321.18 ± 91.16 | 295.83 ± 120.67 |
| 1 | 0 | hostel | 392.54 ± 165.52 | 139.22 ± 34.52 |
| 1 | 0 | mobile | 804.16 ± 243.92 | 161.35 ± 18.19 |
| 1 | 65536 | lab | 337.35 ± 57.67 | 268.62 ± 60.10 |
| 1 | 65536 | hostel | 295.46 ± 85.16 | 163.32 ± 139.23 |
| 1 | 65536 | mobile | 916.92 ± 144.20 | 273.13 ± 117.14 |

### Kernel observations

| Configuration | Observed TCP packets | Retransmitted segments | TCP timeouts | Sampled cwnd range (segments) |
|---|---:|---:|---:|---:|
| nd0-buf0 | 2850 | 50 | 0 | (5, 57) |
| nd0-buf65536 | 2794 | 36 | 1 | (1, 57) |
| nd1-buf0 | 2743 | 48 | 1 | (1, 57) |
| nd1-buf65536 | 2764 | 51 | 0 | (1, 57) |

The summary JSON records raw advertised-window ranges from client TCP headers and the per-socket effective receive buffers are in requests.json. TCP header windows use the negotiated scale factor. Raw ranges alone do not measure receive-window bytes or establish a throughput bottleneck.
There were 1 repeated client SYN intervals visible at the server capture point. A lost initial SYN may never reach that point. The setup-retry trial used a controlled path outage and captures the actual kernel retry schedule. The shaped traffic, the port-range trials and the healthy-cookie baseline are distinct experiments. Primary V3 namespaces shared the guest kernel. Guest CPU scheduling, buffering, the memory-backed disk and concurrent dead-peer probes limit comparisons to the separate Windows scale study. Small cohorts also limit fairness and tail estimates.

### Reproduction and raw files

Use the supplied guest scripts inside a fresh disposable offline guest. From the project root, copy the scripts in `labnet/offline_guest` into the guest project alongside `server/`. The captured runs used that directory as `/app` and wrote raw files to `/evidence`. The main entry point is `sh /app/run_linux.sh`. Use a fresh guest for each kernel-argument variant, `exam_extra=1` for supplemental probes and `exam_peer=1` for the standalone peer timer. The guest uses `iproute2`, `tc`, `tcpdump`, Python with SQLite, Linux network namespaces, veth, HTB and netem. It starts with loopback only and has no default route off the guest. The guest invocations used QEMU TCG, no disk and `-nic none`. The scripts and package manifest document the environment.

Raw PCAPs, per-student timing, per-trial ss samples, before/after nstat, qdisc statistics, SQLite databases and verification files are under `results/linux-measurements/paths/`. The supplemental kernel trials are in `results/linux-measurements/supplement/`. Feed the paths directory to `python -m analysis.linux_analysis <paths-directory>` to recreate the per-seed statistics. The workload's five random seeds control arrival jitter only. The five timing streams for each dead-peer condition share one outage. The combined paths run exited with status 1 when its concurrent peer timing probe failed. All 20 shaped-path trials had already completed and passed database verification. The separate peer-timers directory records the follow-up.

The attributed [external E7 benchmark](external_e7_benchmark.md) analyzes 35 existing trials, including both missing network comparisons. Instructor acceptance as a substitute for this implementation's supervised under-load experiments is unconfirmed.
