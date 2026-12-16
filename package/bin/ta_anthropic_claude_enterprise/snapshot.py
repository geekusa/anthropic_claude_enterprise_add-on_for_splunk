"""Change detection for snapshot-style inputs (directory, org configuration).

Snapshot inputs re-read the whole resource every run. Re-indexing unchanged
records is noise, so each record's hash is kept in the input checkpoint and a
record is only emitted when it is new, changed, or the periodic full refresh
is due (so "latest by id" searches never go stale).
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

REFRESH_SECONDS = 24 * 3600


def record_key(sourcetype: str, payload: dict[str, Any]) -> str:
    """Stable identity for a record within its sourcetype."""
    if payload.get("workspace_id") and payload.get("user_id"):
        ident = f"{payload['workspace_id']}:{payload['user_id']}"
    else:
        ident = next(
            (str(payload[k]) for k in ("id", "uuid", "organization_id") if payload.get(k)),
            None,
        )
    if ident is None:
        ident = record_hash(payload)
    return f"{sourcetype}|{ident}"


def record_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


class ChangeFilter:
    """Decide which records to emit, and produce the state to checkpoint."""

    def __init__(
        self,
        state: dict[str, Any] | None,
        now: float | None = None,
        refresh_seconds: int = REFRESH_SECONDS,
    ):
        state = state or {}
        self._now = time.time() if now is None else now
        previous = state.get("hashes") if isinstance(state.get("hashes"), dict) else {}
        last_full = state.get("last_full_emit_epoch") or 0
        self._full = (self._now - last_full) >= refresh_seconds
        self._previous = previous
        self._seen: dict[str, str] = {}
        self._last_full = self._now if self._full else last_full

    @property
    def full_refresh(self) -> bool:
        return self._full

    def should_emit(self, sourcetype: str, payload: dict[str, Any]) -> bool:
        key = record_key(sourcetype, payload)
        digest = record_hash(payload)
        self._seen[key] = digest
        return self._full or self._previous.get(key) != digest

    def state(self, carry_sourcetypes: tuple[str, ...] = ()) -> dict[str, Any]:
        """New state to checkpoint.

        Records not seen this run (deleted upstream) are dropped, except for
        ``carry_sourcetypes``: resources whose collection failed this run keep
        their previous hashes so a transient error doesn't cause a re-emit.
        """
        hashes = dict(self._seen)
        for key, digest in self._previous.items():
            if key.split("|", 1)[0] in carry_sourcetypes:
                hashes.setdefault(key, digest)
        return {"hashes": hashes, "last_full_emit_epoch": self._last_full}
