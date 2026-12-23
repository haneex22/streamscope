"""Example external producer, independent of the internal generator."""

import json
import random
import time
from urllib.request import Request, urlopen


def send(i):
    rows = []
    for service in ("search", "billing"):
        peak = service == "search" and i % 30 < 4
        for _ in range(random.randint(500, 1500)):
            rows.append(
                {
                    "service": service,
                    "ms": round(random.uniform(50, 150) + 300 * peak, 2),
                    "error": random.random() < 0.01,
                }
            )
    req = Request(
        "http://127.0.0.1:8038/api/events",
        json.dumps(rows).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=5) as r:
        print(json.load(r), flush=True)


if __name__ == "__main__":
    i = 0
    while True:
        send(i)
        time.sleep(1)
        i += 1
