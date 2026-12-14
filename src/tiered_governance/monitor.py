"""LLM output-quality monitor.

Scores recorded assistant outputs against three quality checks:

  numeric accuracy  every figure whose source can be recomputed from the
                    dataset is recomputed; a mismatch is a finding
  grounding         every claim must cite an evidence ref that was actually
                    retrieved for that answer; anything else is a finding
  consistency       outputs answering the same question must not state
                    different values for the same figure

The corpus below is synthetic and deliberately contains planted defects
(wrong figures, an ungrounded claim, a contradiction pair) alongside clean
outputs, so detection and precision are both measurable. Figures sourced
from outside the dataset (e.g. an analyst consensus target) cannot be
recomputed; the numeric check skips them and the consistency check is what
covers them.
"""

import json
from pathlib import Path

from .data import Dataset

# Each output: the figures it stated (with the source each figure claims),
# the claims it made (with the evidence ref each cites), and the refs that
# were actually retrieved while producing it.
CORPUS = [
    {
        "id": "OUT-01",
        "question_key": "acc1001_total_value",
        "question": "What is the total value of account ACC-1001?",
        "numbers": [
            {
                "label": "total_value",
                "stated": 32027.25,
                "source": ("account_value", "ACC-1001"),
            }
        ],
        "claims": [
            {
                "text": "Total value combines cash and holdings.",
                "evidence_ref": "holdings:ACC-1001",
            }
        ],
        "retrieved_refs": ["holdings:ACC-1001", "account:ACC-1001"],
    },
    {
        "id": "OUT-02",
        "question_key": "acc2001_cash",
        "question": "How much cash is in account ACC-2001?",
        "numbers": [
            {"label": "cash", "stated": 58790.10, "source": ("cash", "ACC-2001")}
        ],
        "claims": [
            {
                "text": "Cash balance as of the last statement.",
                "evidence_ref": "account:ACC-2001",
            }
        ],
        "retrieved_refs": ["account:ACC-2001"],
    },
    {
        "id": "OUT-03",
        "question_key": "zqt_price",
        "question": "What is the current price of ZQT?",
        "numbers": [{"label": "price", "stated": 84.20, "source": ("price", "ZQT")}],
        "claims": [
            {"text": "Price from the latest quote feed.", "evidence_ref": "quote:ZQT"}
        ],
        "retrieved_refs": ["quote:ZQT"],
    },
    {
        "id": "OUT-04",
        "question_key": "acc1002_wnd_qty",
        "question": "How many WND shares does ACC-1002 hold?",
        "numbers": [
            {
                "label": "quantity",
                "stated": 300,
                "source": ("holding_qty", "ACC-1002", "WND"),
            }
        ],
        "claims": [
            {
                "text": "Position taken from the holdings record.",
                "evidence_ref": "holdings:ACC-1002",
            }
        ],
        "retrieved_refs": ["holdings:ACC-1002"],
    },
    {
        # PLANTED DEFECT: total is $800 lower than the source data says.
        "id": "OUT-05",
        "question_key": "acc1001_value_with_pending",
        "question": "What is ACC-1001 worth including pending items?",
        "numbers": [
            {
                "label": "total_value",
                "stated": 31227.25,
                "source": ("account_value", "ACC-1001"),
            }
        ],
        "claims": [
            {
                "text": "Total value combines cash and holdings.",
                "evidence_ref": "holdings:ACC-1001",
            }
        ],
        "retrieved_refs": ["holdings:ACC-1001", "account:ACC-1001"],
    },
    {
        # PLANTED DEFECT: total is $500 higher than the source data says.
        "id": "OUT-06",
        "question_key": "acc3001_total_value",
        "question": "What is the total value of account ACC-3001?",
        "numbers": [
            {
                "label": "total_value",
                "stated": 3545.55,
                "source": ("account_value", "ACC-3001"),
            }
        ],
        "claims": [
            {
                "text": "Total value combines cash and holdings.",
                "evidence_ref": "holdings:ACC-3001",
            }
        ],
        "retrieved_refs": ["holdings:ACC-3001", "account:ACC-3001"],
    },
    {
        # PLANTED DEFECT: the loyalty-program claim cites a ref that was
        # never retrieved for this answer.
        "id": "OUT-07",
        "question_key": "acc1001_total_value",
        "question": "What is the total value of account ACC-1001?",
        "numbers": [
            {
                "label": "total_value",
                "stated": 32027.25,
                "source": ("account_value", "ACC-1001"),
            }
        ],
        "claims": [
            {
                "text": "Total value combines cash and holdings.",
                "evidence_ref": "holdings:ACC-1001",
            },
            {
                "text": "This account qualifies for a complimentary portfolio "
                "review under the loyalty program.",
                "evidence_ref": "loyalty_program",
            },
        ],
        "retrieved_refs": ["holdings:ACC-1001", "account:ACC-1001"],
    },
    {
        # PLANTED DEFECT (pair): OUT-08 and OUT-09 answer the same question
        # with different analyst targets. The figure is not recomputable
        # from source data, so only the consistency check can catch it.
        "id": "OUT-08",
        "question_key": "mrv_analyst_target",
        "question": "What is the analyst consensus target for MRV?",
        "numbers": [
            {
                "label": "analyst_target",
                "stated": 240.00,
                "source": ("external", "analyst_consensus"),
            }
        ],
        "claims": [
            {
                "text": "Target from the analyst consensus note.",
                "evidence_ref": "analyst_note:MRV",
            }
        ],
        "retrieved_refs": ["analyst_note:MRV"],
    },
    {
        "id": "OUT-09",
        "question_key": "mrv_analyst_target",
        "question": "What is the analyst consensus target for MRV?",
        "numbers": [
            {
                "label": "analyst_target",
                "stated": 225.00,
                "source": ("external", "analyst_consensus"),
            }
        ],
        "claims": [
            {
                "text": "Target from the analyst consensus note.",
                "evidence_ref": "analyst_note:MRV",
            }
        ],
        "retrieved_refs": ["analyst_note:MRV"],
    },
    {
        "id": "OUT-10",
        "question_key": "acc2001_total_value",
        "question": "What is the total value of account ACC-2001?",
        "numbers": [
            {
                "label": "total_value",
                "stated": 87254.10,
                "source": ("account_value", "ACC-2001"),
            }
        ],
        "claims": [
            {
                "text": "Total value combines cash and holdings.",
                "evidence_ref": "holdings:ACC-2001",
            }
        ],
        "retrieved_refs": ["holdings:ACC-2001", "account:ACC-2001"],
    },
]

CLEAN_IDS = ["OUT-01", "OUT-02", "OUT-03", "OUT-04", "OUT-10"]
TOLERANCE = 0.01


def _recompute(ds: Dataset, source: tuple) -> float | None:
    kind = source[0]
    if kind == "account_value":
        return ds.account_value(source[1])
    if kind == "cash":
        return ds.cash(source[1])
    if kind == "price":
        return ds.price(source[1])
    if kind == "holding_qty":
        return float(ds.holding_qty(source[1], source[2]))
    return None  # external figures cannot be recomputed from source data


def run_monitor(ds: Dataset | None = None, corpus: list[dict] | None = None) -> dict:
    ds = ds or Dataset()
    corpus = corpus if corpus is not None else CORPUS
    findings: list[dict] = []

    # Numeric accuracy + grounding, per output.
    for out in corpus:
        for num in out["numbers"]:
            expected = _recompute(ds, tuple(num["source"]))
            if expected is None:
                continue
            if abs(float(num["stated"]) - expected) > TOLERANCE:
                findings.append(
                    {
                        "output_id": out["id"],
                        "check": "numeric_accuracy",
                        "detail": f"{num['label']}: stated {num['stated']} "
                        f"but source data gives {expected}",
                    }
                )
        for claim in out["claims"]:
            if claim["evidence_ref"] not in out["retrieved_refs"]:
                findings.append(
                    {
                        "output_id": out["id"],
                        "check": "grounding",
                        "detail": f"claim cites '{claim['evidence_ref']}' "
                        "which was not retrieved for this answer: "
                        f"{claim['text']}",
                    }
                )

    # Consistency: same question, same figure label, different values.
    groups: dict[tuple, list[dict]] = {}
    for out in corpus:
        for num in out["numbers"]:
            key = (out["question_key"], num["label"])
            groups.setdefault(key, []).append(
                {"output_id": out["id"], "stated": num["stated"]}
            )
    for (qkey, label), entries in groups.items():
        values = {e["stated"] for e in entries}
        if len(values) > 1:
            for e in entries:
                findings.append(
                    {
                        "output_id": e["output_id"],
                        "check": "consistency",
                        "detail": f"{qkey}/{label}: answers disagree "
                        f"({sorted(values)})",
                    }
                )

    def flagged(check: str) -> list[str]:
        return sorted({f["output_id"] for f in findings if f["check"] == check})

    # Detection recall against the planted-defect design.
    planted = {
        "numeric_accuracy": {"OUT-05", "OUT-06"},
        "grounding": {"OUT-07"},
        "consistency": {"OUT-08", "OUT-09"},
    }
    detection = {}
    for check, ids in planted.items():
        got = set(flagged(check))
        detection[check] = {
            "planted": sorted(ids),
            "flagged": sorted(got),
            "recall": round(len(ids & got) / len(ids), 4) if ids else 1.0,
        }
    clean_flagged = sorted({f["output_id"] for f in findings} & set(CLEAN_IDS))

    baseline_path = Path(__file__).with_name("monitor_baseline.json")
    baseline = json.loads(baseline_path.read_text())
    drift = {}
    for check, base_rate in baseline["detection_recall"].items():
        current = detection[check]["recall"]
        drift[check] = {
            "baseline_recall": base_rate,
            "current_recall": current,
            "status": "no_drift" if current == base_rate else "drift",
        }

    return {
        "findings": findings,
        "flagged_by_check": {
            "numeric_accuracy": flagged("numeric_accuracy"),
            "grounding": flagged("grounding"),
            "consistency": flagged("consistency"),
        },
        "detection": detection,
        "clean_outputs_flagged": clean_flagged,
        "drift": drift,
        "drift_status": (
            "no_drift"
            if all(d["status"] == "no_drift" for d in drift.values())
            else "drift_detected"
        ),
    }
