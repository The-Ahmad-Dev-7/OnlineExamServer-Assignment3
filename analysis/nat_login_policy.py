"""Compare first-attempt admission for an ordinary shared-NAT login burst."""

import json
import random
from pathlib import Path
from unittest.mock import patch

from server.limits import Limits


def main():
    root = Path(__file__).resolve().parents[1]
    rows = []
    for seed in range(621201, 621206):
        rng = random.Random(seed)
        arrivals = sorted(rng.uniform(0, 10) for _ in range(1000))
        for config in ("limits.json", "limits_strict_perip.json"):
            cfg = json.loads((root / "config" / config).read_text(encoding="utf-8"))
            with patch("server.limits.time.monotonic") as clock:
                clock.return_value = 0.0
                limits = Limits(cfg)
                admitted = 0
                for at in arrivals:
                    clock.return_value = at
                    accepted, _ = limits.allow_login("192.0.2.10")
                    admitted += accepted
            rows.append({"seed": seed, "config": config, "duration_s": 10,
                         "legitimate_first_attempts": len(arrivals), "admitted": admitted,
                         "rate_limited": len(arrivals) - admitted})
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
