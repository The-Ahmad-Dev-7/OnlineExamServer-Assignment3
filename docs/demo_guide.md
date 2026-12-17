# Ten-minute demonstration guide

**Audience:** instructor and group reviewers  
**Purpose:** demonstrate the tested local implementation, show a live crash/recovery run, and state its limits. This guide does not include E7 or attack-style traffic.

## Before the ten-minute slot

- Use the project's existing Python environment from the repository root. The E5 smoke profile uses port 5070; confirm that port is free.
- Keep the package PDF, `docs/diagrams.md`, `docs/final_audit.md`, and `docs/experimental_evidence.md` open.
- Keep `docs/timer_validation_followup.md` available to explain why a delayed ACK affects countdown estimation and why a successful database check can coexist with a workload failure.
- The live E5 smoke demo uses 120 local clients, starts the exam for 70 seconds, terminates the V3 server at 20 seconds, waits 3 seconds, then restarts it against the same fresh database. It makes a new `results/demo-e5-*` directory and does not overwrite the preserved five-repetition E5 results.

## Demonstration sequence

| Time | Action | What to explain |
|---|---|---|
| 0:00-1:00 | State the workload and scope | Explain login bursts, saves, reconnection and submission. Use the Windows scale table to show what passed at 2,000 local connections and why shaped-path performance remains open. |
| 1:00-2:00 | Open `docs/diagrams.md` and the stakeholder matrix in `docs/proposal.md` | Trace client -> TCP framing -> V1/V3 -> session/admission -> SQLite writer -> metrics. Explain durability/latency and NAT/limit conflicts. |
| 2:00-3:00 | Walk through the protocol sequence | Explain the length prefix, LOGIN, SAVE sequence/question ID, ACK-after-commit, RESUME, and SUBMIT. TCP carries a byte stream, not message boundaries. |
| 3:00-5:00 | Run one fresh E5 crash/recovery smoke trial | Use the PowerShell commands below. The runner kills the V3 server at 20 seconds and restarts it after 3 seconds. Point to the successful RESUME and validation output. This single demo repetition is separate from the five preserved E5 repetitions. |
| 5:00-6:00 | Inspect this demo run's reports | Open its `workload.json`, `verify.json`, and `server2/summary.json`. Explain that workload completion and database/ACK consistency are independent checks. State the observed outcome; do not assume PASS if the run reports a failure. |
| 6:00-7:00 | Show the preserved five-run E5 table/figure | Report mean, 95% interval and n together. The five runs report zero lost acknowledged answers and duplicates, but high SAVE tail latency and connection failures remain limitations. |
| 7:00-8:00 | Explain the capacity model | Compare observed SAVE latency and occupancy with the queue model. Show why the local setup and endpoint snapshots leave queue residence time, SYN loss and TIME_WAIT duration unverified. |
| 8:00-9:00 | Show the test summary | Show the revision verification log or run `python -m unittest discover -s tests -t . -v` if time permits. Do not start E7 or a full experiment suite. |
| 9:00-10:00 | Open `docs/final_audit.md` and take individual questions | Identify the missing assignment-scale repetitions, Linux transport captures, supervised E7, group work/signatures, Git contribution history and hardware/runtime details. Each member answers only for work they actually completed. |

## Live E5 demo commands

Run these in PowerShell from the repository root. The runner requires a fresh output path and preserves all existing results.

```powershell
$DemoRoot = Join-Path 'results' ("demo-e5-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
Write-Host "E5 demo output: $DemoRoot"
python -m experiments.experiments E5 --profile smoke --reps 1 --out $DemoRoot
if ($LASTEXITCODE -ne 0) { throw "E5 demo failed; retain and review the partial output at $DemoRoot" }

$Trial = Join-Path $DemoRoot 'crash_recover\rep0'
Get-Content (Join-Path $Trial 'workload.json')
Get-Content (Join-Path $Trial 'verify.json')
Get-Content (Join-Path $Trial 'server2\summary.json')
```

If the live trial fails or runs past its timebox, preserve the new output and state the failure. Use the already-preserved successful five-run E5 reports to explain the validated result set; keep the one-run demo separate from those statistics. Do not replace or rerun `results/final-20261213-213704/E5`.

## Read-only commands for the preserved V1 shutdown confirmation

```powershell
$Run = 'results/v1-shutdown-confirm-20261213-220828'
Get-Content (Join-Path $Run 'workload.json')
Get-Content (Join-Path $Run 'verify.json')
Get-Content (Join-Path $Run 'server/summary.json')
```

## Presenter reminders

- Keep `docs/experimental_evidence.md` and the matching raw result folder open when discussing figures.
- Label earlier one-repetition measurements "preliminary"; do not mix them with the corrected E1, local smoke, or five-run E5 data.
- Do not claim packet captures, Linux path shaping, E7 results, target-scale capacity, or contribution history that is not present.
- Group members must complete and sign their own contribution and ethics fields. The viva and signed undertaking are not completed by this guide.

## Conceptual viva questions

1. **Why use a length prefix?** TCP delivers ordered bytes. The receiver reads a fixed-size header, checks the advertised size, and reads exactly that many bytes before decoding the JSON payload.
2. **What if the SAVE committed but the ACK was lost?** The client resumes with its session token, learns which saves the server holds, and retries pending operations with their original sequence numbers. The storage uniqueness and idempotency checks prevent duplicate rows.
3. **What makes a successful ACK durable?** The server waits for SQLite to acknowledge the commit in WAL mode. Group commit can amortize commit work across requests and adds batching delay. E5 tests process crash and restart. Power loss was outside that experiment.
4. **What do V1 and V3 share?** They use the same framing, session behavior and storage implementation. V1 dedicates a thread to a connection. V3 uses asyncio to multiplex connections. Both ultimately depend on the same serialized SQLite write path.
5. **Why distinguish TCP setup and LOGIN latency?** Setup measures connection establishment. LOGIN requires an application request and response after the connection exists. Application latency and setup latency therefore answer separate questions.
6. **What does Jain's fairness index measure here?** It measures equality of successful SAVE ACK counts across configured students, including students with zero ACKs. Similar counts can coexist with very different response times.
7. **Why does faster connection churn affect TIME_WAIT?** The endpoint retaining TIME_WAIT state accumulates approximately the connection close rate times retention duration under steady conditions. Active closer, endpoint scope, and the observation window matter.
8. **Can a successful 2,000-client run establish the deployment limit?** It supports the specific workload on the tested environment. Compare peak concurrent connections, completion, latency tails, repeated results, and network conditions before generalizing.
9. **How do you compare the analytical model with the experiment?** Use the same request class and observation window for arrival rate, latency and occupancy. A configured burst is nonstationary, and measured end-to-end round-trip latency includes network and waiting time as well as service.
10. **How do you explain E6 and E7?** E6 used different client labels on one unshaped host. E7 has defensive configuration and unit evidence and still requires instructor-supervised laboratory evaluation.

## Final verification addendum

Use [the final local verification](final_local_verification.md) to distinguish matched repetitions, diagnostic failures, Windows application-idle measurements, and genuine lab work. The final package uses the shared-source profile for the targeted LOGIN scenarios. The original rate-limited trials remain in the evidence.


### Verified rehearsal

The revision rehearsal completed all 120 submissions with 122 successful reconnects and zero lost or duplicate answers or submissions. Use `results/revision-demo-e5/crash_recover/rep0/` as the preserved reference. This one run is separate from the five E5 study repetitions. The scheduled live presentation and viva remain group activities.
