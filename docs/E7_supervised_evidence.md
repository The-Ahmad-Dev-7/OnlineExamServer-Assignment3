# Instructor-supervised E7 evidence procedure

E7 requires an instructor-controlled isolated laboratory. This procedure covers approval, ordinary exam traffic, measurements, and reporting. The instructor supplies and operates the laboratory exercise.

1. Record the instructor, date, isolated topology, host addresses, network test window, approved traffic limits, stop conditions, and capture retention policy. All members complete the signed ethics undertaking. Have the instructor verify the lab has no route to external networks.
2. Record the server version and configuration hash, Windows or Linux build, application admission limits, effective kernel defense settings, authorized capture interfaces, trial ID, seed, and clock alignment. Use synthetic student identities and fresh output directories.
3. Run the same ordinary legitimate LOGIN/SAVE/SUBMIT workload for the baseline and each condition. For each trial preserve the configuration, request logs, application counters, resource samples, workload report, and database verifier report. Use separate legitimate cohorts with a shared source and with distinct sources. Keep cohort sizes and arrival schedules fixed.
4. During instructor-controlled exercise windows, capture the approved server-side counters, connection setup and backlog observations, legitimate-client outcomes, and any permitted traces. Record exact start and stop timestamps and the instructor's condition identifier. Record whether each defense setting applied and use only the authorized network boundary.
5. At the stop condition or end of each window, confirm with the instructor that the exercise has ended. Save logs, check legitimate-client recovery and database integrity, and record any aborted or incomplete trial. Apply the instructor's cleanup and retention instructions.
6. Repeat approved conditions with five independent workload seeds when the lab schedule permits. Report each trial's legitimate LOGIN and SUBMIT completion, setup and SAVE percentiles, connection failures, application rejection counts, CPU and memory, and shared-source effects. Compare baseline and defense conditions with per-trial outcomes and confidence intervals where available.

For the ordinary exam baseline, start from an archived E2 or E3 configuration and make a copy for the lab. Record the instructor-approved host and port, fit only the legitimate workload settings to the authorized test window, and choose a fresh result directory and a seed absent from that condition's register. From the project root run `python -m experiments.runner --config <baseline-config.json>`. Archive both verifier reports and the corresponding manifest. If the instructor runs the baseline on a distributed topology, record each group's own seed, request log and clock reference before comparing across groups.

| Required record | Entry |
|---|---|
| Instructor, authorized boundary and exercise identifier | To be completed in the lab |
| Baseline and comparison trial manifests, seed and capture identifiers | To be completed in the lab |
| Legitimate-client outcomes, lost or duplicated ACK evidence | To be computed from genuine logs |
| Defense and shared-source/NAT effects, stop and recovery notes | To be verified by the instructor and group |
| Member ethics sign-off and instructor review | To be completed by actual participants |

Status: pending instructor-supervised laboratory work. Earlier application defensive tests and approved localhost runs are retained separately.
