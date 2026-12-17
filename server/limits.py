"""
limits.py - connection and rate limits that work with NAT (F8, Section 2.4).

Problem: 1,000 students in one lab can share ONE public IP. A strict per-IP
limit (say 10 connections per IP) would lock the whole lab out.

Our rule is two-stage:

  Before LOGIN (we only know the IP):
    * loose per-IP limits: up to `ip_prelogin_conns` unauthenticated
      connections per IP and a per-IP LOGIN token bucket that allows a whole
      lab to log in during the start burst.
    * a connection must LOGIN (or RESUME) within `login_deadline` seconds,
      otherwise it is closed. This stops slow clients from parking on
      unauthenticated sockets.

  After LOGIN (we know the student):
    * strict per-session limits: at most `token_conns` connections per
      session token (a new one replaces the oldest, so a student whose old
      connection is half-open can still reconnect at once),
    * a per-session request token bucket (normal client: ~1 request / 15 s,
      so 5 req/s with burst 20 is far above normal use).

  Global:
    * `max_conns` connections in total; above that new connections get
      ERR BUSY with retry_after_ms and are closed (graceful rejection),
    * `max_inflight` requests being processed at once and a store-queue
      high-water mark; above them requests get ERR BUSY (load shedding).
"""

import threading
import time
from collections import defaultdict, deque


class TokenBucket:
    def __init__(self, rate, burst):
        self.rate = float(rate)
        self.burst = float(burst)
        self.tokens = float(burst)
        self.last = time.monotonic()

    def take(self, n=1.0):
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= n:
            self.tokens -= n
            return True
        return False

    def wait_hint_ms(self):
        need = 1.0 - self.tokens
        return int(max(0.0, need / self.rate) * 1000) + 1


class Limits:
    def __init__(self, cfg):
        self.max_conns = cfg.get("max_conns", 2500)
        self.max_inflight = cfg.get("max_inflight", 1000)
        self.store_high_water = cfg.get("store_high_water", 4000)
        self.ip_prelogin_conns = cfg.get("ip_prelogin_conns", 400)
        self.ip_login_rate = cfg.get("ip_login_rate", 150)
        self.ip_login_burst = cfg.get("ip_login_burst", 500)
        self.token_conns = cfg.get("token_conns", 2)
        self.token_rate = cfg.get("token_rate", 5)
        self.token_burst = cfg.get("token_burst", 20)
        self.login_deadline = cfg.get("login_deadline", 10.0)
        self.enabled = cfg.get("limits_enabled", True)

        self.lock = threading.Lock()
        self.conns = 0
        self.inflight = 0
        self.ip_prelogin = defaultdict(int)
        self.ip_buckets = {}
        self.token_buckets = {}
        self.token_handles = defaultdict(deque)   # token -> connection handles

    # ---------------- connection level ----------------
    def try_open(self, ip):
        """Called right after accept(). Returns (ok, reason)."""
        with self.lock:
            if self.conns >= self.max_conns:
                return False, "server full"
            if self.enabled and self.ip_prelogin[ip] >= self.ip_prelogin_conns:
                return False, "too many unauthenticated connections from this IP"
            self.conns += 1
            self.ip_prelogin[ip] += 1
            return True, ""

    def authenticated(self, ip, token, handle):
        """Connection moved from 'pre-login' to 'session'. Returns handles to close."""
        to_close = []
        with self.lock:
            self.ip_prelogin[ip] = max(0, self.ip_prelogin[ip] - 1)
            dq = self.token_handles[token]
            dq.append(handle)
            while len(dq) > self.token_conns:
                to_close.append(dq.popleft())
        return to_close

    def close(self, ip, token, handle, was_authenticated):
        with self.lock:
            self.conns = max(0, self.conns - 1)
            if not was_authenticated:
                self.ip_prelogin[ip] = max(0, self.ip_prelogin[ip] - 1)
                if self.ip_prelogin[ip] == 0:
                    self.ip_prelogin.pop(ip, None)
            elif token is not None:
                dq = self.token_handles.get(token)
                if dq is not None:
                    try:
                        dq.remove(handle)
                    except ValueError:
                        pass
                    if not dq:
                        self.token_handles.pop(token, None)

    # ---------------- request level ----------------
    def allow_login(self, ip):
        """Per-IP login rate. Returns (ok, retry_after_ms)."""
        if not self.enabled:
            return True, 0
        with self.lock:
            b = self.ip_buckets.get(ip)
            if b is None:
                b = self.ip_buckets[ip] = TokenBucket(self.ip_login_rate, self.ip_login_burst)
            if b.take():
                return True, 0
            return False, b.wait_hint_ms()

    def allow_request(self, token):
        if not self.enabled or token is None:
            return True, 0
        with self.lock:
            b = self.token_buckets.get(token)
            if b is None:
                b = self.token_buckets[token] = TokenBucket(self.token_rate, self.token_burst)
            if b.take():
                return True, 0
            return False, b.wait_hint_ms()

    def begin_request(self, store_queue_len):
        """Global load shedding. Returns (ok, retry_after_ms)."""
        with self.lock:
            if self.inflight >= self.max_inflight or store_queue_len >= self.store_high_water:
                return False, 500
            self.inflight += 1
            return True, 0

    def end_request(self):
        with self.lock:
            self.inflight = max(0, self.inflight - 1)
