"""Run one isolated trial and verify its recorded results.

Each trial writes to a new output directory. Existing trial data is never
truncated by this runner, and all child processes are checked and reaped.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time

from analysis.workload import VALIDATION_VERSION, configured_student_plan, validate_workload

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def project_path(path):
    """Resolve relative run paths from the project root."""
    resolved = os.path.abspath(path if os.path.isabs(path) else os.path.join(ROOT, path))
    if os.name == "nt" and os.path.splitdrive(resolved)[0].casefold() != \
            os.path.splitdrive(ROOT)[0].casefold():
        raise ValueError(f"project output must stay on the project drive: {ROOT}")
    return resolved


def require_fresh_directory(path):
    """Allow a missing or empty directory, never an existing result set."""
    if os.path.exists(path):
        if not os.path.isdir(path):
            raise FileExistsError(f"output path exists and is not a directory: {path}")
        if os.listdir(path):
            raise FileExistsError(f"refusing to overwrite existing run output: {path}")
    else:
        os.makedirs(path)


def wait_for_port(host, port, timeout=15, process=None):
    import socket

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if process is not None and process.poll() is not None:
            return False
        try:
            with socket.create_connection((host, port), 1):
                return process is None or process.poll() is None
        except OSError:
            time.sleep(0.1)
    return False


def start_server(version, out, extra, port, db, exam_file, host="127.0.0.1"):
    mod = {"v1": "server.server_threaded", "v3": "server.server_async"}[version]
    out = project_path(out)
    os.makedirs(out, exist_ok=True)
    cmd = [PY, "-m", mod, "--host", host, "--port", str(port), "--out", out,
           "--db", db, "--exam-file", exam_file] + list(extra)
    # Exclusive creation makes a duplicate server log a clear startup failure.
    popen_options = {}
    if os.name == "nt":
        popen_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        control_env = os.environ.copy()
        control_env["EXAM_SERVER_CONTROL_STDIN"] = "1"
        popen_options["stdin"] = subprocess.PIPE
        popen_options["env"] = control_env
    with open(os.path.join(out, "server.stdout"), "x", encoding="utf-8") as log:
        return subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                **popen_options)


def stop_process(process, timeout=10, force=False):
    """Stop and reap a child process, escalating to kill when needed."""
    if process is None:
        return None
    if process.poll() is not None:
        return process.returncode
    try:
        if force:
            process.kill()
        elif os.name == "nt" and getattr(process, "stdin", None) is not None:
            control_pipe = process.stdin
            try:
                control_pipe.write(b"STOP\n")
                control_pipe.flush()
            except (OSError, ValueError):
                if hasattr(signal, "CTRL_BREAK_EVENT"):
                    process.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    process.terminate()
            finally:
                control_pipe.close()
        elif os.name == "nt" and hasattr(signal, "CTRL_BREAK_EVENT"):
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.terminate()
    except OSError:
        pass
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        return process.wait()


def _start_loadgen(cfg, out, port, host, index):
    lg_out = project_path(os.path.join(out, cfg.get("name", f"lg{index}")))
    require_fresh_directory(lg_out)
    cmd = [PY, "-m", "loadgen.loadgen", "--server", f"{host}:{port}", "--out", lg_out]
    cmd.extend(cfg["args"])
    log_path = lg_out + ".stdout"
    popen_options = {}
    if os.name == "nt":
        popen_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    with open(log_path, "x", encoding="utf-8") as log:
        return subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                **popen_options)


def run_trial(cfg):
    out = project_path(cfg["out"])
    expected_by_group, submit_by_group = configured_student_plan(cfg.get("loadgens", []))
    require_fresh_directory(out)
    manifest = {
        "result_classification": "post-correction",
        "validation_version": VALIDATION_VERSION,
        "config": cfg,
    }
    with open(os.path.join(out, "run_manifest.json"), "x", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    host = cfg.get("server_host", "127.0.0.1")
    bind_host = cfg.get("server_bind_host", "127.0.0.1")
    port = cfg["port"]
    db = os.path.join(out, "exam.db")
    exam_file = os.path.join(out, "exam.json")
    server_args = cfg.get("server_args", [])
    loadgens = []
    servers = []
    active_server = None
    crashed_servers = set()

    try:
        active_server = start_server(
            cfg["version"], os.path.join(out, "server"),
            server_args + ["--reset"], port, db, exam_file, bind_host)
        servers.append(active_server)
        if not wait_for_port(host, port, process=active_server):
            raise RuntimeError("server failed readiness validation")

        for i, lg in enumerate(cfg["loadgens"]):
            loadgens.append(_start_loadgen(lg, out, port, host, i))

        crash_at = cfg.get("crash_at")
        if crash_at is not None:
            time.sleep(crash_at)
            stop_process(active_server, force=True)
            crashed_servers.add(active_server)
            time.sleep(cfg.get("crash_down_s", 3))
            active_server = start_server(
                cfg["version"], os.path.join(out, "server2"), server_args,
                port, db, exam_file, bind_host)
            servers.append(active_server)
            if not wait_for_port(host, port, timeout=20, process=active_server):
                raise RuntimeError("restarted server failed readiness validation")

        timeout = cfg.get("loadgen_timeout_s", 600)
        for proc in loadgens:
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"load generator exceeded {timeout}s timeout") from exc
            if code != 0:
                raise RuntimeError(f"load generator exited with status {code}")

        if active_server.poll() is not None:
            raise RuntimeError(f"server exited early with status {active_server.returncode}")
        time.sleep(1)
        server_code = stop_process(active_server)
        if server_code != 0:
            raise RuntimeError(f"server exited with status {server_code} during shutdown")
        active_server = None

        verify_path = os.path.join(out, "verify.json")
        verify_error = None
        try:
            verify = subprocess.run(
                [PY, "-m", "analysis.verify", "--db", db, "--runs", out,
                 "--report", verify_path],
                cwd=ROOT, capture_output=True, text=True)
            sys.stdout.write(verify.stdout)
            verify_error = verify.stderr.strip() if verify.returncode != 0 else None
        except OSError as exc:
            verify = None
            verify_error = str(exc)
        try:
            with open(verify_path, encoding="utf-8") as f:
                db_report = json.load(f)
        except (OSError, json.JSONDecodeError):
            try:
                db_report = json.loads(verify.stdout) if verify else None
            except json.JSONDecodeError:
                db_report = None

        workload_report = validate_workload(
            out, expected_by_group, submit_by_group,
            require_recovery=cfg.get("crash_at") is not None)
        workload_path = os.path.join(out, "workload.json")
        with open(workload_path, "x", encoding="utf-8") as f:
            json.dump(workload_report, f, indent=2)

        failures = []
        if verify_error:
            failures.append(f"database correctness verification failed: {verify_error}")
        if db_report is None:
            failures.append("database correctness verifier produced no readable report")
        elif not db_report.get("PASS"):
            failures.append("database correctness verification failed; see verify.json")
        if not workload_report.get("PASS"):
            failures.append("workload completion validation failed; see workload.json")
        if failures:
            raise RuntimeError("; ".join(failures))
        return out
    finally:
        # A failed generator, restart, or verification must not leave children
        # running in the background. The intentionally crashed server is reaped.
        for proc in loadgens:
            stop_process(proc)
        for proc in servers:
            if proc not in crashed_servers:
                stop_process(proc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="trial config JSON")
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as f:
        run_trial(json.load(f))


if __name__ == "__main__":
    main()
