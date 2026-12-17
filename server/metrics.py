"""
metrics.py - counters, latency percentiles and resource usage (F9).

Every `interval` seconds one row is written to metrics.csv. The columns are
stable so analysis/process.py can plot them directly:

  ts, conns_active, accepts, rejects, errors, timeouts, inflight, store_queue,
  cpu_pct, rss_mb, open_fds, tcp_inuse, tcp_tw,
  then for each request type T: T_n, T_p50, T_p95, T_p99   (this interval only)

Event lines (one JSON object per line) go to events.log for debugging.
"""

import json
import os
import sys
import threading
import time

TYPES = ["LOGIN", "GET_PAPER", "SAVE", "HEARTBEAT", "SUBMIT", "RESUME"]
COUNTERS = ["accepts", "rejects", "errors", "timeouts", "closed", "dup_saves",
            "dup_submits", "busy", "rate_limited", "store_commits", "store_writes"]


def percentile(sorted_vals, p):
    if not sorted_vals:
        return ""
    k = (len(sorted_vals) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo), 3)


def read_sockstat():
    """Return TCP in-use and TIME_WAIT counts for the current OS/network scope."""
    if os.name == "nt":
        return read_windows_tcp_counts()
    try:
        with open("/proc/net/sockstat") as f:
            for line in f:
                if line.startswith("TCP:"):
                    parts = line.split()
                    d = dict(zip(parts[1::2], parts[2::2]))
                    return d.get("inuse", ""), d.get("tw", "")
    except OSError:
        pass
    return "", ""


def read_windows_tcp_counts():
    """Count IPv4 TCP table rows and TIME_WAIT rows with the Windows IP Helper API.

    These are host-wide counts and may include unrelated applications.
    """
    if os.name != "nt":
        return "", ""
    try:
        import ctypes
        from ctypes import wintypes

        iphlpapi = ctypes.WinDLL("iphlpapi.dll", use_last_error=True)
        get_table = iphlpapi.GetTcpTable
        get_table.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), wintypes.BOOL]
        get_table.restype = wintypes.ULONG

        size = wintypes.ULONG(0)
        status = get_table(None, ctypes.byref(size), True)
        if status not in (0, 122):  # ERROR_INSUFFICIENT_BUFFER
            return "", ""
        buffer = ctypes.create_string_buffer(size.value)
        status = get_table(buffer, ctypes.byref(size), True)
        if status != 0:
            return "", ""

        count = wintypes.ULONG.from_buffer(buffer).value
        row = wintypes.ULONG * 5
        row_size = ctypes.sizeof(row)
        time_wait = 11  # MIB_TCP_STATE_TIME_WAIT
        states = [row.from_buffer(buffer, ctypes.sizeof(wintypes.ULONG) + i * row_size)[0]
                  for i in range(count)]
        return len(states), sum(state == time_wait for state in states)
    except (AttributeError, OSError, ValueError, TypeError):
        return "", ""


def read_rss_mb():
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
            psapi = ctypes.WinDLL("psapi.dll", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            get_memory = psapi.GetProcessMemoryInfo
            get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                                   wintypes.DWORD]
            get_memory.restype = wintypes.BOOL
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            if get_memory(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return round(counters.WorkingSetSize / (1024 * 1024), 1)
        except (AttributeError, OSError, ValueError, TypeError):
            pass
        return ""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    return ""


def count_fds():
    try:
        return len(os.listdir("/proc/self/fd"))
    except OSError:
        return ""


def count_open_handles():
    """Return this process's Windows handle count; empty on other platforms."""
    if os.name != "nt":
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        get_count = kernel32.GetProcessHandleCount
        get_count.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        get_count.restype = wintypes.BOOL
        count = wintypes.DWORD()
        if get_count(kernel32.GetCurrentProcess(), ctypes.byref(count)):
            return count.value
    except (AttributeError, OSError, ValueError, TypeError):
        pass
    return ""


class Metrics:
    def __init__(self, out_dir, interval=1.0):
        os.makedirs(out_dir, exist_ok=True)
        self.lock = threading.Lock()
        self.counters = {c: 0 for c in COUNTERS}
        self.gauges = {"conns_active": 0, "inflight": 0}
        self.samples = {t: [] for t in TYPES}
        self.extra = {}                       # store_commit, store_batch ...
        self.all_latency = {t: [] for t in TYPES}   # whole run, for summary
        self.gauge_funcs = {}
        self.interval = interval
        self.out_dir = out_dir
        self.csv = open(os.path.join(out_dir, "metrics.csv"), "w", buffering=1)
        self.events = open(os.path.join(out_dir, "events.log"), "a", buffering=1)
        cols = ["ts", "conns_active", "accepts", "rejects", "errors", "timeouts",
                "inflight", "store_queue", "cpu_pct", "rss_mb", "open_fds", "open_handles",
                "tcp_inuse", "tcp_tw", "commit_p50_ms", "batch_mean"]
        for t in TYPES:
            cols += [f"{t}_n", f"{t}_p50", f"{t}_p95", f"{t}_p99"]
        self.csv.write(",".join(cols) + "\n")
        self._last_cpu = os.times()
        self._last_wall = time.time()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, name="metrics", daemon=True)
        self.thread.start()

    # ------------------------------------------------------------ api
    def inc(self, name, n=1):
        with self.lock:
            self.counters[name] = self.counters.get(name, 0) + n

    def gauge_add(self, name, n):
        with self.lock:
            self.gauges[name] = self.gauges.get(name, 0) + n

    def set_gauge_func(self, name, fn):
        self.gauge_funcs[name] = fn

    def latency(self, mtype, ms):
        with self.lock:
            if mtype in self.samples:
                self.samples[mtype].append(ms)
                self.all_latency[mtype].append(ms)

    def observe(self, name, value):
        with self.lock:
            self.extra.setdefault(name, []).append(value)

    def event(self, kind, **kw):
        kw["ts"] = round(time.time(), 3)
        kw["ev"] = kind
        try:
            self.events.write(json.dumps(kw) + "\n")
        except ValueError:
            pass

    # ------------------------------------------------------------ writer
    def _cpu_pct(self):
        now_cpu, now_wall = os.times(), time.time()
        used = (now_cpu.user - self._last_cpu.user) + (now_cpu.system - self._last_cpu.system)
        wall = now_wall - self._last_wall
        self._last_cpu, self._last_wall = now_cpu, now_wall
        return round(100.0 * used / wall, 1) if wall > 0 else ""

    def _row(self):
        with self.lock:
            samples = self.samples
            self.samples = {t: [] for t in TYPES}
            extra = self.extra
            self.extra = {}
            c = dict(self.counters)
            g = dict(self.gauges)
        commits = sorted(extra.get("store_commit", []))
        batches = extra.get("store_batch", [])
        inuse, tw = read_sockstat()
        sq = self.gauge_funcs["store_queue"]() if "store_queue" in self.gauge_funcs else ""
        row = [round(time.time(), 3), g["conns_active"], c["accepts"], c["rejects"],
               c["errors"], c["timeouts"], g["inflight"], sq, self._cpu_pct(),
                read_rss_mb(), count_fds(), count_open_handles(), inuse, tw, percentile(commits, 50),
               round(sum(batches) / len(batches), 2) if batches else ""]
        for t in TYPES:
            s = sorted(samples[t])
            row += [len(s), percentile(s, 50), percentile(s, 95), percentile(s, 99)]
        return row

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.csv.write(",".join(str(x) for x in self._row()) + "\n")
            except ValueError:
                return

    def summary(self):
        with self.lock:
            if sys.platform == "win32":
                tcp_scope = "host-wide IPv4 TCP table; includes unrelated applications"
            elif sys.platform.startswith("linux"):
                tcp_scope = "system-wide within the current Linux network namespace"
            else:
                tcp_scope = "unavailable on this platform"
            out = {
                "counters": dict(self.counters),
                "resource_scope": {
                    "cpu_pct": "server process CPU, percent of one logical CPU",
                    "rss_mb": "server process resident working-set memory",
                    "open_fds": "server process file descriptors (Linux)",
                    "open_handles": "server process handles (Windows)",
                    "tcp_inuse_tcp_tw": tcp_scope,
                },
            }
            for t in TYPES:
                s = sorted(self.all_latency[t])
                if s:
                    out[t] = {"n": len(s), "mean": round(sum(s) / len(s), 3),
                              "p50": percentile(s, 50), "p95": percentile(s, 95),
                              "p99": percentile(s, 99), "max": round(s[-1], 3)}
        return out

    def close(self):
        self._stop.set()
        # Finish any in-progress sample before taking the summary and closing
        # the files it writes to. This avoids racing the sampler on shutdown.
        self.thread.join()
        with open(os.path.join(self.out_dir, "summary.json"), "w") as f:
            json.dump(self.summary(), f, indent=2)
        self.csv.close()
        self.events.close()
