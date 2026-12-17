# Experimental results index and provenance

> **Public repository edition:** The original results archive is not included here. This index is retained as historical context; references to result paths describe the complete assignment archive. See the public technical documentation and figures for summarized evidence.

Preserve every existing result directory. Reproductions must write to a new
subdirectory under `results/`; `run_all.ps1` refuses to reuse an existing
directory. A report status describes how the data was validated and does not
replace raw logs, run manifests, databases, or verification reports.

## Evidence classes

| Evidence | Classification | What it supports | Limits |
|---|---|---|---|
| `E1`–`E6`, `E8` | Preliminary measurements | Descriptive observations from the earlier experiment folders | Generally one repetition per configuration; old stored `0.0` CI half-widths are not valid intervals. Workload completion was not independently validated by the later validator. |
| `validated-20261213-223950/E1` | Post-correction E1, eight configurations, n=1 | V1/V3 at 30, 50, 60, and 120 students; each run passed independent workload and database checks | One repetition per cell; descriptive only, no between-run CI. |
| `submission-audit-20261213-01/E2`, `E3`, `E4`, `E6`, `E8` | Post-correction Windows local smoke experiments, n=2 per configuration | 32 passing workload reports and 32 passing DB verification reports; tables and graphs regenerated in these new subfolders | E6 is same-host without `tc`; E4 TCP state metrics are host-wide; n=2 intervals are broad. Not Linux path or assignment-scale capacity evidence. |
| `completion-20261214-155952/` and `combined-final/` | Completed local smoke top-ups; 83 passing new trials; at least n=5 per configuration for E1-E6/E8 | 128 combined passing trials across corrected E1, E2, E3, E4, E6, and E8 plus unchanged E5; per-trial manifests and PASS reports are checked; one incomplete E8 run is excluded | E1 stops at 120 clients; E2-E8 use 120 clients; not assignment-scale, shaped-path, E7, or Linux transport evidence. |
| `final-20261213-213704/E5` | Post-correction, five-repetition E5 dataset | Recovery behavior with post-correction workload and database checks; five-run summaries and confidence intervals | Collected before the later V1-only Windows shutdown fix; E5 used V3. These are not assignment-scale capacity proof. |
| `v1-shutdown-confirm-20261213-220828` | Post-V1-fix functional confirmation | Four-client localhost workload, database check, and clean V1 shutdown | One small functional smoke run; not an E1 performance repetition or statistical sample. |
| `repro-smoke-20261213-214543-335`, `repro-smoke-20261213-215002-863` | Failed preliminary smoke attempts | Evidence of the original Windows V1 shutdown failure | Preserve as failed runs. They are not successful workload or performance results. |
| `quick`, `server`, `v1` | Earlier local artifacts | Historical local server and client artifacts, if referenced by the report | Inspect their manifests and logs before making a claim; do not infer validation status from folder names. |

The five `final-.../E5/crash_recover/rep0` through `rep4` directories each
contain a `run_manifest.json`, `workload.json`, and `verify.json`. The workload
reports and database verification reports pass. The five-run aggregate is
summarized in `../docs/experimental_evidence.md`; its figure is derived from the
preserved `raw.json` and `table.csv`, not from a rerun.

The V1 confirmation has separate `workload.json` and `verify.json` reports and
a final server summary. It records four unique logins, four unique submissions,
20 successful SAVE acknowledgements, no reported lost acknowledgements or
duplicates, no gave-up clients or timer inconsistencies, and server exit code
0. It establishes only the tested small localhost case.

## Pending and excluded evidence

- E7 has not been run. It requires instructor-supervised work in an isolated
  lab and is not part of the Windows reproduction script.
- Linux path shaping, Linux-specific TCP queue counters, and endpoint-scoped
  Linux TIME_WAIT evidence are pending instructor-supervised lab work.
- The existing `tcp_statistics_windows.txt` is host-wide and includes
  unrelated connections; it is not project-specific evidence.
- No packet capture or matching 2% Linux loss experiment is present.
- Earlier one-repetition E1–E4, E6, and E8 results need corrected repeated runs
  before they can support between-run confidence intervals.

See `../docs/experimental_evidence.md` for the values, graphs, model
calculations, and comparisons. See `../docs/submission_checklist.md` for the
current completion audit.

## 15 December Windows scale campaign

`scale-20261215-115113/` contains a separate localhost E1–E3 campaign. Use `scale-summary.csv`, per-trial `workload.json` and `verify.json`, the per-trial launch logs, and [the scale validation report](../docs/windows_scale_validation.md). Failed runs and diagnostic follow-ups remain separate from the 128 archived successful trials.

## Timer verification evidence

`timer-confirmation-20261215/` contains fresh, ordinary localhost workloads with delay-aware timer validation. Its launch configurations, resource samples, timer logs, workload/database reports and confidence intervals match the [timer validation follow-up](../docs/timer_validation_followup.md). The diagnostic same-seed repeat remains separate from the historical experiments.

## Final localhost campaign

The final-local-20261215 directory records distinct-seed E1, E2 and E3 repetitions, the effective shared-source profile, hardware sampling, SQLite checks and a fresh repetition inventory. The final-idle-20261215 directory holds the ordinary authenticated idle timeout trials. See [the final local verification](../docs/final_local_verification.md). Earlier campaigns and original failed and incomplete outcomes remain archived.
