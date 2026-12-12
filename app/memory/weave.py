"""One evidenced link between hops, or nothing.

Deterministic. No model, no writes, no second hop in the answer.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from app.memory.rollup import WorkstreamRollup

_STOP = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "your", "are", "was",
    "were", "has", "have", "had", "not", "but", "you", "our", "its", "into",
    "over", "than", "then", "also", "still", "near", "before", "after", "same",
    "another", "again", "what", "which", "should", "would", "could", "about",
    "when", "where", "who", "how", "can", "will", "just", "out", "one", "too",
    "all", "any", "there", "here", "they", "them", "their", "been", "being",
    "does", "did", "doing", "onto", "per", "via", "let", "get", "got",
    "black", "navy", "white", "red", "blue", "green", "gray", "grey",
})
_IS_VALUE = re.compile(
    r"(?i)\b([a-z][a-z ]{0,40}?)\s+is\s+"
    r"(\d+(?:\.\d+)?[a-z]*(?:\s+(?:nights|seconds|minutes|days))?|[a-z]+)"
)


@dataclass
class WeaveLink:
    kind: str
    here_id: str
    there_cid: str
    there_wid: str
    here_text: str
    there_text: str
    score: float
    there_title: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "here_id": self.here_id,
            "there_cid": self.there_cid,
            "there_wid": self.there_wid,
            "here_text": self.here_text,
            "there_text": self.there_text,
            "there_title": self.there_title,
            "score": round(self.score, 3),
        }


def tokens(text: str) -> list[str]:
    return [
        t for t in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(t) >= 3 and t not in _STOP
    ]


def _blob(ws: WorkstreamRollup) -> str:
    parts = [ws.title, ws.goal, " ".join(ws.open_loops or [])]
    parts.extend(ws.decisions or [])
    parts.extend(ws.facts or [])
    parts.extend(ws.entities or [])
    parts.extend(ws.procedures or [])
    parts.extend(ws.ruled_out or [])
    return " ".join(p for p in parts if p)


def _norm(value: str) -> str:
    return " ".join((value or "").lower().split()).strip(" .")


def _slot_rows(ws: WorkstreamRollup) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for raw in ws.slots or []:
        slot = str(raw.get("slot") or "").strip().lower()
        text = str(raw.get("text") or "").strip()
        if slot and text:
            rows.append((slot, text, str(raw.get("id") or ws.workstream_id)))
    blob = _blob(ws)
    for match in _IS_VALUE.finditer(blob):
        end = match.end()
        if end < len(blob) and blob[end:end + 1] == " ":
            nxt = blob[end + 1:end + 8]
            if nxt[:1].isupper():
                continue
        words = tokens(match.group(1))
        slot = "_".join(words[-2:] or words or ["value"])
        value = " ".join(match.group(2).split())
        if slot and value:
            rows.append((slot, value, ws.workstream_id))
    best: dict[str, tuple[str, str]] = {}
    for slot, value, item_id in rows:
        prev = best.get(slot)
        if prev is None or len(value) < len(prev[0]):
            best[slot] = (value, item_id)
    return [(slot, value, item_id) for slot, (value, item_id) in best.items()]


def _distinctive(tok: str, df: dict[str, int], n_docs: int) -> bool:
    if n_docs <= 1:
        return True
    seen = max(1, df.get(tok, 1))
    idf = math.log(n_docs / seen)
    return idf + 1e-9 >= math.log(max(n_docs, 2) / 2)


def _shared_tokens(
    left: WorkstreamRollup,
    right: WorkstreamRollup,
    *,
    df: dict[str, int],
    n_docs: int,
    ignore: set[str] | None = None,
) -> list[str]:
    skip = ignore or set()
    common = set(tokens(_blob(left))) & set(tokens(_blob(right)))
    return sorted(t for t in common if t not in skip and _distinctive(t, df, n_docs))


def _quote(ws: WorkstreamRollup) -> str:
    text = (ws.goal or ws.title or " ".join(ws.open_loops or [])).strip()
    return " ".join(text.split())[:180]


def find_link(
    bound: WorkstreamRollup,
    others: list[tuple[str, WorkstreamRollup]],
    *,
    df: dict[str, int],
    n_docs: int,
    min_shared: int = 2,
) -> WeaveLink | None:
    """First hit wins: tension, then a shared thing. Recurrence is filled later."""
    pairs = [
        (cid, ws) for cid, ws in others
        if ws.workstream_id != bound.workstream_id or cid
    ]
    # A hop does not link to itself inside the same comparison.
    pairs = [(cid, ws) for cid, ws in pairs if not (cid == "" and ws.workstream_id == bound.workstream_id)]

    for cid, other in pairs:
        link = _tension(bound, cid, other, df=df, n_docs=n_docs)
        if link is not None:
            return link
    for cid, other in pairs:
        link = _recurrence(bound, cid, other, df=df, n_docs=n_docs)
        if link is not None:
            return link
    for cid, other in pairs:
        link = _shared_thing(bound, cid, other, df=df, n_docs=n_docs, min_shared=min_shared)
        if link is not None:
            return link
    return None


def _tension(bound, cid, other, *, df, n_docs) -> WeaveLink | None:
    left = _slot_rows(bound)
    right = _slot_rows(other)
    for slot, value, here_id in left:
        for slot2, value2, _there_id in right:
            if slot != slot2 or _norm(value) == _norm(value2):
                continue
            ignore = set(slot.split("_"))
            shared = _shared_tokens(bound, other, df=df, n_docs=n_docs, ignore=ignore)
            if not shared:
                continue
            return WeaveLink(
                kind="tension",
                here_id=here_id,
                there_cid=cid,
                there_wid=other.workstream_id,
                here_text=value,
                there_text=value2,
                there_title=other.title or other.goal,
                score=1.0,
            )
    return None


def _shared_thing(bound, cid, other, *, df, n_docs, min_shared: int) -> WeaveLink | None:
    shared = _shared_tokens(bound, other, df=df, n_docs=n_docs)
    if len(shared) < min_shared:
        return None
    return WeaveLink(
        kind="shared_thing",
        here_id=bound.workstream_id,
        there_cid=cid,
        there_wid=other.workstream_id,
        here_text=_quote(bound),
        there_text=_quote(other),
        there_title=other.title or other.goal,
        score=len(shared) / max(min_shared, 1),
    )


def _stem(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _recurrence(bound, cid, other, *, df, n_docs) -> WeaveLink | None:
    lesson = [t for t in (other.ruled_out or []) if str(t).strip()]
    settled = [t for t in (other.decisions or []) if str(t).strip()]
    if not lesson and not settled:
        return None
    bound_toks = {_stem(t) for t in tokens(" ".join([bound.goal or "", *(bound.open_loops or [])]))}
    other_toks = {_stem(t) for t in tokens(" ".join([other.goal or "", *(other.open_loops or [])]))}
    if not bound_toks:
        return None
    shared = bound_toks & other_toks
    overlap = len(shared) / len(bound_toks)
    # Half the new hop, or one long shared word such as "evening".
    # A single short leftover (hotel, 401) is not enough on its own.
    if overlap < 0.5 and not any(len(t) >= 6 for t in shared):
        return None
    ruled = lesson[0] if lesson else ""
    decision = settled[0] if settled else ""
    there = f'ruled out "{ruled}"; settled "{decision}"'
    return WeaveLink(
        kind="recurrence",
        here_id=bound.workstream_id,
        there_cid=cid,
        there_wid=other.workstream_id,
        here_text=_quote(bound),
        there_text=there,
        there_title=other.title or other.goal,
        score=overlap,
    )


def workstream_from_dict(raw: dict) -> WorkstreamRollup:
    return WorkstreamRollup(
        workstream_id=str(raw.get("workstream_id") or ""),
        title=str(raw.get("title") or ""),
        goal=str(raw.get("goal") or ""),
        status=str(raw.get("status") or "paused"),
        open_loops=list(raw.get("open_loops") or []),
        decisions=list(raw.get("decisions") or []),
        constraints=list(raw.get("constraints") or []),
        facts=list(raw.get("facts") or []),
        entities=list(raw.get("entities") or []),
        procedures=list(raw.get("procedures") or []),
        ruled_out=list(raw.get("ruled_out") or []),
        slots=list(raw.get("slots") or []),
    )


def document_frequency(hops: list[WorkstreamRollup]) -> dict[str, int]:
    df: dict[str, int] = {}
    for ws in hops:
        for tok in set(tokens(_blob(ws))):
            df[tok] = df.get(tok, 0) + 1
    return df
