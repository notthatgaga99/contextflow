"""Forget drops one catalog row and leaves the owner stamp in place."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.memory.catalog import ConversationCatalog
from app.memory.fake_firestore import FakeFirestoreClient
from app.memory.firestore_catalog import FirestoreConversationCatalog
from app.memory.firestore_store import FirestoreMemoryStore
from app.memory.tenant import reset_owners
from tests.test_h2_api import _seed_chat

pytestmark = [pytest.mark.integration, pytest.mark.h2]


@pytest.fixture()
def forget_client(monkeypatch):
    from app.api import main as api_main

    reset_owners()
    cat = ConversationCatalog(max_entries=5, persist=False)
    monkeypatch.setattr(api_main, "catalog", cat)
    monkeypatch.setattr(api_main, "CATALOG_BACKEND", "file")
    return TestClient(api_main.app), api_main


def test_forget_one_chat_keeps_the_other_and_the_stamp(forget_client):
    client, api = forget_client
    _seed_chat(api, "keep-me")
    _seed_chat(api, "drop-me")
    assert client.post("/conversations/keep-me/archive?user_key=local").status_code == 200
    assert client.post("/conversations/drop-me/archive?user_key=local").status_code == 200

    dropped = client.post("/conversations/drop-me/forget", json={"user_key": "local"})
    assert dropped.status_code == 200
    assert dropped.json()["removed"] is True

    listed = client.get("/catalog?user_key=local").json()["conversations"]
    ids = [row["conversation_id"] for row in listed]
    assert ids == ["keep-me"]
    assert client.get("/catalog/drop-me?user_key=local").status_code == 404

    turned = client.post(
        "/turn",
        json={
            "conversation_id": "drop-me",
            "message": "still the lisbon hotel",
            "turn": 4,
            "user_key": "local",
        },
    )
    assert turned.status_code == 200
    ids = [
        row["conversation_id"]
        for row in client.get("/catalog?user_key=local").json()["conversations"]
    ]
    assert "drop-me" not in ids

    refused = client.post("/conversations/keep-me/forget", json={"user_key": "bob"})
    assert refused.status_code == 403
    assert client.get("/conversations/drop-me/rollup?user_key=bob").status_code == 403
    assert api.store.memory_store("drop-me").tenant_key() == "local"
    assert api.store.memory_store("drop-me").is_forgotten() is True


def test_firestore_forget_drops_one_row_and_keeps_owner():
    client = FakeFirestoreClient()
    cat = FirestoreConversationCatalog(client=client, max_entries=5)
    cat.upsert_rollup(
        {"conversation_id": "a", "blurb": "lisbon hotel", "open_count": 1, "workstreams": []},
        user_key="alice",
    )
    cat.upsert_rollup(
        {"conversation_id": "b", "blurb": "townhall script", "open_count": 1, "workstreams": []},
        user_key="alice",
    )
    assert cat.forget("a", user_key="alice") is True
    assert cat.get("a", user_key="alice") is None
    assert cat.get("b", user_key="alice") is not None
    assert cat.forget("a", user_key="bob") is False

    store = FirestoreMemoryStore("a", client=client)
    store.set_tenant_key("alice")
    store.mark_forgotten()
    again = FirestoreMemoryStore("a", client=client)
    assert again.tenant_key() == "alice"
    assert again.is_forgotten() is True
