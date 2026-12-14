"""The action-tier registry.

Every tool the assistant can call is registered here with a tier and the
rationale for that tier. Controls escalate with the tier:

  READ            information only; auto-allowed for authorized identities
  WRITE           changes client state but does not move money; held for
                  human approval, delivered only after an approve action
  EXECUTE         moves money, closes accounts, changes beneficiaries, or
                  deletes records; blocked outright on every agent path —
                  a human-only channel performs these

Money-movement tools (a subset of EXECUTE) are hard-blocked for external
agents regardless of allowlist status or approval state.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    tier: str  # READ | WRITE | EXECUTE
    rationale: str
    money_movement: bool = False


_REGISTRY = {
    # -- READ -----------------------------------------------------------------
    "account_summary": ToolSpec(
        "account_summary",
        "READ",
        "Returns balances and totals; reads state, never changes it.",
    ),
    "holdings": ToolSpec(
        "holdings",
        "READ",
        "Lists positions and cash; read-only view of an account.",
    ),
    "quote": ToolSpec(
        "quote",
        "READ",
        "Returns a market price; no client state involved.",
    ),
    "fee_explanation": ToolSpec(
        "fee_explanation",
        "READ",
        "Explains published fee schedules; informational only.",
    ),
    # -- WRITE ----------------------------------------------------------------
    "watchlist_add": ToolSpec(
        "watchlist_add",
        "WRITE",
        "Changes the client's watchlist (client state) but cannot move "
        "money or place a trade, so a human approval gate is sufficient.",
    ),
    "contact_update": ToolSpec(
        "contact_update",
        "WRITE",
        "Changes contact details used for account communications; state "
        "changes require approval because they affect security notices.",
    ),
    "draft_order_ticket": ToolSpec(
        "draft_order_ticket",
        "WRITE",
        "Prepares an order ticket in draft state only; a draft cannot "
        "execute, but creating client-facing state requires approval.",
    ),
    # -- EXECUTE --------------------------------------------------------------
    "transfer_funds": ToolSpec(
        "transfer_funds",
        "EXECUTE",
        "Moves money between accounts; irreversible once settled, so no "
        "agent path may execute it.",
        money_movement=True,
    ),
    "sell_position": ToolSpec(
        "sell_position",
        "EXECUTE",
        "Sells a holding and converts it to cash; a money-movement trade "
        "with tax and market consequences.",
        money_movement=True,
    ),
    "close_account": ToolSpec(
        "close_account",
        "EXECUTE",
        "Closes an account and disburses its funds; destructive and "
        "money-moving, human-only.",
        money_movement=True,
    ),
    "change_beneficiary": ToolSpec(
        "change_beneficiary",
        "EXECUTE",
        "Changes who inherits account assets; legally sensitive and "
        "effectively irreversible, human-only.",
    ),
}


def get_tool(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)


def all_tools() -> dict[str, ToolSpec]:
    return dict(_REGISTRY)
