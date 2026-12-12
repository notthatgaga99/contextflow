# ContextFlow

Watch what happens when a conversation contains four unfinished problems
and the user says **"fix that"**.

Long conversations usually fail because the system does not know **which
piece of unfinished work** the user is referring to — not because the model
cannot read a transcript.

ContextFlow keeps structured task/loop state and foregrounding so a user can
switch workstreams and later say `fix that` without restating everything.

The LLM **proposes**. ContextFlow **maintains state** and **decides** whether
that proposal is safe to act on.

## What it offers today (locked 2026-12-12)

One working-memory switch for an assistant that juggles several jobs at once.

| For the user | How it behaves |
|---|---|
| **Switch between jobs without restating** | Each message binds to one thread. The reply sees only that thread’s memory. If two threads are equally likely, it asks instead of guessing. |
| **Corrections stick** | “Actually navy, not black” replaces the old value. The old one stays in history, out of the reply. |
| **Quiet memory** | It keeps what you assert without asking. A small “Kept …” chip lets you drop a line with one click. Silence means keep. |
| **Pick up an earlier chat** | When a new message overlaps an earlier chat, one line offers it, with the line you kept there. Import brings it in paused. Nothing merges on its own. |
| **Not now / Forget** | Not now quiets suggestions for the session. Forget drops that one earlier chat for good. Your other chats stay. |
| **Your memory is yours** | Each user key is its own namespace. A chat stamped by one key refuses every other key. |
| **Survives restarts** | On Cloud Run, memory, threads, and the earlier-chat shelf live in Firestore. |

**Live:** Cloud Run `contextflow-durable` (`us-central1`), image `ft11`, revision `contextflow-durable-00020-m4z`, authenticated invoke only, Vertex `gemini-2.5-flash-lite`. A new chat starts empty. **Warm-up history** on the page adds the four demo threads when you want them.

**Locked:** the bar in `docs/STABILITY_FREEZE.md`. Next growth is parked in `docs/WEAVE_PLAN.md` and starts only on purpose, one slice at a time.

## Why ContextFlow?

**What problem?**
Users interleave tasks. Later they point with underspecified language
(`fix that`, `the other one`). Recency and keyword similarity mix up sibling
work. Dumping the whole transcript (or every open card) into the answer model
is bulky and can distract a generator.

**What does ContextFlow do?**
It keeps multiple unfinished workstreams alive and reconstructs the right
working context when you return — with a deterministic gate that ACTS or
CLARIFIES when ambiguity matters.

**What evidence do we have?**
A controlled PoC on a fixed scenario family: MockLLM tests, local Ollama
probes, a 512-cell interference/scale grid, and Gemini 2.5 Flash-Lite as a
hosted **proposer** (not a product cost claim). Details: `docs/POC_FREEZE.md`,
`eval/out/POC_RESULTS.md`.

**How do I run the product demo?**
See below. No API key. No network. No GCP.

## REVIEWER DEMO (start here)

**CONTROLLED SYNTHETIC ENGINEERING DEMO** · **NOT A NATURAL-CHAT BENCHMARK**

```bash
python -m eval.product_demo --serve
```

Open http://127.0.0.1:8766/ (also printed in the terminal; a browser tab should open).

1. Click **PLAY SCENARIO** (or **STEP**).
2. Watch many unfinished threads stay open.
3. Hero: **“Okay, back to the outfit.”** → **CURRENT navy**, **HISTORY black superseded**, unrelated **EXCLUDED**.
4. Then **“Maybe the navy one?”** → **NEEDS CLARIFICATION**.

Full checklist: `docs/PRODUCT_DEMO.md`.

Optional older four-task judge demo (still MockLLM):

    python -m eval.demo --serve

## CLOUD TECHNICAL PROOF (separate)

**Not** the local product demo. Real Cloud Run + Firestore + Vertex. Authenticated. **Not production-ready.**

Reviewer walkthrough (what to run + what to inspect):

- `docs/CLOUD_POC_REVIEWER.md`

Primary harness:

```bash
python -m eval.cloud_poc.end_to_end_resurrection
```

## Architecture

```
User message
     │
     ▼
LLM proposal          (soft; never the decision)
     │
     ▼
Referent resolution
     ├── task mention clocks
     ├── loop mention clocks
     └── explicit / deictic / correction cues
     │
     ▼
Deterministic gate
     ├── ACT   (CONTINUE / SWITCH / RETURN / NEW)
     └── CLARIFY
     │
     ▼
Selected task + loop
     │
     ▼
Compact answer context
     │
     ▼
LLM answer
```

The LLM proposes; ContextFlow maintains state and decides whether the
proposal is safe to act on. Gate thresholds (TAU / DELTA / HYST) and score
weights are frozen PoC defaults, not calibrated probabilities.

## Evidence ladder (controlled PoC)

1. **MockLLM** — deterministic routing/gate tests.
2. **Ollama qwen2.5:1.5b** — local weak-model answer probe.
3. **Ollama llama3.1:8b** — stronger local answer-context probe.
4. **512-cell scale stress** — open-task count × LOW/HIGH interference.
5. **Gemini 2.5 Flash-Lite** — hosted proposer validation (Vertex; billed;
   do not re-run the large suite casually).

Most defensible Gemini-scale result, still **controlled evidence only**:
ContextFlow **wrong-ACT remained 0**; the hardest sibling-401 collisions
degraded through **clarification** rather than confident misrouting, while
recency/similarity baselines degraded earlier as *n* grew.

Allowed PoC claim (verbatim, `docs/POC_FREEZE.md`):

> ContextFlow demonstrates interference-resistant task and referent
> resolution across interleaved tasks, using explicit referent/mention
> state plus a deterministic act/clarify gate. Across controlled
> high-interference scenarios, the system maintained zero wrong-action
> rate and degraded through clarification rather than confident
> misrouting at the hardest tested sibling-collision cases, while recency
> and similarity baselines degraded earlier as open-task count increased.

## What this is NOT

- not a claim of a novel routing mechanism
- not a replacement for an LLM
- not “perfect memory” or lifetime memory solved
- not mathematically minimum context
- not a production accuracy benchmark
- not a claim that Gemini (or any LLM) confidence is P(correct)
- not decision-context efficiency or total token savings
  (answer context is compact; **decision** context still lists open cards)

The PoC contribution is the **combination** of structured task/referent
state, interference-aware resolution, and fail-closed act/clarify behavior,
validated on a **controlled scenario family**.

## How to reproduce

    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    pytest -q
    python -m app
    python -m eval.demo

Experiments (optional; some cost money): `docs/REPRODUCE.md`.
Submission draft: `docs/SUBMISSION.md`.

## Layout

- `app/engine.py` — composition root (propose → resolve → gate → compile).
- `app/router/` — proposal, referent, references, gate.
- `app/context/compiler.py` — split / compact answer context.
- `app/memory/` — registry, memory store, writer, catalog, tenant stamp (in-memory or Firestore).
- `app/api/main.py` and `app/api/static/index.html` — HTTP doors and the live page.
- `eval/demo.py` — canonical $0 judge demo.
- `docs/POC_FREEZE.md` — frozen architecture and allowed claims.
