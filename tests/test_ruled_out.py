"""A falsified guess stays on the hop as one RULED OUT line."""

from app.context.compiler import ContextCompiler
from app.context.working_set import WorkingContextBuilder
from app.memory.extractor import try_parse_hypothesis, try_parse_ruled_out_correction
from app.memory.registry import InMemoryRegistry
from app.memory.rollup import build_conversation_rollup
from app.memory.store import InMemoryMemoryStore
from app.memory.writer import MemoryWriter
from app.models.memory import MemoryPatch, patch_from_dict
from eval.weave.run import load_cases
from tests.conftest import make_task


def _hop(title: str = "auth"):
    reg = InMemoryRegistry()
    reg.add(make_task("A", title, title, ["investigate"], ["auth"]))
    store = InMemoryMemoryStore(conversation_id="c1")
    return reg, store, MemoryWriter(store, reg)


def _commit_turn(writer, message: str, turn: int, asserted: list):
    row = try_parse_hypothesis(message, focus_workstream_id="A")
    if row is None:
        row = try_parse_ruled_out_correction(
            message, asserted=asserted, focus_workstream_id="A",
        )
    assert row is not None, message
    row["source_turn"] = turn
    result = writer.commit([patch_from_dict(row)], turn=turn)
    assert result.ok, result.errors
    return result


def _render(reg, store, task_id: str) -> str:
    task = reg.get(task_id)
    proj = WorkingContextBuilder().project(task, None, store)
    pkg = ContextCompiler().build(
        task, "split",
        active_decisions=proj.decisions,
        ruled_out=proj.ruled_out,
    )
    return ContextCompiler().render(pkg)


def test_correction_rules_out_the_guess():
    reg, store, writer = _hop()
    _commit_turn(writer, "Hypothesis: the 401 is an expired access token.", 1, [])
    asserted = store.asserted("A")
    _commit_turn(
        writer,
        "Correction: staging showed IAM 403, not an expired access token.",
        2,
        asserted,
    )
    guesses = [i for i in store.historical("A") if i.kind == "hypothesis"]
    assert len(guesses) == 1
    assert guesses[0].status == "superseded"
    rendered = _render(reg, store, "A")
    assert "RULED OUT:" in rendered
    assert "expired access token" in rendered
    assert "IAM 403" in rendered


def test_other_hop_does_not_see_it():
    reg, store, writer = _hop()
    reg.add(make_task("B", "outfit", "outfit", ["color"], ["dress"]))
    _commit_turn(writer, "Hypothesis: black for the evening.", 1, [])
    _commit_turn(writer, "Correction: navy, not black.", 2, store.asserted("A"))
    rendered_b = _render(reg, store, "B")
    assert "RULED OUT:" not in rendered_b
    assert "black" not in rendered_b


def test_open_guess_is_not_ruled_out():
    reg, store, writer = _hop()
    _commit_turn(writer, "Hypothesis: the layer cache is stale.", 1, [])
    assert store.asserted("A")[0].status == "asserted"
    assert "RULED OUT:" not in _render(reg, store, "A")


def test_retract_correction_restores_the_guess():
    reg, store, writer = _hop()
    _commit_turn(writer, "Hypothesis: one pint of birch syrup.", 1, [])
    corr = _commit_turn(
        writer, "Correction: half a pint, not one pint.", 2, store.asserted("A"),
    )
    corr_item = next(i for i in corr.items if i.kind == "correction")
    restored = writer.commit([
        MemoryPatch(
            kind="correction", text=corr_item.text, source_turn=3,
            workstream_id="A", action="retract", retract_id=corr_item.id,
            proposer="user",
        ),
    ], turn=3)
    assert restored.ok, restored.errors
    guess = next(i for i in store.historical("A") if i.kind == "hypothesis")
    assert guess.status == "asserted"
    assert "RULED OUT:" not in _render(reg, store, "A")


def test_gold_ruled_out_cases_surface():
    surfaced = 0
    for case in load_cases():
        if case["kind"] != "ruled_out":
            continue
        reg = InMemoryRegistry()
        reg.add(make_task("A", case["id"], case["id"], ["loop"], ["x"]))
        store = InMemoryMemoryStore(conversation_id=case["chats"][0]["cid"])
        writer = MemoryWriter(store, reg)
        for n, message in enumerate(case["chats"][0]["turns"], start=1):
            row = try_parse_hypothesis(message, focus_workstream_id="A")
            if row is None:
                row = try_parse_ruled_out_correction(
                    message, asserted=store.asserted("A"), focus_workstream_id="A",
                )
            assert row is not None, (case["id"], message)
            row["source_turn"] = n
            result = writer.commit([patch_from_dict(row)], turn=n)
            assert result.ok, (case["id"], result.errors)
        roll = build_conversation_rollup(reg, store, conversation_id=case["id"])
        blob = " ".join(roll.workstreams[0].ruled_out)
        gold = case["gold"]["evidence_contains"]
        if all(bit.lower() in blob.lower() for bit in gold):
            surfaced += 1
    assert surfaced >= 5
