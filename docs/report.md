# D4 Technical Report on TCP Design and Testing for an Online Exam Server

**Course:** Computer Networks — Assignment 3

**Group members:** Muhammad Abdullah ([registration ID omitted]) · Saim Bashir ([registration ID omitted]) · Muhammad Ahmad ([registration ID omitted])  
**Revision date:** 17 December 2026  

> **Evidence scope.** The repeated Windows campaigns cover scale and durability. The isolated Linux campaigns add path shaping, packet captures, kernel counters, timeout and cookie-policy measurements. Sections 7 and 9 include the team benchmark revision supplied in the archive.

## Abstract

This project implements a TCP-based online examination service for a workload of up to approximately 2,000 concurrent students. It compares a thread-per-connection server (V1) with an asyncio server (V3), using a shared length-prefixed JSON protocol, resumable sessions, idempotent answer operations, SQLite WAL storage, overload controls, and request/resource instrumentation. A seeded load generator models login bursts, answer saves, heartbeats, disconnects, resume, and deadline submissions. The runner records each trial in a unique output directory and independently checks stored ACK evidence and configured workload completion.

Both server models completed five localhost runs at 2,000 clients with the shared-source admission profile. In the 2,000-client deadline comparison, group commit met the five-second submission-start and ten-second acknowledgement targets in all ten staged-login trials. Per-save commit exceeded the start window in all ten trials. Five preserved 120-client recovery runs and a separate demo rehearsal reported zero acknowledged-answer losses or duplicates. Windows endpoint measurements confirm which peer holds TIME_WAIT. E7 application-control measurements appear in section 9. The Linux path and healthy-cookie results appear in sections 7 and 9.

## 1. Introduction and scope

The engineering problem is not simply to accept many TCP sockets. A timed examination generates distinct phases: students arrive near the start, clients save answers periodically, mobile or transient links disconnect and reconnect, and many students submit near a common deadline. The service must preserve acknowledged work through these transitions while constraining resource use.

The project implements a prototype rather than a production service. Its central correctness rule is that a successful SAVE or SUBMIT acknowledgement follows the configured durable database commit. Its availability rule is that limits must not treat all users behind a shared NAT as a single authenticated client. Its measurement rule is that database correctness and completion of the configured workload are separate claims.

The 11-page assignment statement `docs/Statement (1).pdf` has been read. The exact F1–F10, E1–E8, D1–D6 and C1–C10 criteria, marks and PLOs are mapped in `docs/final_audit.md`. That map records evidence gaps; it does not assign instructor scores or claim full compliance. In particular, the handout’s C5 rubric says “§5.4” while its eight transport investigations are listed in §3.4; this report audits those eight listed items.

## 2. Stakeholder requirements and traceability

**Table 1. Stakeholder requirements, responses, and evidence limits.**

| Stakeholder | Requirement | Engineering response | Evidence and limitation |
|---|---|---|---|
| Students | Login promptly; keep answers through reconnects | Session token, authoritative exam clock, RESUME, idempotent requests | Service tests, E5 recovery logs and an emulated campus path in section 7 |
| Invigilators / exam cell | Correct deadline and final submission | Server clock included in ACKs; persisted exam clock; durable SUBMIT | Unit tests and workload report; assignment-scale deadline SLA not yet demonstrated |
| IT and security staff | Bound resource use and handle slow or abusive peers | Read/login/idle timeouts, global and per-session limits, explicit errors | Local control checks and the team E7 benchmark |
| Network administrators | Avoid excess connection churn and unfair resource use | Persistent mode by default, backoff, metrics, SAVE ACK fairness | E4 preliminary connection attempts; Linux endpoint and port-range measurements in section 7 |
| Management | A modest deployment with measurable limits | V1/V3 comparison and analytical reference model | Repeated smoke evidence and separate Windows E1 scale trials |
| Helpdesk | Explain failures using records | Structured event, request, connection, and validation logs | Present per run; retention and operational policy not evaluated |

### 2.1 Functional requirements represented in the repository

The following table maps the handout’s F1–F10 requirements to the implementation. The detailed audit records the exact wording, evidence and open actions.

**Table 2. Handout functional requirements and implementation.**

| ID | Repository interpretation | Main implementation area |
|---|---|---|
| F1 | Application protocol and message formats | server/protocol.py, server/session.py |
| F2 | TCP framing and message-size bounds | server/protocol.py |
| F3 | Session authentication and reconnect/resume | server/session.py |
| F4 | Idempotent SAVE and SUBMIT processing | server/session.py, server/store.py |
| F5 | Durable ACK behavior | server/store.py |
| F6 | Threaded and event-driven server comparison | server/server_threaded.py, server/server_async.py |
| F7 | Connection deadlines, idle timeouts, and dead-peer controls | server/common.py, server/limits.py |
| F8 | Admission control and overload shedding with NAT awareness | server/limits.py |
| F9 | Instrumentation and result processing | server/metrics.py, analysis/ |
| F10 | Multi-phase student load generation | loadgen/loadgen.py |

See the functional requirements matrix in docs/final_audit.md for requirement-specific verification.

### 2.2 Prioritized engineering conflicts

1. **Durability versus latency.** Per-save commit is easy to reason about but performs a durable write for each answer. Group commit amortizes commit work across a short batch and may increase queueing latency. Both are implemented as selectable policies; the measurements do not justify claiming group commit is always faster.
2. **Protection versus NAT availability.** Pre-login policy must avoid treating a classroom NAT as one student. Authenticated per-session limits provide a finer control point, while global limits protect the server.
3. **Concurrency versus operational simplicity.** V1 is easier to inspect but creates a thread per accepted connection. V3 can maintain many waiting coroutines with fewer application threads, but still uses the same serialized database writer.
4. **Buffering versus overload.** A larger backlog can defer rejection but cannot increase service rate. Increasing buffers or queues changes where delay accumulates; it does not by itself provide capacity.

## 3. Transport and application design

### 3.1 Transport behavior relevant to this workload

The TCP three-way handshake establishes a reliable byte stream, but it does not
establish that the examination service has processed a request or committed an
answer. A client can lose a connection after the server commits but before the
application ACK reaches the client. The session protocol handles that ambiguous
outcome with stable sequence information and RESUME. TCP retransmits segments
according to operating-system timers; example retry delays are not portable
constants and should not be painted onto a setup-time graph as if they were
measured on every host.

Before application acceptance, the operating system maintains handshake and
completed-connection queues. The listen backlog and system limits affect how
many connections wait for accept, but a queue is not a service-rate increase.
Section 7 compares the Windows login measurements with Linux listener counters at 2,000 clients. A count of overflow events measures queue pressure. Estimating mean time in each queue requires additional timing information.

TIME_WAIT is associated with the active closer. Persistent connections reduce
the connection creation and close rate; per-request mode makes connection
churn visible. The Windows measurements in the current run include host-wide
TCP counts, not a process-specific breakdown. Section 7 reports the Linux endpoint and timer observations. Similarly, keep-alive is a slow
transport-level backstop, while application heartbeats can detect an idle
failure sooner at the cost of extra traffic. The project model gives idealized
timer estimates; section 7 reports measured application and kernel notification times.

Nagle's algorithm and delayed acknowledgements can interact for small
request/response writes. TCP_NODELAY may avoid waiting for a small segment to
be combined, but the observed E3 single-run data do not show a simple latency
improvement. Receive and send buffers affect flow control and large paper
downloads, but changing a buffer is not itself evidence of higher path capacity.
These mechanisms motivate E3, E4, and E8; the repeated measurements appear in section 7 [1–4].

### 3.2 TCP framing

TCP transports an ordered byte stream, not application messages [1, 2]. The project places a four-byte big-endian length before each UTF-8 JSON body. The receiver buffers partial data and emits only complete frames. Request and response size bounds restrict memory consumption. These rules allow multiple frames in one receive and a single frame split across multiple receives.

TCP acknowledgements are not application-level durability evidence. The service’s protocol ACK indicates that the operation was accepted and, for SAVE/SUBMIT, that the store operation completed according to the configured policy. The verifier compares these records with the run’s database.

### 3.3 Message exchange

The application messages are LOGIN, GET_PAPER, SAVE, HEARTBEAT, SUBMIT, and RESUME. LOGIN returns a session token and remaining exam time. GET_PAPER returns the exam paper when enabled. SAVE carries a question identifier, sequence, and answer. HEARTBEAT returns the current remaining time. SUBMIT marks the session submitted. RESUME returns the server's saved question-to-sequence map.

![Application protocol sequence diagram](figures/diagram_protocol_sequence.png)

**Figure 1.** SAVE and SUBMIT acknowledgements follow storage completion. The
network-level TCP ACK alone is not the durability event. The server is
authoritative for the exam deadline; a client's wall clock is not used to
decide whether the exam remains open.

### 3.4 Sessions and retry safety

A session token identifies a student across connections. A reconnecting client sends RESUME and receives durable state for the server’s saved answers. Sequence information makes retries idempotent: repeating a stored operation does not create a second logical answer or submission. A lost reply may therefore lead to a retry without turning a successful prior commit into a duplicate row.

The protocol separates transport state from exam state. A TCP connection can close while the student's authenticated session and stored answers remain. After SUBMIT is committed, later SAVE operations are rejected.

![Session state diagram](figures/diagram_session_state.png)

**Figure 2.** Exam state can outlive a TCP connection. A submitted student
cannot save further answers; a valid reconnect can inspect the stored state.

### 3.5 Durability and storage

The store uses SQLite in WAL mode [8, 10] and a single writer thread. Request handlers submit work to the writer and wait for the corresponding result before sending a successful SAVE or SUBMIT ACK. The configured synchronization mode controls the durability policy; the normal measured configurations use a durable SQLite setting. The writer serializes state updates and maintains an in-memory view for sessions and resume responses.

Group commit can reduce repeated commit overhead by batching jobs. It can also add waiting time before an item is committed, especially near a burst or restart. The E5 five-repetition results show that correctness and tail latency must be reported together: all five reports pass correctness, but mean SAVE p99 is approximately 3.21 seconds with a broad interval during the crash/recovery workload.

### 3.6 Server concurrency models

V1 accepts a connection and starts a worker thread for it. This makes blocking reads and writes straightforward but adds thread and scheduling overhead. V3 uses an asyncio event loop and coroutine-based connection handlers [6, 7]. Both variants call the same session service and storage writer; therefore V3 does not eliminate storage serialization.

The project runs both models on one host. The combined corrected E1 campaign has five passing repetitions at each tested count: 30, 50, 60, and 120 configured clients. Latency intervals are broad, and the maximum count remains far below 2,000, so these smoke data do not establish a concurrency-model winner or assignment-scale capacity.

## 4. System architecture

The experiment runner owns the life cycle of one server and the configured load-generator groups. Each trial gets a fresh output path with a run manifest, server logs, load-generator logs, a run-specific exam file and database, a database verifier report, and a separate workload report. The server and load generator bind to localhost for ordinary local experiments.

The workload validator builds the set of expected student identifiers from actual load-generator arguments. It counts unique successful LOGIN and SUBMIT students, checks gave-up requests, timer inconsistencies, and recovery evidence, and treats E2 as login-only. The database verifier checks acknowledged writes against the database. A successful result must satisfy both checks; a database PASS alone does not establish that the configured workload finished.

![System architecture diagram](figures/diagram_architecture.png)

*Figure 3. System architecture and evidence flow for ordinary local runs and the separate supervised Linux lab.*

The standalone Mermaid sources, protocol sequence, and session-state diagram
are also available in docs/diagrams.md.

## 5. Experimental methodology

### 5.1 Workload definitions

The experiment definitions include the following factors:

**Table 3. Experiment plan and evidence scope.**

| Experiment | Factor under study | Important evidence |
|---|---|---|
| E1 | V1 thread-per-connection versus V3 asyncio at several client counts | Latency percentiles, resources, connect failures |
| E2 | Start burst, backlog size, and arrival window | Login and connection setup distributions; OS queue counters are needed for queue claims |
| E3 | Flush policy and TCP_NODELAY | SAVE tail latency, commit observations, deadline behavior |
| E4 | Persistent versus per-request connections and active closer | Connection attempts and endpoint-specific TIME_WAIT evidence |
| E5 | Disconnect/reconnect and server crash/recovery | Workload reports, ACK/database verification, recovery timing, tail latency |
| E6 | Labeled client groups and heterogeneous paths | Per-group latency and fairness; shaped Linux path results in section 7 |
| E7 | Security hardening experiments | Application controls, Linux ordinary traffic and external under-load comparisons |
| E8 | TCP_NODELAY and buffer configuration | Request latency and paper download observations |

The load generator has seed, arrival, save, heartbeat, disconnect, spike, and connection-mode options. Runs should record the actual client count derived from the trial configuration, not just a profile default. Each run must have a fresh output directory; existing evidence is never a destination for a new run.

### 5.2 Host and path scope

The archived Windows scale results and the smaller Linux path experiments use separate host and workload settings.

The host profile captured during this review is Windows 10 x64 build 19045, Intel Core i5-7300HQ at 2.50 GHz, four logical processors, and 17,059,426,304 bytes of OS-visible physical memory. The runtime is CPython 3.12.10 64-bit (MSC v.1943), SQLite 3.49.1, NumPy 2.5.5, and Matplotlib 3.11.2. CPU and memory were read from the Windows processor registry and `GlobalMemoryStatusEx` [11]; Python platform reporting is documented in the `platform` library [9], and library versions were read from the runtime. Archived run manifests lack per-run host metadata, so the group must confirm this profile applies to all cited runs. The exact Windows update revision was unavailable. Full collection details are in `docs/test_environment.md`.

The isolated Linux guest used network namespaces in QEMU. Section 7 reports the guest settings, measurements and limitations.

### 5.3 Repetition and uncertainty

The corrected aggregator reports two-sided 95% Student-t intervals over passing, seed-distinct trial values. The combined summary at `results/completion-20261214-155952/combined-final/` contains at least five passing repetitions per reported configuration: n=5 for E1-E6 and n=5 or n=6 for E8. The E8 difference follows an interrupted attempt: one run lacks complete workload and database reports and is excluded; it remains preserved with its partial logs. Some metrics are unavailable in older raw files, so their available n can be below the number of passing runs (for example, E1 LOGIN-to-final-SUBMIT has n=4 and E3 submission-spike timing has n=3). Missing metrics are not treated as zero. Earlier preliminary tables with one repetition and a displayed half-width of 0.0 remain invalid. All these repeated results are 120-client smoke evidence except E1, which tests 30, 50, 60, and 120 clients; none establishes assignment-scale performance.

## 6. Verification and Windows process lifecycle

Database correctness and workload success are reported separately. The database verifier checks ACK logs, stored answers and submissions, missing data, and duplicates. The workload validator checks whether the configured unique students completed the required login and submission operations, whether the load generator gave up, whether its timer observations disagreed, and whether recovery evidence is complete.

The previous Windows V1 runner failure had a specific cause. The runner sent CTRL_BREAK_EVENT to a child created in a new process group. On this execution environment the child did not handle the event: in both failed output directories the server log had only its listen line, the final server summary was absent, and metrics.csv continued growing for roughly the runner’s ten-second stop timeout. The runner then force-killed the still-running process, which surfaced as a nonzero shutdown status. A separate minimal child-process reproduction confirmed that CTRL_BREAK_EVENT was not delivered in this environment.

The fix uses an opt-in private stdin control pipe for runner-managed Windows servers. The runner sends STOP; the server sets a stop event, exits its accept loop, closes active client sockets, joins handler threads, drains and joins the SQLite writer, stops and joins the metrics sampler, and only then closes files. Metrics sampling uses an interruptible event wait so a long sample interval does not stall shutdown. The runner continues to validate the actual process exit code.

A four-client localhost V1 run confirms this path: the runner returned successfully; database and workload reports both PASS; all four students logged in and submitted; 20 SAVE ACKs were recorded; and the final server summary was present. A regression test now sends a validly framed `STOP` request over TCP, expects a normal protocol error, confirms the server remains alive, then confirms the runner-only stdin control can stop it with exit code zero. The stop channel is a private local child-process pipe and is not part of the exam protocol. These checks verify lifecycle behavior, not performance at scale.

## 7. Experimental results

### 7.1 Repeated Windows localhost scale experiments

The final E1–E3 campaign recorded 77 fresh trials. The workload validator passed 76 trials, the database validator passed all 77, and the logs recorded zero timer inconsistencies. Peak sampled active connections reached 2,000. E1 covers 100, 500, 1,000 and 2,000 clients on both models, with five passing, seed-distinct runs per cell. The V1 1,000-client cell retains a sixth completed attempt that failed workload validation with only 206 of 1,000 submissions. The oldest one-run scale observations and timer diagnostics are archived in [the scale supplement](../docs/windows_scale_validation.md) and [the timer follow-up](../docs/timer_validation_followup.md).

**Table 4. E1 at 2,000 clients with the shared-source profile. Values are means ± 95% confidence half-widths across five seeds.**

| Model | LOGIN p95 ms | SAVE p99 ms | Requests/s | Peak CPU % | Peak RSS MiB | Peak Windows handles |
|---|---:|---:|---:|---:|---:|---:|
| V1 | 44.32 ± 8.80 | 49.33 ± 10.05 | 286.51 ± 0.47 | 81.00 ± 25.93 | 154.14 ± 4.44 | 12,171.6 ± 2.4 |
| V3 | 39.48 ± 2.51 | 48.80 ± 6.15 | 286.39 ± 0.41 | 57.18 ± 5.06 | 181.56 ± 0.32 | 4,168.0 ± 0.0 |

The paired V3-minus-V1 difference was −8,003.6 ± 2.4 handles, +27.42 ± 4.68 MiB peak RSS and −0.54 ± 14.18 ms SAVE p99. CPU is a percentage of one logical processor. The latency difference is unresolved at this scale. The tested ramp reached the 2,000-client ceiling and leaves each model's saturation point open.

E2 completed all 2,000 logins in each of five comparable runs per configuration, crossing 10 s and 60 s arrivals with backlog 128 and 4,096. These Windows trials describe application admission and latency. On the team benchmark build [12], a simultaneous Linux burst averaged 6,589 listen overflows with both limits at 128 and zero with both at 4,096. Spreading arrivals over 10 s produced zero overflows at all three settings. The [E2 supplement](../docs/companion_e2_evidence.md) includes the 45-run comparison. The primary V3 build returned 40,000 LOGIN ACKs from 40,000 scheduled attempts across 20 Linux trials. Five seeds crossed both windows with both queue settings. The guest recorded 0 listen overflows and 0 SYN retransmissions. The [primary Linux E2 table](../docs/linux_e2_scale.md) reports timing distributions and intervals.

E3 completed and durably acknowledged all 2,000 submissions in each of 20 comparable staged-login trials. Group commit met the five-second start and ten-second ACK targets in 10/10 trials, and per-save commit met both targets in 0/10. With TCP_NODELAY enabled, SAVE p99 was 103.05 ± 112.33 ms for group commit and 878.12 ± 357.14 ms for per-save commit (five seeds each). Across both NODELAY settings, 287 per-save requests began after the server deadline and zero group-commit requests did. See [the final local verification](../docs/final_local_verification.md) for the exact workload, shared-source limits and trial inventory.

### 7.2 Post-correction E1 smoke campaign

The corrected E1 results combine `results/validated-20261213-223950/E1` with the seed-distinct top-ups in `results/completion-20261214-155952/E1`. V1 and V3 each have five passing repetitions at 30, 50, 60, and 120 configured students. All 40 workload reports and all 40 database reports pass. Each 120-student run completed every required login and submission; no lost acknowledgements or duplicates were reported.

At 120 students, both implementations show similar mean successful-request throughput. The confidence intervals for latency are broad, especially for SAVE p99, and do not identify a stable winner. The LOGIN-to-final-SUBMIT metric is available in four of five repetitions because the earlier corrected raw file did not emit that field.

**Table 5. Combined corrected E1 measurements at 120 configured students (mean +/- 95% Student-t half-width).**

| Metric | V1 | V3 |
|---|---:|---:|
| Unique successful logins / submissions | 120 / 120 in all five runs | 120 / 120 in all five runs |
| LOGIN p95 latency | 130.394 +/- 73.540 ms (n=5) | 39.150 +/- 6.681 ms (n=5) |
| SAVE p99 latency | 76.794 +/- 52.853 ms (n=5) | 159.350 +/- 261.991 ms (n=5) |
| Mean request latency | 23.174 +/- 2.294 ms (n=5) | 26.130 +/- 12.146 ms (n=5) |
| Successful-request throughput | 17.128 +/- 0.226 req/s (n=5) | 17.146 +/- 0.237 req/s (n=5) |
| LOGIN-to-final-SUBMIT interval | 58.490 +/- 1.202 s (n=4) | 58.917 +/- 0.582 s (n=4) |
| Connection failure rate | 0% in all five runs | 0% in all five runs |
| Jain fairness of SAVE ACK counts | 0.990 +/- 0.001 (n=5) | 0.990 +/- 0.001 (n=5) |

![Combined corrected E1 SAVE p99 by configured clients](figures/audit_e1_save_p99.png)

*Figure 4. E1 SAVE p99 means and 95% confidence bands across five runs per cell.*

### 7.3 Post-correction local smoke experiments

The combined E2, E3, E4, E6, and E8 summaries use 120-client Windows smoke trials. E2 is login-only by design; the other experiments require and report 120 unique successful logins and submissions in each included run. Every included workload and database report passes. There are five distinct-seed repetitions per E2, E3, E4, and E6 configuration; E8 has six for its first three configurations and five for its final configuration. All intervals below are two-sided 95% Student-t half-widths. E8 retains one interrupted trial without final workload/database reports; it is excluded from the aggregates.

**Table 6. Selected combined local smoke measurements (mean +/- 95% Student-t half-width).**

| Experiment / configuration | Selected result | Scope limit |
|---|---|---|
| E2, 10 s, backlog 128 | LOGIN p95 39.181 +/- 8.110 ms (n=5) | Login-only; no queue counters. |
| E2, 10 s, backlog 4096 | LOGIN p95 36.134 +/- 2.343 ms (n=5) | Same-host; no backlog effect claimed. |
| E2, 60 s, backlog 128 | LOGIN p95 32.702 +/- 6.205 ms (n=5) | Login-only; no queue counters. |
| E2, 60 s, backlog 4096 | LOGIN p95 43.280 +/- 22.909 ms (n=5) | Same-host; no backlog effect claimed. |
| E3, NODELAY on, per-save flush | SAVE p99 39.991 +/- 55.556 ms (n=5) | 120 students; interval overlaps alternatives. |
| E3, NODELAY on, group flush | SAVE p99 63.069 +/- 28.043 ms (n=5) | No supported flush-policy ranking. |
| E3, NODELAY off, per-save flush | SAVE p99 91.930 +/- 171.622 ms (n=5) | Very broad interval. |
| E3, NODELAY off, group flush | SAVE p99 58.286 +/- 12.965 ms (n=5) | No causal conclusion. |
| E4, persistent | 120 connects; SAVE p99 45.089 +/- 9.496 ms (n=5) | Windows TCP state remains host-wide. |
| E4, per-request, client closes | 3,589.600 +/- 28.897 connects; SAVE p99 229.749 +/- 350.351 ms (n=5) | About 29.9x persistent connects. |
| E4, per-request, server closes | 3,577.800 +/- 91.294 connects; SAVE p99 511.060 +/- 1,205.131 ms (n=5) | About 29.8x persistent connects; broad tail interval. |
| E6, three local groups | SAVE p99 71.602 +/- 40.733 ms (n=5) | Same-host, without Linux `tc`; not a path comparison. |
| E8, NODELAY off, default send buffer | GET_PAPER p95 7.130 +/- 3.691 ms (n=6) | Local paper transfer. |
| E8, NODELAY off, 65,536-byte send buffer | GET_PAPER p95 8.835 +/- 4.009 ms (n=6) | Server `SO_SNDBUF`; interval overlaps alternatives. |
| E8, NODELAY on, default send buffer | GET_PAPER p95 6.313 +/- 2.441 ms (n=6) | No tuning effect established. |
| E8, NODELAY on, 65,536-byte send buffer | GET_PAPER p95 7.289 +/- 4.510 ms (n=5) | No tuning effect established. |

The completion summary validates 128 included trials across the corrected E1, E2, E3, E4, E6, and E8 campaigns plus the unchanged E5 campaign; every included database and workload report passes. E2 successful-request throughput averaged about 12.110 req/s in the 10 s cases and 2.021 req/s in the 60 s cases, consistent with configured pacing rather than a capacity limit. E3 throughput was 42.565-42.687 req/s. The first-SUBMIT-to-final-response metric is present only in three newer repetitions per E3 configuration; their configuration means range from 4.710 to 4.739 s. The older E3 raw files do not contain that metric. This remains 120-client local evidence.

E4 connect attempts average about 30 times the persistent reference for per-request modes. Windows `peak_time_wait` is host-wide and cannot be compared directly with the analytical single-endpoint estimate. E6's group labels were simulated on one host without traffic shaping. E8 varies the accepted server socket's send buffer, not its receive buffer. These scenario rates and latency values do not validate Linux queue behavior, shaped links, or 2,000-client capacity.

![Combined E2 LOGIN p95 by backlog and arrival window](figures/audit_e2_login_p95.png)

*Figure 5. E2 LOGIN p95 means and 95% confidence bands (n=5 per cell).*

![Combined E3 SAVE p99 by NODELAY and flush configuration](figures/audit_e3_save_p99.png)

*Figure 6. E3 SAVE p99 means and 95% confidence bands (n=5 per cell).*

![Combined E4 connection attempts by connection mode](figures/audit_e4_connect_attempts.png)

*Figure 7. E4 connection attempts and 95% confidence bands.*

A separate Windows endpoint probe used five seeded batches with four regular LOGIN connections per closer per batch. All 20 client-close connections held TIME_WAIT on the client, and all 20 server-close connections held it on the server. State remained present around 118 s and had cleared around 120 s on average, at two-second sampling resolution. The probe uses 40 tagged loopback flows and does not test ephemeral-port exhaustion. See [revision evidence](../docs/revision_evidence.md).

![Combined local E6 SAVE p99](figures/audit_e6_local_save_p99.png)

*Figure 8. E6 local three-group SAVE p99 means and 95% confidence bands (n=5).*

![Combined E8 GET_PAPER p95 by TCP settings](figures/audit_e8_paper_p95.png)

*Figure 9. E8 paper-download means and 95% confidence bands (n=5 or 6); no causal tuning effect is established.*

### 7.4 Post-correction E5 repetitions

Five E5 repetitions are preserved under results/final-20261213-213704/E5. Every repetition had 120 configured students, 120 unique successful logins, 120 unique successful submissions, zero gave-up requests, zero timer inconsistencies, zero lost-on-resume answers, and no recovery errors. Every database verifier report and every workload report passed.

Across five runs, mean SAVE p99 was 3,207.707 ms with 95% Student-t half-width 497.528 ms. Mean connection failure rate was 10.785% with half-width 1.824 percentage points. Jain SAVE ACK fairness was 0.9950 with half-width 0.0010. Lost acknowledged answers and duplicates were zero in all five runs. The high tail latency and connection failure rate remain important limitations; correctness did not imply the response-time target was satisfied.

**Table 7. Five-repetition post-correction E5 crash/recovery results.**

| Post-correction E5 metric | Mean | 95% CI half-width | Repetitions |
|---|---:|---:|---:|
| SAVE p99 latency | 3,207.707 ms | 497.528 ms | 5 |
| Connection failure rate | 10.785% | 1.824 percentage points | 5 |
| Jain SAVE ACK fairness | 0.9950 | 0.0010 | 5 |
| Successful-request throughput | 35.417 requests/s | 1.275 requests/s | 5 |
| LOGIN-to-final-SUBMIT interval | 69.921 s | 2.405 s | 5 |
| Lost acknowledged answers | 0 | 0 | 5 |
| Duplicate answer/submission rows | 0 | 0 | 5 |

![Post-correction E5 five-repetition results](figures/e5_post_correction_five_reps.png)

*Figure 10. E5 five-repetition means with 95% Student-t confidence bands; all runs used 120 configured students.*

### 7.5 V1 functional confirmation and demo rehearsal

The fresh four-client V1 test at results/v1-shutdown-confirm-20261213-220828 recorded four unique successful logins, four unique successful submissions, twenty SAVE ACKs, zero gave-ups, zero timer inconsistencies, zero lost acknowledged answers, zero duplicates, database PASS, workload PASS, and a clean server exit with summary output. This is intentionally reported as a smoke confirmation and not combined with the 120-client E1 table.

A separate V3 crash-and-recovery rehearsal completed all 120 logins and submissions. It recorded 122 successful reconnects, 1,454 verified SAVE acknowledgements and zero lost or duplicate answers or submissions. This rehearsal has one repetition and is separate from the five-run E5 series.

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

## 8. Analytical capacity model

The analytical reference calculator uses service time S = 6 ms and one modeled worker, so μ = 1/S = 166.7 requests/s. At λ = 66 requests/s, utilization ρ = λ/μ = 0.396. For the M/M/1 assumption set, mean time in the system is:

~~~text
W = 1 / (μ - λ) = 1 / (166.7 - 66) ≈ 0.00993 s = 9.93 ms
L = λW ≈ 66 × 0.00993 ≈ 0.66 requests
~~~

This is a stationary mean, not a p95 or p99 guarantee. The actual program uses bounded queues, a single SQLite writer, and bursty work. At the modeled deadline rate of 400 requests/s, λ exceeds μ, so an unbounded M/M/1 queue is unstable. A finite implementation eventually queues or rejects work; a backlog delays rejection but cannot increase service capacity.

For the start burst, Little’s Law gives a mean occupancy estimate L = λW only if the assumed residence time is representative of a stable flow. Using the model’s assumed 0.5 ms, 2,000 logins in 60 seconds give L ≈ 33.3 × 0.0005 = 0.0167; in 10 seconds L ≈ 200 × 0.0005 = 0.10. Rounding to at least one queue slot is an illustrative integer statement, not a measured or sufficient SYN/accept backlog requirement.

The model’s remaining calculations are conditional illustrations: at 2% independent SYN-attempt loss it predicts 41.3 ms expected setup delay under its retry ladder; at 200 new connections/s and 60 seconds TIME_WAIT it estimates 12,000 sockets on the active-closing side; keep-alive with the displayed values estimates up to 110 seconds while the application heartbeat example estimates about 25 seconds. The Windows endpoint probe yields roughly 120 seconds for this host. Using that measured duration, 200 new connections/s would imply about 24,000 TIME_WAIT sockets at steady state. The 16,384-port local dynamic range gives an illustrative upper bound of about 137 new connections/s to one fixed destination if all those ports remain unavailable for 120 seconds. The probe did not drive port exhaustion or measure reuse policy.

**Table 8. Analytical predictions and whether a comparable measurement exists.**

| Model item | Model value | Measured reference | Comparison status |
|---|---:|---|---|
| M/M/1 steady arrival, λ=66 req/s | W=9.93 ms, L≈0.66 | Matched E1 SAVE window records rate, occupancy and mean response time in the scale supplement | Different workload rates, operation mixes, and worker assumptions; not a model error measurement. |
| Deadline spike, λ=400 req/s | λ exceeds μ=166.7 req/s; unbounded queue unstable | Windows E3 submits a finite burst. See the scale supplement for completed counts and elapsed time. | No matched arrival-rate test; capacity claim remains unverified. |
| Login burst queue occupancy | 0.017 (60 s) or 0.10 (10 s) under assumed 0.5 ms residence | E2 measured 2,000 clients over 10 s or 60 s. Linux burst overflow counts ranged from 0 to 6,589 per run on average. | Overflow counts show sensitivity to the effective backlog. Mean queue residence remains a model assumption. |
| 2% independent SYN-attempt loss | 41.3 ms expected delay | Linux mobile path with 2% loss per direction and separate timed path interruption | The deterministic outage trial checks the kernel retry schedule. Its loss distribution differs from the independent-loss model. |
| TIME_WAIT at 200 new connects/s | ≈12,000 sockets after 60 s | Linux endpoint and 20-port exhaustion trials in section 7 | The Linux timer observations support a roughly 60 s estimate at the measured close rate. |
| Dead-peer detection | ≈110 s TCP keepalive | Five sockets timed out after the path outage under the configured keepalive policy | Section 7 compares the 60 s application deadline with the kernel result. |

The follow-up E1 window measured V1 SAVE arrivals at 249.500 (1) per second and V3 at 251.100 ± 20.965 (2) per second. Those means can exceed the assumed single-worker rate of 166.67/s while occupancy stays finite. The ideal model omits batching and concurrent requests. Reported response times are round trips, so they cannot directly calibrate that service-rate assumption.

For E3, we reconstructed each successful SUBMIT interval from its client start time and round-trip duration. Sweeping those intervals yielded a mean of 14.1 in-flight client requests with group commit and 242.3 with per-save commit, averaging ten trials per policy. Within each run, throughput multiplied by mean latency matched the reconstructed mean occupancy. This checks the finite observation window using client timing. Server-only queue occupancy and a saturated service rate require separate measurement.

## 9. Security and ethics

Five in-process trials used matched schedules of 1,000 legitimate first LOGIN attempts over ten simulated seconds. Changing only the number of source identities shows the cost of applying the strict policy to a shared campus address.

| First-attempt admission | One shared source | 1,000 distinct sources |
|---|---:|---:|
| Default NAT-aware profile | 1,000/1,000 | 1,000/1,000 |
| Strict per-IP profile | 24/1,000 | 1,000/1,000 |

On the primary build, 15 seeded ordinary-traffic trials yielded 240 submissions from 240 students and 480 captured SYN or SYN-ACK packets across three cookie policies. See the [primary E7 capture table](../docs/e7_control_captures.md). The default per-session limiter constrained one session while a second continued. Five in-memory trials measured the pre-login timeout at 10.006 ± 0.006 s. The Linux ordinary-traffic study completed 80/80 submissions under each cookie policy and 80/80 with one idle connection. Full local methods and numbers are in the [Linux supplement](../docs/linux_measurements.md).

**E7 team benchmark.** Five runs per condition on the archived threaded build [12] cover both network-level comparisons. Under SYN flood, mean per-run login p95 was 39.74 s with cookies disabled and 26.71 ms with cookies enabled. All 500 students eventually submitted in each repetition. Without cookies, the logs show 424 failed TCP attempts per run on average. Under sustained slow clients, mean completions increased from 739.2 to 1,000 out of 1,000 with the defense bundle. The strict shared-IP policy completed only 169.4 out of 1,000 without slow traffic. The [E7 supplement](../docs/external_e7_benchmark.md) gives interval estimates, kernel counters and reanalysis of 35 trials.

LOGIN uses dummy credentials and accepts a nonempty password for a syntactically valid student ID. The prototype also exchanges framed JSON over cleartext TCP. A real exam would require university identity verification and protected transport. The group ethics and contribution disclosures accompany the submission.

## 10. Engineering trade-offs and recommendation

**Table 9. Engineering trade-offs.**

| Decision | Benefit | Cost or unresolved risk |
|---|---|---|
| Four-byte length prefix with bounded frames | Correct framing and bounded message memory | Protocol remains custom and requires versioning discipline |
| Persistent student connection | Fewer handshakes and lower connection churn | Requires robust idle handling and RESUME |
| SQLite WAL with one writer | Simple, durable local persistence | Writer serialization may dominate under a large spike |
| Group commit option | Can amortize commit work | Batch wait contributes to tail latency |
| Per-session post-login rate limits | Avoids treating a NAT cohort as one user | Login and token transitions still need careful capacity tuning |
| V1 and V3 implementations | Allows architecture comparison | V3 uses fewer handles at 2,000 localhost clients and more resident memory |
| Windows private stdin shutdown control | Reliable runner-managed stop without console signal delivery | Manual console stop and subprocess-specific behavior remain separate paths |

For the tested local workload, start with V3, one persistent connection per student and durable group commit. The paired results favor V3 on handle use, while memory and latency trade-offs should be checked on the planned server. Use the measured shared-source login settings for an equivalent burst and retain per-session limits after LOGIN. For the exam cell, keep the server clock authoritative and acknowledge submissions after commit. For IT, apply the shared-source login profile and monitor admission and queue drops. For helpdesk staff, use the student sequence number and ACK record to reconcile reconnects. For capacity planning, budget for V3's measured additional 27 MiB of memory at 2,000 clients.

## 11. Measurement limits

1. The repeated scale runs cover Windows localhost and Linux loopback. Linux path and tuning runs use ten students per trial. Recovery evidence applies to 120 clients.
2. The bounded Linux runs measure healthy traffic, path impairment and transport timers. Linux saturation thresholds and 2,000-client performance under shaped loss remain open.
3. The capacity model assumes a stationary single worker. Its estimates cannot establish a ceiling for the bounded, batched implementation.
4. The primary build supplies the local E7 controls. The archived team build supplies the 35 network-level trials. Its server source, unit tests and commit manifest are included in `benchmark-build/`. The pinned E7 runners set the seed to the repetition number (1–5). The per-run result files record the repetition ID.

## 12. Conclusion

Both concurrency models handled the repeated 2,000-client localhost workload. Group commit met the tested deadline spike on all ten trials, and the 120-client recovery series preserved acknowledged answers under restart. The measured TIME_WAIT ownership supports using persistent connections to reduce churn. The shaped Linux measurements and default-cookie baseline support a bounded recommendation. The team benchmark shows that strict per-IP limits penalized students sharing an address, while the defense bundle preserved legitimate completions under sustained slow traffic.

## References

- [1] Eddy, W. (Ed.). (2022). *Transmission Control Protocol (TCP)* (RFC 9293). Internet Engineering Task Force. [RFC Editor](https://www.rfc-editor.org/rfc/rfc9293.html).
- [2] Braden, R. (Ed.). (1989). *Requirements for Internet Hosts — Communication Layers* (RFC 1122). Internet Engineering Task Force. [RFC Editor](https://www.rfc-editor.org/rfc/rfc1122.html). See RFC 9293 for the current consolidated TCP specification.
- [3] Paxson, V., Allman, M., Chu, J., & Sargent, M. (2011). *Computing TCP’s Retransmission Timer* (RFC 6298). Internet Engineering Task Force. [RFC Editor](https://www.rfc-editor.org/rfc/rfc6298.html).
- [4] Allman, M., Paxson, V., & Blanton, E. (2009). *TCP Congestion Control* (RFC 5681). Internet Engineering Task Force. [RFC Editor](https://www.rfc-editor.org/rfc/rfc5681.html).
- [5] Eddy, W. (2007). *TCP SYN Flooding Attacks and Common Mitigations* (RFC 4987). Internet Engineering Task Force. [RFC Editor](https://www.rfc-editor.org/rfc/rfc4987.html).

RFC publication details verified against the RFC Editor catalogue on 14 December 2026. The following primary references document the Python interfaces and host-information API relevant to this implementation and environment record; the results archive preserves the runtime settings.

- [6] Python Software Foundation. *asyncio — Asynchronous I/O*, Python 3.12 Library Reference. Accessed 14 December 2026. [Python documentation](https://docs.python.org/3.12/library/asyncio.html).
- [7] Python Software Foundation. *socket — Low-level networking interface*, Python 3.12 Library Reference. Accessed 14 December 2026. [Python documentation](https://docs.python.org/3.12/library/socket.html).
- [8] Python Software Foundation. *sqlite3 — DB-API 2.0 interface for SQLite databases*, Python 3.12 Library Reference. Accessed 14 December 2026. [Python documentation](https://docs.python.org/3.12/library/sqlite3.html).
- [9] Python Software Foundation. *platform — Access to underlying platform identifying data*, Python 3.12 Library Reference. Accessed 14 December 2026. [Python documentation](https://docs.python.org/3.12/library/platform.html).
- [10] SQLite Consortium. *Write-Ahead Logging*. Accessed 14 December 2026. [SQLite documentation](https://www.sqlite.org/wal.html).
- [11] Microsoft. *GlobalMemoryStatusEx function (sysinfoapi.h)*. Accessed 14 December 2026. [Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-globalmemorystatusex).

**AI assistance disclosure.** AI assisted with code maintenance, testing, data analysis and report preparation. The declaration in `docs/contribution_and_ethics.md` records the scope of assistance.


- [12] Online Exam Server team benchmark, archived E2 and E7 measurements, commit 6ce6320f. [Archived results](https://github.com/hamza-shd-dev/online-exam-server/tree/6ce6320f4402da5a2f8edd2c1d54c1fe81e37708/results).
