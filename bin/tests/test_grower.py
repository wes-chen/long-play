#!/usr/bin/env python3
"""Regression tests for grower.py name matching.

Queue entries keep the stored spelling; a log row or command typed
without accents (or with a plain hyphen for an en dash) must still
join, or a second bounce re-enters the queue against the once-ever
rule and mark/record report the entry missing.

Run: python3 bin/tests/test_grower.py  (stdlib only)
"""
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import grower


def run_quiet(fn, *args):
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        fn(*args)
    finally:
        sys.stdout = old
    return buf.getvalue()


def fresh(log_text):
    d = tempfile.mkdtemp(prefix="lp-grower-")
    grower.LOG = os.path.join(d, "listening-log.md")
    grower.STATE = os.path.join(d, "grower-state.json")
    with open(grower.LOG, "w") as f:
        f.write(log_text)


def check_unaccented_second_bounce_does_not_reenter():
    # First bounce stored accented; the second-chance bounce typed
    # unaccented is the same album and must stay terminal.
    fresh("## Weekly log\n\n"
          "| 3 | Homogenic | Björk | anchor | bounced off | chat | 2.0 | 2026-01-01 |\n"
          "| 7 | Homogenic | Bjork | anchor | bounced off | chat | 2.0 | 2026-02-01 |\n")
    r = json.loads(run_quiet(grower.scan))
    assert r == {"added": 1, "queue_size": 1}, r
    r = json.loads(run_quiet(grower.scan))
    assert r == {"added": 0, "queue_size": 1}, r


def check_mark_requeued_unaccented_finds_accented():
    fresh("## Weekly log\n\n"
          "| 3 | Homogenic | Björk | anchor | bounced off | chat | 2.0 | 2026-01-01 |\n")
    run_quiet(grower.scan)
    r = json.loads(run_quiet(grower.mark_requeued, "3", "Bjork", "Homogenic"))
    assert "marked" in r, r
    assert grower.load_state()["queue"][0]["requeued"] is True


def check_record_second_dash_variant_finds_entry():
    fresh("## Weekly log\n\n"
          "| 3 | Selected Ambient Works 85–92 | Aphex Twin | adventurous | bounced off | chat | 1.0 | 2026-01-01 |\n")
    run_quiet(grower.scan)
    r = json.loads(run_quiet(grower.record_second, "3", "Aphex Twin",
                             "Selected Ambient Works 85-92", "loved"))
    assert r.get("grower") is True, r


if __name__ == "__main__":
    tests = (check_unaccented_second_bounce_does_not_reenter,
             check_mark_requeued_unaccented_finds_accented,
             check_record_second_dash_variant_finds_entry)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"grower tests: {len(tests)}/{len(tests)} passed")
