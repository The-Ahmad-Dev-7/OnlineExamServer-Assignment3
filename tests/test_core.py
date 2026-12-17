"""
Unit tests:  python -m unittest discover -s tests -v
"""

import os
import shutil
import socket
import tempfile
import threading
import time
import unittest

from server import protocol as P
from server.limits import Limits
from server.metrics import Metrics
from server.session import ConnCtx, ExamClock, ExamService
from server.store import Store


class FramingTest(unittest.TestCase):
    def test_split_one_byte_at_a_time(self):
        data = P.encode({"type": "SAVE", "seq": 1}) + P.encode({"type": "HEARTBEAT"})
        r = P.FrameReader()
        got = []
        for b in data:                       # worst case: every recv() gives 1 byte
            r.feed(bytes([b]))
            got.extend(r.frames())
        self.assertEqual([m["type"] for m in got], ["SAVE", "HEARTBEAT"])

    def test_many_frames_in_one_read(self):
        data = b"".join(P.encode({"type": "HEARTBEAT", "seq": i}) for i in range(50))
        r = P.FrameReader()
        r.feed(data)
        self.assertEqual([m["seq"] for m in r.frames()], list(range(50)))

    def test_too_big_frame_rejected(self):
        r = P.FrameReader(max_size=100)
        r.feed(P.HEADER.pack(10_000))
        with self.assertRaises(P.ProtocolError):
            list(r.frames())

    def test_recv_frame_over_socketpair_partial_writes(self):
        a, b = socket.socketpair()
        payload = P.encode({"type": "PAPER", "pad": "x" * 300_000})

        def slow_send():
            for i in range(0, len(payload), 7777):
                a.sendall(payload[i:i + 7777])
                time.sleep(0.001)
        threading.Thread(target=slow_send).start()
        msg = P.recv_frame(b, max_size=P.MAX_RESPONSE)
        self.assertEqual(len(msg["pad"]), 300_000)
        a.close()
        b.close()


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.db = os.path.join(self.dir, "t.db")
        self.metrics = Metrics(os.path.join(self.dir, "m"), interval=60)
        self.store = Store(self.db, policy="group", metrics=self.metrics)
        self.clock = ExamClock(os.path.join(self.dir, "exam.json"), 600)
        self.svc = ExamService(self.store, Limits({}), self.metrics, self.clock, paper_bytes=1000)

    def tearDown(self):
        try:
            self.store.close()
        finally:
            try:
                self.metrics.close()
            finally:
                shutil.rmtree(self.dir)

    def call(self, msg, ctx):
        reply, pending = self.svc.process(msg, ctx)
        if pending:
            pending.result(5)
        return reply

    def login(self, sid="s1"):
        ctx = ConnCtx("10.0.0.1", 1000)
        r = self.call({"type": "LOGIN", "student_id": sid, "password": "pw"}, ctx)
        return ctx, r["token"]

    def test_duplicate_save_is_not_stored_twice(self):
        ctx, tok = self.login()
        m = {"type": "SAVE", "token": tok, "seq": 5, "qid": 3, "answer": "first"}
        r1 = self.call(m, ctx)
        r2 = self.call(dict(m, answer="retry"), ctx)    # same seq = retry
        self.assertNotIn("dup", r1)
        self.assertTrue(r2["dup"])
        rows = self.store.db.execute("SELECT answer FROM answers").fetchall()
        self.assertEqual(rows, [("first",)])

    def test_old_seq_does_not_overwrite_newer(self):
        ctx, tok = self.login()
        self.call({"type": "SAVE", "token": tok, "seq": 9, "qid": 1, "answer": "new"}, ctx)
        self.call({"type": "SAVE", "token": tok, "seq": 4, "qid": 1, "answer": "old"}, ctx)
        self.assertEqual(self.store.db.execute("SELECT answer FROM answers").fetchone()[0], "new")

    def test_login_retry_returns_same_token(self):
        _, t1 = self.login("s7")
        _, t2 = self.login("s7")
        self.assertEqual(t1, t2)

    def test_submit_idempotent_and_blocks_later_saves(self):
        ctx, tok = self.login()
        self.call({"type": "SUBMIT", "token": tok, "seq": 1}, ctx)
        r = self.call({"type": "SUBMIT", "token": tok, "seq": 1}, ctx)
        self.assertTrue(r["dup"])
        r = self.call({"type": "SAVE", "token": tok, "seq": 2, "qid": 1, "answer": "late"}, ctx)
        self.assertEqual(r["code"], P.E_OVER)

    def test_resume_after_restart(self):
        ctx, tok = self.login()
        self.call({"type": "SAVE", "token": tok, "seq": 3, "qid": 2, "answer": "a"}, ctx)
        self.store.close()
        store2 = Store(self.db, policy="per-save")       # simulate restart
        svc2 = ExamService(store2, Limits({}), self.metrics, self.clock, paper_bytes=1000)
        r, _ = svc2.process({"type": "RESUME", "token": tok}, ConnCtx("10.0.0.9", 1))
        self.assertEqual(r["saved"], {"2": 3})
        store2.close()
        self.store = Store(self.db)          # so tearDown can close something

    def test_needs_login(self):
        r = self.call({"type": "SAVE", "token": "nope", "seq": 1, "qid": 1, "answer": "x"},
                      ConnCtx("1.1.1.1", 1))
        self.assertEqual(r["code"], P.E_AUTH)


class LimitsTest(unittest.TestCase):
    def test_nat_lab_can_log_in(self):
        """1000 students behind one IP logging in over 10 s must not be blocked."""
        lim = Limits({})
        ok = sum(lim.allow_login("192.168.1.1")[0] for _ in range(500))
        self.assertEqual(ok, 500)                 # burst allowance

    def test_per_session_bucket(self):
        lim = Limits({"token_rate": 1, "token_burst": 3})
        res = [lim.allow_request("tok")[0] for _ in range(5)]
        self.assertEqual(res, [True, True, True, False, False])

    def test_oldest_connection_replaced(self):
        lim = Limits({"token_conns": 1})
        lim.try_open("1.1.1.1")
        lim.try_open("1.1.1.1")
        self.assertEqual(lim.authenticated("1.1.1.1", "tok", "h1"), [])
        self.assertEqual(lim.authenticated("1.1.1.1", "tok", "h2"), ["h1"])


if __name__ == "__main__":
    unittest.main()
