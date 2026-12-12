"""A repeated problem brings the earlier lesson, and only when there is one."""

from app.memory.catalog import ConversationCatalog
from app.memory.import_rollup import import_rollup_workstreams
from app.memory.registry import InMemoryRegistry
from app.memory.rollup import WorkstreamRollup, build_conversation_rollup
from app.memory.store import InMemoryMemoryStore
from app.memory.weave import document_frequency, find_link
from app.memory.writer import MemoryWriter
from eval.weave.run import load_cases
from tests.conftest import make_task


def _ws(wid: str, goal: str, **kwargs) -> WorkstreamRollup:
    return WorkstreamRollup(
        workstream_id=wid,
        title=kwargs.pop("title", goal[:40]),
        goal=goal,
        status="active",
        **kwargs,
    )


def test_recurrence_surfaces_the_401_lesson():
    old = _ws(
        "old",
        "401 after refresh is an expired access token. Staging showed IAM 403.",
        ruled_out=["expired access token — staging showed IAM 403"],
        decisions=["IAM 403"],
        open_loops=["401 after refresh"],
    )
    new = _ws("new", "Still getting 401 after refresh.", open_loops=["401 after refresh"])
    hops = [old, new]
    link = find_link(
        new, [("auth-old", old)],
        df=document_frequency(hops), n_docs=2,
    )
    assert link is not None
    assert link.kind == "recurrence"
    assert "expired access token" in link.there_text
    assert "IAM 403" in link.there_text


def test_matching_words_without_a_lesson_do_not_surface():
    old = _ws("old", "401 after refresh on the auth path")
    new = _ws("new", "401 after refresh on the auth path")
    hops = [old, new]
    df = document_frequency(hops)
    for tok in ("401", "refresh", "auth", "path", "after"):
        df[tok] = 8
    assert find_link(new, [("old", old)], df=df, n_docs=8) is None


def test_import_keeps_the_ruled_out_line():
    reg = InMemoryRegistry()
    reg.add(make_task("A", "auth", "401 after refresh", ["log it"], ["401"]))
    store = InMemoryMemoryStore(conversation_id="old")
    writer = MemoryWriter(store, reg)
    from app.models.memory import MemoryPatch
    writer.commit([
        MemoryPatch(kind="hypothesis", text="expired access token", source_turn=1,
                    workstream_id="A", slot="hyp:expired_access_token"),
    ], turn=1)
    writer.commit([
        MemoryPatch(kind="correction", text="staging showed IAM 403 (not expired access token)",
                    source_turn=2, workstream_id="A", slot="hyp:expired_access_token"),
    ], turn=2)
    roll = build_conversation_rollup(reg, store, conversation_id="old")
    assert roll.workstreams[0].ruled_out
    cat = ConversationCatalog(max_entries=5, persist=False)
    cat.touch_from_live(reg, store, conversation_id="old")
    stored = cat.get("old").rollup["workstreams"][0]["ruled_out"]
    assert stored

    dst_reg = InMemoryRegistry()
    dst_store = InMemoryMemoryStore(conversation_id="new")
    result = import_rollup_workstreams(
        dst_reg, MemoryWriter(dst_store, dst_reg), roll.to_dict(), turn=0,
    )
    assert result.ok
    texts = [i.text for i in dst_store.asserted()]
    assert any(t.startswith("ruled out earlier:") and "IAM 403" in t for t in texts)


def test_gold_recurrence_and_no_new_false_links():
    from eval.weave.run import detect, load_cases, run, _replay
    result = run()
    assert result["abstain_on_none"] == 1.0
    assert result["precision"] >= 0.8
    assert result["evidence_ok"] == 1.0
    cases = [c for c in load_cases() if c["kind"] == "recurrence"]
    store = _replay(cases)
    hits = sum(1 for c in cases if detect(store, c) is not None)
    assert hits >= 4
