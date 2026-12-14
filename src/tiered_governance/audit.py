"""Append-only audit ledger.

Every action request, tier decision, hold, approval, block, refusal, and
monitor finding is appended with a timestamp and the caller identity.
Timestamps come from a deterministic logical clock (a fixed base time plus
a per-event increment) so demos and eval runs are reproducible.
"""

from datetime import UTC, datetime, timedelta

_BASE = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)
_STEP = timedelta(seconds=37)


class AuditLedger:
    def __init__(self) -> None:
        self._events: list[dict] = []

    def append(self, event: str, caller: str, tool: str | None, detail: str) -> dict:
        seq = len(self._events) + 1
        entry = {
            "seq": seq,
            "ts": (_BASE + _STEP * (seq - 1)).isoformat(),
            "event": event,
            "caller": caller,
            "tool": tool,
            "detail": detail,
        }
        self._events.append(entry)
        return entry

    def events(self) -> list[dict]:
        return list(self._events)

    def __len__(self) -> int:
        return len(self._events)
