"""Count distinct, comparable local repetitions and retain failed outcomes."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from analysis.completion_summary import get_seed
from analysis.scale_summary import collect
from experiments.experiments import E1, E2, E3, ci95

METRICS = (
    "connect_p95_ms", "connect_fail_pct", "LOGIN_p95_ms", "SAVE_p99_ms",
    "SUBMIT_p99_ms", "GET_PAPER_p95_ms", "measured_throughput_rps",
    "fairness_jain_save_acks", "peak_cpu_pct", "peak_rss_mb", "peak_handles",
    "peak_conns", "peak_store_q", "submit_request_start_span_s",
    "submission_spike_completion_s",
    "window_save_arrival_rps", "window_save_mean_ms", "window_client_save_occupancy",
    "server_busy", "store_commits", "store_writes",
)


def configuration_key(experiment, name):
    if experiment == "E2" or experiment == "E1" and name.endswith("_2000"):
        return name + "_shared"
    if experiment == "E3":
        return name + "_staged_login"
    return name


def condition_and_seed(trial):
    manifest = json.loads((trial / "run_manifest.json").read_text(encoding="utf-8"))
    seed = get_seed(manifest)
    config = manifest["config"]
    # Harness addresses and output paths do not define a workload condition.
    for key in ("out", "port", "loadgen_timeout_s"):
        config.pop(key, None)
    for group in config["loadgens"]:
        args = group["args"]
        args[args.index("--seed") + 1] = "<seed>"
    args = config["server_args"]
    if "--limits" in args:
        index = args.index("--limits") + 1
        limits = json.loads(Path(args[index]).read_text(encoding="utf-8"))
        limits.pop("_comment", None)
        args[index] = limits
    return config, seed


def collect_cells(root):
    current = defaultdict(list)
    for row in collect(root):
        experiment = row["experiment"]
        config = row["configuration"].split("__", 1)[0]
        row["origin"] = "fresh"
        row["comparison"] = config
        current[experiment, config].append(row)
    archived = Path("results/timer-confirmation-20261215")
    aliases = {
        ("E2", "w10_bl4096_nat_budget"): "w10_bl4096_shared",
        ("E3", "nd1_group_staged_login"): "nd1_group_staged_login",
    }
    for row in collect(archived):
        experiment = row["experiment"]
        configuration = row["configuration"].split("__", 1)[0]
        name = aliases.get((experiment, configuration))
        if row["result"] != "PASS" or not name or not current.get((experiment, name)):
            continue
        reference = root / experiment / current[experiment, name][0]["configuration"]
        old = archived / experiment / row["configuration"]
        if condition_and_seed(reference)[0] == condition_and_seed(old)[0]:
            row["origin"] = "matched prior"
            row["comparison"] = name
            current[experiment, name].append(row)
    return current


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    root = parser.parse_args().campaign
    cells = collect_cells(root)
    counts, intervals, trials = [], [], []
    for exp, builder in (("E1", E1), ("E2", E2), ("E3", E3)):
        for name, _ in builder(2000, 5050, 0):
            key = configuration_key(exp, name)
            rows = cells[exp, key]
            seeds = set()
            conditions = []
            for row in rows:
                base = root if row["origin"] == "fresh" else Path("results/timer-confirmation-20261215")
                trial = base / exp / row["configuration"]
                if (trial / "run_manifest.json").is_file():
                    condition, seed = condition_and_seed(trial)
                    if seed in seeds or conditions and condition != conditions[0]:
                        raise ValueError(f"incomparable repetition for {exp}/{key}: {seed}")
                    seeds.add(seed)
                    conditions.append(condition)
                    row["seed"] = seed
                server_summary = trial / "server" / "summary.json"
                if server_summary.is_file():
                    counters = json.loads(server_summary.read_text(encoding="utf-8"))["counters"]
                    row["store_commits"] = counters.get("store_commits")
                    row["store_writes"] = counters.get("store_writes")
                if exp == "E3" and row["result"] != "INCOMPLETE":
                    end = json.loads((trial / "exam.json").read_text(encoding="utf-8"))["end"]
                    first_submit = {}
                    with (trial / "lab" / "requests.csv").open(encoding="utf-8", newline="") as log:
                        for request in csv.DictReader(log):
                            if request["type"] == "SUBMIT":
                                started = float(request["start_ts"])
                                sid = request["sid"]
                                first_submit[sid] = min(first_submit.get(sid, started), started)
                    row["first_submit_starts_after_exam_end"] = sum(
                        started > end for started in first_submit.values()
                    )
                trials.append(row)
            complete = [row for row in rows if row["result"] in {"PASS", "FAIL"}]
            passing = [row for row in complete if row["result"] == "PASS"]
            deadline_passes = sum(
                row.get("submit_request_start_span_s") is not None
                and row["submit_request_start_span_s"] <= 5
                and row.get("submission_spike_completion_s") is not None
                and row["submission_spike_completion_s"] <= 10
                and row.get("lost_submissions") == 0
                for row in passing
            ) if exp == "E3" else ""
            counts.append({
                "experiment": exp, "configuration": key,
                "matched_previous": sum(row["origin"] == "matched prior" for row in complete),
                "completed": len(complete), "passed": len(passing),
                "failed": len(complete) - len(passing), "incomplete": len(rows) - len(complete),
                "runs_to_five": max(0, 5 - len(complete)),
                "passes_to_five": max(0, 5 - len(passing)),
                "deadline_goal_passes": deadline_passes,
            })
            for metric in METRICS:
                average, half, n = ci95(row.get(metric) for row in passing)
                if n:
                    intervals.append({"experiment": exp, "configuration": key,
                                      "metric": metric, "mean": average,
                                      "ci95_half_width": half, "n": n})
    write_csv(root / "repetition-inventory.csv", list(counts[0]), counts)
    write_csv(root / "confidence-intervals.csv",
              ["experiment", "configuration", "metric", "mean", "ci95_half_width", "n"], intervals)
    paired = []
    for clients in (100, 500, 1000, 2000):
        suffix = "_shared" if clients == 2000 else ""
        v1, v3 = (
            {row["seed"]: row for row in cells["E1", f"{model}_{clients}{suffix}"]
             if row["result"] == "PASS"}
            for model in ("v1", "v3")
        )
        for metric in ("SAVE_p99_ms", "measured_throughput_rps", "peak_cpu_pct",
                       "peak_rss_mb", "peak_handles"):
            differences = [
                v3[seed][metric] - v1[seed][metric] for seed in v3.keys() & v1.keys()
                if v1[seed].get(metric) is not None and v3[seed].get(metric) is not None
            ]
            average, half, n = ci95(differences)
            paired.append({"clients": clients, "metric": metric, "mean_v3_minus_v1": average,
                           "ci95_half_width": half, "n": n})
    write_csv(root / "paired-v1-v3.csv",
              ["clients", "metric", "mean_v3_minus_v1", "ci95_half_width", "n"], paired)
    (root / "independent-trials.json").write_text(json.dumps(trials, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
