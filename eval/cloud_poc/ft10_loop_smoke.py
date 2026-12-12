"""Live ft10 loop: one decision, import paused, bind that hop, forget stays gone.

Paced Vertex turns. No new surface. A fresh user_key so other catalogs stay put.

  python -m eval.cloud_poc.ft10_loop_smoke
"""

from __future__ import annotations

import json
import os
import uuid
from urllib.parse import quote

from eval.cloud_poc.catalog_h2_cloud_smoke import SERVICE, _http, _pace, _token, _url

DEFAULT_PROJECT = "contextflow-gagan-20261019"
DEFAULT_REGION = "us-central1"

SRC_MSG = (
    "Order a cedar kayak for the lake house, 14 feet, forest green, deliver Friday."
)
DST_MSG = (
    "The cedar kayak for the lake house stays 14 feet, forest green, deliver Friday."
)
AGAIN_MSG = "cedar kayak for the lake house again"


def _texts(roll: dict) -> tuple[list[str], list[str], list[str], str]:
    decisions: list[str] = []
    facts: list[str] = []
    procedures: list[str] = []
    for ws in roll.get("workstreams") or []:
        if not isinstance(ws, dict):
            continue
        decisions.extend(str(x) for x in (ws.get("decisions") or []) if str(x).strip())
        facts.extend(str(x) for x in (ws.get("facts") or []) if str(x).strip())
        procedures.extend(str(x) for x in (ws.get("procedures") or []) if str(x).strip())
    return decisions, facts, procedures, str(roll.get("blurb") or "")


def run(project: str = DEFAULT_PROJECT, region: str = DEFAULT_REGION) -> dict:
    suffix = uuid.uuid4().hex[:8]
    src = f"loop-src-{suffix}"
    dst = f"loop-dst-{suffix}"
    user_key = f"loop-user-{suffix}"
    other_key = f"loop-other-{suffix}"
    base = _url(project, region)
    token = _token()
    checks: list[dict] = []
    out: dict = {
        "service": SERVICE,
        "base_url": base,
        "src": src,
        "dst": dst,
        "user_key": user_key,
        "checks": checks,
    }

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail[:500]})

    code, health = _http("GET", f"{base}/health", token)
    check("health_ok", code == 200 and isinstance(health, dict), str(health)[:300])

    _pace()
    code, first = _http(
        "POST", f"{base}/turn", token,
        {"conversation_id": src, "message": SRC_MSG, "turn": 1, "user_key": user_key},
        tenant=user_key,
    )
    check("src_turn_ok", code == 200 and isinstance(first, dict), str(first)[:400])
    out["src_transition"] = first.get("transition") if isinstance(first, dict) else None
    out["src_task_id"] = first.get("task_id") if isinstance(first, dict) else None

    code, roll = _http(
        "GET", f"{base}/conversations/{src}/rollup", token, tenant=user_key,
    )
    decisions, facts, procedures, blurb = _texts(roll if isinstance(roll, dict) else {})
    out["blurb"] = blurb
    out["decisions"] = decisions
    out["facts"] = facts
    out["procedures"] = procedures
    kept = " ".join(decisions + facts + procedures + [blurb]).lower()
    check(
        "source_kept_a_line",
        code == 200 and ("forest green" in kept or "14 feet" in kept or "cedar" in kept),
        f"blurb={blurb[:180]} decisions={decisions[:4]} facts={facts[:4]} procedures={procedures[:2]}",
    )

    code, matched = _http(
        "GET",
        f"{base}/catalog/match?q={quote('cedar kayak forest green')}&user_key={user_key}&limit=3",
        token,
        tenant=user_key,
    )
    hits = (matched.get("matches") if isinstance(matched, dict) else None) or []
    check(
        "match_offers_src",
        code == 200 and any(h.get("conversation_id") == src for h in hits),
        str(matched)[:400],
    )

    code, imported = _http(
        "POST", f"{base}/conversations/{dst}/import-rollup", token,
        {"source_conversation_id": src, "user_key": user_key, "turn": 0},
        tenant=user_key,
    )
    rows = (imported.get("imported") if isinstance(imported, dict) else None) or []
    paused = bool(rows) and all(r.get("status") == "paused" for r in rows)
    imported_id = rows[0].get("new_workstream_id") if rows else None
    out["imported_id"] = imported_id
    check(
        "import_paused",
        code == 200 and paused and bool(imported_id),
        str(imported)[:400],
    )

    _pace()
    code, second = _http(
        "POST", f"{base}/turn", token,
        {"conversation_id": dst, "message": DST_MSG, "turn": 1, "user_key": user_key},
        tenant=user_key,
    )
    check("dst_turn_ok", code == 200 and isinstance(second, dict), str(second)[:400])
    if isinstance(second, dict):
        l1 = str(second.get("l1_expose") or "")
        out["dst_transition"] = second.get("transition")
        out["dst_task_id"] = second.get("task_id")
        out["l1_excerpt"] = l1[:400]
        bound = (
            second.get("task_id") == imported_id
            and second.get("transition") in ("SWITCH", "RETURN", "CONTINUE")
            and second.get("interrupt") is not True
        )
        check("bound_imported_hop", bound, f"{second.get('transition')} {second.get('task_id')}")
        check(
            "l1_is_that_hop",
            "kayak" in l1.lower() and ("forest green" in l1.lower() or "14 feet" in l1.lower()),
            l1[:300],
        )

    code, forgot = _http(
        "POST", f"{base}/conversations/{src}/forget", token,
        {"user_key": user_key},
        tenant=user_key,
    )
    check(
        "forget_ok",
        code == 200 and isinstance(forgot, dict) and forgot.get("removed") is True,
        str(forgot)[:300],
    )

    code, listed = _http("GET", f"{base}/catalog?user_key={user_key}", token, tenant=user_key)
    ids = [
        row.get("conversation_id")
        for row in ((listed.get("conversations") if isinstance(listed, dict) else None) or [])
    ]
    check("forgot_src_absent", code == 200 and src not in ids, str(ids))
    check("other_chat_stays", dst in ids, str(ids))

    code, refused = _http(
        "GET", f"{base}/conversations/{src}/rollup?user_key={other_key}", token,
    )
    check("other_key_still_refused", code == 403, str(refused)[:200])

    _pace()
    code, again = _http(
        "POST", f"{base}/turn", token,
        {"conversation_id": src, "message": AGAIN_MSG, "turn": 2, "user_key": user_key},
        tenant=user_key,
    )
    check("forgotten_turn_ok", code == 200, str(again)[:300])
    code, listed2 = _http("GET", f"{base}/catalog?user_key={user_key}", token, tenant=user_key)
    ids2 = [
        row.get("conversation_id")
        for row in ((listed2.get("conversations") if isinstance(listed2, dict) else None) or [])
    ]
    check("turn_does_not_restore", code == 200 and src not in ids2, str(ids2))
    code, matched2 = _http(
        "GET",
        f"{base}/catalog/match?q={quote('cedar kayak lake house')}&user_key={user_key}&limit=3",
        token,
        tenant=user_key,
    )
    hits2 = (matched2.get("matches") if isinstance(matched2, dict) else None) or []
    check(
        "match_misses_forgotten",
        code == 200 and not any(h.get("conversation_id") == src for h in hits2),
        str(matched2)[:300],
    )

    out["ok"] = all(c["ok"] for c in checks)
    return out


def main() -> int:
    project = os.getenv("GCP_PROJECT", DEFAULT_PROJECT)
    region = os.getenv("GCP_REGION", DEFAULT_REGION)
    result = run(project, region)
    out_path = os.getenv("CF_POC_OUT", "eval/out/ft10_loop_smoke.json")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    failed = [c for c in result["checks"] if not c["ok"]]
    print(json.dumps({
        "ok": result["ok"],
        "failed": failed,
        "n": len(result["checks"]),
        "src_transition": result.get("src_transition"),
        "dst_transition": result.get("dst_transition"),
        "dst_task_id": result.get("dst_task_id"),
        "imported_id": result.get("imported_id"),
        "blurb": result.get("blurb"),
        "decisions": result.get("decisions"),
        "facts": result.get("facts"),
        "procedures": result.get("procedures"),
    }, indent=2))
    print(f"wrote={out_path}", flush=True)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
