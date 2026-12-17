# D1 — Project Proposal: Scalable Online Examination over TCP

**Course:** Computer Networks — Assignment 3

**Group members:** Muhammad Abdullah ([registration ID omitted]) · Saim Bashir ([registration ID omitted]) · Muhammad Ahmad ([registration ID omitted])  
**Submission date:** 15 December 2026  
**Deliverable:** D1 project proposal.

## 1. Executive summary

This project implements and evaluates a TCP-based online examination service for a workload of up to approximately 2,000 concurrent students. The service must admit legitimate students during a start-time burst, accept periodic answer saves, preserve acknowledged answers across disconnects and server restart, and handle concentrated submissions near the exam deadline. These goals interact: durable writes increase response time, while strict connection limits can exclude a whole computer laboratory behind one NAT address.

The prototype includes two server designs: V1, with one thread per connection, and V3, based on asyncio. Both share a framed application protocol, session service, admission controls, authoritative exam clock, SQLite WAL store, and metrics. A load generator exercises login, paper retrieval, saves, heartbeats, reconnect/resume, and submission. The experiment runner writes each run to an isolated output directory and checks database correctness separately from workload completion.

This is a controlled systems prototype. It does not demonstrate production readiness, campus-network performance, or protection against real external attacks. The final lab report documents the isolated Linux path measurements and the archived security comparisons.

## 2. Problem, stakeholders, and goals

The assignment handout requires a stakeholder-requirement matrix. Table 1 records each stakeholder’s concern and the conflict that informs the design.

**Table 1. Stakeholder-requirement matrix.**

| Stakeholder | Key concern / requirement | Possible conflict |
|---|---|---|
| Students | Log in quickly, never lose answers, and tolerate flaky connectivity | Strict timeouts and per-IP limits can disconnect legitimate students |
| Invigilators / exam cell | Exam integrity, accurate timer, reliable final submission | Strong consistency and durable disk writes add latency |
| IT security | Resist SYN floods, slow clients, and abuse | Rate limits and short timeouts can block legitimate users behind NAT |
| Network administrators | Avoid campus-uplink saturation and share fairly with other traffic | Larger buffers and more connections increase bandwidth and queueing load |
| University management | Keep costs low and run on modest hardware | Over-provisioning is easy but costs money |
| Helpdesk | Predictable behavior and clear failure modes for troubleshooting | Complex tuning is harder to explain and debug |

The engineering goals are to frame bounded TCP messages; authenticate resumable sessions; make SAVE/SUBMIT idempotent; acknowledge only after durable commit; compare thread-per-connection and asynchronous servers; apply bounded timeouts/admission without unfairly blocking NAT groups; and record latency, resources, verification, and workload completion for each run.

The handout targets login p95 below 2 seconds for 2,000 arrivals in 60 seconds, connection failure below 0.5%, steady-state SAVE p99 below 1 second, 2,000 submissions within 5 seconds and acknowledgements within 10 seconds, no lost submissions or acknowledged answers, Jain fairness at least 0.9, and CPU/memory/file-descriptor measurements at 2,000 clients. It permits justified refinements and grades evidence and reasoning. The scale supplement records which localhost conditions met the numerical goals. The final report gives the repeated measurements and the shaped-path comparison.

## 3. Proposed architecture

Each simulated student opens a TCP connection and exchanges four-byte, big-endian length-prefixed UTF-8 JSON messages. The selected server accepts connections and passes complete messages through framing, admission controls, session logic, and a single-writer storage queue. The store uses SQLite WAL mode and the selected flush policy. Metrics and event logs record server activity. The runner keeps each trial database, exam clock, raw load-generator logs, server logs, and reports together in a unique output directory.

![Architecture sketch showing the clients, load generator, server, SQLite writer, validators, and run evidence](figures/diagram_architecture.png)

V1 is a simple comparison point. V3 is intended to reduce per-connection thread overhead. Both still share the SQLite writer, so asynchronous I/O does not remove storage serialization. The architecture, protocol sequence, and session-state diagrams are in the technical report and the standalone diagrams document.

## 4. Evaluation plan

The E1–E8 plan covers architecture scaling, start bursts, deadline spikes and flush policy, connection churn, crash/recovery, heterogeneous clients, security hardening, and TCP tuning. The handout requires at least five seeded repetitions per configuration with 95% confidence intervals. Each run records configured/completed clients, recovery state, database verification and raw logs.

The corrected local smoke evidence has five passing seed-distinct repetitions per configuration for E1-E6 and five or six for E8; E1 covers 30-120 clients and E2-E8 use up to 120. A separate Windows localhost campaign has five passing repetitions per E1-E3 configuration at the tested scale, with failed and interrupted attempts retained separately. E5 has five crash/recovery repetitions at 120 clients. The lab report accompanies the final submission with E7 comparisons, Linux path measurements and packet captures. Localhost results do not establish campus-path performance.

## 5. Risks, safety, and scope

| Risk | Consequence | Mitigation |
|---|---|---|
| A single host hides network delay and queue effects | Local latency may understate real-path latency | Compare local measurements with the isolated Linux path measurements. |
| SQLite remains a single-writer bottleneck | Group commit can increase tail latency under bursts | Measure both flush policies and report the observed tail |
| NAT-based limits block legitimate cohorts | Students behind one address may be rejected together | Keep pre-login limits tolerant; use authenticated session limits afterward |
| Crash or lost reply creates uncertainty | Acknowledged answers could be lost or duplicated | Durable ACK ordering, stable sequence numbers, RESUME, and database/ACK verification |
| Attack traffic escapes its lab | Harm to outside systems and disciplinary risk | Do not run E7 without instructor supervision in the isolated lab |

This proposal does not authorize attack-style testing. Security measurements are limited to the isolated lab.


## 6. Work allocation

| Member | Roll number | Assigned work | Share |
|---|---|---|---:|
| Muhammad Abdullah | [registration ID omitted] | Protocol, server design and correctness | 1/3 |
| Saim Bashir | [registration ID omitted] | Load testing and transport measurements | 1/3 |
| Muhammad Ahmad | [registration ID omitted] | Linux lab, security evaluation and analysis | 1/3 |

All three members share responsibility for reviewing the report and preparing the demonstration. Individual confirmations appear in D6.
