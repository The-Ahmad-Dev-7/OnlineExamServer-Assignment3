"""Summarize the bounded three-path exam workload and Linux evidence."""
import collections
import json
import math
import re
import socket
import statistics as st
import struct
import sys
from pathlib import Path

def estimate(values):
    n=len(values)
    return dict(n=n,mean=st.mean(values),ci95_halfwidth=2.77645*st.stdev(values)/math.sqrt(n) if n==5 else None)

def parse_trace(path):
    data=path.read_bytes()
    endian="<" if data[:4] in (b"\xd4\xc3\xb2\xa1",b"\x4d\x3c\xb2\xa1") else ">"
    link=struct.unpack_from(endian+"I",data,20)[0]
    offset={1:14,113:16,276:20}[link]
    pos=24; count=0; last_syn={}; repeats=[]; windows=collections.defaultdict(list)
    while pos+16<=len(data):
        sec,frac,cap,orig=struct.unpack_from(endian+"4I",data,pos)
        pkt=data[pos+16:pos+16+cap];pos+=16+cap
        if len(pkt)<offset+40 or pkt[offset]>>4!=4 or pkt[offset+9]!=6: continue
        tcp=offset+(pkt[offset]&15)*4
        if len(pkt)<tcp+20: continue
        count+=1
        sport,dport,seq=struct.unpack_from("!HHI",pkt,tcp)
        src=socket.inet_ntoa(pkt[offset+12:offset+16])
        if dport==5050 and pkt[tcp+13]&0x12==0x10 and src.startswith("10.66."):
            windows[src].append(struct.unpack_from("!H",pkt,tcp+14)[0])
        if pkt[tcp+13]&0x12==2 and dport==5050:
            key=(socket.inet_ntoa(pkt[offset+12:offset+16]),sport,dport,seq)
            now=sec+frac/(1e9 if data[:4] in (b"\x4d\x3c\xb2\xa1",b"\xa1\xb2\x3c\x4d") else 1e6)
            if key in last_syn and now-last_syn[key]>.05: repeats.append(dict(client=key[0],gap_s=now-last_syn[key]))
            last_syn[key]=now
    return dict(tcp_packets=count,linktype=link,observed_client_syn_flows=len(last_syn),repeated_syn_intervals=repeats,
                client_advertised_window_raw={g:[min(v),max(v)] for g,v in windows.items()})

def counters(path):
    return {s[0]:int(s[1]) for line in path.read_text().splitlines() if len(s:=line.split())>=2 and s[1].isdigit()}

def main(root):
    rows=json.loads((root/"requests.json").read_text())
    result={"trials":[],"cells":[],"configuration_evidence":{}}
    for nd in (0,1):
        for buf in (0,65536):
            folder=root/f"nd{nd}-buf{buf}"
            if not (folder/"verify.json").exists(): continue
            before=counters(folder/"nstat-before.txt"); after=counters(folder/"nstat-after.txt")
            ss="".join(x.read_text() for x in folder.glob("ss-*.txt"))
            result["configuration_evidence"][folder.name]=dict(trace=parse_trace(folder/"exam.pcap"),
                verification=json.loads((folder/"verify.json").read_text()),kernel_counter_change={
                k:after.get(k,0)-before.get(k,0) for k in ("TcpRetransSegs","TcpExtListenDrops","TcpExtListenOverflows","TcpExtTCPTimeouts")},
                cwnd_observed=sorted(set(map(int,re.findall(r"\bcwnd:(\d+)",ss)))),
                rto_ms_observed=sorted(set(map(float,re.findall(r"\brto:([\d.]+)",ss)))))
            for g in ("lab","hostel","mobile"):
                trials=[]
                for seed in range(51701,51706):
                    cohort=[r for r in rows if (r["nodelay"],r["buffer"],r["group"],r["seed"])==(nd,buf,g,seed)]
                    ok=[r for r in cohort if r["completed"]]
                    if not ok: continue
                    rates=[r["paper_bytes"]/r["GET_PAPER_ms"] for r in ok]
                    trials.append(dict(seed=seed,configured=len(cohort),completed=len(ok),paper_ms=st.mean(r["GET_PAPER_ms"] for r in ok),
                         save_ms=st.mean(r["SAVE_ms"] for r in ok),setup_ms=st.mean(r["connect_ms"] for r in ok),
                         fairness=sum(rates)**2/(len(rates)*sum(x*x for x in rates))))
                result["trials"].append(dict(nodelay=nd,buffer=buf,group=g,observations=trials))
                if trials: result["cells"].append(dict(nodelay=nd,buffer=buf,group=g,
                     **{k:estimate([r[k] for r in trials]) for k in ("paper_ms","save_ms","setup_ms","fairness")}))
    (root/"analysis-summary.json").write_text(json.dumps(result,indent=2))
    return result

if __name__=="__main__": main(Path(sys.argv[1]))
