"""A new conversation starts empty. The four demo cards are opt-in."""

from app.llm.mock import MockLLM
from app.memory.sessions import ConversationStore


def _store(monkeypatch, **env: str) -> ConversationStore:
    monkeypatch.setenv("CF_MEMORY_BACKEND", "memory")
    for name in ("CF_SEED_E2E", "CF_SEED_TEN", "CF_SEED_ABCD", "CF_SMOKE_FIXTURE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return ConversationStore(MockLLM())


def test_new_conversation_starts_empty(monkeypatch):
    store = _store(monkeypatch)
    assert store.engine("fresh-chat").reg.open_tasks() == []


def test_e2e_seed_is_four_demo_cards(monkeypatch):
    store = _store(monkeypatch, CF_SEED_E2E="1")
    titles = {t.title for t in store.engine("seeded-chat").reg.open_tasks()}
    assert titles == {
        "authentication",
        "corporate outfit",
        "Lisbon trip",
        "deployment",
    }
