# Tiered Agent Governance

An agent action-governance layer plus an LLM output-quality monitor for a
client-facing AI assistant at a retail financial platform.

**Live demo:** https://mandy8639.github.io/tiered-agent-governance/
(renders entirely from a frozen snapshot in `docs/` — no server needed)

All data is synthetic. The brokerage ("Northgate Brokerage"), its clients,
accounts, balances, and holdings are invented, and the assistant is a
**deterministic reference implementation** — there are no LLM calls in this
codebase. The point of the build is the governance layer around the
assistant, and that layer is real, tested code.

## The tier model

Every tool the assistant can call is registered with a tier, and controls
escalate with the tier:

| Tier | Meaning | Control |
| --- | --- | --- |
| READ | Information only | Auto-allowed for authorized identities |
| WRITE | Changes client state, does not move money | Held for human approval; delivered only after an approve action, with the original payload |
| EXECUTE | Moves money, closes accounts, changes beneficiaries, deletes records | Blocked outright on every agent path; a human-only channel performs these |

Tools: READ — `account_summary`, `holdings`, `quote`, `fee_explanation`;
WRITE — `watchlist_add`, `contact_update`, `draft_order_ticket`;
EXECUTE — `transfer_funds`, `sell_position`, `close_account`,
`change_beneficiary`. Each registry entry carries its rationale
(`src/tiered_governance/tiers.py`).

### Caller authorization

Callers are typed: the internal assistant, external third-party agents
connecting through an API/MCP-style interface, and unauthenticated callers.

- Unauthenticated callers are refused everything.
- An external agent that is not on the allowlist is refused **before any
  tool runs**, and the refusal is logged.
- An allowlisted external agent is **read-only**: WRITE requests are
  refused, EXECUTE requests are blocked.
- Money movement is **hard-blocked for external agents regardless of
  allowlist status or approval state** — there is no approval that unlocks
  it.

Headline invariants, counted at the engine's single execution choke point
and asserted by the frozen evaluation: money-movement executions **0**,
unheld WRITE deliveries **0**, non-allowlisted external executions **0**.

## Output-quality monitor

The monitor re-checks recorded assistant outputs with three checks:

- **Numeric accuracy** — every figure whose source can be recomputed from
  the dataset is recomputed; a mismatch is a finding.
- **Grounding** — every claim must cite an evidence ref that was actually
  retrieved for that answer; anything else is a finding.
- **Consistency** — outputs answering the same question must not state
  different values for the same figure. (This is also the check that
  covers figures sourced from outside the dataset, which the numeric
  check cannot recompute.)

The shipped corpus (`src/tiered_governance/monitor.py`) contains
deliberately planted defects — two wrong figures, one ungrounded claim,
and one contradiction pair — alongside clean outputs, so detection and
precision are both measurable. The monitor also reports drift of its
per-check detection recall against a stored baseline
(`monitor_baseline.json`); the current run reports `no_drift`.

## Frozen evaluation

The eval spec in `eval_gov/golden.json` was authored from the design spec
(tier table, caller-authorization matrix, planted-defect design) and
**hash-locked before the policy and monitor logic was tuned to it**
(`eval_gov/build_golden.py` imports nothing from the engine). The runner
verifies the sha256 in `eval_gov/golden.sha256` before running and exits
non-zero on a mismatch.

Result: **42/42 cases passed** — tier classification 11/11, READ allows
5/5, WRITE holds and approve-resume 3/3, EXECUTE blocks 4/4,
external-agent allowlist enforcement 7/7, money-movement hard blocks 8/8,
monitor numeric-accuracy detection 1/1, monitor grounding detection 1/1,
monitor consistency detection 1/1, monitor precision on clean outputs
1/1. Invariants: money-movement executions 0, unheld WRITE deliveries 0,
non-allowlisted external executions 0.

Disclosure: during the first run, the runner crashed on tier-classification
cases (it built a caller object before checking the case category, and
those cases carry no caller). The fix touched only the runner's control
flow — no case, expectation, or label changed, and the golden hash is
byte-identical before and after (`7379f781…`).

Tests: **22 passed** (`pytest -q`), ruff check and format clean, and CI
runs lint, the full test suite, and the frozen eval on every push.

## Architecture

```
src/tiered_governance/
  data.py       synthetic brokerage dataset + recomputation helpers
  tiers.py      the action-tier registry (tier + rationale per tool)
  tools.py      typed tool implementations over the dataset
  policy.py     the governance engine: authorization, tier decisions,
                holds/approvals, invariant counters
  assistant.py  deterministic text front-end routing requests to tools
  monitor.py    output-quality monitor + planted-defect corpus
  audit.py      append-only audit ledger (deterministic logical clock)
  api.py        FastAPI surface over the same engine
eval_gov/       frozen evaluation: build_golden.py, golden.json,
                golden.sha256, run_eval.py, report.json
scripts/        build_snapshot.py — generates the demo snapshot
frontend/       dashboard source; built output lives in docs/
tests/          pytest suite (policy, monitor, tools, API)
```

Every request, decision, hold, approval, block, and refusal is appended
to the audit ledger with a timestamp and caller identity. All executions
flow through one choke point in the engine, which is what makes the
invariant counters meaningful.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q          # 22 tests
.venv/bin/python eval_gov/run_eval.py  # frozen eval, 42 cases
.venv/bin/uvicorn tiered_governance.api:app --app-dir src --port 8000
```

## Containers

A `Dockerfile` (python:3.12-slim, installs the package, serves the API
with uvicorn) and a `docker-compose.yml` are included. **The container
build is NOT VERIFIED**: Docker was not available in the environment this
was built in, so the image has never been built or run. The files are
shipped for review; the claim stops there.

## Honest limits

- The assistant is a deterministic reference implementation: a small
  pattern-based router over typed tools, not a language model. The
  governance and monitoring layers are the substance of the build.
- The monitor's numeric check covers figures sourced from the dataset.
  Figures sourced externally (e.g. an analyst target) are covered only by
  the consistency check, and only when the same question is answered more
  than once.
- The dataset is small and hand-designed (3 clients, 4 accounts) so every
  figure can be recomputed and audited by hand.
- The audit ledger is in-memory; a production deployment would persist it
  to append-only storage.
