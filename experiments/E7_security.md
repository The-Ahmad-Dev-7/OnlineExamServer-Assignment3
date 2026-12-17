# E7 security evaluation

Five in-process trials used matched schedules of 1,000 legitimate first LOGIN attempts over ten simulated seconds. Changing only the number of source identities shows the cost of applying the strict policy to a shared campus address.

| First-attempt admission | One shared source | 1,000 distinct sources |
|---|---:|---:|
| Default NAT-aware profile | 1,000/1,000 | 1,000/1,000 |
| Strict per-IP profile | 24/1,000 | 1,000/1,000 |

Every seed produced the counts shown. Under the strict profile, sharing one source reduced first-attempt admission by 97.6 percentage points. The default per-session policy allowed a burst of 20 requests and limited the next one. A second session still received service, and the first resumed after its 201 ms retry hint in simulated time.

In a separate in-memory stream test, the V3 connection handler enforced its configured 10 s pre-login timeout in 10.006 ± 0.006 s (mean and 95% Student-t half-width, five wall-clock observations). It recorded a timeout, closed its writer, released its connection slot and admitted a replacement in all five trials. These observations cover an idle pre-login stream and the application admission policy. The effect of network-level slow clients and the SYN-cookie comparison on legitimate exam traffic still require isolated lab measurements.

## Evidence and reproduction

The five raw trial files and combined evidence file are in `results/e7-defensive-20261217/`. They record the seed, first-attempt counts, session results, elapsed time and slot cleanup. The combined file also records Python, the OS and the SHA-256 hashes of both configuration files. The session bucket check is deterministic and uses the same inputs on each repetition.

Run `python -m analysis.e7_controls --out results/e7-new-run` from the project root using a fresh output directory. The script opens no network sockets. The V3 handler uses a real asynchronous reader and timer and a mock writer. Rate-limiter comparisons use the implementation from `server/limits.py` with a controlled clock. The checks do not measure TCP backlog behavior, client throughput under competing traffic or kernel defenses.

### Isolated Linux healthy-cookie comparison

With ordinary loopback exam traffic, 80/80 submissions succeeded in Linux fallback-cookie mode and 80/80 in always-cookie mode. Kernel counter deltas showed 0/0 cookies sent and validated in fallback mode and 80/80 in always-cookie mode. Each mode used five seeds. The team benchmark supplement documents the SYN-cookie and sustained slow-client comparisons. With one idle pre-login connection present, 80/80 legitimate submissions completed. The server closed the idle connection in each of five trials, with mean observed EOF at 10.03 s. The mean of the five post-connect login timings was 40.0 ms in the fallback baseline and 43.0 ms with one idle client.

## External under-load benchmark

The attributed [team E7 benchmark](../docs/external_e7_benchmark.md) analyzes 35 existing trials, including both missing network comparisons. Instructor acceptance as a substitute for this implementation's supervised under-load experiments is unconfirmed.
