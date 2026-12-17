"""Verify the offline E7 ordinary-traffic captures against the student and kernel records."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import struct

def read_handshakes(path):
    data=path.read_bytes()
    endian={b"\xd4\xc3\xb2\xa1":"<",b"\xa1\xb2\xc3\xd4":">",b"\x4d\x3c\xb2\xa1":"<",b"\xa1\xb2\x3c\x4d":">"}[data[:4]]
    assert struct.unpack_from(endian+"I",data,20)[0]==1, "expected Ethernet loopback capture"
    pos=24
    flags=[]
    while pos<len(data):
        _,_,cap,wire=struct.unpack_from(endian+"IIII",data,pos)
        assert 0<cap<=wire
        start=pos+16
        frame=data[start:start+cap]
        assert len(frame)==cap and frame[12:14]==b"\x08\x00" and frame[23]==6
        offset=14+4*(frame[14]&15)
        assert 5052 in struct.unpack_from(">HH",frame,offset)
        flag=frame[offset+13]
        assert flag&2
        flags.append(flag)
        pos=start+cap
    assert pos==len(data)
    return dict(syn=sum(not flag&16 for flag in flags),synack=sum(bool(flag&16) for flag in flags),
                packets=len(flags),sha256=hashlib.sha256(data).hexdigest())

def kernel(path):
    keys={"TcpExtSyncookiesSent","TcpExtSyncookiesRecv","TcpExtSyncookiesFailed","TcpExtListenOverflows","TcpExtListenDrops"}
    return {a[0]:int(a[1]) for line in path.read_text().splitlines() if len(a:=line.split())>=2 and a[0] in keys}

def analyze(root):
    trials=[]
    for mode in (0,1,2):
        for seed in range(51701,51706):
            d=root/f"policy-{mode}"/str(seed)
            src=json.loads((d/"clients.json").read_text())
            assert src["seed"]==seed and src["cookie_mode"]==mode
            rows=src["rows"]
            assert len(rows)==len({r["student"] for r in rows})==16
            trace=read_handshakes(d/"handshakes.pcap")
            assert trace["syn"]>=16 and trace["synack"]>=16,(d,trace)
            before=kernel(d/"nstat-before.txt"); after=kernel(d/"nstat-after.txt")
            assert len(before)==len(after)==5
            trials.append(dict(mode=mode,seed=seed,logins=len(rows),submits=sum(r["submitted"] for r in rows),
                mean_login_ms=statistics.mean(r["login_ms"] for r in rows),**trace,
                **{k:after[k]-before[k] for k in before}))
    conditions=[]
    for mode in (0,1,2):
        group=[r for r in trials if r["mode"]==mode]
        vals=[r["mean_login_ms"] for r in group]
        conditions.append(dict(mode=mode,logins=sum(r["logins"] for r in group),submits=sum(r["submits"] for r in group),
                         packets=sum(r["packets"] for r in group),cookies_sent=sum(r["TcpExtSyncookiesSent"] for r in group),
                         cookies_validated=sum(r["TcpExtSyncookiesRecv"] for r in group),mean_login_ms=statistics.mean(vals),
                         ci95_halfwidth_ms=2.776445*statistics.stdev(vals)/len(vals)**.5))
    return dict(trials=trials,conditions=conditions)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(analyze(a.root),indent=2)+"\n",encoding="utf-8")
