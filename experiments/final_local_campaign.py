"""Sequential Windows localhost campaign. Preserve every attempted repetition."""
import argparse
import ctypes
import csv
import json
from pathlib import Path
import socket
import subprocess
import sys
import time

from experiments.experiments import E1, E2, E3


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong)
        for name in ("total", "free", "page", "free_page", "virtual", "free_virtual", "extended")
    ]


def cases(seed, limits):
    for experiment, builder in (("E1", E1), ("E2", E2), ("E3", E3)):
        for name, cfg in builder(2000, 5050, seed):
            if experiment == "E2" or experiment == "E1" and name.endswith("_2000"):
                cfg["server_args"].extend(["--limits", str(limits)])
                name += "_shared"
            if experiment == "E3":
                args = cfg["loadgens"][0]["args"]
                args[args.index("--arrival-window") + 1] = "15"
                cfg["server_args"][cfg["server_args"].index("--exam-duration") + 1] = "35"
                name += "_staged_login"
            yield experiment, name, cfg


def run(root, resume):
    root.mkdir(parents=True, exist_ok=resume)
    limits = root / "shared-source-limits.json"
    profile = json.loads(Path("config/limits.json").read_text())
    profile.update(ip_login_rate=250, ip_login_burst=600)
    if limits.is_file():
        if json.loads(limits.read_text()) != profile:
            raise ValueError("shared-source profile differs from the existing campaign")
    else:
        limits.write_text(json.dumps(profile, indent=2) + "\n")
    priorities = {
        "v1_2000_shared": 0, "v3_2000_shared": 1,
        "nd1_group_staged_login": 2, "nd0_group_staged_login": 3,
        "w10_bl128_shared": 4, "w10_bl4096_shared": 5,
        "w60_bl128_shared": 6, "w60_bl4096_shared": 7,
        "nd1_per-save_staged_login": 8, "nd0_per-save_staged_login": 9,
    }
    equivalent = {
        "nd1_group_staged_login": 2,
        "w10_bl4096_shared": 2,
    }
    pending = []
    for rep in range(5):
        for exp, name, cfg in cases(932000 + rep, limits):
            if rep >= 5 - equivalent.get(name, 0):
                continue
            pending.append((priorities.get(name, 10), rep, exp, name, cfg))
    pending.sort(key=lambda item: item[:2])
    resource_log = root / "resources.csv"
    have_resources = resource_log.is_file()
    with resource_log.open("a" if resume else "x", newline="") as log:
        writer = csv.writer(log)
        if not have_resources:
            writer.writerow(["experiment", "configuration", "repetition", "epoch_s", "available_bytes"])
        for _, rep, exp, name, cfg in pending:
            label = f"{name}__r{rep}"
            path = root / f"{exp}-{label}.json"
            if path.is_file():
                continue

            def sample():
                mem = Memory()
                mem.length = ctypes.sizeof(mem)
                if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                    raise OSError("Could not read available memory")
                writer.writerow([exp, name, rep, time.time(), mem.free])
                log.flush()
                return mem.free
            if (root / "pause-after-current.txt").exists() or sample() < 1536 * 1024**2:
                print("Stopped at a trial boundary", flush=True)
                break
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                cfg["port"] = sock.getsockname()[1]
            cfg["out"] = str(root / exp / label)
            cfg["loadgen_timeout_s"] = 120
            with path.open("x", encoding="utf-8") as manifest:
                json.dump(cfg, manifest, indent=2)
            with (root / f"{exp}-{label}.stdout").open("x") as stdout:
                child = subprocess.Popen(
                    [sys.executable, "-m", "experiments.runner", "--config", str(path)],
                    stdout=stdout, stderr=subprocess.STDOUT,
                )
                while child.poll() is None:
                    sample()
                    time.sleep(5)
            print(exp, label, child.returncode, flush=True)
    (root / "local-confirmation-finished.txt").write_text(
        "Campaign finished or stopped at a trial boundary.\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--resume", action="store_true",
                        help="continue into unused trial paths of the same planned campaign")
    args = parser.parse_args()
    run(args.out, args.resume)
