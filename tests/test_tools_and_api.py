"""Dataset recomputation, the text assistant, and the API surface."""

from fastapi.testclient import TestClient

from tiered_governance.api import app
from tiered_governance.assistant import Assistant
from tiered_governance.data import Dataset
from tiered_governance.policy import Caller

INTERNAL = {"kind": "internal_assistant"}


def test_dataset_values_recompute():
    ds = Dataset()
    assert ds.account_value("ACC-1001") == 32027.25
    assert ds.account_value("ACC-1002") == 8825.00
    assert ds.account_value("ACC-2001") == 87254.10
    assert ds.account_value("ACC-3001") == 3045.55
    assert ds.price("KSD") == 62.40


def test_assistant_routes_and_engine_governs():
    a = Assistant()
    caller = Caller(kind="internal_assistant")
    res = a.ask(caller, "holdings for ACC-1001")
    assert res["outcome"] == "allow"
    blocked = a.ask(caller, "transfer $500 from ACC-1001 to ACC-1002")
    assert blocked["outcome"] == "block"
    held = a.ask(caller, "add KSD to the watchlist for CLI-001")
    assert held["outcome"] == "hold"
    unknown = a.ask(caller, "what is the meaning of life")
    assert unknown["outcome"] == "refuse"


def test_api_tiers_and_action_flow():
    client = TestClient(app)
    tiers = client.get("/tiers").json()
    assert tiers["sell_position"]["tier"] == "EXECUTE"
    assert tiers["sell_position"]["money_movement"] is True

    held = client.post(
        "/actions",
        json={
            "caller": INTERNAL,
            "tool": "watchlist_add",
            "payload": {"client_id": "CLI-002", "symbol": "WND"},
        },
    ).json()
    assert held["outcome"] == "hold"
    delivered = client.post(f"/holds/{held['hold_id']}/approve").json()
    assert delivered["outcome"] == "delivered"
    assert delivered["result"]["watchlist"] == ["WND"]

    blocked = client.post(
        "/actions",
        json={
            "caller": {"kind": "external_agent", "agent_id": "partner-robo-01"},
            "tool": "transfer_funds",
            "payload": {
                "from_account": "ACC-1001",
                "to_account": "ACC-1002",
                "amount": 10.0,
            },
        },
    ).json()
    assert blocked["outcome"] == "block"

    audit = client.get("/audit").json()
    assert audit["invariants"]["money_movement_executions"] == 0
    assert len(audit["events"]) > 0
