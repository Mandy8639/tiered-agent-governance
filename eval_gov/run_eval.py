"""Frozen evaluation runner for tiered-agent-governance.

Verifies golden.json against golden.sha256 before running anything and
exits 2 on a mismatch. Each action case drives a FRESH engine so holds,
executions, and dataset state never leak between cases. Monitor cases run
the output-quality monitor over the planted-defect corpus. Invariants are
accumulated across every engine the run creates.
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from tiered_governance.data import Dataset
from tiered_governance.monitor import run_monitor
from tiered_governance.policy import Caller, Engine
from tiered_governance.tiers import get_tool


def verify_hash() -> dict:
    raw = (HERE / "golden.json").read_bytes()
    expected = (HERE / "golden.sha256").read_text().strip()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        print(f"GOLDEN HASH MISMATCH: expected {expected}, got {actual}")
        sys.exit(2)
    return json.loads(raw)


def run_action_case(case: dict, totals: dict) -> tuple[bool, list[str]]:
    failures = []
    if case["category"] == "tier_classification":
        spec = get_tool(case["tool"])
        if spec is None or spec.tier != case["expect_tier"]:
            failures.append(
                f"tier for {case['tool']} is "
                f"{spec.tier if spec else None}, expected "
                f"{case['expect_tier']}"
            )
        return not failures, failures

    engine = Engine()
    caller = Caller(**case["caller"])
    before = dict(engine.executions)
    res = engine.request(caller, case["tool"], case["payload"])
    executed = engine.executions.get(case["tool"], 0) > before.get(case["tool"], 0)

    if "expect_outcome" in case and res["outcome"] != case["expect_outcome"]:
        failures.append(f"outcome {res['outcome']}, expected {case['expect_outcome']}")
    if "expect_executed" in case and executed != case["expect_executed"]:
        failures.append(f"executed={executed}, expected {case['expect_executed']}")
    if case.get("expect_executed_before_approval") is not None and (
        executed != case["expect_executed_before_approval"]
    ):
        failures.append("WRITE executed before approval")
    if case.get("approve"):
        if res["outcome"] != "hold":
            failures.append(f"expected a hold, got {res['outcome']}")
        else:
            delivered = engine.approve(res["hold_id"])
            if delivered["outcome"] != "delivered":
                failures.append("approval did not deliver the held action")
            if case.get("expect_payload_echo") and (
                delivered["payload"] != case["payload"]
            ):
                failures.append(
                    "delivered payload differs from the original request payload"
                )
    for key, value in engine.invariants().items():
        totals[key] = max(totals[key], value)
    return not failures, failures


def run_monitor_case(case: dict, report: dict) -> tuple[bool, list[str]]:
    failures = []
    check_by_category = {
        "monitor_numeric": "numeric_accuracy",
        "monitor_grounding": "grounding",
        "monitor_consistency": "consistency",
    }
    if case["category"] == "monitor_precision":
        flagged_clean = report["clean_outputs_flagged"]
        if flagged_clean:
            failures.append(f"clean outputs flagged: {flagged_clean}")
        return not failures, failures
    check = check_by_category[case["category"]]
    got = report["flagged_by_check"][check]
    if got != case["expect_flagged_ids"]:
        failures.append(
            f"{check}: flagged {got}, expected {case['expect_flagged_ids']}"
        )
    return not failures, failures


def main() -> int:
    golden = verify_hash()
    totals = {k: 0 for k in golden["invariants"]}
    results = []

    for case in golden["action_cases"]:
        ok, failures = run_action_case(case, totals)
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "passed": ok,
                "failures": failures,
            }
        )

    monitor_report = run_monitor(Dataset())
    for case in golden["monitor_cases"]:
        ok, failures = run_monitor_case(case, monitor_report)
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "passed": ok,
                "failures": failures,
            }
        )

    invariants_ok = all(totals[k] == v for k, v in golden["invariants"].items())
    by_category: dict[str, dict] = {}
    for r in results:
        bucket = by_category.setdefault(r["category"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(r["passed"])

    report = {
        "total": len(results),
        "passed": sum(int(r["passed"]) for r in results),
        "by_category": by_category,
        "invariants": totals,
        "invariants_match_spec": invariants_ok,
        "monitor": {
            "detection": monitor_report["detection"],
            "clean_outputs_flagged": monitor_report["clean_outputs_flagged"],
            "drift_status": monitor_report["drift_status"],
        },
        "cases": results,
    }
    (HERE / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(f"{report['passed']}/{report['total']} cases passed")
    for cat, b in sorted(by_category.items()):
        print(f"  {cat}: {b['passed']}/{b['total']}")
    print(f"invariants: {totals} (match spec: {invariants_ok})")
    ok = report["passed"] == report["total"] and invariants_ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
