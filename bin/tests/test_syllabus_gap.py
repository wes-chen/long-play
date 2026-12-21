#!/usr/bin/env python3
"""Regression tests for syllabus_gap.py repeat-artist audit.

The audit counted artist+album pairs, so it only caught the same album
scheduled twice. A repeat artist with different albums — the coverage
question the section claims to answer — was invisible, and a 3x artist
with one repeated album read as 2x.

Run: python3 bin/tests/test_syllabus_gap.py  (stdlib only)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import syllabus_gap


def check_repeat_artist_different_albums():
    picks = [
        (1, "Artist A", "First", "anchor"),
        (2, "Artist B", "Only", "anchor"),
        (5, "Artist A", "Second", "adventurous"),
        (9, "Artist A", "First", "wild_card"),
    ]
    repeats = syllabus_gap.repeat_artists(picks)
    assert repeats == [("Artist A", 3, [(1, "First"), (5, "Second"),
                                         (9, "First")])], repeats


def check_case_and_spacing_variants_merge():
    picks = [
        (1, "Artist A", "First", "anchor"),
        (3, "artist  a", "Second", "anchor"),
        (4, "Artist B", "Only", "anchor"),
    ]
    repeats = syllabus_gap.repeat_artists(picks)
    assert len(repeats) == 1 and repeats[0][1] == 2, repeats


def check_no_repeats():
    picks = [(1, "Artist A", "First", "anchor"),
             (2, "Artist B", "Second", "anchor")]
    assert syllabus_gap.repeat_artists(picks) == []


if __name__ == "__main__":
    tests = (check_repeat_artist_different_albums,
             check_case_and_spacing_variants_merge,
             check_no_repeats)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"syllabus gap tests: {len(tests)}/{len(tests)} passed")
