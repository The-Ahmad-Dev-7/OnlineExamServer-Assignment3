# E2 at 2,000 logins per run

These team measurements use the server revision in `benchmark-build/`. Its manifest identifies the tested source. Each configuration has five recorded repetitions. The tables show the mean and two-sided 95% Student-t interval half-width across repetitions. Login p95 refers to a within-run percentile. Each of the 45 runs completed 2,000 logins.

## Linux queue measurements

| Kernel cap | Backlog | Arrivals | Login p95 (ms) | Listen overflows | Listen drops | Client SYN retransmissions |
|---:|---:|---|---:|---:|---:|---:|
| 128 | 128 | Simultaneous | 7,411.2 ± 5,598.9 | 6,588.8 ± 804.2 | 6,588.8 ± 804.2 | 2,248.6 ± 420.8 |
| 128 | 128 | Uniform, 10 s | 568.9 ± 171.4 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| 4096 | 128 | Simultaneous | 7,739.8 ± 5,459.9 | 6,507.2 ± 488.1 | 6,507.2 ± 488.1 | 2,049.4 ± 345.5 |
| 4096 | 128 | Uniform, 10 s | 640.9 ± 292.1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| 4096 | 4096 | Simultaneous | 5,676.8 ± 3,538.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| 4096 | 4096 | Uniform, 10 s | 588.2 ± 247.2 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |

With backlog 128, a simultaneous burst overflowed the listener under both kernel caps. Raising the kernel cap alone left the application backlog at 128. When both limits reached 4,096, the recorded overflow count fell to zero. All three 10-second configurations recorded zero listen overflows. Counters count kernel events, including retries by a student. They do not count unique students.

## Windows 60-second arrival window

| Requested backlog | Login p95 (ms) | Failed TCP attempts |
|---:|---:|---:|
| 16 | 33.1 ± 0.5 | 0.0 ± 0.0 |
| 128 | 33.7 ± 1.2 | 0.0 ± 0.0 |
| 1024 | 34.2 ± 1.0 | 0.0 ± 0.0 |

## Evidence and analysis

The package contains 111 verified archive files, including 30 Linux socket snapshots, 30 captures with 142,237 packet records, 45 load-generator summaries and both per-run tables. Counter deltas are those recorded in the Linux runs table. The Windows and Linux timing comparisons use their respective hosts. The source records five repetitions per configuration. For the Linux campaign, the pinned runner assigns the repetition number as the load-generator seed (1–5). The complete fresh primary-build Linux series is in `docs/linux_e2_scale.md`.

From the project root, run `python -m analysis.analyze_companion_e2 results/companion-e2 e2-analysis.json` to verify the archived blobs and recalculate the tables. The 2,000-client Windows series for the primary implementation is documented in `docs/final_local_verification.md`.
