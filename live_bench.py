"""Check delivery during a one-million event run and record all observed frames."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = "http://127.0.0.1:8038/api/"
name = "live" + uuid4().hex[:6]
body = json.dumps(
    [{"service": name, "ms": 100 + i % 2, "error": i % 50 == 0} for i in range(5000)]
).encode()
ready = Event()


def record():
    times, totals = [], []
    deadline = time.perf_counter() + 60
    with urlopen(BASE + "live?source=api&seconds=900&service=" + name, timeout=6) as r:
        for line in r:
            if time.perf_counter() > deadline:
                raise TimeoutError("Incomplete series")
            if not line.startswith(b"data:"):
                continue
            times.append(time.perf_counter())
            frame = json.loads(line[5:])
            totals.append(frame["summary"]["n"])
            ready.set()
            if totals[-1] == 1000000:
                assert frame["summary"]["errors"] == 20000
                assert frame["summary"]["ms"] == 100.5
                return times, totals
    raise ConnectionError("SSE disconnected")


with ThreadPoolExecutor(max_workers=1) as pool:
    observer = pool.submit(record)
    assert ready.wait(8)
    start = time.perf_counter()
    for _ in range(200):
        req = Request(BASE + "events", body, {"Content-Type": "application/json"})
        with urlopen(req, timeout=6) as res:
            assert json.load(res)["accepted"] == 5000
    elapsed = time.perf_counter() - start
    times, totals = observer.result()

assert len(totals) >= 3 and totals[0] == 0 and totals == sorted(totals)
gaps = [round(times[i] - times[i - 1], 4) for i in range(1, len(times))]
report = {
    "service": name,
    "seconds": round(elapsed, 4),
    "eps": int(1000000 / elapsed),
    "received": totals,
    "intervals": gaps,
    "max_interval": max(gaps),
}
print(json.dumps(report, indent=2))
assert max(gaps) <= 3 and report["eps"] >= 5000
