#!/usr/bin/env python3
"""Regression tests: rollup consumers must read canonical weekly files only.

`rollup.py 1` health checks write window-suffixed sidecars
(YYYY-Www.1d.json) next to the canonical YYYY-Www.json. Consumers that
globbed every *.json double-counted the overlapping window in the taste
vector and let sidecars crowd canonical weeks out of "last 4 rollups"
windows. bin/course_wrapped.py already filtered; taste_vector,
taste_blend, and telegram_draft now do the same.

Run: python3 bin/tests/test_canonical_rollups.py  (stdlib only)
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import taste_blend
import taste_vector
import telegram_draft

ALBUM_ROW = {"name": "Test Artist — Test Album", "tracks": 4,
             "completed_tracks": 4, "max_progress_pct": 95.0, "hits": 4}
TAGS = {"test artist|test album": {"genre": "test-genre"}}


def _stage():
    tmp = tempfile.mkdtemp(prefix="canonical-rollups-")
    roll = {"albums": [ALBUM_ROW],
            "top_tracks": [{"track": "Test Tone", "artists": ["Test Artist"],
                            "max_progress_pct": 95.0}]}
    for name in ("2026-W50.json", "2026-W50.1d.json",
                 "2026-W49.json", "2026-W49.1d.json",
                 "2026-W48.json", "2026-W47.json", "2026-W46.json"):
        with open(os.path.join(tmp, name), "w") as f:
            json.dump(roll, f)
    for mod in (taste_vector, taste_blend, telegram_draft):
        mod.ROLLUPS = tmp
    return tmp


def check_helpers_filter_sidecars():
    _stage()
    for mod in (taste_vector, taste_blend, telegram_draft):
        names = [os.path.basename(p) for p in mod.canonical_rollups()]
        assert names == ["2026-W46.json", "2026-W47.json", "2026-W48.json",
                         "2026-W49.json", "2026-W50.json"], (mod.__name__, names)
        newest = [os.path.basename(p)
                  for p in mod.canonical_rollups(reverse=True)[:4]]
        assert newest == ["2026-W50.json", "2026-W49.json",
                          "2026-W48.json", "2026-W47.json"], (mod.__name__, newest)
    print("ok - check_helpers_filter_sidecars")


def check_implicit_signals_count_each_week_once():
    _stage()
    scores, weights, n_albums, _ = taste_vector.implicit_signals(TAGS)
    # 5 canonical weeks, not 7 files: sidecars must not double-count.
    assert n_albums == 5, n_albums
    assert weights["test-genre"] == 5 * 0.5, dict(weights)
    print("ok - check_implicit_signals_count_each_week_once")


def check_completion_ratio_uses_watchlist_track_count():
    # 1 completed of 1 touched on a 10-track assigned album is 10%
    # completion (score 0.1 * 0.8 * 0.5 weight = 0.04), not 100% (0.4).
    tmp = tempfile.mkdtemp(prefix="completion-denom-")
    row = {"name": "Test Artist — Test Album", "tracks": 1,
           "watchlist_track_count": 10, "completed_tracks": 1,
           "max_progress_pct": 95.0, "hits": 1}
    with open(os.path.join(tmp, "2026-W50.json"), "w") as f:
        json.dump({"albums": [row]}, f)
    taste_vector.ROLLUPS = tmp
    scores, weights, n_albums, _ = taste_vector.implicit_signals(TAGS)
    assert n_albums == 1, n_albums
    assert abs(scores["test-genre"] - 0.04) < 1e-9, dict(scores)
    print("ok - check_completion_ratio_uses_watchlist_track_count")


def check_implicit_signals_prefer_structured_artist_album():
    # Structured artist/album fields win over parsing the display name:
    # an artist name containing a spaced dash mis-splits as
    # "Test" / "Artist — Test Album" and would miss the tag lookup.
    tmp = tempfile.mkdtemp(prefix="structured-row-")
    row = {"name": "Test - Artist — Test Album",
           "artist": "Test - Artist", "album": "Test Album",
           "tracks": 4, "completed_tracks": 4,
           "max_progress_pct": 95.0, "hits": 4}
    with open(os.path.join(tmp, "2026-W50.json"), "w") as f:
        json.dump({"albums": [row]}, f)
    taste_vector.ROLLUPS = tmp
    tags = {"test - artist|test album": {"genre": "test-genre"}}
    scores, weights, n_albums, _ = taste_vector.implicit_signals(tags)
    assert n_albums == 1, n_albums
    assert scores["test-genre"] > 0, dict(scores)
    print("ok - check_implicit_signals_prefer_structured_artist_album")


def main():
    check_helpers_filter_sidecars()
    check_implicit_signals_count_each_week_once()
    check_completion_ratio_uses_watchlist_track_count()
    check_implicit_signals_prefer_structured_artist_album()
    return 0


if __name__ == "__main__":
    sys.exit(main())
