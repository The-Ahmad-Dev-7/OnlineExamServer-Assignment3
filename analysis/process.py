"""
process.py - turn raw CSVs into the graphs the report needs. Uses only
matplotlib + numpy. Each function is safe if its inputs are missing.

  python -m analysis.process --exp E1 --dir results/E1
  python -m analysis.process --server results/E2/.../server --loadgen results/E2/.../lg0

Figures are written as PNGs next to the data. Nothing here invents numbers;
it only reads what the runs produced.
"""

import argparse
import csv
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def _read_csv(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def _floats(rows, col):
    out = []
    for r in rows:
        try:
            out.append(float(r[col]))
        except (ValueError, KeyError, TypeError):
            out.append(np.nan)
    return np.array(out)


# ---- per-run figures ------------------------------------------------------
def latency_cdf(loadgen_dirs, out_png, title):
    plt.figure(figsize=(7, 4.5))
    plotted = False
    for d in loadgen_dirs:
        f = os.path.join(d, "requests.csv")
        if not os.path.exists(f):
            continue
        rows = [r for r in _read_csv(f) if r["type"] == "SAVE" and r["result"] == "ok"]
        lat = np.sort(_floats(rows, "latency_ms"))
        lat = lat[np.isfinite(lat) & (lat > 0)]
        if len(lat):
            y = np.arange(1, len(lat) + 1) / len(lat)
            plt.plot(lat, y, label=os.path.basename(d.rstrip("/")))
            plotted = True
    if not plotted:
        plt.close()
        return False
    plt.xscale("log")
    plt.xlabel("successful SAVE request latency, including retries (ms, log scale)")
    plt.ylabel("fraction of requests <= x")
    plt.title(title)
    plt.grid(True, which="both", alpha=0.3)
    plt.legend(fontsize=8, title="load generator")
    plt.tight_layout()
    plt.savefig(out_png, dpi=120)
    plt.close()
    return True


def setup_time_hist(loadgen_dirs, out_png, title):
    plt.figure(figsize=(7, 4.5))
    allvals = []
    for d in loadgen_dirs:
        f = os.path.join(d, "connects.csv")
        if os.path.exists(f):
            v = _floats([r for r in _read_csv(f) if r["ok"] == "1"], "setup_ms")
            allvals.append(v[~np.isnan(v)])
    if not allvals:
        plt.close(); return
    data = np.concatenate(allvals)
    data = data[np.isfinite(data)]
    if not len(data):
        plt.close(); return
    plt.hist(data, bins=80)
    plt.xlabel("successful TCP connection setup time (ms)")
    plt.ylabel("connections")
    plt.title(title)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_png, dpi=120)
    plt.close()


def server_timeseries(server_dir, out_png):
    f = os.path.join(server_dir, "metrics.csv")
    if not os.path.exists(f):
        return
    rows = _read_csv(f)
    if not rows:
        return
    ts = _floats(rows, "ts")
    if not np.isfinite(ts).any():
        return
    ts = ts - np.nanmin(ts)
    fig, axes = plt.subplots(4, 2, figsize=(12, 11))
    axes = axes.flat

    def plot_column(ax, col, label):
        values = _floats(rows, col)
        if np.isfinite(values).any():
            ax.plot(ts, values, label=label)
            return True
        return False

    def finish_axis(ax, title, ylabel):
        ax.set_title(title)
        ax.set_xlabel("elapsed time (s)")
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.3)
        handles, labels = ax.get_legend_handles_labels()
        if labels:
            ax.legend(fontsize=8)

    plot_column(axes[0], "conns_active", "active")
    finish_axis(axes[0], "Active server connections", "connections")

    for col, label in (("SAVE_p50", "p50"), ("SAVE_p95", "p95"), ("SAVE_p99", "p99")):
        plot_column(axes[1], col, label)
    finish_axis(axes[1], "SAVE request latency", "milliseconds")

    plot_column(axes[2], "cpu_pct", "process CPU")
    finish_axis(axes[2], "Server process CPU", "% of one logical CPU")
    plot_column(axes[3], "rss_mb", "resident set")
    finish_axis(axes[3], "Server process memory", "MB resident")

    plot_column(axes[4], "open_fds", "Linux file descriptors")
    plot_column(axes[4], "open_handles", "Windows handles")
    finish_axis(axes[4], "Process descriptors / handles", "count")

    plot_column(axes[5], "tcp_inuse", "TCP in-use")
    plot_column(axes[5], "tcp_tw", "TIME_WAIT")
    finish_axis(axes[5], "TCP counts (scope documented in summary.json)", "sockets")

    plot_column(axes[6], "store_queue", "queued store writes")
    finish_axis(axes[6], "Store writer queue", "jobs")
    axes[7].set_visible(False)
    plt.tight_layout()
    plt.savefig(out_png, dpi=120)
    plt.close()


def jains_index(loadgen_dirs):
    """Jain fairness of successful SAVE ACK counts, including zero-ACK clients."""
    per_student = {}
    for d in loadgen_dirs:
        summary_path = os.path.join(d, "summary.json")
        ack_path = os.path.join(d, "acked.csv")
        if os.path.exists(summary_path):
            with open(summary_path, encoding="utf-8") as f:
                summary = json.load(f)
            cfg = summary.get("config", {})
            clients = int(summary.get("clients", cfg.get("clients", 0)))
            offset = int(cfg.get("id_offset", 0))
            for i in range(clients):
                per_student.setdefault(f"s{offset + i:05d}", 0)
        if not os.path.exists(ack_path):
            continue
        for row in _read_csv(ack_path):
            if row.get("kind") == "SAVE" and row.get("sid"):
                per_student[row["sid"]] = per_student.get(row["sid"], 0) + 1
    counts = list(per_student.values())
    denominator = len(counts) * sum(value * value for value in counts)
    if denominator == 0:
        return None
    return round(sum(counts) ** 2 / denominator, 4)


# ---- experiment-level bar charts from table.csv ---------------------------
def bar_from_table(table_csv, metric, out_png, ylabel=None):
    if not os.path.exists(table_csv):
        return
    rows = [r for r in _read_csv(table_csv) if r["metric"] == metric]
    if not rows:
        return
    labels = [r["config"] for r in rows]
    means = [float(r["mean"]) for r in rows]
    err = []
    labels_with_n = []
    for row in rows:
        try:
            value = float(row.get("ci95_halfwidth") or "nan")
        except ValueError:
            value = np.nan
        err.append(value)
        try:
            n = int(row.get("n") or 0)
        except ValueError:
            n = 0
        labels_with_n.append(f"{row['config']}\n(n={n})")
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(max(6, len(labels) * 1.1), 4.5))
    ax.bar(x, means, label="mean")
    error_mask = np.isfinite(np.asarray(err))
    lower_bounds = np.asarray(means) - np.asarray(err)
    clipped = bool(error_mask.any() and np.any(lower_bounds[error_mask] < 0))
    if error_mask.any():
        ax.errorbar(x[error_mask], np.asarray(means)[error_mask],
                    yerr=np.asarray(err)[error_mask], fmt="none", ecolor="black",
                    capsize=4, label="95% Student-t CI")
    ax.set_xticks(x)
    ax.set_xticklabels(labels_with_n, rotation=30, ha="right", fontsize=8)
    ax.set_ylabel(ylabel or metric)
    ax.set_title(metric + " (mean; 95% CI where estimable)")
    ax.grid(True, axis="y", alpha=0.3)
    if np.all(np.asarray(means) >= 0):
        ax.set_ylim(bottom=0)
    ax.legend(fontsize=8)
    if clipped:
        fig.text(0.5, 0.015,
                 "Nonnegative metric: CI lower bounds below zero are clipped; see table.csv for full intervals.",
                 ha="center", fontsize=8)
        fig.tight_layout(rect=(0, 0.08, 1, 1))
    else:
        fig.tight_layout()
    fig.savefig(out_png, dpi=120)
    plt.close()


def loadgen_dirs_under(d):
    out = set()
    for f in glob.glob(os.path.join(d, "**", "requests.csv"), recursive=True):
        out.add(os.path.dirname(f))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp")
    ap.add_argument("--dir")
    ap.add_argument("--server")
    ap.add_argument("--loadgen", nargs="*")
    a = ap.parse_args()

    if a.server:
        server_timeseries(a.server, os.path.join(a.server, "timeseries.png"))
        print("wrote", os.path.join(a.server, "timeseries.png"))
    if a.loadgen:
        latency_cdf(a.loadgen, "latency_cdf.png", "SAVE latency CDF")
        setup_time_hist(a.loadgen, "setup_hist.png", "connection setup time")
        print("Jain SAVE ACK-count fairness:", jains_index(a.loadgen))

    if a.dir:
        table = os.path.join(a.dir, "table.csv")
        for metric, ylabel in [("SAVE_p99_ms", "ms"), ("LOGIN_p95_ms", "ms"),
                               ("connect_fail_pct", "%"), ("peak_rss_mb", "MB"),
                               ("peak_time_wait", "sockets"), ("peak_fds", "file descriptors"),
                               ("peak_handles", "handles"), ("peak_cpu_pct", "% of one CPU"),
                               ("fairness_jain_save_acks", "Jain index (0-1)"),
                               ("connect_attempts", "connections"),
                               ("GET_PAPER_p95_ms", "ms")]:
            bar_from_table(table, metric, os.path.join(a.dir, f"bar_{metric}.png"), ylabel)
        # per-trial figures for the first rep of each config
        for server_dir in glob.glob(os.path.join(a.dir, "*", "rep0", "server*")):
            server_timeseries(server_dir, os.path.join(server_dir, "timeseries.png"))
        for rep0 in glob.glob(os.path.join(a.dir, "*", "rep0")):
            lgs = loadgen_dirs_under(rep0)
            if lgs:
                latency_cdf(lgs, os.path.join(rep0, "latency_cdf.png"),
                            f"{os.path.basename(os.path.dirname(rep0))} SAVE latency")
                setup_time_hist(lgs, os.path.join(rep0, "setup_hist.png"),
                                "connection setup time")
        print("wrote figures under", a.dir)


if __name__ == "__main__":
    main()
