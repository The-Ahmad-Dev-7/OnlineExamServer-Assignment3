"""Summarize per-student timings and paired nstat snapshots from the offline Linux E2 run."""
import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import mean, stdev

def counters(path):
    result = {}
    for line in path.read_text().splitlines():
        fields = line.split()
        if len(fields) > 1 and fields[1].isdigit():
            result[fields[0]] = int(fields[1])
    return result

def quantile(values, p):
    s = sorted(values)
    pos = (len(s) - 1) * p
    i = int(pos)
    return s[i] + (pos - i) * (s[min(i + 1, len(s)-1)] - s[i])

def analyze(root):
    runs = []
    for f in sorted(root.glob("b*-k*-w*-s*/clients.csv.gz")):
        b, k, w, s = [int(v[1:]) for v in f.parent.name.split("-")]
        with gzip.open(f, "rt") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == len({v["student_index"] for v in rows}) == 2000
        ack = [v for v in rows if v["result"]=="ACK"]
        connect = [float(v["connect_ms"]) for v in rows if v["connect_ms"]]
        before = counters(f.parent/"nstat-before.txt")
        after = counters(f.parent/"nstat-after.txt")
        row = dict(backlog=b,somaxconn=k,window=w,seed=s,ack=len(ack),
                   errors=dict(Counter(v["result"] for v in rows if v["result"]!="ACK")),
                   first_start_s=min(float(v["started_s"]) for v in rows),
                   last_start_s=max(float(v["started_s"]) for v in rows))
        for key in ("TcpExtListenOverflows","TcpExtListenDrops","TcpExtTCPSynRetrans"):
            row[key]=after[key]-before[key]
        for label, values in (("setup",connect),("login",[float(v["login_total_ms"]) for v in ack])):
            for p in (.50,.95,.99):
                row[f"{label}_p{round(100*p)}_ms"]=quantile(values,p) if values else None
        runs.append(row)
    groups=[]
    for case in sorted({(r["backlog"],r["somaxconn"],r["window"]) for r in runs}):
        group=[r for r in runs if (r["backlog"],r["somaxconn"],r["window"])==case]
        assert len(group)==5 and len({r["seed"] for r in group})==5
        names=["ack","last_start_s","setup_p50_ms","setup_p95_ms","setup_p99_ms","login_p95_ms",
               "TcpExtListenOverflows","TcpExtListenDrops","TcpExtTCPSynRetrans"]
        stats={}
        for name in names:
            v=[r[name] for r in group if r[name] is not None]
            if len(v)==5:
                stats[name]={"mean":mean(v),"ci95_halfwidth":2.776445*stdev(v)/len(v)**0.5}
        groups.append(dict(backlog=case[0],somaxconn=case[1],window=case[2],summary=stats))
    assert len(groups)==4
    return dict(runs=runs,conditions=groups)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(analyze(a.source),indent=2)+"\n",encoding="utf-8")
