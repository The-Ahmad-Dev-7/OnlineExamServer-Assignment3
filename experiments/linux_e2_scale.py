"""Run a seeded, ordinary LOGIN workload on the submitted V3 server in offline Linux."""
import asyncio
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import socket
import subprocess
import sys
import time

from server import protocol

ROOT = Path("/evidence")
PORT = 5050

def command(*args):
    return subprocess.check_output(args, text=True)

async def run_clients(seed, window, dest):
    loop = asyncio.get_running_loop()
    rng = random.Random(seed)
    schedule = sorted(rng.uniform(0, window) for _ in range(2000))
    start = time.monotonic() + 0.1
    async def login(index, due):
        began = time.monotonic()
        setup = None
        writer = None
        result = "timeout"
        try:
            async with asyncio.timeout(100):
                reader, writer = await asyncio.open_connection("127.0.0.1", PORT)
                setup = time.monotonic() - began
                writer.write(protocol.encode(dict(type="LOGIN", seq=1,
                    student_id=f"s{seed}-{index}", password="exam")))
                await writer.drain()
                length, = protocol.HEADER.unpack(await reader.readexactly(4))
                assert length <= protocol.MAX_RESPONSE
                response = protocol.decode_body(await reader.readexactly(length))
                result = "ACK" if response.get("for") == "LOGIN" and response["type"] == "ACK" else response.get("code", "invalid")
        except (OSError, EOFError, asyncio.IncompleteReadError) as exc:
            result = type(exc).__name__
        finally:
            if writer:
                writer.close()
        return [index, round(due,4), round(began-start,4), round(setup*1000,3) if setup is not None else "",
                round((time.monotonic()-began)*1000,3), result]
    tasks = []
    for idx, due in enumerate(schedule):
        ready = loop.create_future()
        loop.call_at(start + due, ready.set_result, None)
        async def scheduled(i, d, gate):
            await gate
            return await login(i, d)
        tasks.append(asyncio.create_task(scheduled(idx, due, ready)))
    rows = await asyncio.gather(*tasks)
    with gzip.open(dest/"clients.csv.gz", "wt", newline="") as out:
        w = csv.writer(out)
        w.writerow(["student_index","scheduled_s","started_s","connect_ms","login_total_ms","result"])
        w.writerows(rows)
    return sum(row[-1] == "ACK" for row in rows)

def study():
    command("ip","link","set","lo","up")
    command("sh","-c","modprobe inet_diag; modprobe tcp_diag")
    (ROOT/"host.json").write_text(json.dumps(dict(kernel=platform.release(),python=sys.version,
        cpu=command("cat","/proc/cpuinfo"), memory=command("cat","/proc/meminfo"),
        server_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path("/app/server").glob("*.py")})))
    limits = dict(ip_login_rate=3000,ip_login_burst=3000,ip_prelogin_conns=2500,max_inflight=2500)
    profile = ROOT/"limits.json"
    profile.write_text(json.dumps(limits))
    for rep in range(5):
        cases = [(128,128,10),(4096,4096,10),(128,128,60),(4096,4096,60)]
        if rep%2: cases.reverse()
        for backlog,maximum,window in cases:
            seed=61801+rep
            dest=ROOT/f"b{backlog}-k{maximum}-w{window}-s{seed}"
            dest.mkdir()
            command("sysctl","-w",f"net.core.somaxconn={maximum}")
            args=[sys.executable,"-m","server.server_async","--host","127.0.0.1","--port",str(PORT),
                "--backlog",str(backlog),"--limits",str(profile),"--db","/tmp/exam.db","--reset",
                "--exam-file","/tmp/exam.json","--exam-duration","3600","--out",str(dest/"server")]
            with (dest/"server.log").open("w") as log:
                proc=subprocess.Popen(args,stdout=log,stderr=log)
                try:
                    for _ in range(1800):
                        try:
                            with socket.create_connection(("127.0.0.1",PORT),.2): break
                        except OSError:
                            if proc.poll() is not None: raise RuntimeError((dest/"server.log").read_text())
                            time.sleep(.1)
                    else: raise TimeoutError("server startup: "+Path(f"/proc/{proc.pid}/wchan").read_text())
                    (dest/"ss-listener.txt").write_text(command("ss","-lnt","sport","=",str(PORT)))
                    (dest/"nstat-before.txt").write_text(command("nstat","-asz"))
                    ack=asyncio.run(run_clients(seed,window,dest))
                    (dest/"nstat-after.txt").write_text(command("nstat","-asz"))
                    print(dest.name, ack, "LOGIN ACKs",flush=True)
                finally:
                    proc.terminate()
                    proc.wait(timeout=30)
if __name__=="__main__":
    study()

