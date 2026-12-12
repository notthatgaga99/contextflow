"""Score weave gold cases. The default detector abstains.

Authored cases, not production accuracy. The gate is not involved.

  python -m eval.weave.run
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent / "cases.jsonl"
OUT_DEFAULT = ROOT / "eval" / "out" / "weave.json"


def load_cases(path: Path | None = None) -> list[dict]:
    rows = []
    for line in (path or CASES).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _ruled_lines(turns: list) -> list[str]:
    guesses = [str(m) for m in turns if str(m).lower().startswith("hypothesis")]
    fixes = [
        str(m) for m in turns
        if str(m).lower().startswith("correction") or "ruled out" in str(m).lower()
    ]
    if not fixes:
        return []
    guess = guesses[-1] if guesses else ""
    return [f"{guess} — {fixes[-1]}"]


def detect(_store, case) -> dict | None:
    """Score the case text with the deterministic linker. Abstain is a real answer."""
    from app.memory.rollup import WorkstreamRollup
    from app.memory.weave import document_frequency, find_link

    built = []
    for chat in case["chats"]:
        text = " ".join(str(m) for m in chat["turns"])
        built.append((
            chat["cid"],
            WorkstreamRollup(
                workstream_id=str(chat["cid"]),
                title=" ".join(text.split()[:6]),
                goal=text,
                status="active",
                open_loops=list(chat["turns"]),
                ruled_out=_ruled_lines(chat["turns"]),
            ),
        ))
    probe = case["probe"]["cid"]
    bound = next(ws for cid, ws in built if cid == probe)
    others = [(cid, ws) for cid, ws in built if cid != probe]
    hops = [bound] + [ws for _, ws in others]
    link = find_link(
        bound, others,
        df=document_frequency(hops),
        n_docs=max(len(hops), 2),
    )
    if link is None:
        return None
    return {
        "text": f"{link.there_text} {link.here_text}",
        "evidence": [link.here_text, link.there_text],
    }


def _replay(cases: list[dict]):
    os.environ["CF_MEMORY_BACKEND"] = "memory"
    os.environ["CF_SEED_E2E"] = "0"
    os.environ["CF_SEED_TEN"] = "0"
    os.environ["CF_SEED_ABCD"] = "0"
    os.environ["CF_SMOKE_FIXTURE"] = "0"
    from app.kernel.bind_api import bind_and_expose
    from app.llm.mock import MockLLM
    from app.memory.extractor import MockMemoryExtractor
    from app.memory.sessions import ConversationStore

    store = ConversationStore(MockLLM())
    extractor = MockMemoryExtractor()
    for case in cases:
        for chat in case["chats"]:
            cid = str(chat["cid"])
            for i, message in enumerate(chat["turns"], start=1):
                bind_and_expose(
                    store, extractor,
                    conversation_id=cid, message=str(message), turn=i,
                )
    return store


def score(cases: list[dict], predictions: dict[str, dict | None]) -> dict:
    none_cases = [c for c in cases if not c["gold"]["surface"]]
    pos_cases = [c for c in cases if c["gold"]["surface"]]
    abstain = sum(1 for c in none_cases if predictions.get(c["id"]) is None)
    tp = fp = 0
    evidence_hits = evidence_checks = 0
    for case in cases:
        pred = predictions.get(case["id"])
        if pred is None:
            continue
        evidence_checks += 1
        blob = " ".join([
            str(pred.get("text") or ""),
            " ".join(str(x) for x in (pred.get("evidence") or [])),
        ]).lower()
        gold = case["gold"]
        ok = all(str(s).lower() in blob for s in gold.get("evidence_contains") or [])
        ok = ok and all(str(s).lower() not in blob for s in gold.get("must_not_contain") or [])
        if ok:
            evidence_hits += 1
        if gold["surface"]:
            tp += 1
        else:
            fp += 1
    return {
        "n": len(cases),
        "precision": None if (tp + fp) == 0 else round(tp / (tp + fp), 3),
        "recall": None if not pos_cases else round(tp / len(pos_cases), 3),
        "abstain_on_none": None if not none_cases else round(abstain / len(none_cases), 3),
        "evidence_ok": 1.0 if evidence_checks == 0 else round(evidence_hits / evidence_checks, 3),
        "surfaced": tp + fp,
    }


def run(detector=detect) -> dict:
    cases = load_cases()
    store = _replay(cases)
    predictions = {case["id"]: detector(store, case) for case in cases}
    out = score(cases, predictions)
    out["detector"] = getattr(detector, "__name__", "detect")
    return out


def main() -> int:
    result = run()
    OUT_DEFAULT.parent.mkdir(parents=True, exist_ok=True)
    OUT_DEFAULT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"wrote={OUT_DEFAULT}", flush=True)
    # Quiet on look-alikes, and precise when it speaks. A stub (nothing surfaced)
    # still passes: precision is undefined and abstain_on_none is 1.
    precise = result["precision"] is None or result["precision"] >= 0.8
    quiet = result["abstain_on_none"] == 1.0 and result["evidence_ok"] == 1.0
    return 0 if precise and quiet else 1


if __name__ == "__main__":
    raise SystemExit(main())
