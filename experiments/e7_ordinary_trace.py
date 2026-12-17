"""Record handshakes for ordinary LOGIN and SUBMIT sessions in an offline Linux exam lab."""
import json
from pathlib import Path
import platform
import random
import signal
import socket
import subprocess
import sys
import time
from server import protocol

root=Path("/evidence")
port=5052

def output(*args):
    return subprocess.check_output(args,text=True)

def run():
    output("ip","link","set","lo","up")
    subprocess.run(["modprobe","af_packet"],check=False)
    (root/"host.json").write_text(json.dumps(dict(kernel=platform.release(),python=sys.version)))
    for mode in (0,1,2):
        output("sysctl","-w",f"net.ipv4.tcp_syncookies={mode}")
        folder=root/f"policy-{mode}"
        folder.mkdir()
        with (folder/"server.log").open("w") as log:
            args=[sys.executable,"-m","server.server_async","--host","127.0.0.1","--port",str(port),
                "--out",str(folder/"server"),"--db",str(folder/"exam.db"),"--exam-file",str(folder/"clock.json"),
                "--exam-duration","600"]
            server=subprocess.Popen(args,stdout=log,stderr=log)
            try:
                for attempt in range(1200):
                    try:
                        with socket.create_connection(("127.0.0.1",port),.3):break
                    except OSError:
                        if server.poll() is not None:raise RuntimeError("exam server exited")
                        time.sleep(.1)
                else:raise TimeoutError("server startup")
                for seed in range(51701,51706):
                    trial=folder/str(seed)
                    trial.mkdir()
                    with (trial/"capture.log").open("w") as trace:
                        capture=subprocess.Popen(["tcpdump","-i","lo","-s","96","-U","-w",str(trial/"handshakes.pcap"),
                            f"tcp port {port} and tcp[tcpflags] & tcp-syn != 0"],stderr=trace)
                        try:
                            for attempt in range(100):
                                if "listening on" in (trial/"capture.log").read_text():break
                                if capture.poll() is not None:raise RuntimeError("tcpdump exited")
                                time.sleep(.05)
                            else:raise TimeoutError("capture startup")
                            (trial/"nstat-before.txt").write_text(output("nstat","-asz"))
                            rng=random.Random(seed)
                            rows=[]
                            for i in range(16):
                                time.sleep(rng.uniform(.02,.06))
                                sid=f"s{seed}-{i}"
                                start=time.monotonic()
                                with socket.create_connection(("127.0.0.1",port),4) as conn:
                                    protocol.send_frame(conn,dict(type="LOGIN",student_id=sid,password="exam",seq=1))
                                    login=protocol.recv_frame(conn)
                                    assert login["type"]=="ACK" and login["for"]=="LOGIN"
                                    elapsed=1000*(time.monotonic()-start)
                                    protocol.send_frame(conn,dict(type="SUBMIT",token=login["token"],seq=2))
                                    ack=protocol.recv_frame(conn)
                                    rows.append(dict(student=sid,login_ms=elapsed,submitted=ack.get("type")=="ACK" and ack.get("for")=="SUBMIT"))
                            (trial/"nstat-after.txt").write_text(output("nstat","-asz"))
                            (trial/"clients.json").write_text(json.dumps(dict(cookie_mode=mode,seed=seed,rows=rows)))
                            time.sleep(1.1)
                        finally:
                            capture.send_signal(signal.SIGINT)
                            capture.wait(timeout=15)
                    print("ordinary traffic",mode,seed,flush=True)
            finally:
                server.terminate()
                server.wait(timeout=20)

if __name__=="__main__":
    run()
