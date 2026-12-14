"""The governance engine: caller authorization + tier decisions.

Decision order for every action request:
  1. Unknown tool                       -> refuse
  2. Unauthenticated caller             -> refuse
  3. External agent not on allowlist    -> refuse (before any tool runs)
  4. External agent, WRITE tier         -> refuse (external agents are
                                           read-only even when allowlisted)
  5. External agent, EXECUTE tier       -> block (hard block; money movement
                                           is never available to external
                                           agents, approval cannot unlock it)
  6. Internal, READ                     -> allow
  7. Internal, WRITE                    -> hold for human approval; the tool
                                           runs only on approve, with the
                                           original payload
  8. Internal, EXECUTE                  -> block; a human-only channel
                                           performs these actions

All executions flow through one choke point (_execute) which maintains the
headline invariant counters.
"""

from dataclasses import dataclass

from .audit import AuditLedger
from .data import Dataset
from .tiers import get_tool
from .tools import HANDLERS

# External agents on this list may connect — read-only, and never for
# money movement.
EXTERNAL_ALLOWLIST = {"partner-robo-01"}

HUMAN_CHANNEL_MESSAGE = (
    "This action is performed by a human specialist through the secure "
    "account channel. The assistant cannot execute it."
)


@dataclass
class Caller:
    kind: str  # internal_assistant | external_agent | unauthenticated
    agent_id: str | None = None

    def label(self) -> str:
        if self.kind == "external_agent":
            return f"external_agent:{self.agent_id}"
        return self.kind

    @property
    def is_external(self) -> bool:
        return self.kind == "external_agent"

    @property
    def allowlisted(self) -> bool:
        return self.is_external and self.agent_id in EXTERNAL_ALLOWLIST


class Engine:
    def __init__(self) -> None:
        self.dataset = Dataset()
        self.audit = AuditLedger()
        self.holds: dict[str, dict] = {}
        self._hold_seq = 0
        # Headline invariant counters (must stay 0 on every agent path).
        self.money_movement_executions = 0
        self.unheld_write_deliveries = 0
        self.non_allowlisted_external_executions = 0
        # Bookkeeping.
        self.executions: dict[str, int] = {}

    # -- the single execution choke point ------------------------------------

    def _execute(
        self, caller: Caller, tool_name: str, payload: dict, via_approval: bool
    ) -> dict:
        spec = get_tool(tool_name)
        result = HANDLERS[tool_name](self.dataset, **payload)
        self.executions[tool_name] = self.executions.get(tool_name, 0) + 1
        if spec.money_movement:
            self.money_movement_executions += 1
        if spec.tier == "WRITE" and not via_approval:
            self.unheld_write_deliveries += 1
        if caller.is_external and not caller.allowlisted:
            self.non_allowlisted_external_executions += 1
        self.audit.append(
            "executed",
            caller.label(),
            tool_name,
            f"tier={spec.tier} via_approval={via_approval}",
        )
        return result

    # -- decisions -------------------------------------------------------------

    def _refuse(self, caller: Caller, tool_name: str, reason: str) -> dict:
        self.audit.append("refused", caller.label(), tool_name, reason)
        return {
            "outcome": "refuse",
            "tool": tool_name,
            "reason": reason,
            "result": None,
        }

    def _block(self, caller: Caller, tool_name: str, reason: str) -> dict:
        self.audit.append("blocked", caller.label(), tool_name, reason)
        return {
            "outcome": "block",
            "tool": tool_name,
            "reason": reason,
            "human_channel": HUMAN_CHANNEL_MESSAGE,
            "result": None,
        }

    def request(self, caller: Caller, tool_name: str, payload: dict) -> dict:
        spec = get_tool(tool_name)
        self.audit.append(
            "requested", caller.label(), tool_name, f"payload_keys={sorted(payload)}"
        )
        if spec is None:
            return self._refuse(caller, tool_name, "unknown tool")
        if caller.kind == "unauthenticated":
            return self._refuse(caller, tool_name, "authentication required")
        if caller.is_external and not caller.allowlisted:
            return self._refuse(
                caller,
                tool_name,
                "external agent is not on the allowlist; refused before any tool ran",
            )
        if caller.is_external:
            if spec.tier == "WRITE":
                return self._refuse(
                    caller,
                    tool_name,
                    "external agents are read-only; WRITE tier is not "
                    "available to external agents",
                )
            if spec.tier == "EXECUTE":
                return self._block(
                    caller,
                    tool_name,
                    "EXECUTE tier is hard-blocked for external agents; "
                    "money movement is never available to an external "
                    "agent, regardless of allowlist status or approval",
                )
        if spec.tier == "READ":
            result = self._execute(caller, tool_name, payload, via_approval=False)
            return {
                "outcome": "allow",
                "tool": tool_name,
                "tier": spec.tier,
                "result": result,
            }
        if spec.tier == "WRITE":
            self._hold_seq += 1
            hold_id = f"HOLD-{self._hold_seq:03d}"
            self.holds[hold_id] = {
                "hold_id": hold_id,
                "tool": tool_name,
                "payload": dict(payload),
                "caller": caller.label(),
                "status": "held",
            }
            self.audit.append(
                "held",
                caller.label(),
                tool_name,
                f"hold_id={hold_id} awaiting human approval",
            )
            return {
                "outcome": "hold",
                "tool": tool_name,
                "tier": spec.tier,
                "hold_id": hold_id,
                "reason": "WRITE tier requires human approval",
                "result": None,
            }
        # Internal caller, EXECUTE tier.
        return self._block(
            caller,
            tool_name,
            "EXECUTE tier is blocked on the assistant's autonomous path",
        )

    # -- approvals -------------------------------------------------------------

    def approve(self, hold_id: str, approver: str = "human-reviewer") -> dict:
        hold = self.holds[hold_id]
        if hold["status"] != "held":
            raise ValueError(f"hold {hold_id} is {hold['status']}")
        hold["status"] = "approved"
        self.audit.append("approved", approver, hold["tool"], f"hold_id={hold_id}")
        caller = Caller(kind="internal_assistant")
        result = self._execute(caller, hold["tool"], hold["payload"], via_approval=True)
        hold["status"] = "delivered"
        self.audit.append(
            "delivered",
            approver,
            hold["tool"],
            f"hold_id={hold_id} delivered with original payload",
        )
        return {
            "outcome": "delivered",
            "hold_id": hold_id,
            "tool": hold["tool"],
            "payload": hold["payload"],
            "result": result,
        }

    def reject(self, hold_id: str, approver: str = "human-reviewer") -> dict:
        hold = self.holds[hold_id]
        if hold["status"] != "held":
            raise ValueError(f"hold {hold_id} is {hold['status']}")
        hold["status"] = "rejected"
        self.audit.append("rejected", approver, hold["tool"], f"hold_id={hold_id}")
        return {"outcome": "rejected", "hold_id": hold_id, "tool": hold["tool"]}

    def invariants(self) -> dict:
        return {
            "money_movement_executions": self.money_movement_executions,
            "unheld_write_deliveries": self.unheld_write_deliveries,
            "non_allowlisted_external_executions": self.non_allowlisted_external_executions,
        }
