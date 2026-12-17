"""
loadgen.py - simulates many students taking the exam (F10).

One process runs many students as asyncio tasks. Run several copies on
different hosts/containers (or with different --bind-ips) to get past the
ephemeral-port limit of a single source address.

Behaviour model of one student
  1. Arrival   : waits a random time inside --arrival-window (uniform or
                 Poisson arrivals), then connects and LOGINs.
  2. Paper     : GET_PAPER once (large response, tests buffers/flow control).
  3. Steady    : SAVE every --save-interval s (+-20 % jitter) for a random
                 question, HEARTBEAT every --hb-interval s.
  4. Failures  : with percentage --disconnect-prob per minute the connection
                 is dropped (transport.abort()), the student stays offline for
                 1-10 s, then reconnects with exponential backoff + jitter and
                 sends RESUME. Every unACKed request is re-sent with the SAME
                 seq (the server must treat it as a duplicate).
  5. Deadline  : SUBMIT at a random moment in the last --spike-window seconds
                 before the deadline given by the server (remaining_ms).
  6. Close     : the client closes first after SUBMIT.

Output (folder --out):
  requests.csv  one row per request: latency incl. retries, attempts, result
  connects.csv  one row per connect(): setup time, ok/error
  acked.csv     every SAVE/SUBMIT the server ACKed (for verify.py)
  summary.json  percentiles and counters for this process

Example (local quick test):
  python -m loadgen.loadgen --server 127.0.0.1:5050 --clients 200 \
      --arrival-window 10 --save-interval 5 --out results/quick/lab
"""

import argparse
import asyncio
import csv
import json
import os
import random
import socket
import math
import string
import time
from collections import Counter

from server import protocol as P

RETRY_CODES = {P.E_BUSY, P.E_LIMIT}


class Recorder:
    def __init__(self):
        self.requests = []
        self.connects = []
        self.acked = []
        self.timers = []
        self.counters = {"reconnects": 0, "disconnects_injected": 0, "lost_on_resume": 0,
                         "timer_inconsistent": 0, "gave_up": 0, "auth_relogin": 0}

    def inc(self, k, n=1):
        self.counters[k] = self.counters.get(k, 0) + n


def disconnect_probability(percent_per_minute, elapsed_seconds):
    """Convert a per-student percentage per minute to an interval probability."""
    if not 0 <= percent_per_minute <= 100:
        raise ValueError("disconnect probability must be between 0 and 100 percent")
    if elapsed_seconds < 0:
        raise ValueError("elapsed interval must not be negative")
    if elapsed_seconds == 0 or percent_per_minute == 0:
        return 0.0
    return 1.0 - (1.0 - percent_per_minute / 100.0) ** (elapsed_seconds / 60.0)


def jains_index(values):
    values = list(values)
    if not values or not any(values):
        return None
    return round(sum(values) ** 2 / (len(values) * sum(x * x for x in values)), 4)


def require_fresh_output(path):
    """Never truncate output from a previous load-generator run."""
    if os.path.exists(path):
        if not os.path.isdir(path):
            raise FileExistsError(f"load-generator output is not a directory: {path}")
        if os.listdir(path):
            raise FileExistsError(f"refusing to overwrite existing load-generator output: {path}")
    else:
        os.makedirs(path)


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


class Student:
    def __init__(self, idx, sid, cfg, rec, rng, bind_ip):
        self.idx, self.sid, self.cfg, self.rec, self.rng = idx, sid, cfg, rec, rng
        self.bind_ip = bind_ip
        self.reader = self.writer = None
        self.token = None
        self.seq = 0
        self.acked = {}             # qid -> highest acked seq
        self.end_local = None       # monotonic time of the deadline
        self.deadline_bounds = None
        self.submitted = False

    # ------------------------------------------------------------ network
    async def _connect(self):
        host, port = self.cfg.host, self.cfg.port
        loop = asyncio.get_running_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setblocking(False)
        if self.cfg.rcvbuf:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, self.cfg.rcvbuf)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, self.cfg.nodelay)
        if self.bind_ip:
            sock.bind((self.bind_ip, 0))
        t0 = time.time()
        p0 = time.perf_counter()
        try:
            await asyncio.wait_for(loop.sock_connect(sock, (host, port)), self.cfg.connect_timeout)
        except Exception as e:
            sock.close()
            self.rec.connects.append((self.sid, self.cfg.group, round(t0, 3),
                                      round((time.perf_counter() - p0) * 1000, 2), 0, type(e).__name__))
            raise ConnectionError(f"connect failed: {type(e).__name__}")
        setup_ms = (time.perf_counter() - p0) * 1000
        self.rec.connects.append((self.sid, self.cfg.group, round(t0, 3), round(setup_ms, 2), 1, ""))
        self.reader, self.writer = await asyncio.open_connection(sock=sock, limit=2 ** 23)
        # asyncio switched TCP_NODELAY on; set it back to what we want
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, self.cfg.nodelay)

    def _drop(self):
        if self.writer is not None:
            try:
                self.writer.transport.abort()
            except Exception:
                pass
        self.reader = self.writer = None

    async def _close_nicely(self):
        if self.writer is not None:
            try:
                self.writer.close()
                await asyncio.wait_for(self.writer.wait_closed(), 2)
            except Exception:
                pass
        self.reader = self.writer = None

    async def _one_call(self, msg):
        data = P.encode(msg)
        if self.cfg.split_writes:
            # write-write-read: header and body in two send() calls. With Nagle
            # on, the body waits for the ACK of the header, and the server may
            # delay that ACK (delayed ACK) -> the classic ~40 ms stall (E3/E8).
            self.writer.write(data[:P.HEADER_SIZE])
            await self.writer.drain()
            await asyncio.sleep(0)
            self.writer.write(data[P.HEADER_SIZE:])
        else:
            self.writer.write(data)
        await self.writer.drain()
        header = await self.reader.readexactly(P.HEADER_SIZE)
        (n,) = P.HEADER.unpack(header)
        body = await self.reader.readexactly(n)
        return P.decode_body(body)

    async def _ensure_connected(self):
        if self.writer is not None:
            return
        await self._connect()
        if self.token and self.cfg.mode == "persistent":
            reply = await asyncio.wait_for(self._one_call(
                {"type": "RESUME", "token": self.token}), self.cfg.req_timeout)
            if reply.get("type") == "ACK":
                self.rec.inc("reconnects")
                saved = {int(q): s for q, s in reply.get("saved", {}).items()}
                for qid, seq in self.acked.items():
                    if saved.get(qid, -1) < seq:
                        self.rec.inc("lost_on_resume")    # must stay 0
            elif reply.get("closing"):
                self._drop()
                raise ConnectionError("rejected by server")
            elif reply.get("code") == P.E_AUTH:
                self.token = None

    async def backoff(self, attempt):
        cap = min(self.cfg.backoff_cap, self.cfg.backoff_base * (2 ** attempt))
        await asyncio.sleep(self.rng.uniform(0, cap))   # "full jitter"

    async def rpc(self, msg, max_attempts=None):
        """Send msg and wait for the reply, retrying on errors. Returns reply or None."""
        max_attempts = max_attempts or self.cfg.max_attempts
        start_wall = time.time()
        p0 = time.perf_counter()
        attempt = 0
        result = "fail"
        reply = None
        while attempt < max_attempts:
            attempt += 1
            try:
                await self._ensure_connected()
                send = dict(msg)
                if self.token and "token" in send:
                    send["token"] = self.token
                if self.cfg.mode == "per-request" and self.cfg.closer == "server":
                    send["close"] = True
                attempt_started = time.monotonic()
                reply = await asyncio.wait_for(self._one_call(send), self.cfg.req_timeout)
                reply_received = time.monotonic()
                if self.cfg.mode == "per-request":
                    if self.cfg.closer == "client":
                        await self._close_nicely()
                    else:
                        try:                       # wait for the server's FIN
                            await asyncio.wait_for(self.reader.read(1), 2)
                        except Exception:
                            pass
                        await self._close_nicely()
            except (asyncio.TimeoutError, ConnectionError, OSError,
                    asyncio.IncompleteReadError, P.ProtocolError):
                self._drop()
                await self.backoff(attempt)
                continue
            if reply.get("type") == "ERR":
                code = reply.get("code")
                if code in RETRY_CODES:
                    if reply.get("closing"):
                        self._drop()           # rejected at accept time, server closed it
                    await asyncio.sleep(reply.get("retry_after_ms", 500) / 1000
                                        * self.rng.uniform(1.0, 1.5))
                    continue
                if code == P.E_AUTH and msg["type"] != "LOGIN":
                    self.rec.inc("auth_relogin")
                    self.token = None
                    await self.login()
                    continue
                result = "err:" + code
                break
            result = "ok"
            self._check_timer(reply, attempt_started, reply_received, msg["type"])
            break
        else:
            self.rec.inc("gave_up")
        latency = (time.perf_counter() - p0) * 1000
        self.rec.requests.append((self.sid, self.cfg.group, msg["type"], round(start_wall, 3),
                                  round(latency, 2), attempt, result))
        return reply if result == "ok" else None

    def _check_timer(self, reply, started, received, operation):
        rem = reply.get("remaining_ms")
        if rem is None:
            return
        if type(rem) is not int or rem < 0:
            self.rec.inc("timer_inconsistent")
            self.rec.timers.append((self.sid, operation, started, received, rem, 1))
            return
        # The server samples before writing its response, possibly before fsync.
        # The sample lies inside this attempt, and integer milliseconds round down.
        lower = started + rem / 1000 if rem else -math.inf
        upper = received + (rem + 1) / 1000
        inconsistent = False
        if self.deadline_bounds is not None:
            previous_lower, previous_upper = self.deadline_bounds
            lower = max(lower, previous_lower)
            upper = min(upper, previous_upper)
            inconsistent = lower - upper > self.cfg.timer_tolerance
        if inconsistent:
            self.rec.inc("timer_inconsistent")
        elif lower <= upper:
            self.deadline_bounds = lower, upper
            self.end_local = upper
        self.rec.timers.append((self.sid, operation, started, received, rem,
                                int(inconsistent)))

    # ------------------------------------------------------------ behaviour
    async def login(self):
        reply = await self.rpc({"type": "LOGIN", "student_id": self.sid,
                                "password": "pw-" + self.sid}, max_attempts=self.cfg.max_attempts * 2)
        if reply:
            self.token = reply["token"]
            self.submitted = reply.get("submitted", False)
        return reply

    def _answer(self):
        n = self.rng.randint(self.cfg.answer_min, self.cfg.answer_max)
        return "".join(self.rng.choices(string.ascii_lowercase + " ", k=n))

    async def save(self):
        self.seq += 1
        qid = self.rng.randint(1, self.cfg.questions)
        seq = self.seq
        reply = await self.rpc({"type": "SAVE", "token": self.token, "seq": seq,
                                "qid": qid, "answer": self._answer()})
        if reply and reply.get("for") == "SAVE":
            self.acked[qid] = max(self.acked.get(qid, -1), seq)
            self.rec.acked.append((self.sid, "SAVE", qid, seq))
        elif reply is None:
            # could not get an ACK; the answer may or may not be stored, which is allowed.
            pass

    async def submit(self):
        self.seq += 1
        reply = await self.rpc({"type": "SUBMIT", "token": self.token, "seq": self.seq},
                               max_attempts=self.cfg.max_attempts * 2)
        if reply:
            self.submitted = True
            self.rec.acked.append((self.sid, "SUBMIT", 0, self.seq))

    async def run(self, arrival_delay):
        await asyncio.sleep(arrival_delay)
        if not await self.login():
            return
        if self.cfg.only_login:
            await self._close_nicely()
            return
        if self.cfg.paper:
            await self.rpc({"type": "GET_PAPER", "token": self.token})
        if self.submitted:
            await self._close_nicely()
            return

        now = time.monotonic()
        end = self.end_local or (now + 60)
        submit_at = end - self.rng.uniform(self.cfg.spike_min, self.cfg.spike_window)
        next_save = now + self.rng.uniform(0, self.cfg.save_interval)
        next_hb = now + self.cfg.hb_interval
        while True:
            now = time.monotonic()
            if now >= submit_at:
                break
            wake = min(next_save, next_hb, submit_at)
            step = min(1.0, max(0.0, wake - now))
            await asyncio.sleep(step)
            p_disconnect = disconnect_probability(self.cfg.disconnect_prob, step)
            if p_disconnect and self.rng.random() < p_disconnect and self.writer:
                self.rec.inc("disconnects_injected")
                self._drop()
                await asyncio.sleep(self.rng.uniform(1, 10))   # offline for a while
            now = time.monotonic()
            if now >= next_save and now < submit_at:
                await self.save()
                next_save = now + self.cfg.save_interval * self.rng.uniform(0.8, 1.2)
                next_hb = now + self.cfg.hb_interval
            elif now >= next_hb and now < submit_at and self.cfg.mode == "persistent":
                await self.rpc({"type": "HEARTBEAT", "token": self.token, "seq": self.seq})
                next_hb = now + self.cfg.hb_interval
        await self.submit()
        await self._close_nicely()       # client closes first


def arrival_times(n, window, kind, rng):
    if window <= 0:
        return [0.0] * n
    if kind == "poisson":
        rate = n / window
        t, out = 0.0, []
        for _ in range(n):
            t += rng.expovariate(rate)
            out.append(min(t, window))
        return out
    return sorted(rng.uniform(0, window) for _ in range(n))


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


async def amain(cfg):
    if not 0 <= cfg.disconnect_prob <= 100:
        raise ValueError("--disconnect-prob must be between 0 and 100 percent per minute")
    require_fresh_output(cfg.out)
    rng = random.Random(cfg.seed)
    rec = Recorder()
    ips = [x for x in cfg.bind_ips.split(",") if x] if cfg.bind_ips else [None]
    students = []
    for i in range(cfg.clients):
        sid = f"s{cfg.id_offset + i:05d}"
        students.append(Student(i, sid, cfg, rec, random.Random(rng.random()), ips[i % len(ips)]))
    delays = arrival_times(cfg.clients, cfg.arrival_window, cfg.arrival, rng)
    rng.shuffle(delays)
    t0 = time.time()
    print(f"[loadgen {cfg.group}] {cfg.clients} students -> {cfg.host}:{cfg.port} "
          f"mode={cfg.mode} window={cfg.arrival_window}s", flush=True)
    await asyncio.gather(*(s.run(d) for s, d in zip(students, delays)))
    elapsed = time.time() - t0

    write_csv(os.path.join(cfg.out, "requests.csv"),
              ["sid", "group", "type", "start_ts", "latency_ms", "attempts", "result"], rec.requests)
    write_csv(os.path.join(cfg.out, "connects.csv"),
              ["sid", "group", "start_ts", "setup_ms", "ok", "error"], rec.connects)
    write_csv(os.path.join(cfg.out, "acked.csv"), ["sid", "kind", "qid", "seq"], rec.acked)
    write_csv(os.path.join(cfg.out, "timers.csv"),
              ["sid", "type", "attempt_monotonic_s", "received_monotonic_s",
               "remaining_ms", "inconsistent"], rec.timers)

    summary = {"group": cfg.group, "clients": cfg.clients, "elapsed_s": round(elapsed, 1),
               "seed": cfg.seed, "counters": rec.counters, "config": vars(cfg)}
    save_counts = Counter({f"s{cfg.id_offset + i:05d}": 0 for i in range(cfg.clients)})
    for sid, kind, _qid, _seq in rec.acked:
        if kind == "SAVE":
            save_counts[sid] += 1
    summary["fairness_jain_save_acks"] = jains_index(save_counts.values())
    for t in ("LOGIN", "GET_PAPER", "SAVE", "HEARTBEAT", "SUBMIT"):
        lat = [r[4] for r in rec.requests if r[2] == t and r[6] == "ok"]
        fails = sum(1 for r in rec.requests if r[2] == t and r[6] != "ok")
        if lat or fails:
            summary[t] = {"ok": len(lat), "fail": fails, "mean": round(sum(lat) / len(lat), 2) if lat else None,
                          "p50": pct(lat, 50), "p95": pct(lat, 95), "p99": pct(lat, 99)}
    setups = [r[3] for r in rec.connects if r[4] == 1]
    summary["connect"] = {"attempts": len(rec.connects), "failed": sum(1 for r in rec.connects if r[4] == 0),
                          "p50": pct(setups, 50), "p95": pct(setups, 95), "p99": pct(setups, 99),
                          "over_900ms": sum(1 for x in setups if x > 900)}
    with open(os.path.join(cfg.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=1), flush=True)


def parse():
    p = argparse.ArgumentParser(description="Exam load generator")
    p.add_argument("--server", default="127.0.0.1:5050")
    p.add_argument("--clients", type=int, default=100)
    p.add_argument("--id-offset", type=int, default=0, help="first student number (keep ids unique across hosts)")
    p.add_argument("--group", default="lab", help="label: lab / hostel / mobile")
    p.add_argument("--bind-ips", default="", help="comma list of local source IPs, used round-robin")
    p.add_argument("--arrival", default="uniform", choices=["uniform", "poisson"])
    p.add_argument("--arrival-window", type=float, default=60)
    p.add_argument("--save-interval", type=float, default=30)
    p.add_argument("--hb-interval", type=float, default=15)
    p.add_argument("--disconnect-prob", type=float, default=0.0,
                   help="percent chance of a drop per student per minute (0-100)")
    p.add_argument("--spike-window", type=float, default=5.0)
    p.add_argument("--spike-min", type=float, default=0.2)
    p.add_argument("--mode", default="persistent", choices=["persistent", "per-request"])
    p.add_argument("--closer", default="client", choices=["client", "server"], help="per-request mode: who closes first")
    p.add_argument("--nodelay", type=int, default=1)
    p.add_argument("--rcvbuf", type=int, default=0)
    p.add_argument("--split-writes", action="store_true", help="send header and body in two writes (Nagle test)")
    p.add_argument("--no-paper", dest="paper", action="store_false")
    p.add_argument("--only-login", action="store_true", help="E2: login then leave")
    p.add_argument("--questions", type=int, default=20)
    p.add_argument("--answer-min", type=int, default=100)
    p.add_argument("--answer-max", type=int, default=1000)
    p.add_argument("--connect-timeout", type=float, default=30)
    p.add_argument("--req-timeout", type=float, default=10)
    p.add_argument("--max-attempts", type=int, default=8)
    p.add_argument("--backoff-base", type=float, default=0.5)
    p.add_argument("--backoff-cap", type=float, default=20)
    p.add_argument("--timer-tolerance", type=float, default=2.0)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default="results/loadgen")
    cfg = p.parse_args()
    cfg.host, port = cfg.server.rsplit(":", 1)
    cfg.port = int(port)
    return cfg


if __name__ == "__main__":
    asyncio.run(amain(parse()))
