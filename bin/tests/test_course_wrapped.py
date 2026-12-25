#!/usr/bin/env python3
"""Regression tests for course_wrapped.py prediction accuracy pooling.

The Wrapped's M4 line must pool by prediction, like predictions.py
--accuracy and taste_vector.py: averaging per-week accuracies weights
a week with one scored prediction the same as a full five-prediction
week. Blind week keys are strings and must sort numerically.

Run: python3 bin/tests/test_course_wrapped.py  (stdlib only)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import course_wrapped


def week(accuracy, scores, blind=False):
    return {"blind": blind, "accuracy": accuracy,
            "detail": [{"score": s} for s in scores]}


def check_accuracy_pools_by_prediction():
    # Week 2: one scored prediction, hit. Week 10: five scored, all
    # missed. Pooled accuracy is 1/6 (17%), not the per-week mean 50%.
    line = course_wrapped.prediction_accuracy_line({
        "2": week(1.0, [1.0]),
        "10": week(0.0, [0.0] * 5, blind=True),
    })
    assert line.startswith("17% mean accuracy across 6 predictions"), line
    assert "blind weeks: 10" in line, line


def check_unscored_rows_and_blind_sort():
    # Unscored detail rows (score None) are skipped, not zeroed; blind
    # weeks sort numerically ("2" before "10", not after "1").
    line = course_wrapped.prediction_accuracy_line({
        "10": week(0.5, [1.0, None, 0.0], blind=True),
        "2": week(1.0, [1.0], blind=True),
    })
    assert line.startswith("67% mean accuracy across 3 predictions"), line
    assert "blind weeks: 2, 10" in line, line


def check_legacy_fallback_and_unscored():
    # Weeks scored before detail was stored fall back to the per-week
    # mean; no scored weeks returns None (caller keeps "pending").
    line = course_wrapped.prediction_accuracy_line({
        "1": {"blind": False, "accuracy": 0.8},
        "2": {"blind": False, "accuracy": 0.4},
    })
    assert line.startswith("60% mean accuracy across 2 scored weeks"), line
    assert course_wrapped.prediction_accuracy_line(
        {"1": {"blind": False, "accuracy": None}}) is None


if __name__ == "__main__":
    tests = (check_accuracy_pools_by_prediction,
             check_unscored_rows_and_blind_sort,
             check_legacy_fallback_and_unscored)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"course_wrapped tests: {len(tests)}/{len(tests)} passed")
