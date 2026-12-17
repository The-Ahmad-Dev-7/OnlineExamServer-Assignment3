"""Summarize separate Windows localhost scale trials using the existing metrics."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

from analysis.capacity_model import mm1
from experiments.experiments import configured_client_total, read_peaks, read_trial


def read_report(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def save_window(trial):
    """Compare an interior 20-second E1 window with a hypothetical M/M/1."""
    with (trial / "lab" / "requests.csv").open(newline="", encoding="utf-8") as source:
        requests = list(csv.DictReader(source))
    first_login = min(
        float(row["start_ts"])
        for row in requests if row["type"] == "LOGIN" and row["result"] == "ok"
    )
    start, end = first_login + 15, first_login + 35
    saves = [
        (float(row["start_ts"]), float(row["latency_ms"]) / 1000)
        for row in requests if row["type"] == "SAVE" and row["result"] == "ok"
    ]
    samples = [latency for timestamp, latency in saves if start <= timestamp < end]
    if not samples:
        return {}
    rate = len(samples) / (end - start)
    occupancy = sum(
        max(0, min(end, timestamp + latency) - max(start, timestamp))
        for timestamp, latency in saves
    ) / (end - start)
    utilization, model_occupancy, model_latency = mm1(rate, 1000 / 6)
    return {
        "window_save_arrival_rps": round(rate, 3),
        "window_save_mean_ms": round(1000 * mean(samples), 3),
        "window_client_save_occupancy": round(occupancy, 3),
        "hypothetical_mm1_utilization": round(utilization, 3),
        "hypothetical_mm1_occupancy": model_occupancy,
        "hypothetical_mm1_mean_ms": None if model_latency is None else 1000 * model_latency,
    }


def submit_start_span(trial):
    """Span of first application-level SUBMIT request starts, including failures."""
    requests = trial / "lab" / "requests.csv"
    if not requests.is_file():
        return None
    first_by_student = {}
    with requests.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            if row["type"] == "SUBMIT":
                start = float(row["start_ts"])
                first_by_student[row["sid"]] = min(first_by_student.get(row["sid"], start), start)
    if not first_by_student:
        return None
    return round(max(first_by_student.values()) - min(first_by_student.values()), 3)


def collect(root):
    rows = []
    for config_path in sorted(root.glob("E*-*.json")):
        experiment, configuration = config_path.stem.split("-", 1)
        config = read_report(config_path)
        trial = root / experiment / configuration
        workload = read_report(trial / "workload.json")
        database = read_report(trial / "verify.json")
        server = read_report(trial / "server" / "summary.json").get("counters", {})
        result = "PASS" if workload.get("PASS") and database.get("PASS") else "FAIL"
        if not workload or not database:
            result = "INCOMPLETE"
        rows.append({
            "experiment": experiment,
            "configuration": configuration,
            "version": config["version"],
            "configured_clients": configured_client_total(config),
            "result": result,
            "workload_pass": workload.get("PASS"),
            "database_pass": database.get("PASS"),
            "acknowledged_saves": database.get("acked_saves"),
            "acknowledged_submissions": database.get("acked_submits"),
            "lost_saves": database.get("lost_saves"),
            "lost_submissions": database.get("lost_submits"),
            "timer_inconsistencies": workload.get("timer_inconsistencies"),
            "successful_student_logins": workload.get("unique_successful_logins"),
            "successful_student_submissions": workload.get("unique_successful_submissions"),
            "server_rate_limited": server.get("rate_limited"),
            "server_timeouts": server.get("timeouts"),
            "submit_request_start_span_s": submit_start_span(trial) if workload else None,
            **(read_trial(trial) if database.get("PASS") else read_peaks(trial)),
            **(save_window(trial) if result == "PASS" and experiment == "E1" else {}),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    args = parser.parse_args()
    rows = collect(args.campaign)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with (args.campaign / "scale-summary.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, columns)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()

