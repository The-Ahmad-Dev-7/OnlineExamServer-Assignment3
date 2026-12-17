"""Verify that every acknowledged SAVE and SUBMIT remains in the database.

The checker fails closed when ACK logs are missing or malformed. A run with no
SAVE/SUBMIT ACKs can still pass when its load generator produced a valid,
header-only ``acked.csv`` file (for example, a login-only experiment).

  python -m analysis.verify --db results/run1/exam.db --runs results/run1
"""

import argparse
import csv
import json
import os
import sqlite3
from pathlib import Path
from contextlib import closing


ACK_COLUMNS = {"sid", "kind", "qid", "seq"}


def verify_runs(db_path, runs_dir):
    """Return a correctness report, failing closed when ACK evidence is absent."""
    result = {
        "acked_files": 0,
        "acked_saves": 0,
        "lost_saves": 0,
        "acked_submits": 0,
        "lost_submits": 0,
        "duplicate_answer_rows": None,
        "duplicate_submissions": None,
        "ack_log_errors": [],
        "PASS": False,
    }

    run_root = Path(runs_dir)
    files = sorted(run_root.rglob("acked.csv"))
    result["acked_files"] = len(files)
    loadgen_dirs = {path.parent for name in ("requests.csv", "connects.csv", "acked.csv")
                    for path in run_root.rglob(name)}
    # The runner creates each loadgen directory and its adjacent stdout log
    # before launch. That lets the checker detect a child that exited before
    # producing any CSV files, even when another group completed successfully.
    for stdout_path in run_root.rglob("*.stdout"):
        if stdout_path.name != "server.stdout":
            loadgen_dirs.add(stdout_path.parent / stdout_path.stem)
    if not loadgen_dirs:
        result["ack_log_errors"].append("no load-generator request/connect logs found")
    for directory in sorted(loadgen_dirs):
        for required in ("requests.csv", "connects.csv", "acked.csv"):
            if not (directory / required).is_file():
                result["ack_log_errors"].append(
                    f"missing {required} for load-generator output: {directory}")
    if not files and loadgen_dirs:
        result["ack_log_errors"].append("no acked.csv files found under the run directory")

    try:
        db_uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(db_uri, uri=True)) as db:
            stored = {(sid, qid): seq for sid, qid, seq in db.execute(
                "SELECT student_id, qid, seq FROM answers")}
            submitted = {sid for (sid,) in db.execute(
                "SELECT student_id FROM submissions")}
            result["duplicate_answer_rows"] = db.execute(
                "SELECT COUNT(*) FROM (SELECT student_id, qid, COUNT(*) c FROM answers "
                "GROUP BY student_id, qid HAVING c > 1)").fetchone()[0]
            result["duplicate_submissions"] = db.execute(
                "SELECT COUNT(*) FROM (SELECT student_id, COUNT(*) c FROM submissions "
                "GROUP BY student_id HAVING c > 1)").fetchone()[0]
    except (OSError, sqlite3.Error) as exc:
        result["ack_log_errors"].append(f"database could not be verified: {exc}")
        return result

    expected_by_directory = {}
    for directory in sorted(loadgen_dirs):
        request_path = directory / "requests.csv"
        if not request_path.is_file():
            continue
        expected = {"SAVE": 0, "SUBMIT": 0}
        try:
            with request_path.open(newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                if not {"type", "result"}.issubset(reader.fieldnames or ()):
                    raise ValueError("missing type/result columns")
                for row in reader:
                    if row.get("result") == "ok" and row.get("type") in expected:
                        expected[row["type"]] += 1
            expected_by_directory[directory] = expected
        except (OSError, csv.Error, UnicodeError, ValueError) as exc:
            result["ack_log_errors"].append(f"{request_path}: {exc}")

    ack_counts_by_directory = {directory: {"SAVE": 0, "SUBMIT": 0}
                               for directory in loadgen_dirs}
    for path in files:
        try:
            with path.open(newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                missing = ACK_COLUMNS - set(reader.fieldnames or ())
                if missing:
                    raise ValueError("missing columns: " + ", ".join(sorted(missing)))
                for line, row in enumerate(reader, start=2):
                    sid, kind = row.get("sid"), row.get("kind")
                    if not sid or kind not in ("SAVE", "SUBMIT"):
                        raise ValueError(f"invalid ACK record at line {line}")
                    try:
                        qid, seq = int(row["qid"]), int(row["seq"])
                    except (TypeError, ValueError):
                        raise ValueError(f"invalid qid/seq at line {line}") from None
                    if kind == "SAVE":
                        result["acked_saves"] += 1
                        ack_counts_by_directory[path.parent]["SAVE"] += 1
                        if stored.get((sid, qid), -1) < seq:
                            result["lost_saves"] += 1
                    else:
                        result["acked_submits"] += 1
                        ack_counts_by_directory[path.parent]["SUBMIT"] += 1
                        if sid not in submitted:
                            result["lost_submits"] += 1
        except (OSError, csv.Error, UnicodeError, ValueError) as exc:
            result["ack_log_errors"].append(f"{path}: {exc}")

    for directory, expected in expected_by_directory.items():
        if ack_counts_by_directory[directory] != expected:
            result["ack_log_errors"].append(
                f"ACK log count does not match successful SAVE/SUBMIT requests: {directory}")

    result["PASS"] = (
        bool(loadgen_dirs)
        and len(files) >= len(loadgen_dirs)
        and not result["ack_log_errors"]
        and result["lost_saves"] == 0
        and result["lost_submits"] == 0
        and result["duplicate_answer_rows"] == 0
        and result["duplicate_submissions"] == 0
    )
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--runs", required=True, help="folder that contains loadgen output folders")
    p.add_argument("--report", help="report path (must not exist; defaults to runs/verify.json)")
    a = p.parse_args()

    result = verify_runs(a.db, a.runs)
    print(json.dumps(result, indent=2))
    report = a.report or os.path.join(a.runs, "verify.json")
    if os.path.exists(report):
        p.error(f"refusing to overwrite existing report: {report}; choose a new --report path")
    os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
    with open(report, "x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    if not result["PASS"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
