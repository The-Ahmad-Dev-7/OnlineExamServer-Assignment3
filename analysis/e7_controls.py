"""Exercise application admission and timeout controls in process without network traffic."""

import argparse
import asyncio
import hashlib
import json
import platform
import random
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from server.limits import Limits
from server.server_async import serve_connection


ROOT = Path(__file__).resolve().parents[1]


def admission(cfg, arrivals, sources):
    with patch("server.limits.time.monotonic") as clock:
        clock.return_value = 0.0
        limits = Limits(cfg)
        accepted = 0
        for at, student in arrivals:
            clock.return_value = at
            allowed, _ = limits.allow_login(f"source-{student % sources}")
            accepted += allowed
    return accepted


def session_isolation(cfg):
    with patch("server.limits.time.monotonic", return_value=0.0) as clock:
        limits = Limits(cfg)
        initial = sum(limits.allow_request("A")[0] for _ in range(cfg["token_burst"]))
        allowed, retry_ms = limits.allow_request("A")
        peer_allowed, _ = limits.allow_request("B")
        clock.return_value = retry_ms / 1000
        recovered, _ = limits.allow_request("A")
    return dict(initial_admitted=initial, next_limited=not allowed, retry_ms=retry_ms,
                other_session_admitted=peer_allowed, first_session_recovered=recovered)


async def login_timeout(cfg):
    limits = Limits(cfg)
    metrics = Mock()
    writer = Mock()
    writer.get_extra_info.side_effect = {"peername": ("component-test", 1), "socket": Mock()}.get
    start = time.perf_counter()
    await serve_connection(asyncio.StreamReader(), writer, (metrics, None, limits, None, None),
                           SimpleNamespace(nodelay=True, keepalive=False))
    elapsed = time.perf_counter() - start
    timed_out = any(call.args == ("timeouts",) for call in metrics.inc.call_args_list)
    replacement_accepted, _ = limits.try_open("component-test")
    slots_after = limits.conns - int(replacement_accepted)
    return dict(configured_s=limits.login_deadline, elapsed_s=elapsed, timeout_counted=timed_out,
                closed_once=writer.close.call_count == 1, replacement_admitted=replacement_accepted,
                remaining_previous_slots=slots_after)


async def main(output):
    output.mkdir(parents=True, exist_ok=False)
    configs = {}
    hashes = {}
    for name in ("limits.json", "limits_strict_perip.json"):
        data = (ROOT / "config" / name).read_bytes()
        configs[name] = json.loads(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    trials = []
    for seed in range(717201, 717206):
        rng = random.Random(seed)
        arrivals = sorted((rng.uniform(0, 10), sid) for sid in range(1000))
        cells = []
        for name, cfg in configs.items():
            for sources in (1, 1000):
                cells.append(dict(profile=name, sources=sources, attempts=len(arrivals),
                                  admitted=admission(cfg, arrivals, sources)))
        trial = dict(seed=seed, first_attempts=cells,
                     session=session_isolation(configs["limits.json"]),
                     timeout=await login_timeout(configs["limits.json"]))
        trials.append(trial)
        (output / f"{seed}.json").write_text(json.dumps(trial, indent=2), encoding="utf-8")
    summary = dict(python=platform.python_version(), platform=platform.platform(),
                   config_sha256=hashes, trials=trials)
    (output / "evidence.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    asyncio.run(main(parser.parse_args().out))
