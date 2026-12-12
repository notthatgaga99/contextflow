"""Tension and shared-thing links. Look-alikes stay quiet."""

from app.memory.rollup import WorkstreamRollup
from app.memory.weave import document_frequency, find_link
from eval.weave.run import load_cases


def _ws(wid: str, goal: str, **kwargs) -> WorkstreamRollup:
    title = kwargs.pop("title", None) or " ".join(goal.split()[:6])
    return WorkstreamRollup(
        workstream_id=wid, title=title, goal=goal, status="active", **kwargs,
    )


def _link(bound, others):
    hops = [bound] + [ws for _, ws in others]
    return find_link(
        bound, others,
        df=document_frequency(hops),
        n_docs=max(len(hops), 2),
    )


def test_tension_fires_when_a_shared_thing_disagrees():
    bound = _ws("a", "Birch syrup for the cabin. Delivery day is Friday.")
    other = _ws("b", "Same cabin order of birch syrup. Delivery day is Monday.")
    link = _link(bound, [("cabin-b", other)])
    assert link is not None
    assert link.kind == "tension"
    assert "Friday" in link.here_text or "Friday" in link.there_text
    assert "Monday" in link.here_text or "Monday" in link.there_text


def test_shared_color_alone_does_not_fire():
    bound = _ws("a", "The jacket color is navy.")
    other = _ws("b", "The car color is black.")
    assert _link(bound, [("cars", other)]) is None


def test_common_tokens_do_not_link():
    bound = _ws("a", "The team meeting is Friday.")
    other = _ws("b", "The team meeting is Friday too.")
    hops = [bound, other]
    # Friday and meeting are everywhere in this user's shelf.
    df = document_frequency(hops)
    df["friday"] = 10
    df["meeting"] = 10
    df["team"] = 10
    assert find_link(bound, [("b", other)], df=df, n_docs=10) is None


def test_gold_link_and_tension_precision():
    link_hit = tension_hit = 0
    link_n = tension_n = 0
    false_none = 0
    none_n = 0
    misses = []
    for case in load_cases():
        built = []
        for chat in case["chats"]:
            text = " ".join(chat["turns"])
            built.append((chat["cid"], _ws(chat["cid"], text, open_loops=list(chat["turns"]))))
        hops = [ws for _, ws in built]
        df = document_frequency(hops)
        probe = case["probe"]["cid"]
        bound = next(ws for cid, ws in built if cid == probe)
        others = [(cid, ws) for cid, ws in built if cid != probe]
        link = find_link(bound, others, df=df, n_docs=max(len(built), 2))
        kind = case["kind"]
        if kind == "link":
            link_n += 1
            if link is not None and link.kind == "shared_thing":
                blob = f"{link.here_text} {link.there_text}".lower()
                if all(bit.lower() in blob for bit in case["gold"]["evidence_contains"]):
                    link_hit += 1
                else:
                    misses.append(case["id"])
            else:
                misses.append(case["id"])
        elif kind == "tension":
            tension_n += 1
            if link is not None and link.kind == "tension":
                blob = f"{link.here_text} {link.there_text}".lower()
                if all(bit.lower() in blob for bit in case["gold"]["evidence_contains"]):
                    tension_hit += 1
                else:
                    misses.append((case["id"], blob))
            else:
                misses.append(case["id"])
        elif kind == "none":
            none_n += 1
            if link is not None:
                false_none += 1
                misses.append(("false", case["id"], link.kind))
    assert false_none == 0, misses
    assert link_hit / link_n >= 0.8, misses
    assert tension_hit / tension_n >= 0.8, misses
    abstain = (none_n - false_none) / none_n
    assert abstain >= 0.9
