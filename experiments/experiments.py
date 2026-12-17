"""
experiments.py - define E1..E8, repeat each config N times with different
seeds, and aggregate into tables with 95% confidence intervals.

  # list what is defined
  python -m experiments.experiments --list

  # run one experiment (default 5 reps)
  python -m experiments.experiments E1 --reps 5 --out results/E1

  # quick smoke test (tiny numbers, 2 reps) to check the pipeline
  python -m experiments.experiments E1 --profile smoke --reps 2 --out results/smoke/E1

Scale "full" numbers down with --clients-scale if your machine is small; the
report must state the scale you used (Section 2.3 allows this).

Each experiment is a function that returns a list of (label, trial_cfg). After
all reps run, we read each trial's summary files and build:
  results/<E>/table.csv     one row per (label, metric) with mean and 95% CI
  results/<E>/raw.json      every rep's numbers
"""

import argparse
import copy
import csv
import json
import math
import os
from pathlib import Path
import secrets
import statistics
import sys

from analysis.workload import configured_student_plan
from experiments.runner import project_path, require_fresh_directory, run_trial

# ----- sizes ---------------------------------------------------------------
PROFILES = {
    "full":  {"clients": 2000, "port": 5050},
    "mid":   {"clients": 800,  "port": 5050},
    "smoke": {"clients": 120,  "port": 5070},
}


def t95(n):
    """Two-sided 95% Student-t critical value for the available degrees of freedom."""
    table = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262,
             2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101,
             2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052,
             2.048, 2.045, 2.042]
    df = n - 1
    if df < 1:
        raise ValueError("a confidence interval requires at least two repetitions")
    return table[df - 1] if df <= len(table) else 1.96


def ci95(values):
    vals = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            vals.append(number)
    if not vals:
        return (None, None, 0)
    m = statistics.mean(vals)
    if len(vals) == 1:
        # The observed value is still useful; its between-repetition CI is not estimable.
        return (round(m, 3), None, 1)
    sd = statistics.stdev(vals)
    half = t95(len(vals)) * sd / math.sqrt(len(vals))
    return (round(m, 3), round(half, 3), len(vals))


# ----- building blocks -----------------------------------------------------
def lab_hostel_mobile(clients, **common):
    """Split clients 50/30/20 into three groups with distinct id ranges."""
    n_lab = clients // 2
    n_host = int(clients * 0.3)
    n_mob = clients - n_lab - n_host
    groups = []
    off = 0
    for name, n, extra in [("lab", n_lab, []),
                           ("hostel", n_host, []),
                           ("mobile", n_mob, [])]:
        args = ["--clients", str(n), "--group", name, "--id-offset", str(off)]
        for k, v in common.items():
            args += ["--" + k.replace("_", "-")] + ([] if v is True else [str(v)])
        groups.append({"name": name, "args": args + extra})
        off += n
    return groups


def one_group(clients, group="lab", off=0, **common):
    args = ["--clients", str(clients), "--group", group, "--id-offset", str(off)]
    for k, v in common.items():
        args += ["--" + k.replace("_", "-")] + ([] if v is True else [str(v)])
    return [{"name": group, "args": args}]


# ----- experiment definitions ----------------------------------------------
def E1(clients, port, seed):
    """Concurrency model comparison: V1 vs V3 at a ladder of client counts."""
    trials = []
    for v in ("v1", "v3"):
        for n in sorted({max(50, clients // 20), clients // 4, clients // 2, clients}):
            trials.append((f"{v}_{n}", {
                "version": v, "port": port,
                "server_args": ["--exam-duration", "60", "--flush", "group"],
                "loadgens": one_group(n, arrival_window=10, save_interval=8,
                                      hb_interval=10, seed=seed, no_paper=True)}))
    return trials


def E2(clients, port, seed):
    """Start-of-exam burst: vary backlog/somaxconn, 10 s vs 60 s window."""
    trials = []
    for window in (10, 60):
        for backlog in (128, 4096):
            trials.append((f"w{window}_bl{backlog}", {
                "version": "v3", "port": port,
                "server_args": ["--backlog", str(backlog), "--exam-duration", "40"],
                "loadgens": one_group(clients, arrival_window=window, only_login=True,
                                      seed=seed)}))
    return trials


def E3(clients, port, seed):
    """Deadline spike: NODELAY on/off x flush per-save/group."""
    trials = []
    for nodelay in (1, 0):
        for flush in ("per-save", "group"):
            lg = one_group(clients, arrival_window=3, save_interval=4,
                           spike_window=5, nodelay=nodelay, seed=seed)
            if not nodelay:
                # with Nagle on, split the write so the delayed-ACK stall shows
                lg[0]["args"].append("--split-writes")
            trials.append((f"nd{nodelay}_{flush}", {
                "version": "v3", "port": port,
                "server_args": ["--nodelay", str(nodelay), "--flush", flush,
                                "--exam-duration", "20", "--grace", "15"],
                "loadgens": lg}))
    return trials


def E4(clients, port, seed):
    """TIME_WAIT: persistent vs per-request, client-closes vs server-closes."""
    n = min(clients, 400)                         # high connection RATE, fewer students
    trials = [("persistent", {
        "version": "v3", "port": port,
        "server_args": ["--exam-duration", "60"],
        "loadgens": one_group(n, mode="persistent", save_interval=2,
                              arrival_window=5, seed=seed)})]
    for closer in ("client", "server"):
        trials.append((f"per-request_{closer}close", {
            "version": "v3", "port": port,
            "server_args": ["--exam-duration", "60"],
            "loadgens": one_group(n, mode="per-request", closer=closer,
                                  save_interval=2, hb_interval=2, arrival_window=5,
                                  seed=seed)}))
    return trials


def E5(clients, port, seed):
    """Failures and recovery: 5% disconnect + a server crash mid-exam."""
    return [("crash_recover", {
        "version": "v3", "port": port, "crash_at": 20, "crash_down_s": 3,
        "server_args": ["--exam-duration", "70", "--flush", "group"],
        "loadgens": lab_hostel_mobile(clients, arrival_window=10, save_interval=5,
                                      hb_interval=5, disconnect_prob=5, seed=seed)})]


def E6(clients, port, seed):
    """Heterogeneous clients: the three path groups together (needs tc)."""
    return [("hetero", {
        "version": "v3", "port": port,
        "server_args": ["--exam-duration", "90"],
        "loadgens": lab_hostel_mobile(clients, arrival_window=30, save_interval=20,
                                      hb_interval=10, disconnect_prob=1, seed=seed)})]


def E8(clients, port, seed):
    """TCP tuning: NODELAY and server send-buffer size, paper download time."""
    trials = []
    for nodelay in (0, 1):
        for sndbuf in (0, 65536):
            sa = ["--nodelay", str(nodelay), "--exam-duration", "60"]
            if sndbuf:
                sa += ["--sndbuf", "65536"]
            trials.append((f"nd{nodelay}_snd{sndbuf}", {
                "version": "v3", "port": port, "server_args": sa,
                "loadgens": one_group(clients, group="mobile", arrival_window=20,
                                      save_interval=10, nodelay=nodelay, seed=seed)}))
    return trials


DEFS = {"E1": E1, "E2": E2, "E3": E3, "E4": E4, "E5": E5, "E6": E6, "E8": E8}
# E7 (security hardening) is run manually in the isolated lab: see
# experiments/E7_security.md. It is not automated here on purpose.


# ----- aggregation ---------------------------------------------------------
def read_trial(out):
    """Pull the numbers we care about out of one trial's result files."""
    m = {}
    srv = None
    for cand in ("server2/summary.json", "server/summary.json"):
        p = os.path.join(out, cand)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                srv = json.load(f)
            break
    lg_sums = []
    for name in os.listdir(out):
        p = os.path.join(out, name, "summary.json")
        if os.path.isdir(os.path.join(out, name)) and os.path.exists(p) and name not in ("server", "server2"):
            with open(p, encoding="utf-8") as f:
                lg_sums.append(json.load(f))
    # Pool individual successful request observations before computing percentiles.
    # Taking the maximum of per-group p95s is not the p95 of the combined sample.
    latencies = {t: [] for t in ("LOGIN", "SAVE", "SUBMIT", "GET_PAPER")}
    setup_ms, connect_attempts, connect_failed = [], 0, 0
    fairness_counts = {}
    expected_submit_ids = set()
    login_starts = []
    submit_starts = []
    submit_completions = []
    request_starts = []
    request_completions = []
    successful_latencies = []
    successful_login_ids = set()
    successful_submit_ids = set()
    successful_login_rows = 0
    successful_submit_rows = 0
    successful_request_rows = 0
    for name in os.listdir(out):
        folder = os.path.join(out, name)
        if not os.path.isdir(folder) or name in ("server", "server2"):
            continue
        summary_path = os.path.join(folder, "summary.json")
        if not os.path.exists(summary_path):
            continue
        with open(summary_path, encoding="utf-8") as f:
            summary = json.load(f)
        config = summary.get("config", {})
        try:
            client_count = int(summary.get("clients", config.get("clients", 0)))
            id_offset = int(config.get("id_offset", 0))
            if client_count > 0:
                for i in range(client_count):
                    sid = f"s{id_offset + i:05d}"
                    fairness_counts.setdefault(sid, 0)
                    if not config.get("only_login", False):
                        expected_submit_ids.add(sid)
        except (TypeError, ValueError):
            pass

        request_path = os.path.join(folder, "requests.csv")
        if os.path.exists(request_path):
            with open(request_path, newline="", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    req_type = row.get("type")
                    is_success = row.get("result") == "ok"
                    if is_success:
                        successful_request_rows += 1
                    if is_success and req_type == "LOGIN":
                        successful_login_rows += 1
                        if row.get("sid"):
                            successful_login_ids.add(row["sid"])
                    if is_success and req_type == "SUBMIT":
                        successful_submit_rows += 1
                        if row.get("sid"):
                            successful_submit_ids.add(row["sid"])
                    try:
                        start_ts = float(row["start_ts"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not math.isfinite(start_ts):
                        continue
                    request_starts.append(start_ts)
                    if req_type == "SUBMIT":
                        submit_starts.append(start_ts)
                    try:
                        latency_ms = float(row["latency_ms"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not math.isfinite(latency_ms) or latency_ms < 0:
                        continue
                    completion_ts = start_ts + latency_ms / 1000.0
                    request_completions.append(completion_ts)
                    if is_success:
                        successful_latencies.append(latency_ms)
                    if is_success and req_type in latencies:
                        latencies[req_type].append(latency_ms)
                    if is_success and req_type == "LOGIN":
                        login_starts.append(start_ts)
                    if is_success and req_type == "SUBMIT" and row.get("sid"):
                        submit_completions.append((row["sid"], completion_ts))

        connects_path = os.path.join(folder, "connects.csv")
        if os.path.exists(connects_path):
            with open(connects_path, newline="", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    connect_attempts += 1
                    if row.get("ok") == "1":
                        try:
                            setup_ms.append(float(row["setup_ms"]))
                        except (KeyError, TypeError, ValueError):
                            pass
                    else:
                        connect_failed += 1

        ack_path = os.path.join(folder, "acked.csv")
        if os.path.exists(ack_path):
            with open(ack_path, newline="", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    if row.get("kind") == "SAVE" and row.get("sid"):
                        fairness_counts[row["sid"]] = fairness_counts.get(row["sid"], 0) + 1

    for req_type, values in latencies.items():
        if values:
            values.sort()
            m[f"{req_type}_mean_ms"] = round(statistics.mean(values), 3)
            m[f"{req_type}_p95_ms"] = _percentile(values, 95)
            m[f"{req_type}_p99_ms"] = _percentile(values, 99)
    m["successful_requests"] = successful_request_rows
    m["successful_logins"] = successful_login_rows
    m["unique_successful_logins"] = len(successful_login_ids)
    m["successful_submissions"] = successful_submit_rows
    m["unique_successful_submissions"] = len(successful_submit_ids)
    m["measured_throughput_rps"] = None
    m["login_to_final_submit_s"] = None
    m["submission_spike_completion_s"] = None
    if successful_latencies:
        m["mean_request_latency_ms"] = round(statistics.mean(successful_latencies), 3)
    if request_starts and request_completions:
        observation_s = max(request_completions) - min(request_starts)
        if observation_s > 0:
            m["measured_throughput_rps"] = round(successful_request_rows / observation_s, 3)
    if (expected_submit_ids and expected_submit_ids.issubset(successful_submit_ids)
            and login_starts and submit_completions):
        final_submit_response = max(
            done for sid, done in submit_completions if sid in expected_submit_ids)
        m["login_to_final_submit_s"] = round(final_submit_response - min(login_starts), 3)
        if submit_starts:
            m["submission_spike_completion_s"] = round(
                final_submit_response - min(submit_starts), 3)
    if connect_attempts:
        setup_ms.sort()
        m["connect_fail"] = connect_failed
        m["connect_attempts"] = connect_attempts
        m["connect_fail_pct"] = round(100 * connect_failed / connect_attempts, 3)
        m["connect_p95_ms"] = _percentile(setup_ms, 95) if setup_ms else None
    if fairness_counts:
        m["fairness_jain_save_acks"] = jains_index(fairness_counts.values())
    gaveup = sum(g["counters"].get("gave_up", 0) for g in lg_sums)
    m["gave_up"] = gaveup
    if srv:
        c = srv.get("counters", {})
        m["server_errors"] = c.get("errors", 0)
        m["server_rejects"] = c.get("rejects", 0)
        m["server_busy"] = c.get("busy", 0)
        m["dup_saves"] = c.get("dup_saves", 0)
    v = os.path.join(out, "verify.json")
    if not os.path.exists(v):
        raise ValueError(f"trial has no correctness report: {v}")
    with open(v, encoding="utf-8") as f:
        vj = json.load(f)
    if not vj.get("PASS"):
        raise ValueError(f"trial failed correctness verification: {v}")
    m["lost_answers"] = vj["lost_saves"] + vj["lost_submits"]
    m["duplicates"] = vj["duplicate_answer_rows"] + vj["duplicate_submissions"]
    # peak server resource use from metrics.csv
    peak = read_peaks(out)
    m.update(peak)
    return m


def read_peaks(out):
    import csv
    peak = {}
    for cand in ("server/metrics.csv", "server2/metrics.csv"):
        p = os.path.join(out, cand)
        if not os.path.exists(p):
            continue
        with open(p) as f:
            for row in csv.DictReader(f):
                for col, key in [("rss_mb", "peak_rss_mb"), ("open_fds", "peak_fds"),
                                 ("open_handles", "peak_handles"),
                                 ("cpu_pct", "peak_cpu_pct"), ("conns_active", "peak_conns"),
                                 ("tcp_tw", "peak_time_wait"), ("store_queue", "peak_store_q")]:
                    try:
                        val = float(row.get(col) or "nan")
                    except ValueError:
                        continue
                    if val == val:   # not nan
                        peak[key] = max(peak.get(key, 0), val)
    return peak


def _percentile(sorted_values, p):
    if not sorted_values:
        return None
    k = (len(sorted_values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    return round(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (k - lo), 3)


def jains_index(values):
    values = list(values)
    denominator = len(values) * sum(x * x for x in values)
    if not values or denominator == 0:
        return None
    return round(sum(values) ** 2 / denominator, 4)


def configured_client_total(cfg):
    """Count unique students from the actual load-generator command arguments."""
    expected, _submits = configured_student_plan(cfg.get("loadgens", []))
    return len(set().union(*expected.values()))


MAX_SEED = (1 << 63) - 1


def _loadgen_seeds(loadgens):
    """Read explicit --seed values from a stored experiment configuration."""
    values = set()
    for loadgen in loadgens:
        args = list(loadgen.get("args", []))
        for index, arg in enumerate(args):
            if arg == "--seed" and index + 1 < len(args):
                values.add(int(args[index + 1]))
            elif arg.startswith("--seed="):
                values.add(int(arg.split("=", 1)[1]))
    return values


def existing_experiment_seeds(experiment, results_root=None):
    """Collect seeds reserved by campaigns or recorded in manifests."""
    root = Path(results_root or Path(__file__).resolve().parents[1] / "results")
    used = set()
    if not root.exists():
        return used
    # Reserve campaign seeds even if a run stopped before creating its first
    # run_manifest.json. A failed or partial attempt must not silently reuse
    # the same random stream as a later repetition.
    for campaign_path in root.rglob("campaign.json"):
        try:
            campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot check seed history in {campaign_path}: {exc}") from exc
        if campaign.get("experiment") == experiment:
            try:
                used.update(int(seed) for seed in campaign.get("seed_values", []))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid seed list in {campaign_path}: {exc}") from exc
    for manifest_path in root.rglob("run_manifest.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot check seed history in {manifest_path}: {exc}") from exc
        config = manifest.get("config", {})
        manifest_experiment = config.get("experiment")
        if manifest_experiment is None:
            # Existing manifests predate the explicit experiment field.
            manifest_experiment = experiment if experiment in manifest_path.relative_to(root).parts else None
        if manifest_experiment != experiment:
            continue
        used.update(_loadgen_seeds(config.get("loadgens", [])))
    return used


def select_seed_base(experiment, repetitions, requested=None, results_root=None):
    """Choose a contiguous seed range that is unique within stored evidence."""
    if repetitions < 1:
        raise ValueError("repetitions must be positive")
    used = existing_experiment_seeds(experiment, results_root)
    if requested is not None:
        if requested < 0 or requested + repetitions - 1 > MAX_SEED:
            raise ValueError(f"seed range must be within 0..{MAX_SEED}")
        proposed = set(range(requested, requested + repetitions))
        overlap = sorted(proposed & used)
        if overlap:
            raise ValueError(f"seed range overlaps seeds already recorded for {experiment}: {overlap}")
        return requested
    if repetitions > MAX_SEED + 1:
        raise ValueError("repetition count exceeds the supported seed range")
    for _ in range(128):
        base = secrets.randbelow(MAX_SEED - repetitions + 2)
        if not (set(range(base, base + repetitions)) & used):
            return base
    raise RuntimeError(f"could not select an unused seed range for {experiment}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment", nargs="?", choices=list(DEFS), help="E1..E8 (E7 is manual)")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--profile", default="full", choices=list(PROFILES))
    ap.add_argument("--clients-scale", type=float, default=1.0)
    ap.add_argument("--seed-base", type=int, default=None,
                    help="first repetition seed; default is an unused random 63-bit seed")
    ap.add_argument("--out", default=None)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.experiment:
        for k, fn in DEFS.items():
            print(f"{k}: {fn.__doc__.strip().splitlines()[0]}")
        print("E7: instructor-supervised evidence pending, see experiments/E7_security.md")
        return
    if a.reps < 1:
        ap.error("--reps must be at least 1")
    if not math.isfinite(a.clients_scale) or a.clients_scale <= 0:
        ap.error("--clients-scale must be a finite positive number")
    try:
        seed_base = select_seed_base(a.experiment, a.reps, a.seed_base)
    except (ValueError, RuntimeError) as exc:
        ap.error(str(exc))
    prof = PROFILES[a.profile]
    clients = max(10, int(prof["clients"] * a.clients_scale))
    out_root = project_path(a.out or f"results/{a.experiment}")
    try:
        require_fresh_directory(out_root)
    except FileExistsError as exc:
        ap.error(str(exc))

    campaign = {
        "experiment": a.experiment,
        "profile": a.profile,
        "clients_scale": a.clients_scale,
        "seed_base": seed_base,
        "seed_values": list(range(seed_base, seed_base + a.reps)),
        "repetitions": a.reps,
        "seed_policy": "distinct within this experiment and checked against campaign reservations and run manifests",
    }
    with open(os.path.join(out_root, "campaign.json"), "x", encoding="utf-8") as f:
        json.dump(campaign, f, indent=2)
    print(f"Using {a.reps} distinct {a.experiment} seeds from {seed_base} "
          f"through {seed_base + a.reps - 1}", flush=True)

    raw = {}
    for rep in range(a.reps):
        seed = seed_base + rep
        for label, cfg in DEFS[a.experiment](clients, prof["port"], seed):
            cfg = copy.deepcopy(cfg)
            cfg["experiment"] = a.experiment
            cfg["out"] = os.path.join(out_root, label, f"rep{rep}")
            actual_clients = configured_client_total(cfg)
            print(f"\n=== {a.experiment} {label} rep{rep} "
                  f"(seed {seed}, clients {actual_clients}) ===", flush=True)
            try:
                run_trial(cfg)
            except Exception as e:
                print(f"  trial failed: {e}")
                raise
            raw.setdefault(label, []).append(read_trial(cfg["out"]))

    # build table
    rows = []
    metrics_seen = []
    for label, reps in raw.items():
        for m in reps:
            for k in m:
                if k not in metrics_seen:
                    metrics_seen.append(k)
    for label, reps in raw.items():
        for metric in metrics_seen:
            mean, half, n = ci95([r.get(metric) for r in reps])
            if mean is not None:
                rows.append((label, metric, mean, half, n))
    with open(os.path.join(out_root, "table.csv"), "x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["config", "metric", "mean", "ci95_halfwidth", "n"])
        for config, metric, mean, half, n in rows:
            writer.writerow([config, metric, mean, "" if half is None else half, n])
    with open(os.path.join(out_root, "raw.json"), "x", encoding="utf-8") as f:
        json.dump(raw, f, indent=2)
    print(f"\nWrote {out_root}/table.csv ({len(rows)} rows)")
    # pretty print
    for label in raw:
        print(f"\n[{label}]")
        for r in rows:
            if r[0] == label:
                ci = f" +/- {r[3]}" if r[3] is not None else " (95% CI unavailable for n=1)"
                print(f"   {r[1]:<20} {r[2]}{ci}  (n={r[4]})")


if __name__ == "__main__":
    main()
