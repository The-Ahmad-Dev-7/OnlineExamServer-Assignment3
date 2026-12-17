# Revision evidence

## Windows recovery rehearsal

The new E5 rehearsal used 120 synthetic students on localhost. The runner stopped V3 at 20 seconds and restarted it against the same database after three seconds. The workload logs record 120 logins, 120 submissions, 122 successful reconnects and zero timer inconsistencies. Database verification records 1,454 SAVE acknowledgements, 120 SUBMIT acknowledgements, and zero lost or duplicate answers or submissions. This single rehearsal is separate from the five-run E5 series.

See `results/revision-demo-e5/crash_recover/rep0/workload.json` and `verify.json`. Run `python -m experiments.experiments E5 --profile smoke --reps 1 --out results/my-demo` with a fresh output path to reproduce it.

## Windows endpoint TIME_WAIT

The local probe issued 40 ordinary LOGIN requests, with 20 active closes by each side. Each of five seeded groups tested both conditions. The probe checked the exact client/server port pair in the Windows TCP table every two seconds. TIME_WAIT appeared on the active-closing side of each of the 40 connections and cleared at about 120 seconds. A prior execution produced the same endpoint evidence in `results/revision-e4-endpoints/samples.csv` and encountered a host metadata error after sampling.

See `results/revision-e4-timewait-final/summary.json` and `samples.csv`. Use a fresh path with `python -m experiments.timewait_windows --out results/my-timewait-probe`. The port-range estimate uses the host's 16,384-port dynamic range and the observed interval. Linux timer behavior and a measured exhaustion point remain open.

## Deadline occupancy

`results/revision-analysis/submit-occupancy.json` records calculations from 20 archived E3 trial request logs. The analysis sweeps successful client SUBMIT intervals from first start to last response. Measured time-weighted client occupancy agrees with successful throughput multiplied by mean round-trip time in every trial. Group commit averaged 14.1 in-flight requests, and per-save commit averaged 242.3 across ten trials per policy. The interval includes client round-trip and retry time. Server-only queue occupancy needs a separate measurement.

Run `python -m analysis.submit_occupancy <path-to-requests.csv>` against any listed raw log to reproduce a row. The script accepts multiple paths.

## Legitimate shared-source login policy

`results/revision-analysis/nat-login-policy.json` records five comparisons of 1,000 legitimate first LOGIN attempts distributed over ten seconds. Each seed produces identical arrivals for the two profiles. The default NAT-aware policy admitted all 1,000 in each set. The strict profile admitted 24 and rate-limited 976 in each set. The comparison exercises the token bucket in process using simulated time. Connection caps, retries, NAT routing and defense effectiveness need separate measurements.

Run `python -m analysis.nat_login_policy` to reproduce these results. The live E7 evidence and group sign-offs require the instructor and participants.

See [Linux transport measurements](linux_measurements.md) for the later isolated-guest evidence and its scope.
