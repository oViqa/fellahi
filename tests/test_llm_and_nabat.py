"""Optional LLM path is validated; NABAT follow-up observations; local mode is the default."""
from backend.agents import llm
from tests.conftest import FARMER, crop_report


def test_local_rules_by_default(client):
    assert client.get("/health").json()["mode"] == "local_rules"


def test_llm_outputs_are_validated(monkeypatch):
    monkeypatch.setattr(llm, "_call", lambda role, text: '{"darija": "Nnsa7ek b plan B: 15 m3 w 9999 DH."}')
    assert llm.rephrase_explanation("Nnsa7ek b plan B: 15 m3 w 2,400 DH.", {"15", "2,400"}, "B") is None  # invented number
    monkeypatch.setattr(llm, "_call", lambda role, text: '{"darija": "Plan B: 15 m3, 2,400 DH. Wach katwafe9?"}')
    assert llm.rephrase_explanation("x", {"15", "2,400"}, "B") is not None
    monkeypatch.setattr(llm, "_call", lambda role, text: '{"keywords": ["spray", "kehla"]}')
    assert llm.extract_symptoms("...") is None                                                         # chemical -> rejected
    monkeypatch.setattr(llm, "_call", lambda role, text: "not json")
    assert llm.extract_symptoms("...") is None


def test_observation_without_material_change_keeps_plan(client):
    crop_report(client)
    plan = client.get("/farms/demo-01/plans/current", headers=FARMER).json()["plan"]
    r = client.post("/farms/demo-01/events", headers=FARMER, json={
        "type": "observation", "idempotency_key": "obs-1",
        "text": "L-b9a3 fihom dwayer (7l9at) kehla, f l-wra9 l-te7tanin, w ma kaynch ftir byed."}).json()
    assert r["run"]["status"] == "completed"
    route_run = client.get(f"/runs/{r['run']['run_id']}", headers=FARMER).json()
    nabat = next(x for x in route_run["specialist_results"] if x["agent"] == "nabat" and not x["reused_from_run"])
    assert nabat["data"]["hypotheses"][0] == "early_blight"   # still a 'possible' hypothesis, not a diagnosis
    assert client.get("/farms/demo-01/plans/current", headers=FARMER).json()["plan"]["plan_id"] == plan["plan_id"]
