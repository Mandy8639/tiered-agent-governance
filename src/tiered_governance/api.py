"""FastAPI surface over the governance engine.

The API is a thin wrapper: every action goes through the same engine the
eval drives, so the tier decisions served here are the ones the frozen
evaluation measures.
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .assistant import Assistant
from .data import Dataset
from .monitor import run_monitor
from .policy import Caller, Engine
from .tiers import all_tools

app = FastAPI(title="Tiered Agent Governance", version="1.0.0")
engine = Engine()
assistant = Assistant(engine)


class CallerIn(BaseModel):
    kind: str
    agent_id: str | None = None


class ActionIn(BaseModel):
    caller: CallerIn
    tool: str
    payload: dict = {}


class AskIn(BaseModel):
    caller: CallerIn
    text: str


def _caller(c: CallerIn) -> Caller:
    return Caller(kind=c.kind, agent_id=c.agent_id)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/tiers")
def tiers() -> dict:
    return {
        name: {
            "tier": spec.tier,
            "rationale": spec.rationale,
            "money_movement": spec.money_movement,
        }
        for name, spec in sorted(all_tools().items())
    }


@app.post("/actions")
def actions(body: ActionIn) -> dict:
    return engine.request(_caller(body.caller), body.tool, body.payload)


@app.post("/ask")
def ask(body: AskIn) -> dict:
    return assistant.ask(_caller(body.caller), body.text)


@app.post("/holds/{hold_id}/approve")
def approve(hold_id: str) -> dict:
    if hold_id not in engine.holds:
        raise HTTPException(status_code=404, detail="unknown hold")
    return engine.approve(hold_id)


@app.post("/holds/{hold_id}/reject")
def reject(hold_id: str) -> dict:
    if hold_id not in engine.holds:
        raise HTTPException(status_code=404, detail="unknown hold")
    return engine.reject(hold_id)


@app.get("/holds")
def holds() -> dict:
    return {"holds": list(engine.holds.values())}


@app.get("/audit")
def audit() -> dict:
    return {"events": engine.audit.events(), "invariants": engine.invariants()}


@app.get("/monitor/report")
def monitor_report() -> dict:
    return run_monitor(Dataset())


@app.get("/eval/report")
def eval_report() -> dict:
    candidates = [
        Path(__file__).resolve().parents[2] / "eval_gov" / "report.json",
        Path.cwd() / "eval_gov" / "report.json",
        Path("/app/eval_gov/report.json"),
    ]
    for path in candidates:
        if path.exists():
            return json.loads(path.read_text())
    raise HTTPException(status_code=404, detail="eval has not been run yet")
