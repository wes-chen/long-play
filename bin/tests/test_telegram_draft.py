#!/usr/bin/env python3
"""Regression tests for telegram_draft standout_track selection.

top_tracks rows carry no album field, so the old artist-only match let
a completed track from a different album by the same artist be drafted
as the standout album's track. Candidates must be on the album's
tracklist, and the winner is the most-completed track across the whole
4-rollup window, not the first hit in the newest rollup.

Run: python3 bin/tests/test_telegram_draft.py  (stdlib only)
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import telegram_draft


def track(title, artist, pct, hits=1):
    return {"track": title, "artists": [artist],
            "max_progress_pct": pct, "hits": hits}


def stage(weeks, tracklist_titles, slug="artist--album"):
    """weeks: list of top_tracks lists, oldest first."""
    tmp = tempfile.mkdtemp(prefix="lp-telegram-")
    rollups = os.path.join(tmp, "rollups")
    tracklists = os.path.join(tmp, "tracklists")
    os.makedirs(rollups)
    os.makedirs(tracklists)
    for i, top in enumerate(weeks):
        with open(os.path.join(rollups, f"2026-W{40 + i:02d}.json"), "w") as f:
            json.dump({"top_tracks": top}, f)
    if tracklist_titles is not None:
        path = os.path.join(tracklists, slug + ".json")
        with open(path, "w") as f:
            json.dump({"tracks": [{"title": t, "clean_title": t}
                                  for t in tracklist_titles]}, f)
    telegram_draft.ROLLUPS = rollups
    telegram_draft.TRACKLIST_DIR = tracklists


def check_other_album_track_not_picked():
    # A 100%-completed track by the same artist that is not on this
    # album must not beat an on-album completed track.
    stage([[track("Other Album Song", "Artist", 100.0),
            track("On Album", "Artist", 90.0)]],
          ["Opener", "On Album"])
    out = telegram_draft.standout_track("Artist", "Album")
    assert out["title"] == "On Album", out


def check_most_completed_across_window():
    # The newest rollup's completed track (86%) must not shadow an
    # older rollup's more-completed one (99%).
    stage([[track("Deep Cut", "Artist", 99.0)],
           [track("Recent", "Artist", 86.0)]],
          ["Opener", "Deep Cut", "Recent"])
    out = telegram_draft.standout_track("Artist", "Album")
    assert out["title"] == "Deep Cut", out


def check_no_tracklist_no_sampler_guess():
    # Without a tracklist, membership cannot be verified: no sampler
    # pick and no opener, rather than an artist-only guess.
    stage([[track("Anything", "Artist", 100.0)]], None)
    out = telegram_draft.standout_track("Artist", "Album")
    assert out["title"] is None, out


def check_opener_fallback():
    # No completed on-album track: fall back to the opener.
    stage([[track("On Album", "Artist", 50.0)]],
          ["Opener", "On Album"])
    out = telegram_draft.standout_track("Artist", "Album")
    assert out["title"] == "Opener", out


def check_accented_names_match_unaccented():
    # Tracklist carries the accented spellings; the sampler row carries
    # the unaccented ones. The slug norm deletes accented letters
    # ("Jóga" -> "j-ga"), so matching must fold accents first — while
    # the cache filename keeps the legacy slug (bj-rk--homogenic).
    stage([[track("Joga", "Bjork", 95.0)]],
          ["Bachelorette", "Jóga"], slug="bj-rk--homogenic")
    out = telegram_draft.standout_track("Björk", "Homogenic")
    assert out["title"] == "Joga", out
    assert telegram_draft.norm("Björk") == "bj-rk"  # filename slug held


if __name__ == "__main__":
    checks = [v for k, v in sorted(globals().items())
              if k.startswith("check_")]
    for check in checks:
        check()
        print(f"ok {check.__name__}")
    print(f"{len(checks)}/{len(checks)} passed")
