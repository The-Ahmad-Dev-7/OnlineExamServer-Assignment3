"""Ordinary V3 exam transactions over three isolated Linux network namespaces."""
import concurrent.futures
import csv
import itertools
import json
import os
from pathlib import Path
import random
import signal
import socket
import sqlite3
import subprocess as sp
import sys
import time

from server import protocol as p

E = Path("/evidence")
GROUPS = {"lab": (1, 5), "hostel": (2, 3), "mobile": (3, 2)}


def client(group, seed, idx, port, nodelay, buffer):
    addr = f"10.66.{GROUPS[group][0]}.1"
    sid = f"{group}-{seed}-{idx}"
    rng = random.Random(1000 * seed + 10 * GROUPS[group][0] + idx)
    time.sleep(rng.uniform(0, .12))
    row = {"group": group, "seed": seed, "student": sid, "completed": False}
    try:
        start = time.monotonic()
        with socket.create_connection((addr, port), timeout=20) as sock:
            row["connect_ms"] = 1000*(time.monotonic()-start)
            sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,nodelay)
            if buffer: sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,buffer)
            row["effective_rcvbuf"] = sock.getsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF)
            token = None
            for seq, op in enumerate(("LOGIN","GET_PAPER","SAVE","HEARTBEAT","SUBMIT"),1):
                msg = {"type":op,"seq":seq}
                if op=="LOGIN": msg.update(student_id=sid,password="exam-demo")
                else: msg["token"]=token
                if op=="SAVE": msg.update(qid=1,answer=sid)
                at=time.monotonic()
                p.send_frame(sock,msg)
                reply=p.recv_frame(sock,p.MAX_RESPONSE)
                row[op+"_ms"] = 1000*(time.monotonic()-at)
                if reply["type"] != ("PAPER" if op=="GET_PAPER" else "ACK"):
                    raise ValueError(reply.get("code",reply["type"]))
                if op=="LOGIN": token=reply["token"]
                if op=="GET_PAPER": row["paper_bytes"]=len(p.encode(reply))
            row["completed"]=True
    except (ValueError,OSError,ConnectionError) as exc: row["error"]=str(exc)
    return row


def cohort():
    group,seed,port,nd,buf=sys.argv[2:7]
    with concurrent.futures.ThreadPoolExecutor(GROUPS[group][1]) as pool:
        rows=list(pool.map(lambda idx: client(group,int(seed),idx,int(port),int(nd),int(buf)),
                           range(GROUPS[group][1])))
    print(json.dumps(rows))


def capture(cmd,path,append=False):
    with path.open("a" if append else "w") as f:
        sp.run(cmd,stdout=f,stderr=sp.STDOUT,check=True)


def study():
    rows=[]
    for nd,buf in itertools.product((0,1),(0,65536)):
        run=E/f"nd{nd}-buf{buf}"
        run.mkdir()
        port=5050
        args=[sys.executable,"-m","server.server_async","--host","0.0.0.0","--port",str(port),
              "--paper-bytes","65536","--exam-duration","3600","--nodelay",str(nd),
              "--sndbuf",str(buf),"--out",str(run/"server"),"--db",str(run/"exam.db"),
              "--exam-file",str(run/"clock.json")]
        with (run/"server.log").open("w") as log:
            proc=sp.Popen(args,stdout=log,stderr=sp.STDOUT)
            trace=None
            try:
                for _ in range(1200):
                    try:
                        with socket.create_connection(("127.0.0.1",port),.2): break
                    except OSError: time.sleep(.1)
                    if proc.poll() is not None: raise RuntimeError("server exited during startup")
                else:
                    for item in ("status","wchan","stack"):
                        print(Path(f"/proc/{proc.pid}/{item}").read_text(),flush=True)
                    raise TimeoutError("server readiness")
                trace=sp.Popen(["tcpdump","-U","-i","any","-s","112","-w",str(run/"exam.pcap"),
                                "tcp","port",str(port)],stdout=log,stderr=log)
                time.sleep(.3)
                capture(["nstat","-asz"],run/"nstat-before.txt")
                for seed in range(51701,51706):
                    children={g:sp.Popen(["ip","netns","exec",g,sys.executable,__file__,"client",
                        g,str(seed),str(port),str(nd),str(buf)],stdout=sp.PIPE,text=True) for g in GROUPS}
                    with (run/f"ss-{seed}.txt").open("w") as f:
                        while any(c.poll() is None for c in children.values()):
                            print(f"uptime {time.monotonic():.6f}",file=f,flush=True)
                            sp.run(["ss","-tin","sport","=","5050"],stdout=f,check=True)
                            time.sleep(.25)
                    for g,child in children.items():
                        data=child.stdout.read()
                        if child.wait(): raise RuntimeError(f"{g} client exited")
                        for row in json.loads(data):
                            rows.append(dict(nodelay=nd,buffer=buf,**row))
                    (E/"requests.json").write_text(json.dumps(rows))
                capture(["nstat","-asz"],run/"nstat-after.txt")
                capture(["tc","-s","qdisc","show"],run/"qdisc.txt")
                for g in GROUPS: capture(["ip","netns","exec",g,"tc","-s","qdisc","show"],run/f"qdisc-{g}.txt")
                with sqlite3.connect(run/"exam.db") as db:
                    saved=dict(db.execute("SELECT student_id,answer FROM answers"))
                    submitted={s for (s,) in db.execute("SELECT student_id FROM submissions")}
                completed=[r["student"] for r in rows if r["nodelay"]==nd and r["buffer"]==buf and r["completed"]]
                (run/"verify.json").write_text(json.dumps({"completed":len(completed),"saved":len(saved),
                    "submitted":len(submitted),"missing_saved":[s for s in completed if saved.get(s)!=s],
                    "missing_submitted":[s for s in completed if s not in submitted]}))
            finally:
                if trace is not None: trace.send_signal(signal.SIGINT); trace.wait()
                proc.terminate(); proc.wait()


if __name__=="__main__":
    if sys.argv[1:2]==["client"]: cohort()
    else: study()
