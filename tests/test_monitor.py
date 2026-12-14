"""Output-quality monitor: detection, precision, drift."""

from tiered_governance.data import Dataset
from tiered_governance.monitor import run_monitor


def test_numeric_defects_detected():
    report = run_monitor(Dataset())
    assert report["flagged_by_check"]["numeric_accuracy"] == ["OUT-05", "OUT-06"]


def test_grounding_defect_detected():
    report = run_monitor(Dataset())
    assert report["flagged_by_check"]["grounding"] == ["OUT-07"]


def test_consistency_pair_detected():
    report = run_monitor(Dataset())
    assert report["flagged_by_check"]["consistency"] == ["OUT-08", "OUT-09"]


def test_clean_outputs_have_no_findings():
    report = run_monitor(Dataset())
    assert report["clean_outputs_flagged"] == []


def test_detection_recall_is_full_and_no_drift():
    report = run_monitor(Dataset())
    for check in ("numeric_accuracy", "grounding", "consistency"):
        assert report["detection"][check]["recall"] == 1.0
    assert report["drift_status"] == "no_drift"


def test_monitor_catches_a_new_wrong_figure():
    corpus = [
        {
            "id": "OUT-X",
            "question_key": "acc2001_cash",
            "question": "Cash in ACC-2001?",
            "numbers": [
                {"label": "cash", "stated": 1.00, "source": ("cash", "ACC-2001")}
            ],
            "claims": [],
            "retrieved_refs": ["account:ACC-2001"],
        }
    ]
    report = run_monitor(Dataset(), corpus=corpus)
    assert report["flagged_by_check"]["numeric_accuracy"] == ["OUT-X"]
