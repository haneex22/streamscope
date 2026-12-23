"""Compare repeat dashboard reads over equal data, excluding initial ingestion."""

import json
import statistics
import time

from model import load_model
from server import summarize
from storage import Store

RAW = """
SELECT ts, service, count(*), count(*) FILTER (WHERE failed), sum(ms), max(ms)
FROM raw_events WHERE ts > 0 AND ts <= 200
GROUP BY ts, service ORDER BY ts, service
"""


def compare():
    model = load_model()
    store = Store(temporary=True)
    db = store.db
    try:
        # Exactly 1,250 observations in each of 800 service-second windows.
        db.execute("""CREATE TEMP TABLE raw_events AS
        SELECT (i / 5000 + 1)::bigint AS ts,
          ('app' || (i % 4))::varchar(32) AS service,
          ((i / 4) % 100 = 0) AS failed,
          (50 + (i / 4) % 100 + CASE WHEN i % 4 = 1 AND i / 5000 = 18
             THEN 300 ELSE 0 END)::float8 AS ms
        FROM generate_series(0,999999) AS i""")
        db.execute("ANALYZE raw_events")
        store.save([("api", s, t, n, e, v, p) for t, s, n, e, v, p in db.execute(RAW)])
        db.execute("ANALYZE buckets")

        def read(key):
            rows = (
                db.execute(RAW).fetchall()
                if key == "raw"
                else store.read("api", 200, 200, "")
            )
            return summarize(rows, model)

        expected = read("raw")
        assert expected == read("windows")
        assert expected["summary"]["n"] == 1000000
        assert expected["count"] == 1
        assert expected["alerts"][0]["ts"] == 19
        times = {"raw": [], "windows": []}
        for i in range(10):
            for key in ("raw", "windows") if i % 2 == 0 else ("windows", "raw"):
                start = time.perf_counter()
                result = read(key)
                times[key].append(round(1000 * (time.perf_counter() - start), 3))
                assert result == expected
        med = {k: statistics.median(v) for k, v in times.items()}
        return {
            "rows": 1000000,
            "windows": 800,
            "points": 200,
            "times_ms": times,
            "median_ms": med,
            "reduction_pct": round(100 * (1 - med["windows"] / med["raw"]), 2),
            "alert": expected["alerts"][0],
            "summary": expected["summary"],
        }
    finally:
        db.close()


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
