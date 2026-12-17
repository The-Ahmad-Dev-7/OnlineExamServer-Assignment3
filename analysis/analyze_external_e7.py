"""Reconcile a pinned third-party E7 measurement snapshot and summarize the runs."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from statistics import mean, quantiles, stdev


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def interval(values):
    assert len(values) == 5
    return {"mean": mean(values), "ci95_halfwidth": 2.776445 * stdev(values) / len(values) ** 0.5}


def reconcile(snapshot):
    provenance = load_json(snapshot / "verified-manifest.json")
    for name, record in provenance["files"].items():
        data = (snapshot / name).read_bytes()
        assert len(data) == record["bytes"] and hashlib.sha1(
            f"blob {len(data)}\0".encode() + data
        ).hexdigest() == record["git_blob"], name

    trials = []
    for section in ("E7", "LAB_E7"):
        root = snapshot / "results" / section
        for run in csv_rows(root / "runs.csv"):
            case, repetition = run["config"], int(run["rep"])
            rep_dir = root / "raw" / case / f"rep{repetition}"
            client_dir = rep_dir / "loadgen"
            summary = load_json(client_dir / "summary.json")
            metadata = load_json(client_dir / "meta.json")
            clients = csv_rows(client_dir / "clients.csv")
            connections = csv_rows(client_dir / "connections.csv")
            logins = [float(r["login_ms"]) for r in clients if r["login_ms"]]
            submitted = sum(int(r["submitted"]) for r in clients)
            failed_connections = sum(int(r["ok"]) == 0 for r in connections)
            assert run["status"] == "ok"
            assert len({r["student"] for r in clients}) == len(clients) == summary["clients"] == metadata["students"]
            assert len(logins) == summary["students_logged_in"]
            assert submitted == summary["students_submitted"]
            assert len(connections) == summary["connect_attempts"]
            assert failed_connections == summary["connect_failures"] == int(run["connect_failures"])
            assert float(run["login_p95_ms"]) == summary["login_p95_ms"]
            trial = {
                "dataset": section, "case": case, "rep": repetition, "logged_t0": metadata["t0"],
                "students": len(clients), "legitimate_logins": len(logins), "legitimate_submissions": submitted,
                "failed_tcp_attempts": failed_connections, "tcp_attempts": len(connections),
                "reported_login_p95_ms": summary["login_p95_ms"],
                "successful_client_login_p95_ms": quantiles(logins, n=20, method="inclusive")[-1],
            }
            if section == "LAB_E7":
                for field, key in (("listen_drops", "k_TcpExtListenDrops"),
                                   ("syncookies_sent", "k_TcpExtSyncookiesSent"),
                                   ("syncookies_received", "k_TcpExtSyncookiesRecv")):
                    trial[field] = int(run[key])
                states = (rep_dir / "ss_during_flood.txt").read_text(encoding="utf-8")
                trial["syn_recv_snapshot"] = int(re.search(r"^SYN_RECV=(\d+)$", states, re.M)[1])
            else:
                assert submitted == int(run["students_submitted"])
                trial["server_read_timeouts"] = int(float(run["srv_read_timeouts"]))
                trial["server_rejected_connections"] = int(float(run["srv_rejected_connections"]))
            trials.append(trial)

    conditions = []
    for case in dict.fromkeys((r["dataset"], r["case"]) for r in trials):
        group = [r for r in trials if (r["dataset"], r["case"]) == case]
        assert len({r["logged_t0"] for r in group}) == 5
        assert {r["rep"] for r in group} == set(range(1, 6))
        metrics = {k: interval([r[k] for r in group]) for k in group[0]
                   if k not in {"dataset", "case", "rep", "logged_t0"}}
        conditions.append({"dataset": case[0], "case": case[1], "trials": len(group), "metrics": metrics})
    assert len(conditions) == 7 and len(trials) == 35
    return {"source_commit": provenance["commit"], "verified_source_files": len(provenance["files"]),
            "trials": trials, "conditions": conditions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = reconcile(args.snapshot)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
