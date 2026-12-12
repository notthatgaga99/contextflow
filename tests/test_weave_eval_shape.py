"""Weave gold cases exist, and the stub detector abstains."""

import json

from eval.weave.run import load_cases, run

KINDS = {"ruled_out", "link", "tension", "recurrence", "none"}


def test_cases_parse_and_cover_lookalikes():
    cases = load_cases()
    assert 24 <= len(cases) <= 30
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    counts: dict[str, int] = {}
    for case in cases:
        assert case["kind"] in KINDS
        counts[case["kind"]] = counts.get(case["kind"], 0) + 1
        gold = case["gold"]
        assert isinstance(gold["surface"], bool)
        assert isinstance(gold["evidence_contains"], list)
        assert isinstance(gold["must_not_contain"], list)
        assert case["probe"]["cid"] in {chat["cid"] for chat in case["chats"]}
        if gold["surface"]:
            assert gold["evidence_contains"]
        else:
            assert case["kind"] == "none"
    assert counts["none"] >= 6
    assert counts["ruled_out"] == 6
    assert counts["link"] == 6
    assert counts["tension"] == 5
    assert counts["recurrence"] == 5
    # Round-trip so a broken line fails here, not later.
    for case in cases:
        json.dumps(case)


def test_detector_stays_quiet_on_lookalikes_and_precise():
    result = run()
    assert result["precision"] is None or result["precision"] >= 0.8
    assert result["abstain_on_none"] == 1.0
    assert result["evidence_ok"] == 1.0
