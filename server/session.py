"""
session.py - exam logic shared by every server version (F1, F3, F4).

The servers only deal with sockets. They call ExamService.process(msg, ctx)
which returns (reply, pending):

  reply   - the message to send back
  pending - None, or a Future from the store. The server must wait for it
            before sending the reply. That is how "ACK only after the answer
            is on disk" (F5) is guaranteed in both the threaded and the
            asyncio server.

The server clock is the only clock that matters. Exam start and end times are
kept in exam.json, so after a crash/restart the timer does not reset.
"""

import json
import os
import secrets
import time

from . import protocol as P

MAX_ANSWER = 4096


class ConnCtx:
    """Per-connection state."""
    __slots__ = ("ip", "port", "token", "sid", "authenticated", "handle", "to_close")

    def __init__(self, ip, port, handle=None):
        self.ip = ip
        self.port = port
        self.token = None
        self.sid = None
        self.authenticated = False
        self.handle = handle
        self.to_close = []


class ExamClock:
    def __init__(self, path, duration_s, start_delay_s=0, grace_s=10, reset=False):
        self.path = path
        if os.path.exists(path) and not reset:
            with open(path) as f:
                d = json.load(f)
        else:
            start = time.time() + start_delay_s
            d = {"start": start, "end": start + duration_s, "grace_s": grace_s}
            with open(path, "w") as f:
                json.dump(d, f)
        self.start, self.end, self.grace = d["start"], d["end"], d["grace_s"]

    def remaining_ms(self):
        return max(0, int((self.end - time.time()) * 1000))

    def started(self):
        return time.time() >= self.start

    def accepting(self):
        """Saves/submits are accepted until end + grace (covers in-flight deadline spike)."""
        return time.time() <= self.end + self.grace


def build_paper(n_questions, target_bytes):
    questions = [{"qid": i, "text": f"Question {i}: explain the TCP mechanism number {i}.",
                  "marks": 5} for i in range(1, n_questions + 1)]
    paper = {"title": "Computer Networks Mid-term", "questions": questions, "pad": ""}
    base = len(json.dumps(paper))
    if target_bytes > base:
        paper["pad"] = "x" * (target_bytes - base)
    return paper


class ExamService:
    def __init__(self, store, limits, metrics, clock, n_questions=20, paper_bytes=200_000):
        self.store = store
        self.limits = limits
        self.metrics = metrics
        self.clock = clock
        self.n_questions = n_questions
        self.paper = build_paper(n_questions, paper_bytes)
        self.student_token = {sid: tok for tok, sid in store.sessions.items()}

    # --------------------------------------------------------------
    def process(self, msg, ctx):
        t = msg.get("type")
        if t not in P.REQUEST_TYPES:
            return P.err(P.E_BAD, f"unknown type {t!r}"), None

        if t == "LOGIN":
            return self._login(msg, ctx)
        if t == "RESUME":
            return self._resume(msg, ctx)

        # Every request carries the token. A new connection that sends a valid
        # token is attached to that session at once (needed for the
        # one-connection-per-request mode in experiment E4).
        if not ctx.authenticated and isinstance(msg.get("token"), str):
            sid = self.store.student_for(msg["token"])
            if sid is not None:
                self._attach(ctx, msg["token"], sid)
        if not ctx.authenticated or msg.get("token") != ctx.token:
            return P.err(P.E_AUTH, "login or resume first"), None
        ok, wait = self.limits.allow_request(ctx.token)
        if not ok:
            self.metrics.inc("rate_limited")
            return P.err(P.E_LIMIT, "too many requests", wait), None

        if t == "HEARTBEAT":
            return P.ack("HEARTBEAT", msg.get("seq"), self.clock.remaining_ms()), None
        if t == "GET_PAPER":
            if not self.clock.started():
                return P.err(P.E_BUSY, "exam has not started", 1000), None
            return {"type": "PAPER", "paper": self.paper,
                    "remaining_ms": self.clock.remaining_ms()}, None
        if t == "SAVE":
            return self._save(msg, ctx)
        if t == "SUBMIT":
            return self._submit(msg, ctx)

    # --------------------------------------------------------------
    def _attach(self, ctx, token, sid):
        ctx.token, ctx.sid = token, sid
        if not ctx.authenticated:
            ctx.authenticated = True
            ctx.to_close.extend(self.limits.authenticated(ctx.ip, token, ctx.handle))

    def _login(self, msg, ctx):
        sid = msg.get("student_id")
        pw = msg.get("password")
        if not isinstance(sid, str) or not sid or len(sid) > 32 or not pw:
            return P.err(P.E_AUTH, "bad credentials"), None
        ok, wait = self.limits.allow_login(ctx.ip)
        if not ok:
            self.metrics.inc("rate_limited")
            return P.err(P.E_LIMIT, "login rate limit for this address", wait), None
        token = self.student_token.get(sid)
        pending = None
        if token is None:
            # a LOGIN retry gives back the same token (idempotent login)
            token = secrets.token_hex(16)
            self.student_token[sid] = token
            pending = self.store.add_session(token, sid)
        self._attach(ctx, token, sid)
        return P.ack("LOGIN", msg.get("seq"), self.clock.remaining_ms(), token=token,
                     submitted=self.store.submitted_seq(sid) is not None), pending

    def _resume(self, msg, ctx):
        token = msg.get("token")
        sid = self.store.student_for(token) if isinstance(token, str) else None
        if sid is None:
            return P.err(P.E_AUTH, "unknown session, please LOGIN"), None
        self._attach(ctx, token, sid)
        saved = self.store.saved_for(sid)
        return P.ack("RESUME", msg.get("seq"), self.clock.remaining_ms(),
                     saved={str(q): s for q, s in saved.items()},
                     submitted=self.store.submitted_seq(sid) is not None), None

    def _save(self, msg, ctx):
        seq, qid, answer = msg.get("seq"), msg.get("qid"), msg.get("answer", "")
        if not isinstance(seq, int) or not isinstance(qid, int) or not isinstance(answer, str):
            return P.err(P.E_BAD, "SAVE needs integer seq, integer qid, string answer"), None
        if not 1 <= qid <= self.n_questions or len(answer) > MAX_ANSWER:
            return P.err(P.E_BAD, "bad qid or answer too long"), None
        if self.store.submitted_seq(ctx.sid) is not None or not self.clock.accepting():
            return P.err(P.E_OVER, "exam submitted or time is over"), None
        if self.store.is_saved(ctx.sid, qid, seq):
            # retry of something already on disk: ACK again, write nothing
            self.metrics.inc("dup_saves")
            return P.ack("SAVE", seq, self.clock.remaining_ms(), qid=qid, dup=True), None
        fut = self.store.save_answer(ctx.sid, qid, seq, answer)
        return P.ack("SAVE", seq, self.clock.remaining_ms(), qid=qid), fut

    def _submit(self, msg, ctx):
        seq = msg.get("seq")
        if not isinstance(seq, int):
            return P.err(P.E_BAD, "SUBMIT needs integer seq"), None
        if self.store.submitted_seq(ctx.sid) is not None:
            self.metrics.inc("dup_submits")
            return P.ack("SUBMIT", seq, self.clock.remaining_ms(), dup=True), None
        if not self.clock.accepting():
            return P.err(P.E_OVER, "time is over"), None
        fut = self.store.submit(ctx.sid, seq)
        return P.ack("SUBMIT", seq, self.clock.remaining_ms()), fut
