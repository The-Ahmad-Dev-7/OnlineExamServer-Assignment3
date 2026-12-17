"""Compare measured SUBMIT occupancy with lambda times mean client latency."""

import argparse
import csv
import json
from pathlib import Path


def summarize(log):
    intervals = []
    students = set()
    for row in csv.DictReader(log):
        if row["type"] != "SUBMIT" or row["result"] != "ok":
            continue
        student = row["sid"]
        if student in students:
            raise ValueError(f"Multiple successful SUBMIT rows for {student}")
        students.add(student)
        start = float(row["start_ts"])
        latency = float(row["latency_ms"]) / 1000
        intervals.append((start, latency))
    if not intervals:
        raise ValueError("No successful SUBMIT requests")

    first_start = min(start for start, _ in intervals)
    events = []
    for start, latency in intervals:
        relative = start - first_start
        events.extend(((relative, 1), (relative + latency, -1)))
    duration = max(at for at, _ in events)
    if duration <= 0:
        raise ValueError("SUBMIT observation window has no duration")

    previous = occupancy = area = peak = 0
    for at, change in sorted(events, key=lambda event: (event[0], -event[1])):
        area += occupancy * (at - previous)
        occupancy += change
        peak = max(peak, occupancy)
        previous = at
    rate = len(intervals) / duration
    mean_latency = sum(latency for _, latency in intervals) / len(intervals)
    return {"successful_submissions": len(students), "window_s": duration,
            "throughput_rps": rate, "mean_submit_rtt_ms": mean_latency * 1000,
            "lambda_times_w": rate * mean_latency, "mean_client_in_flight": area / duration,
            "peak_client_in_flight": peak}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request_logs", nargs="+", type=Path)
    args = parser.parse_args()
    rows = []
    for path in args.request_logs:
        with path.open(newline="", encoding="utf-8-sig") as log:
            rows.append({"source": str(path), **summarize(log)})
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
