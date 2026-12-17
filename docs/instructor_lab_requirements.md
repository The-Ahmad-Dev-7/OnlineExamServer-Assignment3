# Outstanding laboratory requirements for instructor discussion

No item on this list was run during this review. E7 and any attack-style workload must only be conducted in an isolated laboratory under instructor supervision and within an explicitly approved scope. Do not run these experiments on public, university production, or third-party networks.

## Ask the instructor to confirm

- The authorized lab host/VM topology, source and destination addresses, network boundary, time window, maximum workload, stop conditions, and recovery procedure.
- Whether the class will use an isolated Linux network namespace or VMs with `tc` shaping for the campus, hostel/broadband, and mobile profiles.
- Which run-scoped Linux counters and outputs to preserve: listen/accept and SYN queue counters, `ss`, `nstat`, `sockstat`, kernel settings, and packet captures.
- Whether and how supervised E7 should evaluate SYN-cookie and slow-client defenses, including legitimate-client effects and NAT side effects. The instructor must set the traffic limits and monitoring/stop procedure; this document intentionally provides no attack commands.
- Which privacy and retention rules apply to packet captures, client identifiers, and lab logs.

## Measurements still absent

- `tc` delay/loss shaping and distinct campus, broadband, and mobile client paths.
- Run-scoped SYN retransmission/loss observations, listen and SYN queue occupancy, overflow/drop counters, and `somaxconn`/`tcp_max_syn_backlog` settings.
- Endpoint-specific TIME_WAIT and ephemeral-port behavior under persistent and per-request connections, including the tested kernel's `tcp_fin_timeout` setting.
- Packet traces for SYN retry timing and TCP_NODELAY versus Nagle/delayed-ACK behavior.
- Controlled TCP keep-alive versus application-heartbeat dead-peer detection, including path/NAT timeout and traffic-cost measurements.
- Receive-window and buffer observations while slow clients retrieve larger papers.
- Loss-path congestion measurements (retransmissions, RTO/cwnd observations) and any optional congestion-control comparison.
- Supervised E7 security results and the group's signed lab-safety undertakings.

The existing Windows TCP statistics snapshot is host-wide and cannot substitute for these run-scoped Linux measurements. Ordinary local repetition top-ups are listed separately in `docs/experiment_completion_plan.md` and do not require running E7.

## Measurements to bring back from the lab

Use a trial ID, synchronized timestamps, and the same nine-column workload and correctness summary for every configuration. Preserve settings and raw output with each trial. Use synthetic student IDs and follow the instructor's capture and retention rules.

| Item | Evidence to request from the instructor's lab | Comparison to make |
|---|---|---|
| Start burst | Run-scoped accept and SYN queue counters, effective kernel and application backlog settings, connection timing | Compare 10 s and 60 s login windows and report queue overflow/drop deltas. |
| Connection setup | Handshake traces and kernel retry timings under the approved network-loss profile | Compare measured setup distributions with the conditional SYN-loss model. |
| TIME_WAIT and reuse | Per-endpoint state timeline, connection counts, active-closer attribution, ephemeral port range and kernel settings | Compare persistent and per-request regimes over matched observation windows. Measure expiry independently of peak state counts. |
| Keep-alive and heartbeat | Effective socket values, half-open detection timestamps, path traffic counts and NAT idle timeout | Compare timing and traffic cost on matched paths. |
| NODELAY and buffers | Trace for small SAVE/ACK exchanges, effective send/receive buffers, receive-window and transfer-time records | Separate delayed ACK, batching and flow control effects from application processing time. |
| Congestion control and E6 | Path rate, latency, loss and jitter, per-connection RTT/RTO/cwnd and retransmissions, per-group application metrics | Compare campus, broadband and mobile groups on real shaped paths. |
| E7 and ethics | Instructor-approved scope and supervision, signed undertakings, defensive telemetry, legitimate-client completion and latency, NAT-group impact | Compare effects the instructor approves, record limitations and have the group review the conclusions. |

## Windows idle evidence and supervised procedure

The final Windows checks measure application idle closure after ordinary authenticated heartbeats stop. They do not exercise a dead network path or a half-open peer. Use the [final local verification](final_local_verification.md) for the measured result and the [supervised E7 evidence procedure](E7_supervised_evidence.md) for the instructor's baseline and evidence checklist.
