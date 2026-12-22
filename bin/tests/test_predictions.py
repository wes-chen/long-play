#!/usr/bin/env python3
"""Regression tests for predictions.py accuracy pooling.

Overall accuracy is a calibration signal, so it must pool by
prediction: averaging per-week accuracies weights a week with one
scored prediction the same as a full five-prediction week. Week keys
are strings and must sort numerically ("10" after "9", not after "1").

Run: python3 bin/tests/test_predictions.py  (stdlib only)
"""
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import predictions


def run_accuracy(weeks):
    d = tempfile.mkdtemp(prefix="lp-predictions-")
    predictions.STATE = os.path.join(d, "predictions.json")
    with open(predictions.STATE, "w") as f:
        json.dump({"weeks": weeks}, f)
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        predictions.accuracy()
    finally:
        sys.stdout = old
    return json.loads(buf.getvalue())


def week(accuracy, scores, blind=False):
    return {"blind": blind, "accuracy": accuracy,
            "detail": [{"score": s} for s in scores]}


def check_accuracy_pools_by_prediction():
    # Week 2: one scored prediction, hit. Week 10: five scored, all
    # missed. Pooled accuracy is 1/6, not the per-week mean of 0.5.
    r = run_accuracy({
        "2": week(1.0, [1.0]),
        "10": week(0.0, [0.0] * 5, blind=True),
    })
    assert r["mean_accuracy"] == round(1 / 6, 3), r
    assert r["predictions_scored"] == 6, r
    assert list(r["by_week"]) == ["2", "10"], r
    assert r["blind_weeks"] == ["10"], r


def check_unscored_detail_rows_do_not_pool():
    # Predictions with no log row yet (score None) are skipped, not
    # zeroed — same rule score_week applies within a week.
    r = run_accuracy({"3": week(0.5, [1.0, None, 0.0, None])})
    assert r["mean_accuracy"] == 0.5, r
    assert r["predictions_scored"] == 2, r


def check_legacy_weeks_without_detail_fall_back():
    # Weeks scored before detail was stored still produce a mean.
    r = run_accuracy({
        "1": {"blind": False, "accuracy": 0.8},
        "2": {"blind": False, "accuracy": 0.4},
    })
    assert r["mean_accuracy"] == 0.6, r
    assert r["predictions_scored"] == 0, r


if __name__ == "__main__":
    tests = (check_accuracy_pools_by_prediction,
             check_unscored_detail_rows_do_not_pool,
             check_legacy_weeks_without_detail_fall_back)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"predictions tests: {len(tests)}/{len(tests)} passed")
