"""
common.py - command-line options, socket options and object wiring shared by
server_threaded.py (V1) and server_async.py (V3).
"""

import argparse
import json
import os
import socket
import sys
import threading

from .limits import Limits
from .metrics import Metrics
from .session import ExamClock, ExamService
from .store import Store


def parse_args(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5050)
    p.add_argument("--backlog", type=int, default=4096,
                   help="listen() backlog; the kernel caps it at net.core.somaxconn")
    p.add_argument("--nodelay", type=int, default=1, help="1 = TCP_NODELAY on (Nagle off)")
    p.add_argument("--sndbuf", type=int, default=0, help="SO_SNDBUF bytes, 0 = kernel default/autotune")
    p.add_argument("--rcvbuf", type=int, default=0, help="SO_RCVBUF bytes, 0 = kernel default/autotune")
    p.add_argument("--keepalive", type=int, default=1)
    p.add_argument("--ka-idle", type=int, default=60)
    p.add_argument("--ka-intvl", type=int, default=10)
    p.add_argument("--ka-cnt", type=int, default=5)
    p.add_argument("--idle-timeout", type=float, default=60.0,
                   help="close a logged-in connection with no message for this long")
    p.add_argument("--read-timeout", type=float, default=10.0,
                   help="once a frame has started, the rest must arrive within this time")
    p.add_argument("--flush", default="group", choices=["per-save", "group", "nosync"])
    p.add_argument("--group-wait-ms", type=float, default=5.0)
    p.add_argument("--group-max", type=int, default=256)
    p.add_argument("--db", default="data/exam.db")
    p.add_argument("--exam-file", default="data/exam.json")
    p.add_argument("--out", default="results/server", help="folder for metrics.csv/events.log")
    p.add_argument("--exam-duration", type=float, default=300.0)
    p.add_argument("--start-delay", type=float, default=0.0)
    p.add_argument("--grace", type=float, default=10.0)
    p.add_argument("--reset", action="store_true", help="delete old database and start a new exam")
    p.add_argument("--paper-bytes", type=int, default=200_000)
    p.add_argument("--questions", type=int, default=20)
    p.add_argument("--limits", default="", help="JSON file with limit values (see config/limits.json)")
    p.add_argument("--no-limits", action="store_true", help="disable per-IP/per-session limits")
    p.add_argument("--max-conns", type=int, default=0)
    p.add_argument("--accept-delay-ms", type=float, default=0,
                   help="(V1 only, E2) pause after each accept() to emulate a busy accept loop")
    return p.parse_args()


def build(args):
    os.makedirs(os.path.dirname(args.db) or ".", exist_ok=True)
    os.makedirs(os.path.dirname(args.exam_file) or ".", exist_ok=True)
    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(args.db + suffix)
            except FileNotFoundError:
                pass
    limit_cfg = {}
    if args.limits:
        with open(args.limits) as f:
            limit_cfg = json.load(f)
    if args.no_limits:
        limit_cfg["limits_enabled"] = False
    if args.max_conns:
        limit_cfg["max_conns"] = args.max_conns

    metrics = Metrics(args.out)
    store = Store(args.db, policy=args.flush, group_wait_ms=args.group_wait_ms,
                  group_max=args.group_max, metrics=metrics)
    limits = Limits(limit_cfg)
    clock = ExamClock(args.exam_file, args.exam_duration, args.start_delay, args.grace,
                      reset=args.reset)
    service = ExamService(store, limits, metrics, clock, args.questions, args.paper_bytes)
    metrics.set_gauge_func("store_queue", store.queue_length)
    metrics.event("start", recovery_s=round(store.recovery_seconds, 4),
                  sessions=len(store.sessions), flush=args.flush,
                  remaining_ms=clock.remaining_ms(), config=vars(args))
    return metrics, store, limits, clock, service


def make_listener(args):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    # Buffers must be set BEFORE listen(): the receive buffer decides the
    # window-scale option that is sent in the SYN-ACK. Accepted sockets
    # inherit these values.
    if args.sndbuf:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, args.sndbuf)
    if args.rcvbuf:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, args.rcvbuf)
    s.bind((args.host, args.port))
    s.listen(args.backlog)
    return s


def tune_conn(sock, args):
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1 if args.nodelay else 0)
    if args.keepalive:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "TCP_KEEPIDLE"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, args.ka_idle)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, args.ka_intvl)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, args.ka_cnt)


def watch_stdin_for_shutdown(on_shutdown):
    """Watch the runner's private stdin pipe for a graceful STOP command."""
    if os.environ.get("EXAM_SERVER_CONTROL_STDIN") != "1":
        return None

    def read_command():
        try:
            command = sys.stdin.readline()
        except (OSError, ValueError):
            return
        if not command or command.strip().upper() == "STOP":
            on_shutdown()

    thread = threading.Thread(target=read_command, name="shutdown-control", daemon=True)
    thread.start()
    return thread
