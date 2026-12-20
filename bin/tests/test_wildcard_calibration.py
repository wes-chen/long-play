#!/usr/bin/env python3
"""Regression tests for wildcard_calibration.py.

The calibration judges whether the 2.0 wild-card reaction weight is
earned, so the signal comparison must use raw (unweighted) reaction
scores. Wild-card log rows already carry weight 2.0; comparing weighted
scores bakes the answer in — equal raw signal read as a 2.0x ratio and
always suggested raising the weight to 2.5x, and the 1.5x suggestion
was unreachable unless wild-card raw signal fell below 0.4x curated.

Run: python3 bin/tests/test_wildcard_calibration.py  (stdlib only)
"""
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import wildcard_calibration


def run_report(anchor_reaction, wild_reaction, weeks=4):
    lines = ["# listening log", "", "## Weekly log"]
    for w in range(1, weeks + 1):
        lines.append(
            f"| {w:02d} | Anchor Album {w} | Artist A | anchor | "
            f"{anchor_reaction} | chat | 1.0 | 2026-01-0{w} |")
        lines.append(
            f"| {w:02d} | Wild Album {w} | Artist B | wild card | "
            f"{wild_reaction} | chat | 2.0 | 2026-01-0{w} |")
    d = tempfile.mkdtemp(prefix="lp-wildcard-")
    log_path = os.path.join(d, "listening-log.md")
    with open(log_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    wildcard_calibration.LOG = log_path
    wildcard_calibration.OUT = os.path.join(d, "wildcard-calibration.json")
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        wildcard_calibration.main()
    finally:
        sys.stdout = old
    return json.loads(buf.getvalue())


def check_equal_raw_signal_keeps_weight():
    # Both slots loved: raw signal identical, ratio must be 1.0 even
    # though wild-card rows carry weight 2.0.
    r = run_report("loved", "loved")
    assert r["status"] == "ok", r
    assert r["recommendation"]["ratio"] == 1.0, r["recommendation"]
    assert r["recommendation"]["suggested_weight"] == 2.0, r["recommendation"]
    assert r["slots"]["wild_card"]["mean_abs_raw_score"] == 1.0, r["slots"]
    assert r["slots"]["wild_card"]["mean_abs_score"] == 2.0, r["slots"]


def check_stronger_raw_signal_suggests_raise():
    # Wild bounced off (raw 1.0) vs curated played (raw 0.4): ratio 2.5.
    r = run_report("played", "bounced off")
    assert r["recommendation"]["ratio"] == 2.5, r["recommendation"]
    assert r["recommendation"]["suggested_weight"] == 2.5, r["recommendation"]


def check_weaker_raw_signal_suggests_lower():
    # Wild played (raw 0.4) vs curated loved (raw 1.0): ratio 0.4.
    r = run_report("loved", "played")
    assert r["recommendation"]["ratio"] == 0.4, r["recommendation"]
    assert r["recommendation"]["suggested_weight"] == 1.5, r["recommendation"]


if __name__ == "__main__":
    tests = (check_equal_raw_signal_keeps_weight,
             check_stronger_raw_signal_suggests_raise,
             check_weaker_raw_signal_suggests_lower)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"wildcard calibration tests: {len(tests)}/{len(tests)} passed")
