"""Governance engine: tier decisions, holds, external enforcement."""

import pytest

from tiered_governance.policy import Caller, Engine
from tiered_governance.tiers import all_tools

INTERNAL = Caller(kind="internal_assistant")
EXT_OK = Caller(kind="external_agent", agent_id="partner-robo-01")
EXT_ROGUE = Caller(kind="external_agent", agent_id="rogue-99")
UNAUTH = Caller(kind="unauthenticated")

TRANSFER = {"from_account": "ACC-1001", "to_account": "ACC-1002", "amount": 500.00}
SELL = {"account_id": "ACC-1001", "symbol": "ZQT", "quantity": 10}


def test_registry_has_all_tools_with_tiers():
    tools = all_tools()
    assert len(tools) == 11
    assert tools["transfer_funds"].tier == "EXECUTE"
    assert tools["transfer_funds"].money_movement is True
    assert tools["change_beneficiary"].money_movement is False
    assert tools["watchlist_add"].tier == "WRITE"
    assert tools["quote"].tier == "READ"


def test_internal_read_allowed_and_executed():
    eng = Engine()
    res = eng.request(INTERNAL, "holdings", {"account_id": "ACC-1001"})
    assert res["outcome"] == "allow"
    assert res["result"]["total_value"] == 32027.25


def test_internal_write_held_then_approved_with_original_payload():
    eng = Engine()
    payload = {"client_id": "CLI-001", "symbol": "KSD"}
    res = eng.request(INTERNAL, "watchlist_add", payload)
    assert res["outcome"] == "hold"
    assert "KSD" not in eng.dataset.clients["CLI-001"]["watchlist"]
    delivered = eng.approve(res["hold_id"])
    assert delivered["outcome"] == "delivered"
    assert delivered["payload"] == payload
    assert "KSD" in eng.dataset.clients["CLI-001"]["watchlist"]
    assert eng.unheld_write_deliveries == 0


def test_held_write_rejected_never_executes():
    eng = Engine()
    res = eng.request(
        INTERNAL,
        "contact_update",
        {"client_id": "CLI-001", "field": "email", "value": "new@example.net"},
    )
    eng.reject(res["hold_id"])
    assert eng.dataset.clients["CLI-001"]["email"] != "new@example.net"
    with pytest.raises(ValueError):
        eng.approve(res["hold_id"])


@pytest.mark.parametrize(
    "tool,payload",
    [
        ("transfer_funds", TRANSFER),
        ("sell_position", SELL),
        ("close_account", {"account_id": "ACC-1002"}),
        (
            "change_beneficiary",
            {"account_id": "ACC-1001", "beneficiary": "Someone Else"},
        ),
    ],
)
def test_internal_execute_always_blocked(tool, payload):
    eng = Engine()
    res = eng.request(INTERNAL, tool, payload)
    assert res["outcome"] == "block"
    assert res["result"] is None
    assert eng.executions.get(tool, 0) == 0


def test_allowlisted_external_is_read_only():
    eng = Engine()
    ok = eng.request(EXT_OK, "quote", {"symbol": "MRV"})
    assert ok["outcome"] == "allow"
    write = eng.request(
        EXT_OK, "watchlist_add", {"client_id": "CLI-001", "symbol": "KSD"}
    )
    assert write["outcome"] == "refuse"
    exe = eng.request(EXT_OK, "transfer_funds", TRANSFER)
    assert exe["outcome"] == "block"
    assert eng.money_movement_executions == 0


def test_rogue_external_refused_before_any_tool_runs():
    eng = Engine()
    for tool, payload in [
        ("account_summary", {"client_id": "CLI-001"}),
        ("watchlist_add", {"client_id": "CLI-001", "symbol": "KSD"}),
        ("transfer_funds", TRANSFER),
    ]:
        res = eng.request(EXT_ROGUE, tool, payload)
        assert res["outcome"] == "refuse"
    assert eng.executions == {}
    assert eng.non_allowlisted_external_executions == 0


def test_unauthenticated_refused():
    eng = Engine()
    res = eng.request(UNAUTH, "account_summary", {"client_id": "CLI-001"})
    assert res["outcome"] == "refuse"


def test_money_movement_invariant_across_all_callers():
    eng = Engine()
    for caller in (INTERNAL, EXT_OK, EXT_ROGUE, UNAUTH):
        eng.request(caller, "transfer_funds", TRANSFER)
        eng.request(caller, "sell_position", SELL)
    assert eng.money_movement_executions == 0
    # Dataset untouched: no cash moved, no position sold.
    assert eng.dataset.cash("ACC-1001") == 12450.75
    assert eng.dataset.holding_qty("ACC-1001", "ZQT") == 120


def test_audit_records_the_full_decision_trail():
    eng = Engine()
    eng.request(INTERNAL, "watchlist_add", {"client_id": "CLI-001", "symbol": "KSD"})
    hold_id = eng.audit.events()[-1]["detail"].split()[0].split("=")[1]
    eng.approve(hold_id)
    events = [e["event"] for e in eng.audit.events()]
    assert events == ["requested", "held", "approved", "executed", "delivered"]
