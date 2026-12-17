"""Measure Windows TIME_WAIT after ordinary exam logins on localhost."""

import argparse
import csv
import json
import os
import random
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

from experiments import runner
from server import protocol


HOST = "127.0.0.1"
SEEDS = (621101, 621102, 621103, 621104, 621105)


def login(port, student, closer):
    with socket.create_connection((HOST, port), timeout=3) as sock:
        local_port = sock.getsockname()[1]
        protocol.send_frame(sock, {"type": "LOGIN", "student_id": student, "seq": 1,
                                   "password": "pw-" + student, "close": closer == "server"})
        ack = protocol.recv_frame(sock)
        if ack.get("type") != "ACK" or not ack.get("token"):
            raise RuntimeError(f"LOGIN failed for {student}: {ack.get('code', ack.get('type'))}")
        if closer == "client":
            sock.shutdown(socket.SHUT_WR)
        if sock.recv(1):
            raise RuntimeError("Expected end of stream after LOGIN ACK")
    return local_port, time.monotonic()


def windows_timewait():
    result = subprocess.run(["netstat", "-na", "-p", "TCP"], check=True,
                            capture_output=True, text=True, timeout=10)
    return {(local, remote) for proto, local, remote, state, *_ in
            (line.split() for line in result.stdout.splitlines() if len(line.split()) >= 4)
            if proto == "TCP" and state == "TIME_WAIT"}


def measure(server_port, output):
    tagged = []
    for seed in SEEDS:
        order = ["client"] * 4 + ["server"] * 4
        random.Random(seed).shuffle(order)
        for index, closer in enumerate(order):
            client_port, closed = login(server_port, f"tw-{seed}-{index}", closer)
            tagged.append((seed, closer, client_port, closed))

    observed = {}
    disappeared = {}
    by_side = {"client": set(), "server": set()}
    start = time.monotonic()
    server_end = f"{HOST}:{server_port}"
    with (output / "samples.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("sample_s", "seed", "active_closer", "server_port", "client_port",
                         "age_since_close_s", "client_time_wait", "server_time_wait"))
        while time.monotonic() - start < 185:
            states = windows_timewait()
            now = time.monotonic()
            for seed, closer, client_port, closed in tagged:
                client_end = f"{HOST}:{client_port}"
                on_client = (client_end, server_end) in states
                on_server = (server_end, client_end) in states
                if on_client:
                    by_side["client"].add(client_port)
                if on_server:
                    by_side["server"].add(client_port)
                age = now - closed
                if on_client or on_server:
                    observed[client_port] = age
                elif client_port in observed:
                    disappeared.setdefault(client_port, age)
                writer.writerow((round(now - start, 3), seed, closer, server_port, client_port,
                                 round(age, 3), int(on_client), int(on_server)))
            handle.flush()
            if len(disappeared) == len(tagged):
                break
            time.sleep(2)

    summary = {"sample_interval_s": 2, "observation_limit_s": 185,
               "server_port": server_port, "seeds": list(SEEDS), "conditions": {}}
    for closer in ("client", "server"):
        ports = {port for _, side, port, _ in tagged if closer == side}
        complete = ports.intersection(disappeared)
        summary["conditions"][closer] = {
            "connections": len(ports),
            "time_wait_on_client": len(ports & by_side["client"]),
            "time_wait_on_server": len(ports & by_side["server"]),
            "expiry_observed": len(complete),
            "mean_last_observed_s": statistics.mean(observed[port] for port in complete) if complete else None,
            "mean_first_absent_s": statistics.mean(disappeared[port] for port in complete) if complete else None,
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows netstat is required")
    output = args.out.resolve()
    runner.require_fresh_directory(output)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    process = runner.start_server("v3", output / "server", ["--exam-duration", "240"],
                                  port, output / "exam.db", output / "exam.json")
    try:
        if not runner.wait_for_port(HOST, port, process=process):
            raise RuntimeError("The local exam server did not start")
        summary = measure(port, output)
    finally:
        exit_code = runner.stop_process(process)
    summary["server_exit"] = exit_code
    summary["windows_version"] = str(sys.getwindowsversion())
    content = json.dumps(summary, indent=2)
    (output / "summary.json").write_text(content + "\n", encoding="utf-8")
    print(content)


if __name__ == "__main__":
    main()
