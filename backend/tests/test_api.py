import pytest
from fastapi.testclient import TestClient

from smogsense import main
from smogsense.agent.runtime import sanitize_narrative
from smogsense.models import PlanNarrative
from smogsense.providers import ProviderError
from tests.conftest import make_report

LOC = {"name": "Delhi", "latitude": 28.61, "longitude": 77.21}


@pytest.fixture
def client(monkeypatch):
    async def fake_build_report(location):
        return make_report()

    monkeypatch.setattr(main, "build_report", fake_build_report)
    main._hits.clear()
    return TestClient(main.app)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["x-request-id"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_plan_falls_back_to_rules_without_llm(client):
    r = client.post("/api/plan", json={"location": LOC, "profile": {"children": 2}})
    assert r.status_code == 200
    body = r.json()
    assert body["generated_by"] == "rules"
    assert body["actions"]
    action_ids = {a["id"] for a in body["actions"]}
    assert set(body["narrative"]["priority_action_ids"]) <= action_ids
    assert "children" in body["narrative"]["health_note"]
    assert {m["role"] for m in body["baseline"]["members"]} >= {"commuter", "child"}
    assert len(body["baseline"]["indoor_hourly"]) == 24
    # every action carries an explanation and an uncertainty range
    for a in body["actions"]:
        assert a["id"] in body["narrative"]["action_explanations"]
        lo, hi = a["impact"]["exposure_reduction_range"]
        assert lo <= a["impact"]["exposure_reduction_pct"] <= hi


def test_plan_validates_input(client):
    assert client.post("/api/plan", json={"location": {**LOC, "latitude": 123}}).status_code == 422
    bad_profile = {"location": LOC, "profile": {"adults": 0}}
    assert client.post("/api/plan", json=bad_profile).status_code == 422


def test_impact_endpoint(client):
    r = client.post(
        "/api/impact", json={"location": LOC, "action_ids": ["timed_ventilation", "bogus"]}
    )
    assert r.status_code == 200
    assert r.json()["action_ids"] == ["timed_ventilation"]


def test_chat_without_llm_is_503(client):
    r = client.post("/api/chat", json={"location": LOC, "message": "hi"})
    assert r.status_code == 503


def test_chat_rejects_oversized_message(client):
    r = client.post("/api/chat", json={"location": LOC, "message": "x" * 2001})
    assert r.status_code == 422


def test_provider_failure_is_502(client, monkeypatch):
    async def boom(location):
        raise ProviderError("down")

    monkeypatch.setattr(main, "build_report", boom)
    r = client.post("/api/conditions", json=LOC)
    assert r.status_code == 502
    assert "down" not in r.text  # internal details are not leaked


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main.settings, "rate_limit_per_minute", 3)
    codes = [
        client.post("/api/impact", json={"location": LOC, "action_ids": []}).status_code
        for _ in range(5)
    ]
    assert codes[:3] == [200, 200, 200]
    assert codes[3:] == [429, 429]


def test_sanitize_drops_invented_action_ids():
    n = PlanNarrative(
        headline="h",
        health_note="n",
        timeline=[],
        priority_action_ids=["a", "made_up", "a", "b"],
        action_explanations={"a": "x", "made_up": "y"},
        community_tip="c",
    )
    clean = sanitize_narrative(n, {"a", "b"})
    assert clean.priority_action_ids == ["a", "b"]
    assert clean.action_explanations == {"a": "x"}


def test_reverse_geocode_endpoint(client, monkeypatch):
    from smogsense.models import Location

    class Fake:
        async def lookup(self, lat, lon):
            return Location(name="Kochi", latitude=lat, longitude=lon, country="India")

    monkeypatch.setattr(main, "get_reverse_geocoder", lambda: Fake())
    r = client.get("/api/reverse-geocode", params={"lat": 9.93, "lon": 76.26})
    assert r.status_code == 200 and r.json()["name"] == "Kochi"
    assert client.get("/api/reverse-geocode", params={"lat": 999, "lon": 0}).status_code == 422
