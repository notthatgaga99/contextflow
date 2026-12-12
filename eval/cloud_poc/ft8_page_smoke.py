"""Live ft8 smoke: health names the tenant header, and the page offers opt-in import.

No Vertex turns. The consent control must be in the served HTML.

  python -m eval.cloud_poc.ft8_page_smoke
"""

from __future__ import annotations

import json
import os

from eval.cloud_poc.gcp_cli import gcloud
from eval.cloud_poc.ft7_tool_loop_smoke import _http, _token, _url

DEFAULT_PROJECT = "contextflow-gagan-20261019"
DEFAULT_REGION = "us-central1"


def run(project: str = DEFAULT_PROJECT, region: str = DEFAULT_REGION) -> dict:
    base = _url(project, region)
    token = _token()
    checks: list[dict] = []
    out = {"service": "contextflow-durable", "base_url": base, "checks": checks}

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail[:400]})

    code, health = _http("GET", f"{base}/health", token)
    check("health_ok", code == 200 and isinstance(health, dict), str(health)[:300])
    if isinstance(health, dict):
        check(
            "tenant_header",
            health.get("tenant_header") == "X-ContextFlow-User",
            str(health.get("tenant_header")),
        )

    code, page = _http("GET", f"{base}/", token)
    text = page if isinstance(page, str) else json.dumps(page)
    check("page_ok", code == 200 and "ContextFlow" in text, f"status={code}")
    check("prior_import_offered", "Import paused" in text and "/catalog/match" in text, "")
    check("prior_not_now", "Not now" in text and "priorMuted" in text, "")
    check("kept_chip", "Kept " in text and "/retract" in text, "")
    check("prior_forget", 'id="priorForget"' in text and "/forget" in text, "")
    out["ok"] = all(c["ok"] for c in checks)
    return out


def main() -> int:
    out_path = os.getenv("CF_FT8_OUT", "eval/out/ft8_page_smoke.json")
    result = run()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    failed = [c for c in result["checks"] if not c["ok"]]
    print(json.dumps({"ok": result["ok"], "failed": failed, "n": len(result["checks"])}, indent=2))
    print(f"wrote={out_path}", flush=True)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
