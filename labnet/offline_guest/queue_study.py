"""Collect a bounded Linux listen-queue comparison and controlled setup recovery timings."""
import json
import random
import socket
import subprocess as sp
import threading
import time
from pathlib import Path

E=Path("/evidence")
def cmd(*args):
    return sp.check_output(args,text=True)
def counts():
    return {f[0]:int(f[1]) for line in cmd("nstat","-asz").splitlines() if len(f:=line.split())>1 and f[0] in
        {"TcpExtListenOverflows","TcpExtListenDrops","TcpExtTCPSynRetrans","TcpExtTCPReqQFullDoCookies","TcpExtTCPReqQFullDrop"}}
def server(listener,stop):
    listener.settimeout(.25)
    while not stop.is_set():
        try: conn,_=listener.accept()
        except TimeoutError: continue
        with conn:
            conn.settimeout(5)
            if conn.recv(1)==b"Q": conn.sendall(b"K")

def connection():
    at=time.monotonic()
    with socket.create_connection(("127.0.0.1",5053),12) as s:
        elapsed=time.monotonic()-at
        s.sendall(b"Q")
        assert s.recv(1)==b"K"
    return elapsed

def run():
    trials=[]
    try:
        for maximum in (128,4096):
            cmd("sysctl","-w",f"net.core.somaxconn={maximum}")
            for backlog in (128,4096):
                stop=threading.Event()
                with socket.socket() as listener:
                    listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                    listener.bind(("127.0.0.1",5053))
                    listener.listen(backlog)
                    worker=threading.Thread(target=server,args=(listener,stop))
                    worker.start()
                    try:
                        for seed in range(51701,51706):
                            rng=random.Random(seed); ns=counts(); times=[]
                            for _ in range(32):
                                time.sleep(rng.uniform(.005,.025))
                                times.append(connection())
                            trials.append(dict(seed=seed,somaxconn=maximum,requested_backlog=backlog,mean_setup_ms=sum(times)*1000/len(times),
                                setup_seconds=times,listener=cmd("ss","-lnt","sport","=","5053"),before=ns,after=counts()))
                    finally: stop.set();worker.join()
        (E/"listen.json").write_text(json.dumps(trials))
    finally: pass

def delays():
    rows=[]
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        listener.bind(("127.0.0.1",5053));listener.listen(8)
        stop=threading.Event();worker=threading.Thread(target=server,args=(listener,stop));worker.start()
        try:
            for seconds in (.25,1.4,3.4):
                for rep in range(5):
                    before=counts()
                    cmd("tc","qdisc","add","dev","lo","root","netem","loss","100%")
                    restore=threading.Timer(seconds,lambda: cmd("tc","qdisc","del","dev","lo","root"))
                    restore.start()
                    try: observed=connection()
                    finally: restore.join()
                    after=counts()
                    rows.append(dict(blackout_s=seconds,rep=rep,setup_s=observed,before=before,after=after))
        finally: stop.set();worker.join()
    (E/"setup-retry.json").write_text(json.dumps(rows))

if __name__=="__main__": run();delays()
