# Online exam server assignment submission package

**Final Linux evidence.** The primary V3 build returned 40,000 LOGIN ACKs from 40,000 scheduled attempts across 20 Linux trials. Five seeds crossed both windows with both queue settings. The guest recorded 0 listen overflows and 0 SYN retransmissions. On the primary build, 15 seeded ordinary-traffic trials yielded 240 submissions from 240 students and 480 captured SYN or SYN-ACK packets across three cookie policies. See `docs/linux_e2_scale.md` and `docs/e7_control_captures.md`.


## Review order

1. `documents/proposal.pdf` and `documents/report.pdf` are the print copies. The Markdown in `docs/` and HTML in `documents/` are editable.
2. `docs/revision_evidence.md` links the Windows TIME_WAIT probe, recovery rehearsal, client-side deadline occupancy and legitimate shared-source admission check to the supporting logs and scripts.
3. `docs/final_audit.md` and `docs/submission_checklist.md` map the evidence to the assignment. `docs/final_local_verification.md` describes the repeated 2,000-client tests and retained failures.
4. `docs/demo_guide.md` has the live presentation sequence. `docs/contribution_and_ethics.md` has the contribution fields, ethics undertaking and AI assistance declaration.

## Reproduction

Run `python -m unittest discover -s tests -t . -v` from the project root. `README.md` describes the ordinary load generator and runners. Use a fresh result path for each run. For the localhost failure and recovery demo, use `docs/demo_guide.md`.

## Final evidence

The E2 supplement includes 45 archived 2,000-client runs. The E7 supplement includes 35 archived trials. The matching team server source is in `benchmark-build/`. See [E2](docs/companion_e2_evidence.md), [E7](docs/external_e7_benchmark.md) and the report for the final results by build. The original Linux measurements are described in `docs/linux_measurements.md`.



## Hand-in documents

| Deliverable | Where to find it |
|---|---|
| D1 | `documents/proposal.pdf` |
| D2 | `server/`, `loadgen/`, `experiments/`, `labnet/`, `tests/`, `README.md` |
| D3 | `results/`, `analysis/`, `documents/lab_report.pdf` |
| D4 | `documents/report.pdf` |
| D5 | `docs/demo_guide.md` and the recorded E5 rehearsal |
| D6 | `documents/contribution_and_ethics.pdf` for each member to complete and sign |

**Roster:** Muhammad Abdullah ([registration ID omitted]) · Saim Bashir ([registration ID omitted]) · Muhammad Ahmad ([registration ID omitted]). The proposal assigns one third to each member. Each member must confirm completed work against genuine records. The supplied history does not establish individual contributions by these three members. The verified benchmark revision and its 16-entry commit index are in `benchmark-build/`. Each entry links to its original Git record.
