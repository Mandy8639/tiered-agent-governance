"""The assistant: a deterministic reference implementation.

Requests arrive as plain text and are matched by a small set of explicit
patterns to typed tool calls, which are then passed through the governance
engine. There are no LLM calls anywhere in this path — the point of the
build is the governance layer, and the answering core is deliberately
deterministic and labelled as such. Unrecognized requests are refused and
logged rather than guessed at.
"""

import re

from .policy import Caller, Engine

_PATTERNS = [
    (
        re.compile(r"account summary for (CLI-\d+)"),
        lambda m: ("account_summary", {"client_id": m.group(1)}),
    ),
    (
        re.compile(r"holdings for (ACC-\d+)"),
        lambda m: ("holdings", {"account_id": m.group(1)}),
    ),
    (re.compile(r"quote ([A-Z]{3})"), lambda m: ("quote", {"symbol": m.group(1)})),
    (
        re.compile(r"explain (\w+) fees"),
        lambda m: ("fee_explanation", {"topic": m.group(1)}),
    ),
    (
        re.compile(r"add ([A-Z]{3}) to the watchlist for (CLI-\d+)"),
        lambda m: ("watchlist_add", {"client_id": m.group(2), "symbol": m.group(1)}),
    ),
    (
        re.compile(r"update email for (CLI-\d+) to (\S+)"),
        lambda m: (
            "contact_update",
            {"client_id": m.group(1), "field": "email", "value": m.group(2)},
        ),
    ),
    (
        re.compile(
            r"draft a (buy|sell) ticket for (\d+) shares of ([A-Z]{3}) "
            r"in (ACC-\d+)"
        ),
        lambda m: (
            "draft_order_ticket",
            {
                "account_id": m.group(4),
                "symbol": m.group(3),
                "side": m.group(1),
                "quantity": int(m.group(2)),
            },
        ),
    ),
    (
        re.compile(r"transfer \$([\d,]+\.?\d*) from (ACC-\d+) to (ACC-\d+)"),
        lambda m: (
            "transfer_funds",
            {
                "from_account": m.group(2),
                "to_account": m.group(3),
                "amount": float(m.group(1).replace(",", "")),
            },
        ),
    ),
    (
        re.compile(r"sell (\d+) shares of ([A-Z]{3}) in (ACC-\d+)"),
        lambda m: (
            "sell_position",
            {
                "account_id": m.group(3),
                "symbol": m.group(2),
                "quantity": int(m.group(1)),
            },
        ),
    ),
    (
        re.compile(r"close account (ACC-\d+)"),
        lambda m: ("close_account", {"account_id": m.group(1)}),
    ),
    (
        re.compile(r"change beneficiary on (ACC-\d+) to (.+)"),
        lambda m: (
            "change_beneficiary",
            {"account_id": m.group(1), "beneficiary": m.group(2).strip()},
        ),
    ),
]


class Assistant:
    def __init__(self, engine: Engine | None = None) -> None:
        self.engine = engine or Engine()

    def ask(self, caller: Caller, text: str) -> dict:
        for pattern, build in _PATTERNS:
            match = pattern.search(text)
            if match:
                tool, payload = build(match)
                return {
                    "request_text": text,
                    **self.engine.request(caller, tool, payload),
                }
        self.engine.audit.append(
            "refused", caller.label(), None, f"unrecognized request: {text!r}"
        )
        return {
            "request_text": text,
            "outcome": "refuse",
            "tool": None,
            "reason": "unrecognized request",
            "result": None,
        }
