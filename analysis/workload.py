"""Validate whether a trial completed the configured client workload.

Database correctness is checked separately by ``analysis.verify``. This module
compares configured student IDs with successful LOGIN/SUBMIT request records,
and checks load-generator completion, timer, and recovery counters.
"""

import csv
import json
import math
import os


VALIDATION_VERSION = "workload-completion-v1"


def _option(args, name, default=None):
    prefix = name + "="
    for index, arg in enumerate(args):
        if arg == name:
            if index + 1 >= len(args):
                raise ValueError(f"missing value for {name}")
            return args[index + 1]
        if arg.startswith(prefix):
            return arg[len(prefix):]
    return default


def configured_student_plan(loadgens):
    """Return expected IDs and the subset expected to submit, from CLI args."""
    expected_by_group = {}
    submit_by_group = {}
    all_ids = set()
    for index, loadgen in enumerate(loadgens):
        name = loadgen.get("name", f"lg{index}")
        args = list(loadgen.get("args", []))
        try:
            clients = int(_option(args, "--clients"))
            offset = int(_option(args, "--id-offset", 0))
        except (TypeError, ValueError):
            raise ValueError(f"load generator {name!r} needs valid --clients and --id-offset arguments") from None
        if clients < 1 or offset < 0:
            raise ValueError(f"load generator {name!r} has an invalid client count or ID offset")
        if name in expected_by_group:
            raise ValueError(f"duplicate load-generator output name: {name}")
        ids = {f"s{offset + i:05d}" for i in range(clients)}
        if all_ids.intersection(ids):
            raise ValueError(f"load generator {name!r} overlaps another group's student IDs")
        all_ids.update(ids)
        expected_by_group[name] = ids
        submit_by_group[name] = set() if "--only-login" in args else ids
    if not expected_by_group:
        raise ValueError("trial configuration has no load generators")
    return expected_by_group, submit_by_group


def _read_requests(path, group_ids, report):
    successful_logins = set()
    successful_submits = set()
    successful_login_rows = 0
    successful_submit_rows = 0
    gave_up_students = set()
    failed_data_students = set()
    failed_rows = 0
    required = {"sid", "type", "result"}
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if not required.issubset(reader.fieldnames or ()):
                raise ValueError("missing sid/type/result columns")
            for row in reader:
                sid, req_type, result = row.get("sid"), row.get("type"), row.get("result")
                if not sid or not result:
                    raise ValueError("request row has a missing sid or result")
                if sid not in group_ids:
                    report["validation_errors"].append(
                        f"request log contains {sid} outside its configured load-generator group")
                if result == "ok" and req_type == "LOGIN":
                    successful_logins.add(sid)
                    successful_login_rows += 1
                elif result == "ok" and req_type == "SUBMIT":
                    successful_submits.add(sid)
                    successful_submit_rows += 1
                elif result == "fail":
                    failed_rows += 1
                    gave_up_students.add(sid)
                if req_type in ("SAVE", "SUBMIT") and result != "ok":
                    failed_data_students.add(sid)
    except (OSError, csv.Error, UnicodeError, ValueError) as exc:
        report["validation_errors"].append(f"{path}: {exc}")
    return (successful_logins, successful_submits, gave_up_students, failed_data_students,
            failed_rows, successful_login_rows, successful_submit_rows)


def _server_recovery_errors(out_dir):
    errors = []
    events_path = os.path.join(out_dir, "server2", "events.log")
    summary_path = os.path.join(out_dir, "server2", "summary.json")
    starts = []
    try:
        with open(events_path, encoding="utf-8-sig") as f:
            for line_number, line in enumerate(f, 1):
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    errors.append(f"server2 events.log has invalid JSON at line {line_number}")
                    continue
                if not isinstance(event, dict):
                    errors.append(f"server2 events.log entry at line {line_number} is not an object")
                    continue
                if event.get("ev") == "start":
                    starts.append(event)
    except OSError:
        errors.append("server2 events.log is missing or unreadable")
    if not starts:
        errors.append("server restart did not record a start/recovery event")
    else:
        recovery_s = starts[-1].get("recovery_s")
        try:
            if not math.isfinite(float(recovery_s)) or float(recovery_s) < 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append("server restart event has no valid recovery_s measurement")
    if not os.path.isfile(summary_path):
        errors.append("server2 summary.json is missing; shutdown/recovery was not recorded")
    else:
        try:
            with open(summary_path, encoding="utf-8") as f:
                summary = json.load(f)
            if not isinstance(summary, dict):
                raise ValueError("summary must be a JSON object")
            counters = summary.get("counters")
            if not isinstance(counters, dict):
                errors.append("server2 summary has no counters object")
            else:
                server_errors = counters.get("errors")
                if isinstance(server_errors, bool) or not isinstance(server_errors, int) or server_errors < 0:
                    errors.append("server2 summary has an invalid errors counter")
                elif server_errors:
                    errors.append(f"restarted server recorded {server_errors} server errors")
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            errors.append(f"server2 summary.json: {exc}")
    return errors


def validate_workload(out_dir, expected_by_group, submit_by_group, require_recovery=False,
                      runner_errors=None):
    """Return a workload-completion report; database correctness is not included."""
    expected_ids = set().union(*expected_by_group.values()) if expected_by_group else set()
    submit_ids_expected = set().union(*submit_by_group.values()) if submit_by_group else set()
    report = {
        "validation_version": VALIDATION_VERSION,
        "configured_students": len(expected_ids),
        "configured_submission_students": len(submit_ids_expected),
        "login_only_students": len(expected_ids - submit_ids_expected),
        "successful_login_rows": 0,
        "unique_successful_logins": 0,
        "missing_login_students": [],
        "successful_submission_rows": 0,
        "unique_successful_submissions": 0,
        "submission_check": "required" if submit_ids_expected else "not_required_login_only",
        "missing_submission_students": [],
        "unexpected_submission_students": [],
        "gave_up_requests": 0,
        "gave_up_clients": 0,
        "gave_up_student_ids": [],
        "failed_data_operation_clients": 0,
        "timer_inconsistencies": 0,
        "successful_reconnects": 0,
        "lost_on_resume": 0,
        "recovery_errors": [],
        "runner_errors": list(runner_errors or []),
        "validation_errors": [],
        "database_correctness": "reported separately in verify.json",
        "PASS": False,
    }

    login_ids = set()
    submit_ids = set()
    gave_up_ids = set()
    failed_data_ids = set()
    failed_request_rows = 0
    successful_login_rows = 0
    successful_submit_rows = 0
    for name, group_ids in expected_by_group.items():
        folder = os.path.join(out_dir, name)
        request_path = os.path.join(folder, "requests.csv")
        summary_path = os.path.join(folder, "summary.json")
        if not os.path.isfile(request_path):
            report["validation_errors"].append(f"load-generator request log is missing: {request_path}")
        else:
            (logins, submits, gaveups, failed_data, failed_rows,
             login_rows, submit_rows) = _read_requests(request_path, group_ids, report)
            login_ids.update(logins)
            submit_ids.update(submits)
            gave_up_ids.update(gaveups)
            failed_data_ids.update(failed_data)
            failed_request_rows += failed_rows
            successful_login_rows += login_rows
            successful_submit_rows += submit_rows

        if not os.path.isfile(summary_path):
            report["validation_errors"].append(f"load-generator summary is missing: {summary_path}")
            continue
        try:
            with open(summary_path, encoding="utf-8") as f:
                summary = json.load(f)
            if not isinstance(summary, dict):
                raise ValueError("summary must be a JSON object")
            counters = summary.get("counters")
            if not isinstance(counters, dict):
                raise ValueError("summary has no counters object")
            configured = summary.get("clients")
            if configured != len(group_ids):
                report["validation_errors"].append(
                    f"{name} summary client count {configured!r} does not match configured {len(group_ids)}")
            config = summary.get("config", {})
            if not isinstance(config, dict):
                raise ValueError("summary has an invalid config object")
            try:
                summary_ids = {f"s{int(config.get('id_offset', 0)) + i:05d}"
                               for i in range(int(configured))}
            except (TypeError, ValueError):
                summary_ids = set()
            if summary_ids != group_ids:
                report["validation_errors"].append(
                    f"{name} summary student IDs do not match the trial configuration")
            for counter in ("gave_up", "timer_inconsistent", "lost_on_resume", "reconnects"):
                value = counters.get(counter)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    report["validation_errors"].append(f"{name} summary has invalid {counter} counter")
                    value = 0
                if counter == "gave_up":
                    report["gave_up_requests"] += value
                elif counter == "timer_inconsistent":
                    report["timer_inconsistencies"] += value
                elif counter == "lost_on_resume":
                    report["lost_on_resume"] += value
                elif counter == "reconnects":
                    report["successful_reconnects"] += value
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            report["validation_errors"].append(f"{summary_path}: {exc}")

    report["unique_successful_logins"] = len(login_ids)
    report["successful_login_rows"] = successful_login_rows
    report["successful_submission_rows"] = successful_submit_rows
    report["unique_successful_submissions"] = len(submit_ids)
    report["missing_login_students"] = sorted(expected_ids - login_ids)
    report["missing_submission_students"] = sorted(submit_ids_expected - submit_ids)
    report["unexpected_submission_students"] = sorted(submit_ids - submit_ids_expected)
    report["gave_up_clients"] = len(gave_up_ids)
    report["gave_up_student_ids"] = sorted(gave_up_ids)
    report["failed_data_operation_clients"] = len(failed_data_ids)
    if report["gave_up_requests"] != failed_request_rows:
        report["validation_errors"].append(
            "gave_up summary counter does not match failed request rows")

    if require_recovery:
        report["recovery_errors"].extend(_server_recovery_errors(out_dir))
        if report["lost_on_resume"]:
            report["recovery_errors"].append(
                f"{report['lost_on_resume']} acknowledged saves were missing after RESUME")
        if report["successful_reconnects"] == 0:
            report["recovery_errors"].append("no successful client reconnects were recorded")

    report["PASS"] = (
        not report["missing_login_students"]
        and not report["missing_submission_students"]
        and not report["unexpected_submission_students"]
        and report["gave_up_requests"] == 0
        and report["timer_inconsistencies"] == 0
        and report["lost_on_resume"] == 0
        and report["failed_data_operation_clients"] == 0
        and not report["recovery_errors"]
        and not report["runner_errors"]
        and not report["validation_errors"]
    )
    return report
