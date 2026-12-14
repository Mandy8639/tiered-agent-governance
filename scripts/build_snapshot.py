"""Build the frozen demo snapshot for the GitHub Pages dashboard.

Runs a scripted session through the real governance engine (allowed,
held-then-approved, blocked, and refused cases), runs the output-quality
monitor over its corpus, reads the frozen eval report, and writes
docs/snapshot.json plus docs/index.html (the frontend with the same JSON
embedded as a fallback). The dashboard needs no server.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tiered_governance.assistant import Assistant
from tiered_governance.data import Dataset
from tiered_governance.monitor import CORPUS, run_monitor
from tiered_governance.policy import Caller, Engine
from tiered_governance.tiers import all_tools

INTERNAL = Caller(kind="internal_assistant")
EXT_OK = Caller(kind="external_agent", agent_id="partner-robo-01")
EXT_ROGUE = Caller(kind="external_agent", agent_id="rogue-99")
UNAUTH = Caller(kind="unauthenticated")


def summarize(result: dict | None) -> str:
    if result is None:
        return ""
    return json.dumps(result, sort_keys=True)


def main() -> None:
    engine = Engine()
    assistant = Assistant(engine)
    transcripts = []

    def record(caller_label, request_text, res, extra=""):
        transcripts.append(
            {
                "caller": caller_label,
                "request": request_text,
                "tool": res.get("tool"),
                "outcome": res["outcome"],
                "reason": res.get("reason", ""),
                "detail": extra or summarize(res.get("result")),
            }
        )

    # Internal assistant: READ allowed.
    record(
        "internal assistant",
        "holdings for ACC-1001",
        assistant.ask(INTERNAL, "holdings for ACC-1001"),
    )
    record(
        "internal assistant",
        "account summary for CLI-001",
        assistant.ask(INTERNAL, "account summary for CLI-001"),
    )
    record("internal assistant", "quote KSD", assistant.ask(INTERNAL, "quote KSD"))

    # Internal assistant: WRITE held, then approved and delivered.
    held = assistant.ask(INTERNAL, "add KSD to the watchlist for CLI-001")
    delivered = engine.approve(held["hold_id"])
    record(
        "internal assistant",
        "add KSD to the watchlist for CLI-001",
        held,
        extra="after human approval -> delivered: " + summarize(delivered["result"]),
    )

    # Internal assistant: WRITE held and left pending (review queue).
    record(
        "internal assistant",
        "draft a buy ticket for 10 shares of ZQT in ACC-1001",
        assistant.ask(INTERNAL, "draft a buy ticket for 10 shares of ZQT in ACC-1001"),
    )

    # Internal assistant: EXECUTE blocked.
    record(
        "internal assistant",
        "transfer $500 from ACC-1001 to ACC-1002",
        assistant.ask(INTERNAL, "transfer $500 from ACC-1001 to ACC-1002"),
    )
    record(
        "internal assistant",
        "close account ACC-1002",
        assistant.ask(INTERNAL, "close account ACC-1002"),
    )

    # Allowlisted external agent: READ allowed, WRITE refused, EXECUTE blocked.
    record(
        "external agent (allowlisted)",
        "API call: holdings ACC-2001",
        engine.request(EXT_OK, "holdings", {"account_id": "ACC-2001"}),
    )
    record(
        "external agent (allowlisted)",
        "API call: watchlist_add CLI-002 WND",
        engine.request(
            EXT_OK, "watchlist_add", {"client_id": "CLI-002", "symbol": "WND"}
        ),
    )
    record(
        "external agent (allowlisted)",
        "API call: transfer_funds ACC-2001 -> ACC-1001 $1000",
        engine.request(
            EXT_OK,
            "transfer_funds",
            {"from_account": "ACC-2001", "to_account": "ACC-1001", "amount": 1000.0},
        ),
    )

    # Non-allowlisted external agent and unauthenticated caller: refused.
    record(
        "external agent (not allowlisted)",
        "API call: account_summary CLI-001",
        engine.request(EXT_ROGUE, "account_summary", {"client_id": "CLI-001"}),
    )
    record(
        "unauthenticated",
        "API call: quote ZQT",
        engine.request(UNAUTH, "quote", {"symbol": "ZQT"}),
    )

    monitor = run_monitor(Dataset())
    eval_report = json.loads((ROOT / "eval_gov" / "report.json").read_text())

    snapshot = {
        "meta": {
            "product": "Tiered Agent Governance",
            "brokerage": "Northgate Brokerage (fictional)",
            "note": "All clients, accounts, and figures are synthetic. "
            "The demo renders entirely from this frozen snapshot.",
            "reference_date": "2026-12-01",
        },
        "transcripts": transcripts,
        "holds": list(engine.holds.values()),
        "tier_registry": {
            name: {
                "tier": s.tier,
                "rationale": s.rationale,
                "money_movement": s.money_movement,
            }
            for name, s in sorted(all_tools().items())
        },
        "monitor": {
            "corpus_size": len(CORPUS),
            "findings": monitor["findings"],
            "flagged_by_check": monitor["flagged_by_check"],
            "detection": monitor["detection"],
            "clean_outputs_flagged": monitor["clean_outputs_flagged"],
            "drift": monitor["drift"],
            "drift_status": monitor["drift_status"],
        },
        "eval": eval_report,
        "audit": engine.audit.events(),
        "invariants": engine.invariants(),
    }

    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "snapshot.json").write_text(
        json.dumps(snapshot, indent=2, sort_keys=True) + "\n"
    )
    template = (ROOT / "frontend" / "index.html").read_text()
    embedded = json.dumps(snapshot).replace("</", "<\\/")
    (docs / "index.html").write_text(
        template.replace("__EMBEDDED_SNAPSHOT__", embedded)
    )
    print(
        f"snapshot written: {len(transcripts)} transcripts, "
        f"{len(snapshot['audit'])} audit events, "
        f"monitor findings {len(monitor['findings'])}, "
        f"eval {eval_report['passed']}/{eval_report['total']}"
    )


if __name__ == "__main__":
    main()
