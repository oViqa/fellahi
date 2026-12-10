import pytest
from fastapi.testclient import TestClient

FARMER = {"X-Demo-Token": "demo-farmer-token"}
OTHER = {"X-Demo-Token": "demo-other-farmer-token"}
OPS = {"X-Demo-Token": "demo-operator-token"}
CROP_TEXT = "Salam, l-wra9 dyal tomatich fihom chi b9a3 kehla w sefra, bdat f l-wra9 l-te7tanin. Chnou ndir?"
CLAIM_TEXT = ("Wsslatni risala f WhatsApp: 'Barnamaj Lkhir 2026 kay3ti 2000 DH cash l kol fellah dyal tomatich, "
              "sift ra9m l-CIN dyalek'. Wach n7sbouha f l-budget?")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FELLAH_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("FELLAH_LLM_PROVIDER", raising=False)
    from backend.api.main import app
    with TestClient(app) as c:
        r = c.post("/demo/seed")
        assert r.status_code == 200, r.text
        yield c


def crop_report(client, key="crop-1", text=CROP_TEXT):
    r = client.post("/farms/demo-01/events", headers=FARMER,
                    json={"type": "crop_report", "text": text, "idempotency_key": key})
    assert r.status_code == 200, r.text
    return r.json()


def water_update(client, m3=14, key="water-1"):
    r = client.post("/farms/demo-01/events", headers=OPS, json={
        "type": "water_update", "idempotency_key": key,
        "payload": {"new_water_m3": m3, "source": "Synthetic association notice", "confirmed": True}})
    assert r.status_code == 200, r.text
    return r.json()


def approve(client, plan, headers=FARMER, key="appr-1", **override):
    body = {"content_hash": plan["content_hash"], "state_version": plan["state_version"], "idempotency_key": key}
    body.update(override)
    return client.post(f"/plans/{plan['plan_id']}/approve", headers=headers, json=body)
