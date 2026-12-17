"""A short, self-contained localhost demonstration for a fresh checkout."""

import argparse
import json
import socket
import tempfile
from pathlib import Path

from experiments.runner import ROOT, run_trial


def available_port():
    """Select a currently unused loopback port for this isolated demo."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=("v1", "v3", "both"), default="both",
                        help="V1 = threaded; V3 = asyncio (default: both)")
    args = parser.parse_args()

    results = Path(ROOT) / "results"
    results.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="quick-demo-", dir=results))
    versions = ("v1", "v3") if args.version == "both" else (args.version,)
    clients = 5

    print(f"Reports will be saved in {root.relative_to(ROOT)}", flush=True)
    for version in versions:
        out = root / version
        print(f"\nRunning {version.upper()}: {clients} simulated students...", flush=True)
        config = {
            "version": version,
            "port": available_port(),
            "out": str(out),
            "server_host": "127.0.0.1",
            "server_bind_host": "127.0.0.1",
            "server_args": ["--exam-duration", "12", "--grace", "5",
                            "--paper-bytes", "4096"],
            "loadgens": [{
                "name": "lab",
                "args": ["--clients", str(clients), "--group", "lab",
                         "--arrival-window", "0.5", "--save-interval", "1",
                         "--hb-interval", "2", "--spike-window", "2",
                         "--seed", "42"],
            }],
            "loadgen_timeout_s": 60,
        }
        run_trial(config)
        with (out / "verify.json").open(encoding="utf-8") as handle:
            verification = json.load(handle)
        with (out / "workload.json").open(encoding="utf-8") as handle:
            workload = json.load(handle)
        if not verification["PASS"] or not workload["PASS"] or verification["acked_saves"] < 1:
            raise RuntimeError(f"Demo validation failed; inspect {out}")
        print(f"{version.upper()} PASS: "
              f"{workload['unique_successful_logins']} logins, "
              f"{verification['acked_saves']} acknowledged saves, "
              f"{verification['acked_submits']} submissions, "
              f"{verification['lost_saves']} lost acknowledged saves.", flush=True)

    print(f"\nDEMO PASSED. See {root.relative_to(ROOT)} for workload.json and verify.json.",
          flush=True)


if __name__ == "__main__":
    main()
