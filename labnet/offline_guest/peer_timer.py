"""Measure detection on ten established streams across one isolated path outage."""
import concurrent.futures
import json
from pathlib import Path
import socket
import subprocess as sp
import sys
import time

def peer():
    sockets=[]
    for i in range(10):
        s=socket.create_connection(("10.66.4.1",5070),timeout=120)
        s.sendall(bytes([i]))
        assert s.recv(1)==b"K"
        sockets.append(s)
    print("ready",flush=True)
    sys.stdin.readline()
    for s in sockets: s.close()

def observe(pair,start):
    i,s=pair
    with s:
        try: result="EOF" if not s.recv(1) else "data"
        except TimeoutError as exc:
            result="application deadline" if exc.errno is None else f"kernel errno {exc.errno}"
        except OSError as exc: result=f"kernel errno {exc.errno}"
    return dict(connection=i,mode="application" if i%2==0 else "keepalive",outcome=result,elapsed_s=time.monotonic()-start)

def run():
    for cmd in ("ip netns add peer","ip link add s4 type veth peer name c4","ip link set c4 netns peer",
                "ip addr add 10.66.4.1/30 dev s4","ip link set s4 up",
                "ip -n peer addr add 10.66.4.2/30 dev c4","ip -n peer link set c4 up"):
        sp.run(cmd.split(),check=True)
    pairs=[]
    with socket.socket() as listener:
        listener.bind(("10.66.4.1",5070))
        listener.listen(12)
        listener.settimeout(120)
        child=sp.Popen(["ip","netns","exec","peer",sys.executable,__file__,"peer"],stdout=sp.PIPE,stdin=sp.PIPE,text=True)
        try:
            for _ in range(10):
                s,_=listener.accept()
                s.settimeout(120)
                i=s.recv(1)[0]
                s.setsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE,1)
                for opt,v in ((socket.TCP_KEEPIDLE,60),(socket.TCP_KEEPINTVL,10),(socket.TCP_KEEPCNT,5)):
                    s.setsockopt(socket.IPPROTO_TCP,opt,v)
                s.settimeout(60 if i%2==0 else None)
                s.sendall(b"K")
                pairs.append((i,s))
            assert child.stdout.readline().strip()=="ready"
            time.sleep(1)
            sp.run(["tc","qdisc","add","dev","s4","root","netem","loss","100%"],check=True)
            start=time.monotonic()
            with concurrent.futures.ThreadPoolExecutor(10) as pool:
                rows=list(pool.map(lambda pair: observe(pair,start),pairs))
            Path("/evidence/peer-times.json").write_text(json.dumps(rows,indent=2))
        finally:
            for _,s in pairs: s.close()
            try:
                child.communicate("\n",timeout=15)
            except sp.TimeoutExpired:
                child.terminate()
                child.communicate(timeout=10)

if __name__=="__main__":
    if sys.argv[1:2]==["peer"]: peer()
    else: run()
