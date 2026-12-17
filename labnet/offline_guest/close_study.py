"""Offline TCP close measurements and benign connections under two cookie policies."""
import concurrent.futures
import errno
import json
from pathlib import Path
import random
import socket
import subprocess as sp
import sys
import time

E=Path("/evidence")
def run_cmd(*args):
    return sp.check_output(args,text=True)

def setting(name,value):
    run_cmd("sysctl","-w",name+"="+str(value))

def close_pair(listener,client_first):
    with socket.create_connection(listener.getsockname(),timeout=3) as client:
        server,_=listener.accept()
        with server:
            port=client.getsockname()[1]
            client.sendall(b"Q")
            assert server.recv(1)==b"Q"
            server.sendall(b"K")
            assert client.recv(1)==b"K"
            active,passive=(client,server) if client_first else (server,client)
            active.shutdown(socket.SHUT_WR)
            assert passive.recv(1)==b""
            passive.shutdown(socket.SHUT_WR)
            assert active.recv(1)==b""
            return port

def expiry(fin):
    setting("net.ipv4.tcp_fin_timeout",fin)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",5051))
        listener.listen(8)
        rows=[]
        for seed in range(5):
            for closer in ("client","server"):
                port=close_pair(listener,closer=="client")
                local,remote=(port,5051) if closer=="client" else (5051,port)
                rows.append(dict(seed=seed,closer=closer,local=local,remote=remote,start=time.monotonic()))
        samples=[]
        for _ in range(100):
            states=run_cmd("ss","-tanH","state","time-wait")
            pairs=set()
            for line in states.splitlines():
                fields=line.split()
                if len(fields)>=4:
                    pairs.add(tuple(int(x.rsplit(":",1)[1]) for x in fields[2:4]))
            now=time.monotonic()
            samples.append(dict(at=now,states=states))
            for r in rows:
                age=now-r["start"]
                if (r["local"],r["remote"]) in pairs: r["last_seen"]=age
                elif "last_seen" in r: r.setdefault("first_absent",age)
            if all("first_absent" in r for r in rows): break
            time.sleep(1)
        (E/f"fin-{fin}.json").write_text(json.dumps(dict(fin_timeout=fin,rows=rows,samples=samples)))

def ports():
    setting("net.ipv4.ip_local_port_range","42100 42119")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",5051))
        listener.listen(8)
        results=[]
        for i in range(24):
            try: results.append({"port":close_pair(listener,True)})
            except OSError as exc: results.append({"error":exc.errno})
        print(json.dumps(dict(range=[42100,42119],reuse=run_cmd("sysctl","-n","net.ipv4.tcp_tw_reuse").strip(),
                              outcomes=results,states=run_cmd("ss","-tanH","state","time-wait"))))

def counters():
    fields=run_cmd("nstat","-asz").splitlines()
    return {f[0]:int(f[1]) for line in fields if len(f:=line.split())>1 and f[0] in
            {"TcpExtSyncookiesSent","TcpExtSyncookiesRecv","TcpExtSyncookiesFailed","TcpExtListenDrops","TcpExtListenOverflows"}}

def healthy(mode):
    from server import protocol as p
    folder=E/f"cookies-{mode}"
    folder.mkdir()
    setting("net.ipv4.tcp_syncookies",mode)
    with (folder/"server.log").open("w") as log:
        server=sp.Popen([sys.executable,"-m","server.server_async","--host","127.0.0.1","--port","5052",
            "--db",str(folder/"exam.db"),"--exam-file",str(folder/"exam.json"),"--out",str(folder/"server"),
            "--exam-duration","600"],stdout=log,stderr=log)
        try:
            for _ in range(1200):
                try:
                    with socket.create_connection(("127.0.0.1",5052),.2): break
                except OSError: time.sleep(.1)
            else: raise TimeoutError("readiness")
            time.sleep(.2)
            for seed in range(51701,51706):
                rng=random.Random(seed)
                base=counters()
                rows=[]
                for i in range(16):
                    time.sleep(rng.uniform(.02,.06))
                    at=time.monotonic()
                    with socket.create_connection(("127.0.0.1",5052),2) as s:
                        setup=time.monotonic()-at
                        p.send_frame(s,dict(type="LOGIN",student_id=f"{seed}-{i}",password="demo"))
                        login=p.recv_frame(s)
                        latency=time.monotonic()-at
                        assert login["type"]=="ACK"
                        p.send_frame(s,dict(type="SUBMIT",token=login["token"],seq=1))
                        ack=p.recv_frame(s)
                        rows.append(dict(setup_ms=setup*1000,login_completion_ms=latency*1000,submitted=ack["type"]=="ACK"))
                after=counters()
                (folder/f"{seed}.json").write_text(json.dumps(dict(mode=mode,seed=seed,rows=rows,before=base,after=after)))
                if mode==1:
                    with socket.create_connection(("127.0.0.1",5052),3) as idle:
                        idle.settimeout(18)
                        arrival=time.monotonic()
                        admitted=[]
                        schedule=random.Random(seed)
                        for i in range(16):
                            time.sleep(schedule.uniform(.02,.06))
                            started=time.monotonic()
                            with socket.create_connection(("127.0.0.1",5052),2) as s:
                                p.send_frame(s,dict(type="LOGIN",student_id=f"idle-{seed}-{i}",password="demo"))
                                reply=p.recv_frame(s)
                                latency=1000*(time.monotonic()-started)
                                assert reply["type"]=="ACK"
                                p.send_frame(s,dict(type="SUBMIT",token=reply["token"],seq=1))
                                admitted.append(dict(login_completion_ms=latency,submitted=p.recv_frame(s)["type"]=="ACK"))
                        eof=idle.recv(1)==b""
                        seconds=time.monotonic()-arrival
                    (folder/f"idle-{seed}.json").write_text(json.dumps(dict(seed=seed,closed=eof,
                        observed_eof_s=seconds,students=admitted)))
        finally:
            server.terminate();server.wait()

def child(name,op,*args,output=None):
    run_cmd("ip","netns","add",name)
    run_cmd("ip","-n",name,"link","set","lo","up")
    cmd=["ip","netns","exec",name,sys.executable,__file__,op,*map(str,args)]
    try:
        data=run_cmd(*cmd)
        if output: (E/output).write_text(data)
    finally: run_cmd("ip","netns","del",name)

def main():
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        waits=[pool.submit(child,"expiry"+str(f),"expiry",f) for f in (10,60)]
        for seed in range(5): child("ports"+str(seed),"ports",output=f"ports-{seed}.json")
        for m in (1,2): child("cookies"+str(m),"healthy",m)
        for w in waits: w.result()

if __name__=="__main__":
    if len(sys.argv)==1: main()
    elif sys.argv[1]=="ports": ports()
    elif sys.argv[1]=="expiry": expiry(int(sys.argv[2]))
    elif sys.argv[1]=="healthy": healthy(int(sys.argv[2]))
