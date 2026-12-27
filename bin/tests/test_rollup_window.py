#!/usr/bin/env python3
"""Regression tests: rollup.py must never clobber the canonical weekly file.

`python3 sampler/rollup.py 1` is the contract's health check. It used to
write its 1-day trailing aggregate straight over rollups/YYYY-Www.json --
the weekly aggregate the engine and capacity model read. Three weekly files
(2026-W39..W41) were found holding 1-day windows because of this.

Rule under test:
- a 7-day run writes the canonical `YYYY-Www.json`;
- any other window writes a sidecar `YYYY-Www.{N}d.json` and leaves the
  canonical file untouched;
- bin/course_wrapped.rollup_implicit() counts canonical files only.

Run: python3 bin/tests/test_rollup_window.py  (stdlib only)
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sampler"))

import rollup
import course_wrapped


def _sample(ts):
    # synthetic row: no real listening data in this repo's tests
    return {
        "ts": ts,
        "playing": True,
        "track_uri": "spotify:track:test000000000000000000001",
        "track": "Test Tone",
        "artists": ["Test Artist"],
        "progress_pct": 50.0,
        "item_type": "track",
    }


def _stage():
    tmp = tempfile.mkdtemp(prefix="rollup-window-")
    now = datetime.now(timezone.utc).isoformat()
    with open(os.path.join(tmp, "samples.jsonl"), "w") as f:
        f.write(json.dumps(_sample(now)) + "\n")
    with open(os.path.join(tmp, "watchlist.json"), "w") as f:
        json.dump({}, f)
    os.makedirs(os.path.join(tmp, "rollups"))
    return tmp


def _run(days, tmp):
    rollup.LOG_FILE = os.path.join(tmp, "samples.jsonl")
    rollup.WATCHLIST = os.path.join(tmp, "watchlist.json")
    rollup.ROLLUP_DIR = os.path.join(tmp, "rollups")
    rollup.CTX_JSON = os.path.join(tmp, "no-ctx.json")  # missing -> no session fit
    old = sys.argv
    sys.argv = ["rollup.py", str(days)]
    try:
        rollup.main()
    finally:
        sys.argv = old
    return sorted(os.listdir(rollup.ROLLUP_DIR))


def check_short_window_writes_sidecar():
    tmp = _stage()
    files = _run(1, tmp)
    assert any(f.endswith(".1d.json") for f in files), files
    canonical = [f for f in files
                 if f.endswith(".json") and not f.endswith("d.json")]
    assert not canonical, files
    print("ok - check_short_window_writes_sidecar")


def check_weekly_window_writes_canonical():
    tmp = _stage()
    files = _run(7, tmp)
    canonical = [f for f in files
                 if f.endswith(".json") and not f.endswith("d.json")]
    assert len(canonical) == 1, files
    print("ok - check_weekly_window_writes_canonical")


def check_short_window_does_not_clobber_canonical():
    tmp = _stage()
    _run(7, tmp)
    canonical = [f for f in os.listdir(os.path.join(tmp, "rollups"))
                 if f.endswith(".json") and not f.endswith("d.json")]
    assert len(canonical) == 1
    before = open(os.path.join(tmp, "rollups", canonical[0])).read()
    _run(1, tmp)
    after = open(os.path.join(tmp, "rollups", canonical[0])).read()
    assert before == after, "short-window run modified the canonical file"
    print("ok - check_short_window_does_not_clobber_canonical")


def check_wrapped_counts_canonical_only():
    tmp = _stage()
    course_wrapped.ROLLUPS_DIR = os.path.join(tmp, "rollups")
    files = _run(7, tmp)
    n_windows, completions = course_wrapped.rollup_implicit()
    assert n_windows == 1, (n_windows, files)
    _run(1, tmp)  # sidecar lands in the same dir
    n_windows, completions = course_wrapped.rollup_implicit()
    assert n_windows == 1, (n_windows, sorted(os.listdir(course_wrapped.ROLLUPS_DIR)))
    print("ok - check_wrapped_counts_canonical_only")


def check_paused_watch_hit_counts_toward_completion():
    # ADV-LP-10: a watched track sampled paused at 95% was played between
    # polls and must reach the album row (capacity already counted it);
    # a paused track under the 10% "started" threshold must not.
    tmp = tempfile.mkdtemp(prefix="rollup-paused-")
    now = datetime.now(timezone.utc).isoformat()
    hit = {"album": "Test Album", "artist": "Test Artist",
           "week": 1, "slot": "anchor"}
    rows = [
        {"ts": now, "playing": False,
         "track_uri": "spotify:track:test000000000000000000001",
         "track": "Test Tone", "artists": ["Test Artist"],
         "progress_pct": 95.0, "item_type": "track", "watch_hit": hit},
        {"ts": now, "playing": False,
         "track_uri": "spotify:track:test000000000000000000002",
         "track": "Queued Tone", "artists": ["Test Artist"],
         "progress_pct": 5.0, "item_type": "track", "watch_hit": hit},
    ]
    with open(os.path.join(tmp, "samples.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(tmp, "watchlist.json"), "w") as f:
        json.dump({
            "albums": {"spotify:album:test": {
                "album": "Test Album", "artist": "Test Artist",
                "week": 1, "slot": "anchor", "track_count": 2}},
            "tracks": {"spotify:track:test000000000000000000001": {
                "album_uri": "spotify:album:test"}},
        }, f)
    os.makedirs(os.path.join(tmp, "rollups"))
    files = _run(7, tmp)
    with open(os.path.join(tmp, "rollups", files[0])) as f:
        roll = json.load(f)
    assert len(roll["albums"]) == 1, roll["albums"]
    a = roll["albums"][0]
    assert a["completed_tracks"] == 1, a
    assert a["completion_pct"] == 50.0, a
    assert a["tracks"] == 1, a  # the 5% paused track is not a listen
    assert a["hits"] == 0, a  # hits stays active-only (replay detection)
    assert roll["n_watch_hits"] == 1, roll["n_watch_hits"]
    print("ok - check_paused_watch_hit_counts_toward_completion")


def check_album_context_row_carries_artist():
    # Album-context rows used to carry an album name with no artist, so
    # implicit-signal consumers keyed on "artist|album" skipped them.
    # The row now carries the first credited artist; a later track whose
    # first credit is a featured artist must not overwrite it.
    tmp = tempfile.mkdtemp(prefix="rollup-album-context-")
    now = datetime.now(timezone.utc).isoformat()
    base = {"ts": now, "playing": True, "progress_pct": 95.0,
            "item_type": "track",
            "album_context_uri": "spotify:album:testcontext",
            "album_context_name": "Test Album"}
    rows = [
        dict(base, track_uri="spotify:track:test000000000000000000001",
             track="Test Tone", artists=["Test Artist", "Guest"]),
        dict(base, track_uri="spotify:track:test000000000000000000002",
             track="Guest Tone", artists=["Guest", "Test Artist"]),
    ]
    with open(os.path.join(tmp, "samples.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(tmp, "watchlist.json"), "w") as f:
        json.dump({}, f)
    os.makedirs(os.path.join(tmp, "rollups"))
    files = _run(7, tmp)
    with open(os.path.join(tmp, "rollups", files[0])) as f:
        roll = json.load(f)
    assert len(roll["albums"]) == 1, roll["albums"]
    a = roll["albums"][0]
    assert a["artist"] == "Test Artist", a
    assert a["album"] == "Test Album", a
    assert a["name"] == "Test Artist — Test Album", a
    print("ok - check_album_context_row_carries_artist")


def check_edition_mismatch_counts_toward_capacity():
    # Capacity counted exact watchlist URIs only, so a play attributed by
    # poll.py's edition name-fallback (different edition, different URI)
    # reached the album row but never capacity touched/started/completed.
    # The same track played via both editions counts once, at max progress.
    tmp = tempfile.mkdtemp(prefix="rollup-edition-capacity-")
    now = datetime.now(timezone.utc).isoformat()
    hit = {"album": "Test Album", "artist": "Test Artist", "week": 1,
           "slot": "anchor", "album_uri": "spotify:album:test",
           "track": "Test Tone"}
    rows = [
        {"ts": now, "playing": True,
         "track_uri": "spotify:track:edition00000000000000001",
         "track": "Test Tone - 2011 Remaster", "artists": ["Test Artist"],
         "progress_pct": 95.0, "item_type": "track",
         "watch_hit": dict(hit, edition_mismatch=True)},
        {"ts": now, "playing": True,
         "track_uri": "spotify:track:test000000000000000000001",
         "track": "Test Tone", "artists": ["Test Artist"],
         "progress_pct": 95.0, "item_type": "track", "watch_hit": hit},
    ]
    with open(os.path.join(tmp, "samples.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(tmp, "watchlist.json"), "w") as f:
        json.dump({
            "albums": {"spotify:album:test": {
                "album": "Test Album", "artist": "Test Artist",
                "week": 1, "slot": "anchor", "track_count": 2}},
            "tracks": {"spotify:track:test000000000000000000001": {
                "album_uri": "spotify:album:test", "track": "Test Tone"},
                       "spotify:track:test000000000000000000002": {
                "album_uri": "spotify:album:test", "track": "Other Tone"}},
        }, f)
    os.makedirs(os.path.join(tmp, "rollups"))
    files = _run(7, tmp)
    with open(os.path.join(tmp, "rollups", files[0])) as f:
        roll = json.load(f)
    cap = roll["capacity"]
    assert cap["albums_touched"] == 1, cap
    assert cap["albums_started"] == 1, cap
    assert cap["tracks_touched"] == 1, cap  # both editions, one track
    assert cap["tracks_completed"] == 1, cap  # 95% edition play counts
    per = list(cap["per_album"].values())[0]
    assert per["max_progress_pct"] == 95.0, per
    # The album row merges editions the same way: one distinct track,
    # 1 of 2 completed (50%), not two URIs at 100%.
    assert len(roll["albums"]) == 1, roll["albums"]
    a = roll["albums"][0]
    assert a["tracks"] == 1, a
    assert a["completed_tracks"] == 1, a
    assert a["completion_pct"] == 50.0, a
    print("ok - check_edition_mismatch_counts_toward_capacity")


def check_completed_track_survives_top_tracks_truncation():
    # top_tracks truncates to 15 and sorted by hits alone, so a completed
    # track sampled once paused (hits=0) fell out of the list whenever 15
    # other tracks had more hits — invisible to completion-ranking
    # consumers. Completed tracks now rank first.
    tmp = tempfile.mkdtemp(prefix="rollup-top-tracks-")
    now = datetime.now(timezone.utc).isoformat()
    rows = []
    for i in range(16):  # 16 tracks, 2 hits each, none completed
        for _ in range(2):
            rows.append({"ts": now, "playing": True,
                         "track_uri": f"spotify:track:filler{i:018d}",
                         "track": f"Filler {i}", "artists": ["Test Artist"],
                         "progress_pct": 50.0, "item_type": "track"})
    rows.append({"ts": now, "playing": False,  # completed, paused only
                 "track_uri": "spotify:track:completed00000000000001",
                 "track": "Completed Tone", "artists": ["Test Artist"],
                 "progress_pct": 95.0, "item_type": "track"})
    with open(os.path.join(tmp, "samples.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(tmp, "watchlist.json"), "w") as f:
        json.dump({}, f)
    os.makedirs(os.path.join(tmp, "rollups"))
    files = _run(7, tmp)
    with open(os.path.join(tmp, "rollups", files[0])) as f:
        roll = json.load(f)
    assert roll["n_completed_tracks"] == 1, roll["n_completed_tracks"]
    top = roll["top_tracks"]
    assert len(top) == 15, len(top)
    assert top[0]["track"] == "Completed Tone", top[:3]
    assert top[0]["hits"] == 0, top[0]
    print("ok - check_completed_track_survives_top_tracks_truncation")


def main():
    for check in (check_short_window_writes_sidecar,
                  check_weekly_window_writes_canonical,
                  check_short_window_does_not_clobber_canonical,
                  check_wrapped_counts_canonical_only,
                  check_paused_watch_hit_counts_toward_completion,
                  check_album_context_row_carries_artist,
                  check_edition_mismatch_counts_toward_capacity,
                  check_completed_track_survives_top_tracks_truncation):
        check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
