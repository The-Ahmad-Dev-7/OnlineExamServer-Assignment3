"""Measure authenticated application-idle closure on Windows localhost."""

import argparse
import csv
from pathlib import Path
import socket
import time

from experiments.runner import require_fresh_directory, start_server, stop_process, wait_for_port
from server.protocol import recv_frame, send_frame


def measure(trial, version, keepalive):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    process = start_server(
        version, str(trial / "server"), ["--idle-timeout", "2", "--keepalive", str(keepalive)],
        port, str(trial / "exam.db"), str(trial / "exam.json"),
    )
    try:
        if not wait_for_port("127.0.0.1", port, process=process):
            raise RuntimeError("server readiness probe failed")
        with socket.create_connection(("127.0.0.1", port), timeout=6) as client:
            send_frame(client, {"type": "LOGIN", "student_id": "idle-probe", "password": "probe"})
            login = recv_frame(client)
            if login["type"] != "ACK":
                raise RuntimeError("LOGIN did not succeed")
            for seq in range(5):
                time.sleep(0.5)
                send_frame(client, {"type": "HEARTBEAT", "seq": seq, "token": login["token"]})
                if recv_frame(client)["type"] != "ACK":
                    raise RuntimeError("HEARTBEAT did not succeed")
            last_ack = time.monotonic()
            if client.recv(1) != b"":
                raise RuntimeError("expected idle EOF")
            seconds = time.monotonic() - last_ack
    finally:
        exit_code = stop_process(process)
    if exit_code != 0:
        raise RuntimeError(f"server shutdown returned {exit_code}")
    return seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require_fresh_directory(str(args.out))
    with (args.out / "idle.csv").open("x", newline="", encoding="utf-8") as report:
        writer = csv.writer(report)
        writer.writerow(["server", "keepalive", "repetition", "idle_timeout_s",
                         "seconds_after_last_ack", "result", "error"])
        for repetition in range(5):
            for version in ("v1", "v3"):
                for keepalive in (0, 1):
                    trial = args.out / f"{version}-ka{keepalive}-rep{repetition}"
                    try:
                        seconds = measure(trial, version, keepalive)
                    except (RuntimeError, OSError, EOFError) as error:
                        writer.writerow([version, keepalive, repetition, 2, "", "FAIL", str(error)])
                    else:
                        writer.writerow([version, keepalive, repetition, 2, seconds, "PASS", ""])
                    report.flush()


if __name__ == "__main__":
    main()
