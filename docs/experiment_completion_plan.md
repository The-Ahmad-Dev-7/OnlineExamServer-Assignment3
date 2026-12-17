# Ordinary local experiment repetition plan

**Status: completed on 14 December 2026.** These are local Windows smoke repetitions; they do not replace assignment-scale testing or instructor-supervised lab evidence.

## Combined repetitions

| Experiment | Passing repetitions per configuration | New passing top-up trials | Result |
|---|---:|---:|---|
| E1 | 5 across V1/V3 at 30, 50, 60, and 120 clients | 32 | All workload and database reports pass. |
| E2 | 5 across 4 login-only configurations | 12 | All workload and database reports pass. |
| E3 | 5 across 4 configurations | 12 | All workload and database reports pass; submission-spike timing is present in the three new repetitions per configuration. |
| E4 | 5 across 3 configurations | 9 | All workload and database reports pass; TCP state samples remain host-wide. |
| E6 | 5 for the local three-group workload | 3 | All workload and database reports pass; no Linux path shaping. |
| E8 | 6 for three configurations; 5 for one | 15 | Seven trials from the first attempt and eight recovery-campaign trials pass; one interrupted trial is retained and excluded. |
| E5 | 5 unchanged recovery repetitions | 0 | Preserved; no top-up or rerun. |

There are 83 passing top-up trials and one incomplete E8 attempt. The combined summary in `results/completion-20261214-155952/combined-final/` contains 128 passing trial records across corrected E1, E2, E3, E4, E6, and E8 plus the five E5 runs. It records the excluded E8 path in `metadata.json`. E8 has n=6 for `nd0_snd0`, `nd0_snd65536`, and `nd1_snd0`, and n=5 for `nd1_snd65536`. The incomplete run has no final workload/database reports and is not used in any aggregate.

## Provenance and aggregation

The top-up campaign outputs are under `results/completion-20261214-155952/`. E1-E6 raw aggregates are paired with their per-run manifests, `workload.json`, and `verify.json`. The interrupted E8 campaign did not write `raw.json`; its passing per-run outputs were read with the same `read_trial` aggregator and independently paired with the passing reports. The recovery E8 campaign is in `E8-recovery/`. `analysis/completion_summary.py` checks post-correction classification, PASS reports, and seed uniqueness, and writes summary JSON/CSV plus per-experiment raw tables and provenance.

The combined means and two-sided 95% Student-t intervals use only passing, seed-distinct per-run observations. A metric's available n can be below its configuration's passing-run count when older raw files do not contain that field; absent values are not zero. The E3 `submission_spike_completion_s` metric is available in three newer repetitions per configuration. E8's first attempt reserved its seeds; its recovery used two fresh paired seeds across all four configurations.

To make a new derived summary, select a new empty output path and run:

```powershell
python -m analysis.completion_summary --out results/<new-run>/combined-final
```

This command reads the fixed source campaigns listed in `analysis/completion_summary.py`; do not overwrite existing result folders.

## Remaining assignment evidence

These Windows smoke trials do not demonstrate the handout's 2,000-client targets, network-path behavior, or transport-layer criteria. E1 stops at 120 clients. E7 and all attack-style tests remain instructor-supervised and isolated-lab work. Linux `tc` shaping, run-scoped `ss`/`nstat`, packet captures, endpoint TIME_WAIT and SYN retry evidence, dead-peer measurements, and model-matched trials are still pending. The group must also confirm the host profile and fill genuine member, contribution, authorship, ethics, signature, and Git-history fields.
