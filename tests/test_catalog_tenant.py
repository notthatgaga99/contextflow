"""H2 tenant door: a namespace, not an identity provider.

``X-ContextFlow-User`` wins over query/body. After a conversation is stamped,
another key cannot list, match, read, import, or turn on it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.memory.catalog import ConversationCatalog
from app.memory.tenant import TenantError, reset_owners, resolve_user_key
from app.models.memory import MemoryPatch
from tests.conftest import make_task

pytestmark = [pytest.mark.integration, pytest.mark.h2]


@pytest.fixture()
def tenant_client(monkeypatch):
    from app.api import main as api_main

    reset_owners()
    cat = ConversationCatalog(max_entries=5, persist=False)
    monkeypatch.setattr(api_main, "catalog", cat)
    monkeypatch.setattr(api_main, "CATALOG_BACKEND", "file")
    return TestClient(api_main.app), api_main


def _seed(api_main, cid: str) -> None:
    eng = api_main.store.engine(cid)
    eng.reg.add(make_task("B", "outfit", "corporate outfit", ["choose color"], ["outfit", "navy"]))
    api_main.store.writer(cid).commit(
        [MemoryPatch(kind="decision", text="navy", source_turn=2, workstream_id="B", slot="color")],
        turn=2,
    )


def test_header_wins_over_explicit_key():
    assert resolve_user_key({"x-contextflow-user": "alice"}, "bob") == "alice"
    assert resolve_user_key({}, "bob") == "bob"
    assert resolve_user_key(None, None) == "local"
    with pytest.raises(TenantError):
        resolve_user_key({}, "../x")


def test_alice_rollup_is_invisible_to_bob(tenant_client):
    client, api_main = tenant_client
    src = "tenant-alice-src"
    dst = "tenant-bob-dst"
    _seed(api_main, src)

    r = client.post(
        f"/conversations/{src}/archive",
        params={"user_key": "bob"},
        headers={"X-ContextFlow-User": "alice"},
    )
    assert r.status_code == 200
    assert api_main.store.memory_store(src).tenant_key() == "alice"

    # Header won: the entry lives under alice, not the query key.
    alice = client.get("/catalog", headers={"X-ContextFlow-User": "alice"})
    assert alice.status_code == 200
    assert alice.json()["user_key"] == "alice"
    assert alice.json()["count"] == 1

    bob_list = client.get("/catalog", params={"user_key": "bob"})
    assert bob_list.json()["count"] == 0

    bob_get = client.get(f"/catalog/{src}", params={"user_key": "bob"})
    assert bob_get.status_code == 404

    bob_match = client.get("/catalog/match", params={"q": "navy outfit", "user_key": "bob"})
    assert bob_match.json()["count"] == 0

    bob_import = client.post(
        f"/conversations/{dst}/import-rollup",
        json={"source_conversation_id": src, "user_key": "bob", "turn": 0},
    )
    assert bob_import.status_code == 404
    assert api_main.store.engine(dst).reg.all() == []

    bob_read = client.get(f"/conversations/{src}/rollup", params={"user_key": "bob"})
    assert bob_read.status_code == 403

    bob_turn = client.post(
        "/turn",
        json={"conversation_id": src, "message": "change the color", "turn": 4, "user_key": "bob"},
    )
    assert bob_turn.status_code == 403

    bad = client.get("/catalog", params={"user_key": "../x"})
    assert bad.status_code == 400
