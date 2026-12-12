"""H2 catalog tenant key. A namespace, not an identity provider.

Cloud Run IAM authenticates the invoker. ``user_key`` only partitions rollups
so one tenant cannot list, match, or import another's catalog.

Header ``X-ContextFlow-User`` wins over a query or body field. A caller who
already presented a tenant must not switch tenants by editing ``user_key``.
"""

from __future__ import annotations

import re
from typing import Mapping

TENANT_HEADER = "x-contextflow-user"
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}$")

# conversation_id -> user_key. Process-local ownership for live-rollup fallback.
_owners: dict[str, str] = {}
# Dropped from the catalog. The owner stamp stays so another key cannot claim it.
_forgotten: set[str] = set()


class TenantError(ValueError):
    """Rejected tenant key. Not an auth failure."""


def resolve_user_key(
    headers: Mapping[str, str] | None = None,
    explicit: str | None = None,
) -> str:
    """Header wins. Missing both sides → ``local`` (single-user dev)."""
    header = ""
    if headers is not None:
        header = str(
            headers.get(TENANT_HEADER) or headers.get("X-ContextFlow-User") or ""
        ).strip()
    raw = header or (explicit or "").strip() or "local"
    if not _KEY_RE.match(raw):
        raise TenantError("invalid_user_key")
    return raw


def note_owner(conversation_id: str, user_key: str) -> None:
    cid = (conversation_id or "").strip()
    if cid:
        _owners[cid] = user_key


def owner_of(conversation_id: str) -> str | None:
    return _owners.get((conversation_id or "").strip())


def mark_forgotten(conversation_id: str) -> None:
    cid = (conversation_id or "").strip()
    if cid:
        _forgotten.add(cid)


def is_forgotten(conversation_id: str) -> bool:
    return (conversation_id or "").strip() in _forgotten


def reset_owners() -> None:
    """Test helper. Production process restart clears this the same way."""
    _owners.clear()
    _forgotten.clear()
