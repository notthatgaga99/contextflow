"""Quiet memory: show a new kept line once; the user can drop it.

No prompt before the write. A retry of the same turn is not shown again.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent.turn import kept_rows
from app.memory.tenant import note_owner, reset_owners
from app.memory.writer import WriterResult
from app.models.memory import MemoryItem, MemoryPatch
from tests.conftest import make_task


def test_kept_rows_are_new_assertions_only():
    item = MemoryItem(id="M1", kind="decision", text="navy", source_turn=1)
    old = MemoryItem(id="M0", kind="decision", text="black", source_turn=1, status="superseded")
    assert kept_rows(WriterResult(ok=True, items=[old, item])) == [
        {"id": "M1", "kind": "decision", "text": "navy"},
    ]
    assert kept_rows(WriterResult(ok=True, items=[item], idempotent_retry=True)) == []
    assert kept_rows(None) == []


def test_retract_drops_one_current_line():
    from app.api import main as api

    reset_owners()
    client = TestClient(api.app)
    cid = "quiet-mem-1"
    eng = api.store.engine(cid)
    eng.reg.add(make_task("B", "outfit", "dress", ["color"], ["navy"]))
    committed = api.store.writer(cid).commit(
        [MemoryPatch(kind="decision", text="navy", source_turn=1, workstream_id="B", slot="color")],
        turn=1,
    )
    assert committed.ok
    iid = committed.items[0].id
    r = client.post(
        f"/conversations/{cid}/memory/{iid}/retract",
        json={"turn": 2, "user_key": "local"},
    )
    assert r.status_code == 200
    assert api.store.memory_store(cid).get(iid).status == "retracted"
    assert api.store.memory_store(cid).asserted("B") == []


def test_other_tenant_cannot_drop_a_kept_line():
    from app.api import main as api

    reset_owners()
    client = TestClient(api.app)
    cid = "quiet-mem-alice"
    eng = api.store.engine(cid)
    eng.reg.add(make_task("B", "outfit", "dress", ["color"], ["navy"]))
    committed = api.store.writer(cid).commit(
        [MemoryPatch(kind="decision", text="navy", source_turn=1, workstream_id="B", slot="color")],
        turn=1,
    )
    iid = committed.items[0].id
    note_owner(cid, "alice")
    api.store.memory_store(cid).set_tenant_key("alice")
    r = client.post(
        f"/conversations/{cid}/memory/{iid}/retract",
        json={"turn": 2, "user_key": "bob"},
    )
    assert r.status_code == 403
    assert api.store.memory_store(cid).get(iid).status == "asserted"
