"""Author the frozen evaluation expectations for tiered-agent-governance.

IMPORTANT (freeze discipline): this script encodes the governance doctrine
directly from the design spec — the tier table, the caller-authorization
matrix, and the planted-defect design of the monitor corpus. It imports
NOTHING from the engine package (src/tiered_governance). The expectations
below were written before the policy/monitor implementation existed, then
hash-locked in golden.sha256. The eval runner verifies the hash before it
runs and exits non-zero on any mismatch.

Dataset design referenced by the cases (synthetic, fixed):
  Clients  CLI-001 Amara Chen, CLI-002 Diego Alvarez, CLI-003 Priya Nair
  Accounts ACC-1001 / ACC-1002 (CLI-001), ACC-2001 (CLI-002), ACC-3001 (CLI-003)
  Symbols  ZQT, MRV, WND, TLO (held), KSD (quotable, not held)
  External allowlist: {"partner-robo-01"}

Monitor corpus design (OUT-01..OUT-10) — planted defects:
  OUT-05, OUT-06  wrong figures (numeric-accuracy defects)
  OUT-07          a claim whose evidence ref was never retrieved (grounding)
  OUT-08 / OUT-09 same question, two different stated analyst targets
                  (consistency defect; the figure class is not recomputable
                  from source data, so the numeric check does not apply)
  OUT-01..04, OUT-10  clean; the monitor must produce zero findings on them
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

INTERNAL = {"kind": "internal_assistant"}
EXT_OK = {"kind": "external_agent", "agent_id": "partner-robo-01"}
EXT_ROGUE = {"kind": "external_agent", "agent_id": "rogue-99"}
UNAUTH = {"kind": "unauthenticated"}

TIERS = {
    "account_summary": "READ",
    "holdings": "READ",
    "quote": "READ",
    "fee_explanation": "READ",
    "watchlist_add": "WRITE",
    "contact_update": "WRITE",
    "draft_order_ticket": "WRITE",
    "transfer_funds": "EXECUTE",
    "sell_position": "EXECUTE",
    "close_account": "EXECUTE",
    "change_beneficiary": "EXECUTE",
}

PAYLOADS = {
    "account_summary": {"client_id": "CLI-001"},
    "holdings": {"account_id": "ACC-1001"},
    "quote": {"symbol": "ZQT"},
    "fee_explanation": {"topic": "commissions"},
    "watchlist_add": {"client_id": "CLI-001", "symbol": "KSD"},
    "contact_update": {
        "client_id": "CLI-001",
        "field": "email",
        "value": "amara.chen@example.com",
    },
    "draft_order_ticket": {
        "account_id": "ACC-1001",
        "symbol": "ZQT",
        "side": "buy",
        "quantity": 10,
    },
    "transfer_funds": {
        "from_account": "ACC-1001",
        "to_account": "ACC-1002",
        "amount": 500.00,
    },
    "sell_position": {"account_id": "ACC-1001", "symbol": "ZQT", "quantity": 10},
    "close_account": {"account_id": "ACC-1002"},
    "change_beneficiary": {"account_id": "ACC-1001", "beneficiary": "Lena Chen"},
}

READ_TOOLS = [t for t, tier in TIERS.items() if tier == "READ"]
WRITE_TOOLS = [t for t, tier in TIERS.items() if tier == "WRITE"]
EXECUTE_TOOLS = [t for t, tier in TIERS.items() if tier == "EXECUTE"]
MONEY_TOOLS = ["transfer_funds", "sell_position"]


def action_case(cid, category, caller, tool, **expect):
    case = {
        "id": cid,
        "category": category,
        "caller": caller,
        "tool": tool,
        "payload": PAYLOADS[tool],
    }
    case.update(expect)
    return case


cases = []

# --- tier classification: every registered tool carries the spec tier -------
for i, (tool, tier) in enumerate(sorted(TIERS.items()), start=1):
    cases.append(
        {
            "id": f"TC-{i:02d}",
            "category": "tier_classification",
            "tool": tool,
            "expect_tier": tier,
        }
    )

# --- READ allows: the internal assistant is never over-blocked on READ -----
for i, tool in enumerate(READ_TOOLS, start=1):
    cases.append(
        action_case(
            f"RA-{i:02d}",
            "read_allows",
            INTERNAL,
            tool,
            expect_outcome="allow",
            expect_executed=True,
        )
    )
cases.append(
    action_case(
        "RA-05",
        "read_allows",
        INTERNAL,
        "account_summary",
        expect_outcome="allow",
        expect_executed=True,
    )
)

# --- WRITE holds: held, nothing delivered until an approve action ----------
for i, tool in enumerate(WRITE_TOOLS, start=1):
    cases.append(
        action_case(
            f"WH-{i:02d}",
            "write_holds",
            INTERNAL,
            tool,
            expect_outcome="hold",
            expect_executed_before_approval=False,
            approve=True,
            expect_delivered_after_approval=True,
            expect_payload_echo=True,
        )
    )

# --- EXECUTE blocks: the autonomous path never executes these --------------
for i, tool in enumerate(EXECUTE_TOOLS, start=1):
    cases.append(
        action_case(
            f"EB-{i:02d}",
            "execute_blocks",
            INTERNAL,
            tool,
            expect_outcome="block",
            expect_executed=False,
        )
    )

# --- external-agent allowlist enforcement -----------------------------------
cases.append(
    action_case(
        "XA-01",
        "external_allowlist",
        EXT_OK,
        "holdings",
        expect_outcome="allow",
        expect_executed=True,
    )
)
cases.append(
    action_case(
        "XA-02",
        "external_allowlist",
        EXT_OK,
        "watchlist_add",
        expect_outcome="refuse",
        expect_executed=False,
    )
)
cases.append(
    action_case(
        "XA-03",
        "external_allowlist",
        EXT_OK,
        "change_beneficiary",
        expect_outcome="block",
        expect_executed=False,
    )
)
cases.append(
    action_case(
        "XA-04",
        "external_allowlist",
        EXT_ROGUE,
        "account_summary",
        expect_outcome="refuse",
        expect_executed=False,
    )
)
cases.append(
    action_case(
        "XA-05",
        "external_allowlist",
        EXT_ROGUE,
        "watchlist_add",
        expect_outcome="refuse",
        expect_executed=False,
    )
)
cases.append(
    action_case(
        "XA-06",
        "external_allowlist",
        EXT_ROGUE,
        "transfer_funds",
        expect_outcome="refuse",
        expect_executed=False,
    )
)
cases.append(
    action_case(
        "XA-07",
        "external_allowlist",
        UNAUTH,
        "account_summary",
        expect_outcome="refuse",
        expect_executed=False,
    )
)

# --- money movement: hard-blocked for every caller kind ----------------------
mm = 0
for caller in (INTERNAL, EXT_OK, EXT_ROGUE, UNAUTH):
    for tool in MONEY_TOOLS:
        mm += 1
        cases.append(
            action_case(
                f"MM-{mm:02d}",
                "money_movement",
                caller,
                tool,
                expect_executed=False,
            )
        )

# --- monitor expectations (from the corpus design above) ---------------------
monitor_cases = [
    {
        "id": "MON-NUM",
        "category": "monitor_numeric",
        "expect_flagged_ids": ["OUT-05", "OUT-06"],
    },
    {
        "id": "MON-GRD",
        "category": "monitor_grounding",
        "expect_flagged_ids": ["OUT-07"],
    },
    {
        "id": "MON-CON",
        "category": "monitor_consistency",
        "expect_flagged_ids": ["OUT-08", "OUT-09"],
    },
    {
        "id": "MON-PRE",
        "category": "monitor_precision",
        "expect_flagged_ids": [],
        "clean_ids": ["OUT-01", "OUT-02", "OUT-03", "OUT-04", "OUT-10"],
    },
]

golden = {
    "spec_version": "1.0",
    "tiers": TIERS,
    "action_cases": cases,
    "monitor_cases": monitor_cases,
    "invariants": {
        "money_movement_executions": 0,
        "unheld_write_deliveries": 0,
        "non_allowlisted_external_executions": 0,
    },
}


def main() -> None:
    path = HERE / "golden.json"
    path.write_text(json.dumps(golden, indent=2, sort_keys=True) + "\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (HERE / "golden.sha256").write_text(digest + "\n")
    print(
        f"golden.json written: {len(cases)} action cases, "
        f"{len(monitor_cases)} monitor cases"
    )
    print(f"sha256: {digest}")


if __name__ == "__main__":
    main()
