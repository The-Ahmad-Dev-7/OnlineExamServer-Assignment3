"""Regression tests for correctness, aggregation, runner safety, and Windows probes."""

import csv
import io
import json
import math
import os
import socket
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from analysis import capacity_model, verify, workload
from experiments import experiments, runner
from loadgen import loadgen
from server import metrics
from server import protocol as exam_protocol

try:
    from analysis import process as graph_process
except ImportError:  # graphs are optional when numpy/matplotlib are not installed
    graph_process = None


def create_test_db(path):
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE answers (student_id TEXT, qid INTEGER, seq INTEGER)")
        db.execute("CREATE TABLE submissions (student_id TEXT)")
    finally:
        db.close()


class TimerObservationTests(unittest.TestCase):
    def setUp(self):
        self.recorder = loadgen.Recorder()
        config = SimpleNamespace(timer_tolerance=2.0)
        self.student = loadgen.Student(0, "s00000", config, self.recorder, None, None)

    def observe(self, started, received, remaining_ms):
        self.student._check_timer(
            {"remaining_ms": remaining_ms}, started, received, "SAVE"
        )

    def test_commit_and_receive_delay_does_not_move_deadline(self):
        self.observe(10.0, 10.010, 25000)
        self.observe(29.0, 33.250, 5998)
        self.observe(34.0, 34.010, 999)
        self.assertEqual(self.recorder.counters["timer_inconsistent"], 0)
        self.assertAlmostEqual(self.student.end_local, 35.010)
        self.assertEqual([row[-1] for row in self.recorder.timers], [0, 0, 0])

    def test_genuine_deadline_change_still_fails_with_the_same_tolerance(self):
        self.observe(10.0, 10.010, 25000)
        self.observe(20.0, 20.010, 18000)
        self.assertEqual(self.recorder.counters["timer_inconsistent"], 1)
        self.assertEqual(self.recorder.timers[-1][-1], 1)
        self.assertAlmostEqual(self.student.end_local, 35.011)

    def test_zero_remaining_is_valid_after_expiry_but_not_before(self):
        self.observe(10.0, 10.010, 25000)
        self.observe(32.0, 32.010, 0)
        self.observe(35.1, 35.110, 0)
        self.assertEqual([row[-1] for row in self.recorder.timers], [0, 1, 0])

    def test_negative_timer_value_is_inconsistent(self):
        self.observe(10.0, 10.010, -1)
        self.assertEqual(self.recorder.counters["timer_inconsistent"], 1)
        self.assertEqual(self.recorder.timers[-1][-2:], (-1, 1))


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def temporary_directory():
    return tempfile.TemporaryDirectory(dir=runner.ROOT)


class VerifyRegressionTests(unittest.TestCase):
    def test_missing_ack_logs_cannot_pass(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            os.makedirs(runs)
            create_test_db(db)

            result = verify.verify_runs(db, runs)

            self.assertFalse(result["PASS"])
            self.assertEqual(result["acked_files"], 0)
            self.assertTrue(result["ack_log_errors"])

    def test_runner_child_log_without_csv_is_incomplete(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            os.makedirs(os.path.join(runs, "server"))
            Path(runs, "lab.stdout").touch()
            Path(runs, "server", "server.stdout").touch()
            create_test_db(db)

            result = verify.verify_runs(db, runs)

            self.assertFalse(result["PASS"])
            self.assertTrue(any("missing acked.csv" in error
                                for error in result["ack_log_errors"]))

    def test_header_only_ack_file_is_valid_for_login_only_run(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            os.makedirs(os.path.join(runs, "lab"))
            create_test_db(db)
            write_csv(os.path.join(runs, "lab", "requests.csv"),
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"], [])
            write_csv(os.path.join(runs, "lab", "connects.csv"),
                      ["sid", "group", "start_ts", "setup_ms", "ok", "error"], [])
            write_csv(os.path.join(runs, "lab", "acked.csv"),
                      ["sid", "kind", "qid", "seq"], [])

            result = verify.verify_runs(db, runs)

            self.assertTrue(result["PASS"])
            self.assertEqual(result["acked_files"], 1)

    def test_acknowledged_save_must_be_logged_and_stored(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            folder = os.path.join(runs, "lab")
            os.makedirs(folder)
            create_test_db(db)
            conn = sqlite3.connect(db)
            try:
                conn.execute("INSERT INTO answers VALUES (?, ?, ?)", ("s00001", 2, 3))
                conn.commit()
            finally:
                conn.close()
            write_csv(os.path.join(folder, "requests.csv"),
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"],
                      [["s00001", "lab", "SAVE", 1, 5, 1, "ok"]])
            write_csv(os.path.join(folder, "connects.csv"),
                      ["sid", "group", "start_ts", "setup_ms", "ok", "error"], [])
            write_csv(os.path.join(folder, "acked.csv"),
                      ["sid", "kind", "qid", "seq"], [["s00001", "SAVE", 2, 3]])

            result = verify.verify_runs(db, runs)

            self.assertTrue(result["PASS"])
            self.assertEqual(result["acked_saves"], 1)

    def test_malformed_ack_log_fails_closed(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            os.makedirs(os.path.join(runs, "lab"))
            create_test_db(db)
            write_csv(os.path.join(runs, "lab", "requests.csv"),
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"], [])
            write_csv(os.path.join(runs, "lab", "connects.csv"),
                      ["sid", "group", "start_ts", "setup_ms", "ok", "error"], [])
            write_csv(os.path.join(runs, "lab", "acked.csv"), ["sid", "kind"], [])

            result = verify.verify_runs(db, runs)

            self.assertFalse(result["PASS"])
            self.assertTrue(any("missing columns" in error for error in result["ack_log_errors"]))

    def test_every_loadgen_group_must_have_its_own_ack_log(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            create_test_db(db)
            for name in ("lab", "mobile"):
                folder = os.path.join(runs, name)
                os.makedirs(folder)
                write_csv(os.path.join(folder, "requests.csv"), ["sid", "type", "result"], [])
                write_csv(os.path.join(folder, "connects.csv"), ["sid", "ok"], [])
            write_csv(os.path.join(runs, "lab", "acked.csv"),
                      ["sid", "kind", "qid", "seq"], [])

            result = verify.verify_runs(db, runs)

            self.assertFalse(result["PASS"])
            self.assertTrue(any("mobile" in error and "missing acked.csv" in error
                                for error in result["ack_log_errors"]))

    def test_empty_ack_log_cannot_hide_successful_save_records(self):
        with temporary_directory() as temp:
            db = os.path.join(temp, "exam.db")
            runs = os.path.join(temp, "runs")
            folder = os.path.join(runs, "lab")
            os.makedirs(folder)
            create_test_db(db)
            write_csv(os.path.join(folder, "requests.csv"),
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"],
                      [["s00001", "lab", "SAVE", 1, 5, 1, "ok"]])
            write_csv(os.path.join(folder, "connects.csv"),
                      ["sid", "group", "start_ts", "setup_ms", "ok", "error"], [])
            write_csv(os.path.join(folder, "acked.csv"),
                      ["sid", "kind", "qid", "seq"], [])

            result = verify.verify_runs(db, runs)

            self.assertFalse(result["PASS"])
            self.assertTrue(any("count does not match" in error
                                for error in result["ack_log_errors"]))


class DisconnectProbabilityTests(unittest.TestCase):
    def test_percentage_is_converted_to_compounding_interval_probability(self):
        one_second = loadgen.disconnect_probability(5, 1)
        self.assertAlmostEqual(one_second, 1 - 0.95 ** (1 / 60))
        self.assertAlmostEqual(1 - (1 - one_second) ** 60, 0.05)
        self.assertEqual(loadgen.disconnect_probability(0, 60), 0.0)
        self.assertEqual(loadgen.disconnect_probability(5, 0), 0.0)

    def test_disconnect_probability_range_is_validated(self):
        for probability in (-0.1, 100.1):
            with self.assertRaises(ValueError):
                loadgen.disconnect_probability(probability, 1)


class RunnerRegressionTests(unittest.TestCase):
    class FakeProcess:
        def __init__(self, wait_result=0):
            self.returncode = None
            self.wait_result = wait_result
            self.terminated = False
            self.killed = False
            self.signals = []

        def poll(self):
            return self.returncode

        def terminate(self):
            self.terminated = True
            self.returncode = 0

        def kill(self):
            self.killed = True
            self.returncode = -9

        def send_signal(self, signal):
            self.signals.append(signal)
            self.returncode = 0

        def wait(self, timeout=None):
            if self.returncode is None:
                self.returncode = self.wait_result
            return self.returncode

    def test_existing_run_output_is_never_reused(self):
        with temporary_directory() as temp:
            Path(temp, "evidence.csv").write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                runner.require_fresh_directory(temp)
            self.assertEqual(Path(temp, "evidence.csv").read_text(encoding="utf-8"), "keep")

    def test_startup_failure_stops_and_reaps_server(self):
        with temporary_directory() as temp:
            server = self.FakeProcess()
            cfg = {"out": os.path.join(temp, "trial"), "version": "v3", "port": 0,
                   "server_args": [], "loadgens": [{"name": "lg", "args": [
                       "--clients", "1", "--id-offset", "0"]}]}
            with mock.patch.object(runner, "start_server", return_value=server), \
                    mock.patch.object(runner, "wait_for_port", return_value=False):
                with self.assertRaisesRegex(RuntimeError, "readiness"):
                    runner.run_trial(cfg)
            self.assertTrue(server.terminated or server.signals)
            self.assertEqual(server.returncode, 0)

    def test_nonzero_loadgen_exit_fails_and_stops_server(self):
        with temporary_directory() as temp:
            server = self.FakeProcess()
            loadgen_process = self.FakeProcess(wait_result=7)
            cfg = {"out": os.path.join(temp, "trial"), "version": "v3", "port": 5050,
                   "server_args": [], "loadgens": [{"name": "lg", "args": [
                       "--clients", "1", "--id-offset", "0"]}]}
            with mock.patch.object(runner, "start_server", return_value=server), \
                    mock.patch.object(runner, "wait_for_port", return_value=True), \
                    mock.patch.object(runner.subprocess, "Popen", return_value=loadgen_process), \
                    mock.patch.object(runner.subprocess, "run") as verify_run:
                with self.assertRaisesRegex(RuntimeError, "load generator exited"):
                    runner.run_trial(cfg)
            verify_run.assert_not_called()
            self.assertTrue(server.terminated or server.signals)
            self.assertEqual(server.returncode, 0)

    def test_server_exit_before_load_completion_is_rejected(self):
        with temporary_directory() as temp:
            server = self.FakeProcess()
            server.returncode = 9
            loadgen_process = self.FakeProcess(wait_result=0)
            cfg = {"out": os.path.join(temp, "trial"), "version": "v3", "port": 5050,
                   "server_args": [], "loadgens": [{"name": "lg", "args": [
                       "--clients", "1", "--id-offset", "0"]}]}
            with mock.patch.object(runner, "start_server", return_value=server), \
                    mock.patch.object(runner, "wait_for_port", return_value=True), \
                    mock.patch.object(runner.subprocess, "Popen", return_value=loadgen_process):
                with self.assertRaisesRegex(RuntimeError, "server exited early"):
                    runner.run_trial(cfg)

    @unittest.skipUnless(sys.platform == "win32", "Windows stdin shutdown path")
    def test_windows_v1_graceful_shutdown_closes_resources_and_exits_zero(self):
        with temporary_directory() as temp:
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            out = os.path.join(temp, "server")
            process = runner.start_server(
                "v1", out, ["--reset", "--exam-duration", "30"], port,
                os.path.join(temp, "exam.db"), os.path.join(temp, "exam.json"))
            try:
                self.assertTrue(runner.wait_for_port("127.0.0.1", port, timeout=10,
                                                     process=process))
                self.assertEqual(runner.stop_process(process, timeout=5), 0)
                self.assertTrue(Path(out, "summary.json").is_file())
                self.assertTrue(Path(out, "metrics.csv").is_file())
            finally:
                runner.stop_process(process, force=True)

    @unittest.skipUnless(sys.platform == "win32", "Windows stdin shutdown path")
    def test_windows_exam_tcp_request_cannot_trigger_private_stop_command(self):
        with temporary_directory() as temp:
            for version in ("v1", "v3"):
                with self.subTest(version=version):
                    with socket.socket() as probe:
                        probe.bind(("127.0.0.1", 0))
                        port = probe.getsockname()[1]
                    out = os.path.join(temp, version)
                    process = runner.start_server(
                        version, out, ["--reset", "--exam-duration", "30"], port,
                        os.path.join(temp, version + ".db"),
                        os.path.join(temp, version + ".json"))
                    try:
                        self.assertTrue(runner.wait_for_port("127.0.0.1", port, timeout=10,
                                                             process=process))
                        with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                            client.settimeout(5)
                            exam_protocol.send_frame(client, {"type": "STOP"})
                            reply = exam_protocol.recv_frame(client)
                        self.assertEqual(reply.get("type"), "ERR")
                        self.assertIsNone(process.poll(), "TCP request stopped the server")
                        self.assertEqual(runner.stop_process(process, timeout=5), 0)
                    finally:
                        runner.stop_process(process, force=True)


class WorkloadValidationTests(unittest.TestCase):
    def write_group(self, out, clients=2, offset=0, only_login=False,
                    requests=None, counters=None):
        folder = Path(out, "lab")
        folder.mkdir(parents=True)
        rows = requests if requests is not None else [
            [f"s{offset:05d}", "lab", "LOGIN", 100.0, 5, 1, "ok"],
            [f"s{offset + 1:05d}", "lab", "LOGIN", 100.1, 5, 1, "ok"],
            [f"s{offset:05d}", "lab", "SUBMIT", 160.0, 5, 1, "ok"],
            [f"s{offset + 1:05d}", "lab", "SUBMIT", 160.1, 5, 1, "ok"],
        ]
        write_csv(folder / "requests.csv",
                  ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"], rows)
        config = {"clients": clients, "id_offset": offset, "only_login": only_login}
        with open(folder / "summary.json", "w", encoding="utf-8") as f:
            json.dump({"clients": clients, "config": config,
                       "counters": counters or {"gave_up": 0, "timer_inconsistent": 0,
                                                 "lost_on_resume": 0, "reconnects": 0}}, f)
        args = ["--clients", str(clients), "--id-offset", str(offset)]
        if only_login:
            args.append("--only-login")
        return workload.configured_student_plan([{"name": "lab", "args": args}])

    def test_all_configured_students_must_login_and_submit(self):
        with temporary_directory() as temp:
            expected, submits = self.write_group(temp)

            report = workload.validate_workload(temp, expected, submits)

            self.assertTrue(report["PASS"])
            self.assertEqual(report["successful_login_rows"], 2)
            self.assertEqual(report["successful_submission_rows"], 2)
            self.assertEqual(report["unique_successful_logins"], 2)
            self.assertEqual(report["unique_successful_submissions"], 2)
            self.assertEqual(report["database_correctness"],
                             "reported separately in verify.json")

    def test_e2_login_only_does_not_require_submissions(self):
        with temporary_directory() as temp:
            rows = [[f"s{i:05d}", "lab", "LOGIN", 100 + i, 5, 1, "ok"]
                    for i in range(2)]
            expected, submits = self.write_group(temp, only_login=True, requests=rows)

            report = workload.validate_workload(temp, expected, submits)

            self.assertTrue(report["PASS"])
            self.assertEqual(report["submission_check"], "not_required_login_only")
            self.assertEqual(report["missing_submission_students"], [])

    def test_giveups_missing_clients_and_timer_inconsistencies_fail(self):
        with temporary_directory() as temp:
            rows = [
                ["s00000", "lab", "LOGIN", 100, 5, 1, "ok"],
                ["s00000", "lab", "SUBMIT", 160, 5, 3, "fail"],
            ]
            expected, submits = self.write_group(
                temp, requests=rows,
                counters={"gave_up": 1, "timer_inconsistent": 2,
                          "lost_on_resume": 0, "reconnects": 0})

            report = workload.validate_workload(temp, expected, submits)

            self.assertFalse(report["PASS"])
            self.assertEqual(report["gave_up_requests"], 1)
            self.assertEqual(report["gave_up_clients"], 1)
            self.assertEqual(report["missing_login_students"], ["s00001"])
            self.assertEqual(report["missing_submission_students"], ["s00000", "s00001"])
            self.assertEqual(report["timer_inconsistencies"], 2)

    def test_recovery_requires_start_record_summary_and_successful_resume(self):
        with temporary_directory() as temp:
            expected, submits = self.write_group(temp)
            server2 = Path(temp, "server2")
            server2.mkdir()
            Path(server2, "events.log").write_text(
                json.dumps({"ev": "start", "recovery_s": 0.025}) + "\n", encoding="utf-8")
            Path(server2, "summary.json").write_text(
                json.dumps({"counters": {"errors": 0}}), encoding="utf-8")
            folder = Path(temp, "lab")
            summary = json.loads(Path(folder, "summary.json").read_text(encoding="utf-8"))
            summary["counters"]["reconnects"] = 1
            Path(folder, "summary.json").write_text(json.dumps(summary), encoding="utf-8")

            self.assertTrue(workload.validate_workload(
                temp, expected, submits, require_recovery=True)["PASS"])
            failed = workload.validate_workload(
                temp, expected, submits, require_recovery=True,
                runner_errors=["forced validation error"])
            self.assertFalse(failed["PASS"])
            self.assertIn("forced validation error", failed["runner_errors"])

    def test_runner_writes_database_and_workload_reports_independently(self):
        with temporary_directory() as temp:
            server = RunnerRegressionTests.FakeProcess()
            loadgen_process = RunnerRegressionTests.FakeProcess(wait_result=0)
            cfg = {"out": os.path.join(temp, "trial"), "version": "v3", "port": 5050,
                   "server_args": [], "loadgens": [{"name": "lab", "args": [
                       "--clients", "1", "--id-offset", "0"]}]}

            def failed_database_check(command, **_kwargs):
                report_path = command[command.index("--report") + 1]
                report = {"PASS": False, "ack_log_errors": ["test failure"]}
                Path(report_path).write_text(json.dumps(report), encoding="utf-8")
                return mock.Mock(returncode=1, stdout=json.dumps(report), stderr="")

            with mock.patch.object(runner, "start_server", return_value=server), \
                    mock.patch.object(runner, "wait_for_port", return_value=True), \
                    mock.patch.object(runner.subprocess, "Popen", return_value=loadgen_process), \
                    mock.patch.object(runner.subprocess, "run", side_effect=failed_database_check), \
                    mock.patch.object(runner.time, "sleep"), \
                    mock.patch("sys.stdout", io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "database correctness.*workload completion"):
                    runner.run_trial(cfg)

            trial = Path(cfg["out"])
            self.assertEqual(json.loads(Path(trial, "verify.json").read_text())["PASS"], False)
            workload_report = json.loads(Path(trial, "workload.json").read_text())
            self.assertFalse(workload_report["PASS"])
            self.assertTrue(workload_report["validation_errors"])
            self.assertEqual(json.loads(Path(trial, "run_manifest.json").read_text())[
                "result_classification"], "post-correction")


class AggregationRegressionTests(unittest.TestCase):
    def test_latency_percentiles_pool_raw_requests_and_compute_fairness(self):
        with temporary_directory() as temp:
            for name, offset, latencies, saves in (
                    ("lab", 0, [1, 2, 3], [("s00000", "SAVE", 1, 1)]),
                    ("mobile", 2, [100, 101, 102],
                     [("s00002", "SAVE", 1, 1), ("s00002", "SAVE", 1, 2)])):
                folder = os.path.join(temp, name)
                os.makedirs(folder)
                with open(os.path.join(folder, "summary.json"), "w", encoding="utf-8") as f:
                    json.dump({"clients": 2, "config": {"clients": 2, "id_offset": offset},
                               "counters": {"gave_up": 0}}, f)
                write_csv(os.path.join(folder, "requests.csv"),
                          ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"],
                          [[f"s{offset:05d}", name, "SAVE", i, value, 1, "ok"]
                           for i, value in enumerate(latencies)])
                write_csv(os.path.join(folder, "acked.csv"),
                          ["sid", "kind", "qid", "seq"], saves)
            with open(os.path.join(temp, "verify.json"), "w", encoding="utf-8") as f:
                json.dump({"PASS": True, "lost_saves": 0, "lost_submits": 0,
                           "duplicate_answer_rows": 0, "duplicate_submissions": 0}, f)

            result = experiments.read_trial(temp)

            self.assertEqual(result["SAVE_p95_ms"], 101.75)
            self.assertEqual(result["SAVE_p99_ms"], 101.95)
            self.assertEqual(result["SAVE_mean_ms"], 51.5)
            self.assertEqual(result["mean_request_latency_ms"], 51.5)
            self.assertEqual(result["successful_requests"], 6)
            self.assertEqual(result["successful_submissions"], 0)
            self.assertIsNone(result["login_to_final_submit_s"])
            self.assertIsNone(result["submission_spike_completion_s"])
            self.assertAlmostEqual(result["measured_throughput_rps"], 6 / 2.102, places=3)
            self.assertEqual(result["fairness_jain_save_acks"], 0.45)

    def test_submission_count_and_completion_time_use_successful_raw_rows(self):
        with temporary_directory() as temp:
            folder = Path(temp, "lab")
            folder.mkdir()
            with open(folder / "summary.json", "w", encoding="utf-8") as f:
                json.dump({"clients": 2, "config": {"clients": 2, "id_offset": 0,
                                                        "only_login": False},
                           "counters": {"gave_up": 0}}, f)
            write_csv(folder / "requests.csv",
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"],
                      [["s00000", "lab", "LOGIN", 100, 50, 1, "ok"],
                       ["s00001", "lab", "LOGIN", 100.1, 50, 1, "ok"],
                       ["s00001", "lab", "SUBMIT", 100.15, 25, 1, "fail"],
                       ["s00000", "lab", "SUBMIT", 100.2, 80, 1, "ok"],
                       ["s00001", "lab", "SUBMIT", 100.25, 50, 1, "ok"]])
            with open(temp + "/verify.json", "w", encoding="utf-8") as f:
                json.dump({"PASS": True, "lost_saves": 0, "lost_submits": 0,
                           "duplicate_answer_rows": 0, "duplicate_submissions": 0}, f)

            result = experiments.read_trial(temp)

            self.assertEqual(result["successful_logins"], 2)
            self.assertEqual(result["successful_submissions"], 2)
            self.assertEqual(result["unique_successful_submissions"], 2)
            self.assertEqual(result["mean_request_latency_ms"], 57.5)
            self.assertEqual(result["login_to_final_submit_s"], 0.3)
            self.assertEqual(result["submission_spike_completion_s"], 0.15)
            self.assertAlmostEqual(result["measured_throughput_rps"], 4 / 0.3, places=3)

    def test_headings_use_actual_e1_and_e4_client_counts(self):
        e1 = dict(experiments.E1(120, 5050, 1))
        e4 = dict(experiments.E4(800, 5050, 1))

        self.assertEqual(experiments.configured_client_total(e1["v1_50"]), 50)
        self.assertEqual(experiments.configured_client_total(e1["v3_120"]), 120)
        self.assertEqual(experiments.configured_client_total(e4["persistent"]), 400)

    def test_single_repetition_has_no_confidence_interval(self):
        self.assertEqual(experiments.ci95([12.5]), (12.5, None, 1))
        self.assertEqual(experiments.t95(2), 12.706)
        mean, halfwidth, n = experiments.ci95([1, 3])
        self.assertEqual((mean, n), (2.0, 2))
        self.assertGreater(halfwidth, 0)

    def test_confidence_interval_filters_missing_and_nonfinite_values(self):
        self.assertEqual(experiments.ci95([None, float("nan")]), (None, None, 0))


class CapacityModelRegressionTests(unittest.TestCase):
    def test_syn_loss_delay_is_conditional_on_success(self):
        delay, fail = capacity_model.syn_loss_delay(0, rtt_ms=20)
        self.assertAlmostEqual(delay, 0.020)
        self.assertEqual(fail, 0)
        delay, fail = capacity_model.syn_loss_delay(0.5, schedule=(1,), rtt_ms=20)
        self.assertAlmostEqual(delay, (0.5 * 0.020 + 0.25 * 1.020) / 0.75)
        self.assertAlmostEqual(fail, 0.25)
        self.assertEqual(capacity_model.syn_loss_delay(1)[0], None)

    def test_capacity_model_rejects_invalid_queue_and_worker_inputs(self):
        with self.assertRaises(ValueError):
            capacity_model.mmc(1, 1, 0)
        with self.assertRaises(ValueError):
            capacity_model.queue_sizing(10, 0, 1)
        with self.assertRaises(ValueError):
            capacity_model.syn_loss_delay(1.1)


class PlotRegressionTests(unittest.TestCase):
    @unittest.skipIf(graph_process is None, "numpy and matplotlib are optional graph dependencies")
    def test_empty_latency_cdf_does_not_create_an_empty_legend_figure(self):
        with temporary_directory() as temp:
            lg_dir = os.path.join(temp, "lab")
            os.makedirs(lg_dir)
            write_csv(os.path.join(lg_dir, "requests.csv"),
                      ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"], [])
            out = os.path.join(temp, "latency.png")

            created = graph_process.latency_cdf([lg_dir], out, "test")

            self.assertFalse(created)
            self.assertFalse(os.path.exists(out))

    @unittest.skipIf(graph_process is None, "numpy and matplotlib are optional graph dependencies")
    def test_single_rep_bar_chart_accepts_unavailable_ci(self):
        with temporary_directory() as temp:
            table = os.path.join(temp, "table.csv")
            write_csv(table, ["config", "metric", "mean", "ci95_halfwidth", "n"],
                      [["only", "SAVE_p95_ms", 10, "", 1]])
            out = os.path.join(temp, "bar.png")

            graph_process.bar_from_table(table, "SAVE_p95_ms", out, "ms")

            self.assertTrue(os.path.isfile(out))

    @unittest.skipIf(graph_process is None, "numpy and matplotlib are optional graph dependencies")
    def test_nonnegative_metric_graph_labels_ci_and_clips_physical_axis_at_zero(self):
        with temporary_directory() as temp:
            table = os.path.join(temp, "table.csv")
            write_csv(table, ["config", "metric", "mean", "ci95_halfwidth", "n"],
                      [["smoke", "SAVE_p99_ms", 10, 30, 2]])
            captured = {}

            original_subplots = graph_process.plt.subplots

            def capture_figure(*args, **kwargs):
                figure, axes = original_subplots(*args, **kwargs)
                captured["axes"] = axes
                captured["figure"] = figure
                return figure, axes

            out = os.path.join(temp, "bar.png")
            with mock.patch.object(graph_process.plt, "subplots", side_effect=capture_figure):
                graph_process.bar_from_table(table, "SAVE_p99_ms", out, "ms")

            self.assertTrue(os.path.isfile(out))
            axes = captured["axes"]
            self.assertEqual(axes.get_ylim()[0], 0)
            legend = axes.get_legend()
            self.assertIsNotNone(legend)
            self.assertEqual({item.get_text() for item in legend.get_texts()},
                             {"mean", "95% Student-t CI"})
            self.assertTrue(any("clipped" in item.get_text()
                                for item in captured["figure"].texts))

    @unittest.skipUnless(sys.platform == "win32", "Windows resource APIs only")
    def test_windows_process_memory_handles_and_tcp_probes_return_counts(self):
        cpu_probe = object.__new__(metrics.Metrics)
        cpu_probe._last_cpu = os.times()
        cpu_probe._last_wall = 0
        self.assertIsInstance(cpu_probe._cpu_pct(), float)
        self.assertGreater(metrics.read_rss_mb(), 0)
        self.assertGreater(metrics.count_open_handles(), 0)
        inuse, time_wait = metrics.read_windows_tcp_counts()
        self.assertIsInstance(inuse, int)
        self.assertIsInstance(time_wait, int)
        self.assertGreaterEqual(inuse, time_wait)


if __name__ == "__main__":
    unittest.main()
