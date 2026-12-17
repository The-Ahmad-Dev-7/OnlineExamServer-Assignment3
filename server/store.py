"""
store.py - durable storage for sessions, answers and submissions.

We use SQLite in WAL mode with synchronous=FULL, so a COMMIT returns only
after the WAL file has been fsync()ed. An answer is ACKed to the client only
after its COMMIT has returned (requirement F5).

All writes go through ONE writer thread. Request handlers put a write job in
a queue and wait on a Future. Two flush policies:

  per-save : one job -> one transaction -> one fsync. Simple, slowest under
             a burst because every SAVE pays a full fsync.
  group    : the writer takes the first job, then keeps collecting jobs for
             up to `group_wait_ms` or `group_max` jobs, writes them all in one
             transaction and does ONE fsync. Every job in the batch is then
             acknowledged. This is "group commit".
  nosync   : synchronous=OFF. Only for comparison in E3. NOT durable.

Idempotency (F4) is enforced in SQL:
  answers has PRIMARY KEY (student_id, qid) and is only overwritten when the
  new seq is larger. A retried SAVE with the same seq changes nothing.
  submissions has PRIMARY KEY (student_id), INSERT OR IGNORE.

An in-memory cache (what the server knows is on disk) is rebuilt from the
database at start-up, so after a crash RESUME still reports correct data.
"""

import os
import queue
import sqlite3
import threading
import time
from concurrent.futures import Future

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    student_id TEXT NOT NULL,
    qid INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    answer TEXT NOT NULL,
    saved_at REAL NOT NULL,
    PRIMARY KEY (student_id, qid)
);
CREATE TABLE IF NOT EXISTS submissions (
    student_id TEXT PRIMARY KEY,
    seq INTEGER NOT NULL,
    submitted_at REAL NOT NULL
);
"""


class Store:
    def __init__(self, path, policy="group", group_wait_ms=5, group_max=256, metrics=None):
        if policy not in ("per-save", "group", "nosync"):
            raise ValueError("policy must be per-save, group or nosync")
        self.path = path
        self.policy = policy
        self.group_wait = group_wait_ms / 1000.0
        self.group_max = group_max if policy == "group" else 1
        self.metrics = metrics
        self.q = queue.Queue()
        self.lock = threading.Lock()

        # cache of durable state
        self.sessions = {}      # token -> student_id
        self.saved = {}         # student_id -> {qid: seq}
        self.submitted = {}     # student_id -> seq

        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=" + ("OFF" if policy == "nosync" else "FULL"))
        self.db.executescript(SCHEMA)
        self._recover()

        self._stop = False
        self.thread = threading.Thread(target=self._writer_loop, name="store-writer", daemon=True)
        self.thread.start()

    # ------------------------------------------------------------ recovery
    def _recover(self):
        t0 = time.time()
        for token, sid in self.db.execute("SELECT token, student_id FROM sessions"):
            self.sessions[token] = sid
        for sid, qid, seq in self.db.execute("SELECT student_id, qid, seq FROM answers"):
            self.saved.setdefault(sid, {})[qid] = seq
        for sid, seq in self.db.execute("SELECT student_id, seq FROM submissions"):
            self.submitted[sid] = seq
        self.recovery_seconds = time.time() - t0

    # ------------------------------------------------------------ reads
    def student_for(self, token):
        with self.lock:
            return self.sessions.get(token)

    def saved_for(self, sid):
        with self.lock:
            return dict(self.saved.get(sid, {}))

    def is_saved(self, sid, qid, seq):
        with self.lock:
            return self.saved.get(sid, {}).get(qid, -1) >= seq

    def submitted_seq(self, sid):
        with self.lock:
            return self.submitted.get(sid)

    def queue_length(self):
        return self.q.qsize()

    # ------------------------------------------------------------ writes
    def _submit(self, kind, args) -> Future:
        fut = Future()
        self.q.put((kind, args, fut, time.perf_counter()))
        return fut

    def add_session(self, token, sid):
        return self._submit("session", (token, sid))

    def save_answer(self, sid, qid, seq, answer):
        return self._submit("save", (sid, qid, seq, answer))

    def submit(self, sid, seq):
        return self._submit("submit", (sid, seq))

    def _apply(self, kind, args, now):
        if kind == "session":
            token, sid = args
            self.db.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?)", (token, sid, now))
        elif kind == "save":
            sid, qid, seq, answer = args
            self.db.execute(
                "INSERT INTO answers VALUES (?,?,?,?,?) "
                "ON CONFLICT(student_id, qid) DO UPDATE SET "
                "seq=excluded.seq, answer=excluded.answer, saved_at=excluded.saved_at "
                "WHERE excluded.seq > answers.seq",
                (sid, qid, seq, answer, now))
        elif kind == "submit":
            sid, seq = args
            self.db.execute("INSERT OR IGNORE INTO submissions VALUES (?,?,?)", (sid, seq, now))

    def _update_cache(self, kind, args):
        with self.lock:
            if kind == "session":
                self.sessions[args[0]] = args[1]
            elif kind == "save":
                sid, qid, seq, _ = args
                d = self.saved.setdefault(sid, {})
                if seq > d.get(qid, -1):
                    d[qid] = seq
            elif kind == "submit":
                self.submitted.setdefault(args[0], args[1])

    def _writer_loop(self):
        while not self._stop or not self.q.empty():
            try:
                first = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            batch = [first]
            if self.group_max > 1:
                deadline = time.perf_counter() + self.group_wait
                while len(batch) < self.group_max:
                    left = deadline - time.perf_counter()
                    if left <= 0:
                        break
                    try:
                        batch.append(self.q.get(timeout=left))
                    except queue.Empty:
                        break
            t0 = time.perf_counter()
            now = time.time()
            try:
                self.db.execute("BEGIN")
                for kind, args, _, _ in batch:
                    self._apply(kind, args, now)
                self.db.execute("COMMIT")   # fsync happens here
            except Exception as e:
                try:
                    self.db.execute("ROLLBACK")
                except Exception:
                    pass
                for _, _, fut, _ in batch:
                    fut.set_exception(e)
                continue
            commit_ms = (time.perf_counter() - t0) * 1000
            for kind, args, fut, _ in batch:
                self._update_cache(kind, args)
                fut.set_result(True)
            if self.metrics:
                self.metrics.observe("store_commit", commit_ms)
                self.metrics.observe("store_batch", len(batch))
                self.metrics.inc("store_commits")
                self.metrics.inc("store_writes", len(batch))

    def close(self):
        self._stop = True
        # Drain queued writes and let the sole SQLite owner exit before the
        # main thread closes the connection.
        self.thread.join()
        self.db.close()


def file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0
