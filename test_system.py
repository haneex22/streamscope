from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from model import load_model, train
from server import app, summarize
from stream import Event, collapse, simulate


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
