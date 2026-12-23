import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

import model
import server
from model import load_model, train
from server import app, summarize
from storage import Store
from stream import Event, collapse, simulate


@pytest.fixture(scope="module", autouse=True)
def isolate():
    with TemporaryDirectory() as root, pytest.MonkeyPatch.context() as patch:
        patch.setattr(server, "Store", lambda: Store(temporary=True))
        patch.setattr(model, "MODEL", Path(root) / "test.joblib")
        yield


def test_train():
    assert train()["test"]["f1_score"] >= 0.85


def test_repeatable():
    assert list(simulate(100)) == list(simulate(100))


def test_collapse():
    a = Event(service="a", ms=12, error=True)
    assert list(collapse([a, a], 9)) == [("api", "a", 9, 2, 2, 24, 12)]


def test_weighted():
    rows = [(10, "a", 1, 1, 400, 400), (10, "b", 9, 0, 600, 90)]
    result = summarize(rows, load_model())
    assert result["summary"] == {
        "n": 10,
        "errors": 1,
        "ms": 100,
        "rate": 10,
        "peak": 400,
    }
    assert result["alerts"][0]["service"] == "a"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [{}],
        [{"service": "=cmd", "ms": 1, "error": False}],
        [{"service": "x", "ms": -1, "error": False}],
        [{"service": "x", "ms": 1, "error": "false"}],
    ],
)
def test_reject(client, bad):
    assert client.post("/api/events", json=bad).status_code == 422


def test_atomic(client):
    name = "t" + uuid4().hex[:12]
    event = {"service": name, "ms": 450, "error": True}
    params = {"source": "api", "service": name}
    assert client.post("/api/events", json=[event, {}, event]).status_code == 422
    assert client.get("/api/snapshot", params=params).json()["summary"]["n"] == 0
    for _ in range(2):
        assert client.post("/api/events", json=[event]).json()["accepted"] == 1
    assert client.get("/api/snapshot", params=params).json()["summary"]["n"] == 2
    assert name in client.get("/api/export", params=params).text
    assert (
        client.get("/api/snapshot", params={"service": name}).json()["summary"]["n"]
        == 0
    )
    assert client.get("/api/snapshot?seconds=901").status_code == 422
    app.state.store.db.execute(
        "DELETE FROM buckets WHERE source='api' AND service=%s", (name,)
    )


def test_same_second_and_freeze(client, monkeypatch):
    fixed = server.now()
    monkeypatch.setattr(server, "now", lambda: fixed)
    query = {"source": "api", "service": "fixed", "freeze": "true"}
    event = {"service": "fixed", "ms": 80, "error": False}
    assert client.post("/api/events", json=[event]).status_code == 200
    before = client.get("/api/snapshot", params=query).json()
    assert (
        client.post("/api/events", json=[dict(event, ms=320, error=True)]).status_code
        == 200
    )
    after = client.get("/api/snapshot", params=query).json()
    assert len(after["series"]) == 1
    assert after["summary"] == {"n": 2, "ms": 200, "rate": 50, "peak": 320, "errors": 1}
    for data in (before, after):
        (row,) = csv.DictReader(data["csv"].splitlines())
        assert int(row["events"]) == data["summary"]["n"]
        assert float(row["mean_ms"]) == data["summary"]["ms"]
    assert before["summary"]["n"] == 1


def test_packet_limit(client):
    events = [{"service": "limit", "ms": 60000, "error": False}] * 10000
    assert client.post("/api/events", json=events).json()["accepted"] == 10000
    assert client.post("/api/events", json=events + events[:1]).status_code == 422
    assert (
        client.get("/api/snapshot?service=limit&source=api").json()["summary"]["n"]
        == 10000
    )


def test_rollback(client):
    db = app.state.store
    with pytest.raises(psycopg.errors.CheckViolation):
        db.save(
            [("api", "rollback", 1, 1, 0, 20, 20), ("api", "rollback", 2, 1, 2, 30, 30)]
        )
    assert db.read("api", 2, 2, "rollback") == []


def test_window_bounds(client):
    db = app.state.store
    db.save([("api", "bounds", i, 1, 0, 60, 60) for i in range(902)])
    rows = db.read("api", 900, 900, "bounds")
    assert [r[0] for r in rows] == list(range(1, 901))
    assert len(summarize(rows, load_model())["series"]) == 900


def test_retention():
    store = Store(temporary=True)
    try:
        store.save([("api", "ttl", i, 1, 0, 30, 30) for i in (0, 1)])
        store.clean(86400)
        assert [r[0] for r in store.read("api", 1, 2, "ttl")] == [1]
    finally:
        store.db.close()


def test_alert_limit():
    rows = [(i, "billing", 1, 1, 500, 500) for i in range(110)]
    data = summarize(rows, load_model())
    assert data["count"] == 110
    assert [a["ts"] for a in data["alerts"]] == list(range(109, 9, -1))


def test_empty(client):
    result = client.get("/api/snapshot?service=absent&source=api").json()
    assert result["summary"]["n"] == 0 and not result["series"] and not result["alerts"]


def test_host(client):
    assert (
        client.get("/api/snapshot", headers={"host": "example.org"}).status_code == 400
    )


def test_feature_order():
    class Probe:
        def predict(self, x):
            assert x == [[150, 2], [60, 5]]
            return [False, True]

    rows = [(1, "a", 50, 1, 7500, 200), (1, "b", 20, 1, 1200, 80)]
    assert summarize(rows, Probe())["alerts"][0]["service"] == "b"
