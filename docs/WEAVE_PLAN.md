# Weave plan — connections a generic agent misses

**Status: W0–W4 are in. W5 stays off** because recall after W4 is 0.682, above the 0.6 line that would justify a confirm model. **W6 is not deployed.** Live service remains image ft11, revision `contextflow-durable-00020-m4z`. Product lock remains `docs/STABILITY_FREEZE.md`.

**Audience:** an executor model working one slice at a time. Read this whole file before touching code.
**Starting point:** `main` at `98ba047`, live revision `contextflow-durable-00020-m4z` (ft11 image, seeds off).

---

## 1. The thesis in one paragraph

A generic agent reads whatever is in its window and reasons once. ContextFlow already holds something it does not: **asserted, slotted, superseded memory per hop, per user, across chats.** Weaving means using that structure to surface three things a fresh read cannot see:

1. **What was already ruled out** on this problem, so the next step does not repeat a dead end.
2. **What collides** across hops or chats: same slot, different value, shared thing.
3. **What recurs**: the same problem shape in an earlier chat, with what was learned there.

Every weave output is **one line with two quoted pieces of evidence**, or nothing. Abstaining is the default. That is how it stays useful and quiet.

## 2. Laws (do not break)

- One hop in L1. Weave never adds another hop's content to generate. It may add **this hop's own** ruled-out lines (slice W1).
- Suggest only across hops and chats. Nothing auto-merges. Nothing writes to another hop.
- Every surfaced link quotes its evidence (memory item ids plus text). No evidence, no line.
- Deterministic candidate first. An LLM may only confirm or reject a candidate (slice W5), never invent one.
- The frozen gate stays as is: `app/router/gate.py`, TAU, DELTA, and HYST are untouched.
- No paid embeddings (`CF_EMBED_LOCAL=1`), no graph database, no new region, no billing APIs.
- Tenant law holds: weave reads only the caller's `user_key` catalog and conversations.
- Not now mutes weave lines for the session, like prior-chat lines.

## 3. Why this order (the debate, short)

| Slice | Value to the user | Maintenance cost | Verdict |
|---|---|---|---|
| W0 eval set | Without gold, "insight" is vibes | One jsonl + one runner | **First, always** |
| W1 ruled-out ledger | Stops repeating dead ends inside a hop. Highest problem-solving gain | One kind, one render line | **Build** |
| W2 cross-chat link finder | The core weave: non-obvious connection with evidence | One pure module + one GET | **Build** |
| W3 tension (slot collision) | Catches contradictions early | Rides on W2 | **Build, inside W2's module** |
| W4 recurrence plus lesson | "Last time you ruled out X" across chats | Rollup carries ruled-out lines | **Done** |
| W5 LLM confirm | Pushes inference beyond token overlap | Paced calls, abstain path | **Not started.** Precision 1.0 and recall 0.682, so the condition (recall under 0.6) is not met |
| Graph DB, entity resolution service, embeddings for links, auto "insights" panel, multi-hop L1 | Feels powerful, mostly noise | High | **Do not build** |

---

## 4. Slices

Each slice uses the same loop: **write tests → implement → run the slice tests plus the trust bar → commit → push to main with approval → stop.** Deploy only when the user asks.

### W0 — Weave eval set (no product code)

**Goal:** gold cases that define "good connection" before any detector exists.

**Files to create**
- `eval/weave/cases.jsonl`: 24 to 30 authored cases. One JSON object per line:
  ```json
  {"id": "w01", "kind": "ruled_out|link|tension|recurrence|none",
   "chats": [{"cid": "a", "turns": ["...", "..."]}, {"cid": "b", "turns": ["..."]}],
   "probe": {"cid": "b", "message": "..."},
   "gold": {"surface": true, "evidence_contains": ["403", "IAM"], "must_not_contain": ["navy"]}}
  ```
  Mix: 6 ruled_out, 6 link, 5 tension, 5 recurrence, and **at least 6 `none` cases** that share surface words but have no real connection (Lisbon trivia versus Lisbon hotel, two unrelated "Friday" lines). The `none` cases are what keep precision honest.
- `eval/weave/run.py`: replays chats through `ConversationStore(MockLLM())` with `MockMemoryExtractor` (see `tests/test_agent_tools.py` for the pattern), calls the detector under test, and prints `precision`, `recall`, `abstain_on_none`, and `evidence_ok` as JSON. Write to `eval/out/weave.json`.
- `tests/test_weave_eval_shape.py`: asserts every case parses, has gold, and includes at least 6 `none` cases.

**Acceptance:** runner exits 0 with a stub detector that always abstains: precision is undefined, `abstain_on_none` = 1.0.
**Commit:** `test: add weave gold cases before any detector`

### W1 — Ruled-out ledger inside a hop

**Goal:** when a hypothesis is falsified, the bound hop remembers it as ruled out and generate sees one line: `RULED OUT: expired access token (staging showed IAM 403)`.

**How**
1. `app/models/memory.py`: add `"hypothesis"` to `ITEM_KINDS`.
2. `app/memory/extractor.py`: deterministic parse before the LLM path, next to `try_parse_initial_color_decision`:
   - `Hypothesis: X` / `maybe it's X` / `I think it's X` → `kind=hypothesis`, `slot=hyp:<first 3 content tokens joined by _>`, `text=X`.
   - `Correction: ... not X` / `ruled out X` / `it isn't X` → a `correction` patch on the **same slot** with text `<new finding> (not <X>)`. The writer's slot supersede already turns the hypothesis into `superseded`. Do not change the writer.
3. `app/context/working_set.py`: add `ruled_out: list[str]` to the projection. Fill it from `store.historical(task.id)` where the item is `kind == "hypothesis"` and `status == "superseded"`, newest first, capped at 3. Text = hypothesis text plus ` — ` plus the superseding item's text.
4. `app/context/compiler.py`: add `ruled_out` to `ContextPackage` and `build(...)`. In both render branches, emit `RULED OUT: a; b` right after `DECISIONS`. Pass it from wherever `procedures=` is passed today (grep `procedures=` in `app/`).
5. `app/memory/rollup.py`: add `ruled_out: list[str]` to `WorkstreamRollup` (W4 needs it).

**Tests:** `tests/test_ruled_out.py`
- Hypothesis then correction on the same hop yields one superseded hypothesis and a `RULED OUT` line in the render.
- The ruled-out line of hop A never appears when hop B is bound.
- A hypothesis with no correction is **not** in `RULED OUT`.
- Retracting the correction (existing retract route) brings the hypothesis back to asserted and drops the line.

**Acceptance:** W0 ruled_out cases ≥ 5 of 6 surfaced, 0 leaks onto other hops.
**Commit:** `feat: remember what a hop already ruled out`

### W2 and W3 — Cross-chat link and tension finder

**Goal:** after a turn, find at most one link between the bound hop and **another hop or another chat of the same user**, with evidence.

**New module:** `app/memory/weave.py`, pure functions, no I/O:
```python
@dataclass
class WeaveLink:
    kind: str            # "shared_thing" | "tension" | "recurrence"
    here_id: str         # memory item id or workstream id in the bound hop
    there_cid: str       # conversation id (may equal current)
    there_wid: str
    here_text: str
    there_text: str
    score: float

def find_link(bound: WorkstreamRollup, others: list[tuple[str, WorkstreamRollup]],
              *, df: dict[str, int], n_docs: int) -> WeaveLink | None
```

**Rules (deterministic, in this order; first hit wins):**
1. **Tension:** same `slot` on both sides, both asserted, normalized values differ, **and** at least one distinctive shared token in the two hops' goals or entities. Example: hop A `slot=delivery_day: Friday` for a car trip, hop B `slot=delivery_day: Monday` with a shared `cabin`. Without the shared-token condition, every pair of `color` slots would fire. That is the noise to avoid.
2. **Shared thing:** at least 2 tokens with IDF ≥ log(n_docs/2) appear in both hops' entities, facts, or decisions. Tokens come from `re.findall(r"[a-z0-9]{3,}")` minus a stopword set. Compute IDF over the user's catalog rollups (`df` = how many workstreams contain the token). Common words never link.
3. **Recurrence:** handled in W4. Leave a hook.

Return `None` when nothing clears the bar. **None is the expected answer most of the time.**

**Wiring**
- `app/api/main.py`: `GET /conversations/{cid}/weave?user_key=` → `_read_tenant(...)`, build the bound hop's rollup from the live registry, plus other open hops in the same chat, plus `catalog.list(user_key=uk)` rollups excluding forgotten and the current cid. Return `{"link": null}` or the link as a dict. **Read only.**
- `app/api/static/index.html`: after `suggestPrior`, call `/weave` once per non-warm-up turn. If a link comes back, show **one** line in the existing prior bar: `Connects to · <there title>: "<there_text>" ↔ "<here_text>"` with buttons Not now (sets `priorMuted`) and Open (switches to that hop only if it is in this chat; otherwise does what Import paused does). Precedence: weave line replaces the prior-chat line for that turn. Never two lines.

**Tests:** `tests/test_weave_find.py` (pure: tension fires, shared-color-only does not fire, common tokens do not link, forgotten chats excluded), `tests/test_weave_api.py` (403 for another key, read-only proof: memory and catalog unchanged after the call), and the HTML contract asserts `/weave` and `Connects to`.

**Acceptance on W0:** link plus tension precision ≥ 0.8, `abstain_on_none` ≥ 0.9, evidence_ok = 1.0. If precision is under 0.8, **raise the bar, do not add features.**
**Commit:** `feat: surface one evidenced connection across hops`

### W4 — Recurrence with the lesson

**Goal:** a new hop whose problem shape matches an earlier chat surfaces: `Came up before · <title>: ruled out "<x>"; settled "<decision>"`.

**How**
1. `rollup.py` already carries `ruled_out` (W1). Make sure `catalog.touch_from_live` stores it. It does when `to_dict()` includes it; verify with a test.
2. `weave.py`: rule 3. Recurrence = bound hop's goal plus open-loop tokens versus an earlier chat's workstream goal plus loops, IDF-weighted overlap ≥ 0.5 **and** the earlier workstream has at least one `ruled_out` or decision. No lesson, no line.
3. `import_rollup.py`: when importing, copy `ruled_out` lines as `hypothesis` items already superseded? **No.** Keep it simple: import them as `fact` items with text prefix `ruled out earlier: `. The writer path stays unchanged.

**Tests:** `tests/test_weave_recurrence.py`: earlier chat with a ruled-out 401 line plus a new chat about 401 on refresh surfaces the lesson. An earlier chat with matching words but no lesson does not surface.
**Acceptance:** W0 recurrence ≥ 4 of 5 and no new false positives on `none`.
**Commit:** `feat: bring back what an earlier chat learned`

### W5 — LLM confirm (conditional)

**Only start if** W0 shows precision ≥ 0.8 and recall < 0.6 after W2 to W4.

**How:** in `weave.py`, add `confirm(link, llm) -> WeaveLink | None`. Prompt with exactly the two quoted evidence lines plus both hop titles. Ask for JSON `{"connected": bool, "why": "<≤ 20 words>"}`. On parse failure, timeout, or `connected=false`, return `None`. Loosen the W2 thresholds by one notch **only** behind `CF_WEAVE_CONFIRM=1`, so the LLM filters a wider candidate set. Pace with the existing `CF_VERTEX_MIN_INTERVAL_S`. Mock path: `MockLLM` scripted responses.

**Acceptance:** with confirm on (Vertex, paced, one run), recall rises by at least 0.15 and precision stays ≥ 0.8. Otherwise leave it off and record the numbers in this file.

### W6 — Live proof (when the user asks to deploy)

- `eval/cloud_poc/weave_smoke.py`, modeled on `eval/cloud_poc/ft10_loop_smoke.py`: fresh `user_key`, chat A with a hypothesis then a correction, chat B with the same problem. Check: B's `/weave` returns recurrence with the ruled-out text; another key gets 403; Forget A, then `/weave` on B returns null.
- Bump `deploy/cloudrun-durable.yaml` image tag, `gcloud builds submit`, `gcloud run services replace`. Each needs the user's approval card.

---

## 5. Executor protocol

**Environment (PowerShell, from the repo root `contextflow/contextflow`):**
```powershell
. .\scripts\env_mock_local.ps1
python -m pytest tests/<slice tests> -q --tb=short
python -m pytest -m "trust or integration or h2 or organic" -q   # trust bar, must stay green
python -m eval.weave.run                                          # after W0
```

**Rules**
- Read the files you change before editing. Match their style and comment density.
- Do not edit: `app/router/gate.py`, gate thresholds in `app/config.py`, or anything under `C:\Users\emxxgag\.cursor\plans\`.
- Do not run `git config`. Commit with a PowerShell here-string `@" ... "@`. Do not amend.
- Pushing to `main` and any `gcloud` build or deploy needs the user's approval. Ask, then stop.
- Never print identity tokens. Cloud scripts get them through `eval/cloud_poc/gcp_cli.py`.
- One slice per session. If a slice's acceptance fails, write the numbers under §6 and stop. Do not stack the next slice on a failing one.

## 6. Results log (executor appends here)

| Slice | Date | Commit | Numbers | Note |
|---|---|---|---|---|
| W0 | 2026-12-12 | 9c1ba8e | n=28, precision undefined, recall 0, abstain_on_none 1.0, evidence_ok 1.0 | Stub detector abstains. 6 ruled_out, 6 link, 5 tension, 5 recurrence, 6 none. |
| W1 | 2026-12-12 | ac3a3e4 | gold ruled_out surfaced >= 5/6; leak test 0 | Hypothesis plus same-slot correction. Retract restores the guess. |
| W2–W3 | 2026-12-12 | 4400507 | precision 1.0, recall 0.591, abstain_on_none 1.0, evidence_ok 1.0, surfaced 13/22 | Link and tension. Recurrence still quiet, so recall stays under the later bar. |
| W4 | 2026-12-12 | this commit | precision 1.0, recall 0.682, abstain_on_none 1.0, evidence_ok 1.0, surfaced 15/22. Recurrence 4/5. | Lesson line when half the new hop's words, or one word of 6+ letters, also names an earlier hop that has a ruled-out line or a decision. w20 stays quiet: the new hop says Lisbon and the lesson says Alfama, and "hotel" alone is too short. W5 not started. |
