"""Summarize the archived 2,000-client E2 results and verify their source files."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import struct


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def count_packets(path):
    data = path.read_bytes()
    endianness = {b"\xd4\xc3\xb2\xa1": "<", b"\xa1\xb2\xc3\xd4": ">",
                  b"\x4d\x3c\xb2\xa1": "<", b"\xa1\xb2\x3c\x4d": ">"}[data[:4]]
    cursor = 24
    count = 0
    while cursor + 16 <= len(data):
        captured, wire = struct.unpack_from(endianness + "II", data, cursor + 8)
        assert 0 < captured <= wire
        cursor += 16 + captured
        count += 1
    assert cursor == len(data) and count > 0
    return count


def summarize(root):
    provenance = json.loads((root / "verified-manifest.json").read_text(encoding="utf-8"))
    for path, expected in provenance["files"].items():
        data = (root / path).read_bytes()
        assert len(data) == expected["bytes"], path
        header = f"blob {len(data)}\0".encode()
        assert hashlib.sha1(header + data).hexdigest() == expected["git_blob"], path

    all_runs = []
    for dataset in ("LAB_E2", "E2"):
        folder = root / "results" / dataset
        for row in read_csv(folder / "runs.csv"):
            if dataset == "E2" and row["window"] != "60":
                continue
            case = row["config"]
            rep = int(row["rep"])
            evidence = folder / "raw" / case / f"rep{rep}"
            candidates = list(evidence.rglob("summary.json"))
            assert len(candidates) == 1, (case, rep, candidates)
            summary = json.loads(candidates[0].read_text(encoding="utf-8"))
            assert row["status"] == "ok" and summary["clients"] == 2000
            assert int(row["connect_failures"]) == summary["connect_failures"]
            assert float(row["login_p95_ms"]) == summary["login_p95_ms"]
            result = dict(dataset=dataset, case=case, rep=rep, students=summary["clients"],
                          logins=summary["students_logged_in"], login_p95_ms=summary["login_p95_ms"],
                          failed_tcp_attempts=summary["connect_failures"])
            if dataset == "LAB_E2":
                assert (evidence / "ss_server.txt").stat().st_size > 0
                result.update(somaxconn=int(row["somaxconn"]), backlog=int(row["backlog"]),
                              arrival=row["arrival"], packets_in_capture=count_packets(evidence / "syn.pcap"),
                              listen_overflows=int(row["k_TcpExtListenOverflows"]),
                              listen_drops=int(row["k_TcpExtListenDrops"]),
                              client_syn_retransmissions=int(row["k_client_TcpExtTCPSynRetrans"]))
            else:
                result.update(arrival="uniform60", backlog=int(row["backlog"]))
            all_runs.append(result)

    assert sum(r["dataset"] == "LAB_E2" for r in all_runs) == 30
    assert sum(r["dataset"] == "E2" for r in all_runs) == 15
    cells = []
    for condition in dict.fromkeys((r["dataset"], r["case"]) for r in all_runs):
        rows = [r for r in all_runs if (r["dataset"],r["case"]) == condition]
        assert {r["rep"] for r in rows} == {1, 2, 3, 4, 5}
        names = ("logins", "login_p95_ms", "failed_tcp_attempts", "packets_in_capture",
                 "listen_overflows", "listen_drops", "client_syn_retransmissions")
        stats = {}
        for name in names:
            if name not in rows[0]:
                continue
            values = [row[name] for row in rows]
            stats[name] = dict(mean=statistics.mean(values),
                               ci95_halfwidth=2.776445*statistics.stdev(values)/len(values)**0.5)
        cells.append(dict(dataset=condition[0], case=condition[1], repetitions=5,
                          arrival=rows[0]["arrival"], backlog=rows[0]["backlog"],
                          somaxconn=rows[0].get("somaxconn"), summary=stats))
    return dict(commit=provenance["commit"], source_files=len(provenance["files"]),
                conditions=cells, runs=all_runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    result = summarize(options.snapshot)
    options.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
