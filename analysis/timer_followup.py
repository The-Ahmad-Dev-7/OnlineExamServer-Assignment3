"""Summarize fresh timer-validation trials without pooling old measurements."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from analysis.completion_summary import get_seed
from analysis.scale_summary import collect
from experiments.experiments import ci95


METRICS = (
    "LOGIN_mean_ms", "LOGIN_p95_ms", "LOGIN_p99_ms",
    "SAVE_mean_ms", "SAVE_p95_ms", "SAVE_p99_ms",
    "SUBMIT_mean_ms", "SUBMIT_p95_ms", "SUBMIT_p99_ms",
    "measured_throughput_rps", "fairness_jain_save_acks",
    "submit_request_start_span_s", "submission_spike_completion_s",
    "peak_cpu_pct", "peak_rss_mb", "peak_handles", "connect_fail_pct",
    "window_save_arrival_rps", "window_save_mean_ms", "window_client_save_occupancy",
)


def timer_replay(trial):
    """Replay the earlier receipt-time estimator on the same persistent RPCs."""
    reference = {}
    legacy_errors = defaultdict(int)
    current_errors = 0
    samples = 0
    with (trial / "lab" / "timers.csv").open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            samples += 1
            current_errors += int(row["inconsistent"])
            try:
                remaining = int(row["remaining_ms"])
            except ValueError:
                continue
            if remaining <= 0:
                continue
            sid = row["sid"]
            estimate = float(row["received_monotonic_s"]) + remaining / 1000
            if sid not in reference:
                reference[sid] = estimate
            elif abs(estimate - reference[sid]) > 2.0:
                legacy_errors[row["type"]] += 1
                reference[sid] = estimate
    return {
        "timer_samples": samples,
        "legacy_replayed_timer_flags": sum(legacy_errors.values()),
        "legacy_flags_by_operation": dict(legacy_errors),
        "observed_interval_timer_flags": current_errors,
    }


def summarize(root):
    cases = collect(root)
    successful = defaultdict(list)
    seen = set()
    conditions = {}
    for case in cases:
        exp, label = case["experiment"], case["configuration"]
        config = label.split("__", 1)[0]
        manifest_path = root / exp / label / "run_manifest.json"
        if not manifest_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        seed = get_seed(manifest)
        key = exp, config, seed
        if key in seen:
            raise ValueError(f"duplicate repetition seed: {key}")
        seen.add(key)
        condition = manifest["config"]
        for field in ("port", "out"):
            condition.pop(field)
        for group in condition["loadgens"]:
            args = group["args"]
            args[args.index("--seed") + 1] = "<seed>"
        if condition != conditions.setdefault((exp, config), condition):
            raise ValueError(f"workload settings differ within {exp}/{config}")
        case.update(seed=seed, comparison_configuration=config)
        if case["result"] == "INCOMPLETE":
            continue
        case.update(timer_replay(root / exp / label))
        if case["observed_interval_timer_flags"] != case["timer_inconsistencies"]:
            raise ValueError(f"timer audit does not match workload report: {exp}/{label}")
        if case["result"] == "PASS":
            successful[exp, config].append(case)
    intervals = []
    for (experiment, config), reps in sorted(successful.items()):
        for metric in METRICS:
            average, half_width, n = ci95(row.get(metric) for row in reps)
            if n:
                intervals.append({
                    "experiment": experiment, "configuration": config, "metric": metric,
                    "mean": average, "ci95_half_width": half_width, "n": n,
                })
    return cases, intervals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    args = parser.parse_args()
    cases, intervals = summarize(args.campaign)
    (args.campaign / "timer-followup-summary.json").write_text(
        json.dumps(cases, indent=2) + "\n", encoding="utf-8"
    )
    with (args.campaign / "confidence-intervals.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, ["experiment", "configuration", "metric", "mean",
                                      "ci95_half_width", "n"])
        writer.writeheader()
        writer.writerows(intervals)


if __name__ == "__main__":
    main()
