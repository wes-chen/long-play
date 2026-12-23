#!/usr/bin/env python3
"""Regression tests for taste_vector prediction calibration pooling.

The calibration read must pool by prediction (same rule as
predictions.py --accuracy): averaging per-week accuracies weights a
week with one scored prediction the same as a full five-prediction
week, so one lucky early call can dominate the signal.

Run: python3 bin/tests/test_taste_vector.py  (stdlib only)
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import taste_vector


def run_calibration(weeks):
    d = tempfile.mkdtemp(prefix="lp-taste-vector-")
    taste_vector.PREDICTIONS = os.path.join(d, "predictions.json")
    with open(taste_vector.PREDICTIONS, "w") as f:
        json.dump({"weeks": weeks}, f)
    calib, pending = taste_vector.prediction_calibration()
    assert pending == [], pending
    return calib


def week(accuracy, scores):
    return {"accuracy": accuracy, "detail": [{"score": s} for s in scores]}


def check_calibration_pools_by_prediction():
    # One scored prediction, hit; five scored, all missed. Pooled
    # accuracy is 1/6, not the per-week mean of 0.5.
    r = run_calibration({"2": week(1.0, [1.0]), "10": week(0.0, [0.0] * 5)})
    assert r["mean_accuracy"] == round(1 / 6, 3), r
    assert r["predictions_scored"] == 6, r
    assert r["weeks_scored"] == 2, r


def check_unscored_detail_rows_do_not_pool():
    # Predictions with no log row yet (score None) are skipped, not zeroed.
    r = run_calibration({"3": week(0.5, [1.0, None, 0.0, None])})
    assert r["mean_accuracy"] == 0.5, r
    assert r["predictions_scored"] == 2, r


def check_legacy_weeks_without_detail_fall_back():
    # Weeks scored before detail was stored still produce a mean.
    r = run_calibration({"1": {"accuracy": 0.8}, "2": {"accuracy": 0.4}})
    assert r["mean_accuracy"] == 0.6, r
    assert r["predictions_scored"] == 0, r


if __name__ == "__main__":
    tests = (check_calibration_pools_by_prediction,
             check_unscored_detail_rows_do_not_pool,
             check_legacy_weeks_without_detail_fall_back)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"taste_vector tests: {len(tests)}/{len(tests)} passed")
