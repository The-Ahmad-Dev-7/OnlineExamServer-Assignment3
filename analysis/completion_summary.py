"""Combine validated assignment smoke repetitions without changing source runs.

Run from the project root after E1/E2/E3/E4/E6/E8 top-up campaigns finish:
    python -m analysis.completion_summary --out results/completion-20261214-155952/combined-final

The source raw.json files are paired with their per-trial manifests and PASS
reports. Numeric zeroes are retained; null or absent metrics remain unavailable.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from experiments.experiments import ci95, read_trial


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "E1": ["results/validated-20261213-223950/E1", "results/completion-20261214-155952/E1"],
    "E2": ["results/submission-audit-20261213-01/E2", "results/completion-20261214-155952/E2"],
    "E3": ["results/submission-audit-20261213-01/E3", "results/completion-20261214-155952/E3"],
    "E4": ["results/submission-audit-20261213-01/E4", "results/completion-20261214-155952/E4"],
    "E6": ["results/submission-audit-20261213-01/E6", "results/completion-20261214-155952/E6"],
    "E8": [
        "results/submission-audit-20261213-01/E8",
        "results/completion-20261214-155952/E8",
        "results/completion-20261214-155952/E8-recovery",
    ],
    "E5": ["results/final-20261213-213704/E5"],
}
MINIMUM_PER_CONFIG = 5


def load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def get_seed(manifest: dict) -> int:
    seeds = set()
    for group in manifest.get("config", {}).get("loadgens", []):
        args = group.get("args", [])
        for i, arg in enumerate(args[:-1]):
            if arg == "--seed":
                seeds.add(int(args[i + 1]))
    if len(seeds) != 1:
        raise ValueError(f"expected exactly one common per-trial seed, found {sorted(seeds)}")
    return seeds.pop()


def collect() -> tuple[dict, list[dict], list[dict]]:
    combined: dict[str, dict[str, list[dict]]] = {}
    trials = []
    excluded_trials = []
    for experiment, folders in SOURCES.items():
        for folder in folders:
            source = ROOT / folder
            raw_path = source / "raw.json"
            if raw_path.is_file():
                raw = load_json(raw_path)
                candidates = [
                    (config, source / config / f"rep{rep_index}", metrics)
                    for config, reps in raw.items()
                    for rep_index, metrics in enumerate(reps)
                ]
            else:
                # Retain useful passing trials from an interrupted campaign
                # whose aggregate was never written. The run manifest and both
                # PASS reports remain the source of truth for inclusion.
                candidates = []
                for config_dir in sorted(p for p in source.iterdir() if p.is_dir()):
                    for trial in sorted(config_dir.glob("rep*")):
                        if not trial.is_dir():
                            continue
                        required = [trial / name for name in (
                            "run_manifest.json", "workload.json", "verify.json")]
                        if not all(path.is_file() for path in required):
                            excluded_trials.append({
                                "experiment": experiment,
                                "config": config_dir.name,
                                "path": str(trial.relative_to(ROOT)).replace("\\", "/"),
                                "reason": "missing run manifest, workload report, or database verification report",
                            })
                            continue
                        manifest = load_json(required[0])
                        workload = load_json(required[1])
                        verify = load_json(required[2])
                        if workload.get("PASS") is not True or verify.get("PASS") is not True:
                            excluded_trials.append({
                                "experiment": experiment,
                                "config": config_dir.name,
                                "path": str(trial.relative_to(ROOT)).replace("\\", "/"),
                                "reason": "workload or database verification did not pass",
                            })
                            continue
                        candidates.append((config_dir.name, trial, read_trial(str(trial))))

            for config, trial, metrics in candidates:
                manifest_path = trial / "run_manifest.json"
                workload_path = trial / "workload.json"
                verify_path = trial / "verify.json"
                for required in (manifest_path, workload_path, verify_path):
                    if not required.is_file():
                        raise FileNotFoundError(required)
                manifest = load_json(manifest_path)
                workload = load_json(workload_path)
                verify = load_json(verify_path)
                if manifest.get("result_classification") != "post-correction":
                    raise ValueError(f"not a corrected trial: {manifest_path}")
                if workload.get("PASS") is not True or verify.get("PASS") is not True:
                    raise ValueError(f"workload or database verification failed: {trial}")
                seed = get_seed(manifest)
                combined.setdefault(experiment, {}).setdefault(config, []).append((seed, metrics))
                trials.append({
                    "experiment": experiment,
                    "config": config,
                    "source_campaign": folder,
                    "repetition_directory": trial.name,
                    "seed": seed,
                    "configured_students": workload.get("configured_students"),
                    "submission_students": workload.get("configured_submission_students"),
                    "unique_successful_logins": workload.get("unique_successful_logins"),
                    "unique_successful_submissions": workload.get("unique_successful_submissions"),
                    "workload_pass": workload.get("PASS"),
                    "database_pass": verify.get("PASS"),
                    "path": str(trial.relative_to(ROOT)).replace("\\", "/"),
                })
    for experiment, configs in combined.items():
        for config, reps in configs.items():
            seeds = [seed for seed, _ in reps]
            if len(reps) < MINIMUM_PER_CONFIG:
                raise ValueError(f"{experiment}/{config}: expected at least {MINIMUM_PER_CONFIG} valid runs, found {len(reps)}")
            if len(set(seeds)) != len(seeds):
                raise ValueError(f"{experiment}/{config}: duplicate seeds {seeds}")
    return combined, trials, excluded_trials


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError(f"refusing to overwrite non-empty summary directory: {out}")

    combined, trials, excluded_trials = collect()
    all_metrics = sorted({metric for configs in combined.values() for reps in configs.values()
                          for _, row in reps for metric in row})
    summary = {}
    table_rows = []
    availability_rows = []
    for experiment, configs in combined.items():
        summary[experiment] = {}
        for config, reps in configs.items():
            summary[experiment][config] = {}
            for metric in all_metrics:
                vals = [row.get(metric) for _, row in reps]
                mean, half, n = ci95(vals)
                summary[experiment][config][metric] = {
                    "mean": mean,
                    "ci95_halfwidth": half,
                    "n": n,
                    "expected_repetitions": len(reps),
                    "observations": [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)],
                    "status": "measured" if n else "unavailable",
                }
                table_rows.append([experiment, config, metric, "" if mean is None else mean,
                                   "" if half is None else half, n, len(reps),
                                   "measured" if n else "unavailable"])
                if n < len(reps):
                    if metric in ("login_to_final_submit_s", "submission_spike_completion_s"):
                        reason = "login-only workload; no SUBMIT phase" if experiment == "E2" else "not emitted by this workload/configuration"
                    elif metric == "fairness_jain_save_acks" and experiment == "E2":
                        reason = "login-only workload; no SAVE ACK distribution"
                    elif metric.startswith(("SAVE_", "SUBMIT_")) and experiment == "E2":
                        reason = "login-only workload; no SAVE or SUBMIT observations"
                    else:
                        reason = "not emitted or not configured; omitted observations are not zero"
                    availability_rows.append([experiment, config, metric, n, len(reps), reason])

    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / "trials.json").write_text(json.dumps(trials, indent=2), encoding="utf-8")
    for filename, header, rows in (
        ("table.csv", ["experiment", "config", "metric", "mean", "ci95_halfwidth", "n", "expected_repetitions", "status"], table_rows),
        ("metric-availability.csv", ["experiment", "config", "metric", "available_n", "expected_n", "reason"], availability_rows),
        ("trials.csv", list(trials[0].keys()), [[t[k] for k in trials[0]] for t in trials]),
    ):
        with (out / filename).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
    for experiment, configs in combined.items():
        experiment_dir = out / experiment
        experiment_dir.mkdir()
        experiment_raw = {
            config: [metrics for _, metrics in repetitions]
            for config, repetitions in configs.items()
        }
        (experiment_dir / "raw.json").write_text(
            json.dumps(experiment_raw, indent=2), encoding="utf-8")
        with (experiment_dir / "table.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["config", "metric", "mean", "ci95_halfwidth", "n"])
            for config, repetitions in configs.items():
                for metric in all_metrics:
                    values = [row.get(metric) for _, row in repetitions]
                    mean, half, n = ci95(values)
                    if mean is not None:
                        writer.writerow([config, metric, mean,
                                         "" if half is None else half, n])
    actual_repetitions = {
        experiment: {config: len(reps) for config, reps in configs.items()}
        for experiment, configs in combined.items()
    }
    metadata = {
        "provenance": "source raw.json rows where available; passing trials from the interrupted E8 campaign were reconstructed with the same read_trial aggregator and paired with their run manifests and PASS reports",
        "confidence_intervals": "two-sided 95% Student-t intervals over independent per-trial values; half-width blank when not estimable",
        "zero_policy": "numeric zero observations are retained; null or missing values are unavailable, not zero",
        "profile": "ordinary local smoke; 120 clients per trial for E2-E8; E1 includes 30, 50, 60, and 120 clients",
        "minimum_repetitions_per_configuration": MINIMUM_PER_CONFIG,
        "actual_repetitions_per_configuration": actual_repetitions,
        "valid_trials": len(trials),
        "excluded_incomplete_or_failed_trials": excluded_trials,
        "all_workload_and_database_checks_pass": all(t["workload_pass"] and t["database_pass"] for t in trials),
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Combined summary written to {out}; validated {len(trials)} unique-seed trials.")


if __name__ == "__main__":
    main()
