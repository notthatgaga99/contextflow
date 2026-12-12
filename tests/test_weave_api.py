"""Weave is a read. Another key is refused. A forgotten chat is not a link."""

from fastapi.testclient import TestClient

from app.memory.catalog import ConversationCatalog
from app.memory.tenant import mark_forgotten, reset_owners
from tests.conftest import make_task


def _client(monkeypatch):
    from app.api import main as api_main

    reset_owners()
    cat = ConversationCatalog(max_entries=5, persist=False)
    monkeypatch.setattr(api_main, "catalog", cat)
    monkeypatch.setattr(api_main, "CATALOG_BACKEND", "file")
    monkeypatch.setenv("CF_SEED_E2E", "0")
    monkeypatch.setenv("CF_MEMORY_BACKEND", "memory")
    return TestClient(api_main.app), api_main, cat


def _park(cat, cid: str, goal: str):
    cat.upsert_rollup({
        "conversation_id": cid,
        "blurb": goal[:40],
        "open_count": 1,
        "workstreams": [{
            "workstream_id": "B",
            "title": "cabin syrup",
            "goal": goal,
            "status": "paused",
            "open_loops": [goal],
        }],
    }, user_key="local")


def test_weave_finds_tension_and_does_not_write(monkeypatch):
    client, api, cat = _client(monkeypatch)
    eng = api.store.engine("here")
    eng.reg.add(make_task(
        "A", "cabin syrup",
        "Birch syrup for the cabin. Delivery day is Friday.",
        ["day"], ["cabin"],
    ))
    _park(cat, "there", "Same cabin order of birch syrup. Delivery day is Monday.")
    before_items = len(api.store.memory_store("here").all())
    before_catalog = cat.list(user_key="local")
    got = client.get("/conversations/here/weave", params={"user_key": "local"})
    assert got.status_code == 200
    link = got.json()["link"]
    assert link["kind"] == "tension"
    assert "Friday" in link["here_text"] or "Friday" in link["there_text"]
    assert len(api.store.memory_store("here").all()) == before_items
    assert [e.conversation_id for e in cat.list(user_key="local")] == [
        e.conversation_id for e in before_catalog
    ]


def test_other_key_is_refused_and_forgotten_is_skipped(monkeypatch):
    client, api, cat = _client(monkeypatch)
    api.store.memory_store("here").set_tenant_key("local")
    from app.memory.tenant import note_owner
    note_owner("here", "local")
    eng = api.store.engine("here")
    eng.reg.add(make_task(
        "A", "cabin syrup",
        "Birch syrup for the cabin. Delivery day is Friday.",
        ["day"], ["cabin"],
    ))
    refused = client.get("/conversations/here/weave", params={"user_key": "bob"})
    assert refused.status_code == 403
    _park(cat, "there", "Same cabin order of birch syrup. Delivery day is Monday.")
    mark_forgotten("there")
    quiet = client.get("/conversations/here/weave", params={"user_key": "local"})
    assert quiet.status_code == 200
    assert quiet.json()["link"] is None
