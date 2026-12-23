import os
from pathlib import Path

import psycopg

UPSERT = """INSERT INTO buckets AS b VALUES (%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT(source,service,ts) DO UPDATE SET
n=b.n+excluded.n, errors=b.errors+excluded.errors,
total=b.total+excluded.total, peak=greatest(b.peak,excluded.peak)"""


class Store:
    def __init__(self):
        self.db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
        self.db.execute(Path("schema.sql").read_text())

    def save(self, rows, demo=False):
        with self.db.cursor() as cur:
            cur.executemany(
                UPSERT.split("DO UPDATE")[0] + "DO NOTHING" if demo else UPSERT, rows
            )

    def clean(self, ts):
        self.db.execute("DELETE FROM buckets WHERE ts<=%s", (ts - 86400,))

    def read(self, source, ts, seconds, service):
        return self.db.execute(
            """SELECT ts,service,n,errors,total,peak FROM buckets
        WHERE source=%s AND ts>%s AND ts<=%s AND (%s::text='' OR service=%s)
        ORDER BY ts,service""",
            (source, ts - seconds, ts, service, service),
        ).fetchall()
