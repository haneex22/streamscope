import asyncio
import csv
import io
import json
import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

from fastapi import Body, Depends, FastAPI, Query
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from model import load_model
from storage import Store
from stream import Event, collapse, simulate


def now():
    return int(time.time())


def seed(store):
    t = now()
    store.clean(t)
    store.save((row for s in range(t - 300, t + 1) for row in simulate(s)), True)


async def produce(store):
    previous = now() - 1
    while True:
        t = now()
        if t > previous:
            try:
                await asyncio.to_thread(store.save, list(simulate(t)), True)
                if t // 60 != previous // 60:
                    await asyncio.to_thread(store.clean, t)
                previous = t
            except Exception:
                logging.getLogger(__name__).exception("Demo producer failed")
        await asyncio.sleep(0.2)


@asynccontextmanager
async def lifespan(app):
    app.state.model = load_model()
    store = app.state.store = Store()
    seed(store)
    task = asyncio.create_task(produce(store))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        store.db.close()


app = FastAPI(title="StreamScope", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.post("/api/events")
def ingest(events: Annotated[list[Event], Body(min_length=1, max_length=10000)]):
    ts = now()
    rows = list(collapse(events, ts))
    app.state.store.save(rows)
    return {"accepted": len(events), "ts": ts, "services": len(rows)}


def merge(group, n, e, total, peak):
    group[0] += n
    group[1] += e
    group[2] += total
    group[3] = max(group[3], peak)


def metrics(values):
    n, e, total, peak = values
    return {
        "n": n,
        "errors": e,
        "ms": round(total / max(1, n), 2),
        "rate": round(100 * e / max(1, n), 3),
        "peak": round(peak, 2),
    }


def summarize(rows, model):
    by_time = defaultdict(lambda: [0, 0, 0, 0])
    services = defaultdict(lambda: [0, 0, 0, 0])
    all_values = [0, 0, 0, 0]
    features = []
    for ts, s, n, e, total, peak in rows:
        features.append([total / n, 100 * e / n])
        for group in (by_time[ts], services[s], all_values):
            merge(group, n, e, total, peak)
    alerts = []
    if rows:
        for (t, s, n, e, v, p), flag in zip(rows, model.predict(features)):
            if flag:
                alerts.append(dict(ts=t, service=s, **metrics([n, e, v, p])))
    return {
        "summary": metrics(all_values),
        "series": [dict(ts=t, **metrics(v)) for t, v in by_time.items()],
        "services": [dict(service=s, **metrics(v)) for s, v in services.items()],
        "alerts": alerts[::-1][:100],
        "count": len(alerts),
    }


def filters(
    source: Literal["demo", "api"] = "demo",
    seconds: int = Query(60, ge=1, le=900),
    service: str = Query("", pattern="^([A-Za-z][A-Za-z0-9_-]{0,31})?$"),
):
    return source, seconds, service


@app.get("/api/snapshot")
def snapshot(params: Annotated[tuple, Depends(filters)], freeze: bool = False):
    source, seconds, service = params
    t = now()
    rows = app.state.store.read(source, t, seconds, service)
    result = dict(
        ts=t, seconds=seconds, source=source, **summarize(rows, app.state.model)
    )
    if freeze:
        # Both views must use exactly the same rows, including the open second.
        result["csv"] = csv_text(rows)
    return result


@app.get("/api/live")
async def live(params: Annotated[tuple, Depends(filters)]):
    async def frames():
        while True:
            result = await asyncio.to_thread(snapshot, params)
            yield "data: " + json.dumps(result) + "\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        frames(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


def csv_text(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["unix_s", "service", "events", "errors", "mean_ms", "peak_ms"])
    for t, s, n, e, v, p in rows:
        writer.writerow([t, s, n, e, round(v / n, 3), round(p, 3)])
    return buf.getvalue()


@app.get("/api/export")
def export(
    params: Annotated[tuple, Depends(filters)],
    end: int | None = Query(None, ge=0, le=9999999999),
):
    source, seconds, service = params
    rows = app.state.store.read(
        source, end if end is not None else now(), seconds, service
    )
    return Response(
        csv_text(rows),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=stream.csv"},
    )


app.mount("/", StaticFiles(directory="web", html=True))
