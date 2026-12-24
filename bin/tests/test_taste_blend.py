#!/usr/bin/env python3
"""Regression tests for taste_blend his_recent_tracks ranking.

The blend's recent-listening side must aggregate the last 4 canonical
weekly rollups before ranking. Returning the first n tracks of the
newest rollup meant older weeks were never consulted, a track sampled
at a few percent ranked the same as a completed one, and dedupe by
title alone collapsed same-title tracks by different artists. Those
tracks also feed the overlap-artist signal, so poll noise must not
rank as listening.

Run: python3 bin/tests/test_taste_blend.py  (stdlib only)
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import taste_blend


def track(title, artist, pct, hits=1):
    return {"track": title, "artists": [artist],
            "max_progress_pct": pct, "hits": hits}


def stage(weeks):
    """weeks: list of top_tracks lists, oldest first."""
    tmp = tempfile.mkdtemp(prefix="lp-taste-blend-")
    for i, top in enumerate(weeks):
        with open(os.path.join(tmp, f"2026-W{40 + i:02d}.json"), "w") as f:
            json.dump({"top_tracks": top}, f)
    taste_blend.ROLLUPS = tmp


def check_aggregates_across_weeks_completed_first():
    # Newest week alone has 5 tracks, none completed; an older week's
    # completed track must still rank first, and a track heard in
    # three weeks must outrank one-week tracks.
    stage([
        [track("Old Completed", "A", 95.0), track("Repeat", "B", 40.0)],
        [track("Repeat", "B", 55.0)],
        [track("Repeat", "B", 60.0, hits=2)],
        [track(f"New {i}", "C", 50.0) for i in range(5)],
    ])
    out = taste_blend.his_recent_tracks(5)
    titles = [t["title"] for t in out]
    assert titles[0] == "Old Completed", titles
    assert titles[1] == "Repeat", titles
    repeat = out[1]
    assert repeat["weeks_seen"] == 3, repeat
    assert repeat["hits"] == 4, repeat
    assert repeat["max_progress_pct"] == 60.0, repeat


def check_unstarted_tracks_excluded():
    # Below the 10% started floor in every week: poll noise, not
    # listening. A later week reaching the floor rescues the track,
    # and max progress is the best week, not the newest.
    stage([
        [track("Queued", "A", 3.0, hits=9),
         track("Rescued", "B", 96.0)],
        [track("Queued", "A", 5.0, hits=9),
         track("Rescued", "B", 20.0)],
    ])
    out = taste_blend.his_recent_tracks(5)
    assert [t["title"] for t in out] == ["Rescued"], out
    assert out[0]["max_progress_pct"] == 96.0, out


def check_same_title_different_artists_kept():
    stage([[track("Intro", "A", 90.0), track("Intro", "B", 92.0)]])
    out = taste_blend.his_recent_tracks(5)
    assert len(out) == 2, out
    assert {t["artists"][0] for t in out} == {"A", "B"}, out


if __name__ == "__main__":
    tests = (check_aggregates_across_weeks_completed_first,
             check_unstarted_tracks_excluded,
             check_same_title_different_artists_kept)
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"taste_blend tests: {len(tests)}/{len(tests)} passed")
