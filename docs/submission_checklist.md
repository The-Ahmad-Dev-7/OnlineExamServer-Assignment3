# Assignment 3 submission checklist and exact-criteria audit

**Final Linux evidence.** The primary V3 build returned 40,000 LOGIN ACKs from 40,000 scheduled attempts across 20 Linux trials. Five seeds crossed both windows with both queue settings. The guest recorded 0 listen overflows and 0 SYN retransmissions. On the primary build, 15 seeded ordinary-traffic trials yielded 240 submissions from 240 students and 480 captured SYN or SYN-ACK packets across three cookie policies. See `docs/linux_e2_scale.md` and `docs/e7_control_captures.md`.


## Final evidence inventory

The E2 supplement includes 45 archived 2,000-client runs. The E7 supplement includes 35 archived trials. The matching team server source is in `benchmark-build/`. See [E2](companion_e2_evidence.md), [E7](external_e7_benchmark.md) and the report for the final results by build. Earlier status entries below are dated working records.

## Historical audit


The [technical timer follow-up](timer_validation_followup.md) records the latest tests, timer diagnosis and independent repetitions. The earlier Windows campaign remains separate, with all failed and passing records preserved.

**Status:** exact assignment criteria have been read from all 11 pages of `docs/Statement (1).pdf` and mapped in `docs/final_audit.md`. This is a group-review checklist, not a score or a claim of complete rubric compliance. E7 and other attack-style work remain instructor-supervised and isolated-lab only.

## 15 December Windows scale update

The [Windows scale validation](windows_scale_validation.md) records the separate E1–E3 workload attempts, successes, failures, timer observations and TCP snapshots. The later [final local verification](final_local_verification.md) has five passing repetitions in every E1–E3 cell. Shaped-path measurements, supervised E7 and group-only items remain before full rubric compliance.

## Deliverables D1-D6

| ID | Handout deliverable | Current evidence | Before submission |
|---|---|---|---|
| D1 | Proposal, 2-3 pages: problem analysis, stakeholder matrix, requirements, architecture sketch, test plan, risk list, work split | `docs/proposal.md` contains the six-row stakeholder matrix, system architecture sketch, and required proposal sections; PDF export checked within range | Names, roll numbers and date are entered. Each member must enter actual tasks, evidence reviewed and signature; check Word rendering. |
| D2 | Code repository: servers, load generator, lab scripts, tests, README and member contribution commit history | Source, tests, lab procedures and README are packaged | Workspace has no Git history; provide genuine project repository/history if available. |
| D3 | Experiment data: raw logs, counters, pcaps, processing scripts | Raw run logs, application counters and analysis scripts are present | Linux `ss`/`nstat` evidence and packet captures are absent; add only if collected in the supervised lab. |
| D4 | Report, 12-15 pages, following the handout's 11-part structure | `docs/report.md` and 14-page PDF; DOCX may repaginate | Names, roll numbers and date are entered. Add instructor; verify the recorded host applies to cited runs; review actual sources and Word rendering. |
| D5 | Ten-minute demo including failure/recovery and individual questions | `docs/demo_guide.md` is a plan | Perform the live demo and individual viva; this has not been observed. |
| D6 | Individual contribution statement and ethics undertaking, signed by all, with D4 | Named template at `docs/contribution_and_ethics.md` | Every member enters actual work, evidence reviewed, approximate contribution if required, signature and date; complete and sign the lab-safety undertaking. |

## Technical requirements and evidence

| Area | Current status | Remaining requirement |
|---|---|---|
| F1-F5 protocol, framing, sessions, idempotency and durable ACKs | Implemented with tests; E5 reports pass DB/workload checks with zero reported losses/duplicates in five 120-client runs | Group review; no 2,000-client correctness claim. |
| F6 concurrency models | V1 and V3 implemented; corrected E1 has five smoke repetitions per cell at 30-120 clients and five passing Windows localhost repetitions per cell at 100-2,000 clients | Investigate variable latency and failed validations; real-path validation remains open. |
| F7-F9 timeouts, overload and observability | Application controls and metrics are present; local tests pass | Windows TCP snapshots are available. Controlled dead-peer, E7 and kernel queue measurements remain pending. |
| F10 load model | Configurable arrivals/saves/heartbeats/disconnects/deadline behavior and source-IP binding exist | Windows scale runs share one loopback path. Multiple source hosts and emulated paths remain unverified. |
| E1-E8 | E1-E4/E6/E8 have n=5+ per local configuration; E5 n=5; E7 not run | E1-E3 also have five passing Windows localhost repetitions per cell. E7 and required transport captures remain incomplete; E7 stays supervised. |
| Ordinary local top-ups | Completed under `results/completion-20261214-155952/`; aggregate and provenance are in `results/completion-20261214-155952/combined-final/` | 83 passing seed-distinct top-up trials; one incomplete E8 trial is retained and excluded. E1-E6/E8 now meet at least n=5 per configuration; no E5 rerun. |
| Section 3.4 transport investigations / C5 | Local latency and connection churn are partly measured | Backlog/SYN counters, SYN-loss retry trace, endpoint TIME_WAIT/port evidence, keep-alive comparison, packet traces, receive-window/slow-client measurements, and congestion metrics are absent. See exact item matrix in `docs/final_audit.md`. |
| Section 4.3 metrics and Section 4.4 model | Application latency, errors, fairness, resources and conditional model are documented | No matched queue/SYN-loss/TIME_WAIT/dead-peer measurements; Windows TCP snapshots are host-wide. |
| Safety and ethics | E7 plan and limits exist; no attack-style run occurred | Only perform required E7 work under instructor supervision in an isolated lab; signatures remain incomplete. |
| Exact rubric | Full F/E/D/C wording, marks and PLOs mapped in `docs/final_audit.md` from `docs/Statement (1).pdf` | C5 calls the list "Section 5.4" while the handout places its eight items in Section 3.4; confirm the instructor's intended cross-reference if needed. |

## Group completion

- [x] Read all pages of the assignment statement and map exact F1-F10, E1-E8, D1-D6 and C1-C10 IDs.
- [x] Export proposal/report PDFs at 3 and 14 pages, within their required ranges; recheck final DOCX pagination.
- [ ] Group-confirm `docs/test_environment.md` matches the machine used for the archived experiments; add any missing Windows update/kernel settings.
- [ ] Review `docs/instructor_lab_requirements.md` with the instructor; no E7 or attack-style tests have been run.
- [x] Derive E3 submission-spike timing from corrected raw logs: the earlier eight-run range was 4.743-4.821 s; three newer repetitions per configuration average 4.710-4.739 s. Both are 120-client local evidence, not a 2,000-client claim.
- [x] Regenerate report figures from the combined passing local smoke trials; the group must still verify course-specific references and review final word-processor rendering.
- [ ] Establish genuine group authorship for core server logic as required by the handout; the AI declaration records assistance in server files and this requirement is not claimed complete.
- [ ] Complete work allocation, genuine contributions, percentages if required, ethics undertaking and signatures. The four names and roll numbers have been entered from the user's message.
- [ ] Supply actual Git history if available; do not infer contribution balance from the file tree.
- [ ] Conduct the live failure/recovery demo and individual viva.
- [ ] Complete transport captures and instructor-supervised E7. The Windows localhost E1-E3 cells have five passing repetitions each; see the separate inventory and retained failed trials.
- [ ] Reopen the refreshed package and review DOCX pagination in the group's word processor.

## Fields the group must complete manually

- **Proposal D1:** names, roll numbers and date are entered; each member must state actual tasks, evidence reviewed and sign their row.
- **Report D4:** names, roll numbers and date are entered; add the instructor and verify experimental host/runtime details. Add the actual sources and access dates used by the group; do not cite sources no member consulted.
- **Contribution statement D6:** names, roll numbers and date are entered; each member must supply actual work, supporting evidence, approximate contribution if required, signature and date.
- **Ethics undertaking D6/C7:** for every member, read the lab instructions, confirm "I read the lab safety instructions," and sign/date. Complete this before supervised security work.
- **Environment review:** confirm the captured CPU/memory/OS/runtime profile applies to each cited run; supply any required Windows update/kernel revision and system settings from genuine records.
- **Repository/teamwork and authorship:** provide genuine Git history if available. The handout requires group-written core server logic; this package discloses AI-assisted changes to server files, so the group must establish genuine authorship and resolve the requirement with the instructor before claiming it is met. Do not reconstruct history or contributions from timestamps.

## Audit conclusion

The package includes the verified prototype, archived smoke evidence and the Windows scale trials. The full experimental and transport requirements remain partially complete. The exact criterion audit distinguishes completed code/document evidence from missing measurements and group-only completion items. No signatures, contribution history, packet captures, supervised E7 results or live viva are represented as complete.

## Final local verification

Use [the current repetition inventory](final_local_verification.md) for the exact E1–E3 counts. The E4 and E8 local repeated cells and the five E5 recovery trials are preserved. Complete the Linux-specific comparisons, instructor-supervised E7, genuine group attribution and signatures, and the demo/viva before claiming the complete rubric.


### Revision evidence

The revised report incorporates the five-seed E1–E3 campaign, measured Windows TIME_WAIT expiry, E3 client occupancy and a legitimate shared-source policy comparison. The E5 rehearsal passed. See [revision evidence](revision_evidence.md) for logs and reproduction.

The later Linux captures, port-range observations, path timing, keepalive and healthy-cookie baseline are in [the Linux supplement](linux_measurements.md). Live attack comparison remains open.

## E7 evidence update

The attributed [external E7 benchmark](external_e7_benchmark.md) analyzes 35 existing trials, including both missing network comparisons. Instructor acceptance as a substitute for this implementation's supervised under-load experiments is unconfirmed.
