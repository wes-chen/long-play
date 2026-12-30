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


def check_unaccented_feedback_joins_accented_tag():
    # Tag keys keep the stored spelling; a feedback row typed without
    # accents (or with a plain hyphen for an en-dash title) must still
    # count instead of being silently dropped from the vector.
    d = tempfile.mkdtemp(prefix="lp-taste-vector-")
    taste_vector.LOG = os.path.join(d, "listening-log.md")
    with open(taste_vector.LOG, "w") as f:
        f.write("| 4 | Homogenic | Bjork | adventurous | loved | chat | 1.0 | 2026-01-01 |\n")
        f.write("| 5 | Selected Ambient Works 85-92 | Aphex Twin | anchor | played | chat | 1.0 | 2026-01-01 |\n")
    tags = {"björk|homogenic": {"genre": "electronic"},
            "aphex twin|selected ambient works 85–92": {"genre": "ambient"}}
    scores, weights, n = taste_vector.explicit_feedback(tags)
    assert n == 2, (n, dict(scores))
    assert scores["electronic"] == 1.0 and scores["ambient"] == 0.4, dict(scores)


def check_unaccented_rollup_row_joins_accented_tag():
    d = tempfile.mkdtemp(prefix="lp-taste-vector-")
    taste_vector.ROLLUPS = d
    with open(os.path.join(d, "2026-W01.json"), "w") as f:
        json.dump({"albums": [{"artist": "Bjork", "album": "Homogenic",
                               "tracks": 10, "completed_tracks": 10,
                               "watchlist_track_count": 10,
                               "max_progress_pct": 100, "hits": 10}]}, f)
    tags = {"björk|homogenic": {"genre": "electronic"}}
    scores, weights, n_albums, pending = taste_vector.implicit_signals(tags)
    assert n_albums == 1, (n_albums, dict(scores))
    assert scores["electronic"] > 0, dict(scores)


def check_legacy_weeks_without_detail_fall_back():
    # Weeks scored before detail was stored still produce a mean.
    r = run_calibration({"1": {"accuracy": 0.8}, "2": {"accuracy": 0.4}})
    assert r["mean_accuracy"] == 0.6, r
    assert r["predictions_scored"] == 0, r


if __name__ == "__main__":
    tests = (check_calibration_pools_by_prediction,
             check_unscored_detail_rows_do_not_pool,
             check_unaccented_feedback_joins_accented_tag,
             check_unaccented_rollup_row_joins_accented_tag,
             check_legacy_weeks_without_detail_fall_back)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"taste_vector tests: {len(tests)}/{len(tests)} passed")
