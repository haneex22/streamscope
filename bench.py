"""Run against the local demo instance. Retains the test series for inspection."""

import itertools
import json
import platform
import statistics
import time
import uuid
from urllib.request import Request, urlopen

url = "http://127.0.0.1:8038/api/"
name = "load" + uuid.uuid4().hex[:6]
body = json.dumps(
    [{"service": name, "ms": 50 + i % 100, "error": i % 100 == 0} for i in range(5000)]
).encode()
request = Request(
    url + "events", data=body, headers={"Content-Type": "application/json"}
)
times = []
start = time.perf_counter()
for _ in range(200):
    t = time.perf_counter()
    with urlopen(request, timeout=10) as r:
        assert json.load(r)["accepted"] == 5000
    times.append(time.perf_counter() - t)
elapsed = time.perf_counter() - start
with urlopen(url + "snapshot?source=api&seconds=900&service=" + name) as r:
    result = json.load(r)
assert result["summary"]["n"] == 1000000
assert result["summary"]["errors"] == 10000
with urlopen(url + "live", timeout=5) as r:
    frames = []
    while len(frames) < 6:
        if r.readline().startswith(b"data:"):
            frames.append(time.perf_counter())
print(
    json.dumps(
        {
            "system": platform.platform(),
            "cpu": platform.processor(),
            "service": name,
            "seconds": elapsed,
            "eps": int(1000000 / elapsed),
            "median_ms": statistics.median(times) * 1000,
            "p95_ms": sorted(times)[189] * 1000,
            "max_ms": max(times) * 1000,
            "rows": len(result["series"]),
            "max_interval": max(b - a for a, b in itertools.pairwise(frames)),
            "summary": result["summary"],
        },
        indent=2,
    )
)
