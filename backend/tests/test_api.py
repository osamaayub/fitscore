from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import JOB, RESUME

CID = {"X-Client-Id": "3f6c2a1e-8d4b-4c5a-9e2f-1a2b3c4d5e6f"}


def client(analyzer, auth=None):
    app.state.analyzer = analyzer
    app.state.auth = auth
    return TestClient(app)


def test_create_then_read(fakes):
    c = client(fakes[0])
    res = c.post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=CID)
    assert res.status_code == 201
    body = res.json()
    assert body["score"] == 69 and body["cached"] is False
    assert c.get(f"/api/analyses/{body['id']}", headers=CID).json()["title"] == "Backend Engineer (Python)"
    other = {"X-Client-Id": "99999999-8d4b-4c5a-9e2f-1a2b3c4d5e6f"}
    assert c.get(f"/api/analyses/{body['id']}", headers=other).status_code == 404  # owner-only
    assert c.get("/api/analyses", headers=CID).json()[0]["id"] == body["id"]


def test_needs_a_client_id(fakes):
    assert client(fakes[0]).post("/api/analyses", json={"resume": RESUME, "job": JOB}).status_code == 400


def test_validates_input(fakes):
    res = client(fakes[0]).post("/api/analyses", json={"resume": "too short", "job": JOB}, headers=CID)
    assert res.status_code == 422


def test_limit_is_429(fakes):
    a = fakes[0]
    a.daily_limit = 0
    assert client(a).post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=CID).status_code == 429


def test_ai_failure_is_502(fakes):
    a = fakes[0]

    class Boom:
        def invoke(self, _):
            raise RuntimeError("down")

    a.extract = Boom()
    res = client(a).post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=CID)
    assert res.status_code == 502 and "not charged" in res.json()["detail"]


def test_unknown_id_is_404(fakes):
    c = client(fakes[0])
    assert c.get("/api/analyses/not-a-uuid", headers=CID).status_code == 404
    assert c.get("/api/analyses/00000000-0000-0000-0000-000000000000", headers=CID).status_code == 404
