#!/usr/bin/env python3
"""Regression tests: bin/album_tracks.py must verify album identity.

On 2026-10-05 the resolver cached Section.80's tracklist under the
To Pimp A Butterfly slug: resolve() picked the first search result whose
subtitle contained the artist, falling back to items[0], and never checked
the album title. A mislabeled cache poisons guided cues, duration profiles,
and watchlist mapping downstream.

Rule under test:
- resolve() only accepts a result whose artist AND album title match;
  a same-artist different-album result is refused, never cached;
- artist matching is word-boundary, not substring: "Ride" must not match
  "Jaded Juice Riders";
- the fetched experience's album title is re-verified before the cache
  is written; mismatch fails loudly instead of caching;
- a cache hit never touches the network;
- --force re-resolves and overwrites an existing cache through the same
  verified path, and a failed re-resolve leaves the cache untouched.

Run: python3 bin/tests/test_album_tracks.py  (stdlib only)
"""
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import album_tracks


def _item(title, subtitle, uri):
    return {"title": title, "subtitle": subtitle, "spotify_uri": uri,
            "spotify_url": "https://open.spotify.com/album/x",
            "is_explicit": False}


def _search(*items):
    return json.dumps({"ok": True, "sections": [{"items": list(items)}]})


def _exp(title, track="Track One"):
    return {"ok": True, "title": title,
            "sections": [{"items": [{"title": track, "duration_ms": 180000,
                                     "spotify_uri": "spotify:track:1",
                                     "spotify_url": "u1"}]}]}


class _R:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


def _mock(search_json, exp):
    def fake(*args):
        if "search" in args:
            return _R(stdout=search_json)
        if "experience" in args:
            return _R(stdout=json.dumps(exp))
        raise AssertionError("unexpected command: %r" % (args,))
    return fake


def _patch_sh(fn):
    real = album_tracks.sh
    album_tracks.sh = fn
    return real


def check_picks_title_match_not_first_artist_match():
    # The Oct-5 incident: Section.80 ranks first for the TPAB query.
    # The resolver must skip it and take the title-matching result.
    items = _search(
        _item("Section.80", "Kendrick Lamar", "spotify:album:section80"),
        _item("To Pimp A Butterfly", "Kendrick Lamar", "spotify:album:tpab"),
    )
    real = _patch_sh(_mock(items, _exp("To Pimp A Butterfly")))
    try:
        (uri, url, tracks), err = album_tracks.resolve(
            "Kendrick Lamar", "To Pimp A Butterfly")
    finally:
        album_tracks.sh = real
    assert err is None, err
    assert uri == "spotify:album:tpab", uri
    assert len(tracks) == 1
    print("ok - check_picks_title_match_not_first_artist_match")


def check_no_title_match_fails_loudly_and_writes_nothing():
    items = _search(
        _item("To Pimp A Butterfly", "Kendrick Lamar", "spotify:album:tpab"),
        _item("DAMN.", "Kendrick Lamar", "spotify:album:damn"),
    )
    tmp = tempfile.mkdtemp()
    real_cache, real_sh = album_tracks.CACHE, _patch_sh(
        _mock(items, _exp("To Pimp A Butterfly")))
    album_tracks.CACHE = tmp
    old_argv = sys.argv
    sys.argv = ["album_tracks.py", "Kendrick Lamar", "Section.80"]
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                album_tracks.main()
            except SystemExit as e:
                assert e.code == 1, e.code
            else:
                raise AssertionError("main() did not exit(1)")
        out = json.loads(buf.getvalue())
        assert "no album title match" in out["error"], out
        assert os.listdir(tmp) == [], os.listdir(tmp)
    finally:
        album_tracks.CACHE = real_cache
        album_tracks.sh = real_sh
        sys.argv = old_argv
    print("ok - check_no_title_match_fails_loudly_and_writes_nothing")


def check_deluxe_suffix_accepted():
    # "Deluxe" editions are the same album; substring rule must accept them.
    items = _search(
        _item("good kid, m.A.A.d city (Deluxe)", "Kendrick Lamar",
              "spotify:album:gkmc-deluxe"),
    )
    real = _patch_sh(_mock(items, _exp("good kid, m.A.A.d city (Deluxe)")))
    try:
        (uri, url, tracks), err = album_tracks.resolve(
            "Kendrick Lamar", "good kid, m.A.A.d city")
    finally:
        album_tracks.sh = real
    assert err is None, err
    assert uri == "spotify:album:gkmc-deluxe", uri
    print("ok - check_deluxe_suffix_accepted")


def check_substring_artist_not_matched():
    # Nov 2026 incident: "Ride" matched "Jaded Juice Riders" by substring
    # and a stranger's album was cached under the Ride slug. The resolver
    # must skip the substring artist and take the word-boundary match.
    items = _search(
        _item("Nowhere", "Jaded Juice Riders", "spotify:album:riders"),
        _item("Nowhere", "Ride", "spotify:album:nowhere"),
    )
    real = _patch_sh(_mock(items, _exp("Nowhere")))
    try:
        (uri, url, tracks), err = album_tracks.resolve("Ride", "Nowhere")
    finally:
        album_tracks.sh = real
    assert err is None, err
    assert uri == "spotify:album:nowhere", uri
    print("ok - check_substring_artist_not_matched")


def check_substring_artist_only_fails_loudly():
    # When the only title match carries the artist as a substring of
    # another name, there is no artist match at all: fail, never cache.
    items = _search(
        _item("Nowhere", "Jaded Juice Riders", "spotify:album:riders"),
    )
    real = _patch_sh(_mock(items, _exp("Nowhere")))
    try:
        result, err = album_tracks.resolve("Ride", "Nowhere")
    finally:
        album_tracks.sh = real
    assert result is None, result
    assert "no album title match" in err, err
    print("ok - check_substring_artist_only_fails_loudly")


def check_sequel_album_refused():
    # Nov 30 2026 Week 10 poisoning: the old substring rule accepted
    # "KicK iiii" for "Kick I" ("kick-i" in "kick-iiii"). A sequel is a
    # different record; with only the sequel present the resolve must
    # fail loudly, never cache the wrong album.
    items = _search(
        _item("KicK iiii", "Arca", "spotify:album:kick-iiii"),
    )
    real = _patch_sh(_mock(items, _exp("KicK iiii")))
    try:
        result, err = album_tracks.resolve("Arca", "Kick I")
    finally:
        album_tracks.sh = real
    assert result is None, result
    assert "no album title match" in err, err
    print("ok - check_sequel_album_refused")


def check_experience_title_mismatch_refused():
    # Even if the search pick were wrong, the experience re-check catches it.
    items = _search(
        _item("Section.80", "Kendrick Lamar", "spotify:album:section80"),
    )
    # Search matches Section.80 honestly; experience returns another album.
    real = _patch_sh(_mock(items, _exp("To Pimp A Butterfly")))
    try:
        result, err = album_tracks.resolve("Kendrick Lamar", "Section.80")
    finally:
        album_tracks.sh = real
    assert result is None, result
    assert "does not match" in err, err
    print("ok - check_experience_title_mismatch_refused")


def check_cache_hit_never_calls_api():
    tmp = tempfile.mkdtemp()
    slug = album_tracks.slug("Kendrick Lamar", "To Pimp A Butterfly")
    with open(os.path.join(tmp, slug + ".json"), "w") as f:
        json.dump({"tracks": [{"n": 1, "title": "t"}]}, f)

    def boom(*args):
        raise AssertionError("network touched on cache hit: %r" % (args,))

    real_cache, real_sh = album_tracks.CACHE, _patch_sh(boom)
    album_tracks.CACHE = tmp
    old_argv = sys.argv
    sys.argv = ["album_tracks.py", "Kendrick Lamar", "To Pimp A Butterfly"]
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            album_tracks.main()
        out = json.loads(buf.getvalue())
        assert out["tracks"] == 1 and out["cached"].endswith(slug + ".json"), out
    finally:
        album_tracks.CACHE = real_cache
        album_tracks.sh = real_sh
        sys.argv = old_argv
    print("ok - check_cache_hit_never_calls_api")


def check_force_reresolves_existing_cache():
    # The Nov 9 Settle incident: a poisoned cache could only be repaired
    # by moving the file aside, because a cache hit short-circuits.
    # --force must re-resolve through the verified path and overwrite it.
    tmp = tempfile.mkdtemp()
    slug = album_tracks.slug("Kendrick Lamar", "To Pimp A Butterfly")
    path = os.path.join(tmp, slug + ".json")
    with open(path, "w") as f:
        json.dump({"tracks": [{"n": 1, "title": "old"}],
                   "spotify_uri": "spotify:album:old"}, f)
    items = _search(
        _item("To Pimp A Butterfly", "Kendrick Lamar", "spotify:album:tpab"))
    real_cache, real_sh = album_tracks.CACHE, _patch_sh(
        _mock(items, _exp("To Pimp A Butterfly")))
    album_tracks.CACHE = tmp
    old_argv = sys.argv
    sys.argv = ["album_tracks.py", "--force",
                "Kendrick Lamar", "To Pimp A Butterfly"]
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            album_tracks.main()
        out = json.loads(buf.getvalue())
        assert out["tracks"] == 1, out
        assert out.get("uri") == "spotify:album:tpab", out
        with open(path) as f:
            fresh = json.load(f)
        assert fresh["spotify_uri"] == "spotify:album:tpab", fresh
        assert fresh["tracks"][0]["title"] == "Track One", fresh
    finally:
        album_tracks.CACHE = real_cache
        album_tracks.sh = real_sh
        sys.argv = old_argv
    print("ok - check_force_reresolves_existing_cache")


def check_force_failure_leaves_cache_untouched():
    # A failed re-resolve must not clobber the cache it was meant to fix:
    # the write happens only after a successful resolve.
    tmp = tempfile.mkdtemp()
    slug = album_tracks.slug("Kendrick Lamar", "Section.80")
    path = os.path.join(tmp, slug + ".json")
    with open(path, "w") as f:
        json.dump({"tracks": [{"n": 1, "title": "kept"}],
                   "spotify_uri": "spotify:album:kept"}, f)
    before = open(path, "rb").read()
    items = _search(
        _item("To Pimp A Butterfly", "Kendrick Lamar", "spotify:album:tpab"))
    real_cache, real_sh = album_tracks.CACHE, _patch_sh(
        _mock(items, _exp("To Pimp A Butterfly")))
    album_tracks.CACHE = tmp
    old_argv = sys.argv
    sys.argv = ["album_tracks.py", "--force", "Kendrick Lamar", "Section.80"]
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                album_tracks.main()
            except SystemExit as e:
                assert e.code == 1, e.code
            else:
                raise AssertionError("main() did not exit(1)")
        out = json.loads(buf.getvalue())
        assert "no album title match" in out["error"], out
        assert open(path, "rb").read() == before
    finally:
        album_tracks.CACHE = real_cache
        album_tracks.sh = real_sh
        sys.argv = old_argv
    print("ok - check_force_failure_leaves_cache_untouched")


def main():
    for check in (check_picks_title_match_not_first_artist_match,
                  check_no_title_match_fails_loudly_and_writes_nothing,
                  check_deluxe_suffix_accepted,
                  check_substring_artist_not_matched,
                  check_substring_artist_only_fails_loudly,
                  check_sequel_album_refused,
                  check_experience_title_mismatch_refused,
                  check_cache_hit_never_calls_api,
                  check_force_reresolves_existing_cache,
                  check_force_failure_leaves_cache_untouched):
        check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
