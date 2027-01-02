#!/usr/bin/env python3
"""M8: monthly taste-blend — DRAFTING MECHANISM ONLY.

Blends his recent listening with a friend's or artist's playlist into a
shared 10-track mix. DRAFT ONLY — nothing is sent, no playlist is created;
the draft is surfaced in chat for Wesley's approval, and he sends it
himself.

His side (real data): top tracks from the last 4 sampler rollups +
loved albums from the listening log.
Their side: a source playlist named in
~/workspace/goals/album-recommender-music-digest/hidden_files/taste-blend-source.json
{"type": "friend"|"artist", "name": "...", "playlist_uri": "spotify:playlist:..."}.
STUBBED until Wesley names a friend's playlist or picks an artist —
the draft says so plainly.

Overlap: shared artists between his recent listening and the source feed
hidden_files/taste-blend-overlap.json, which the M2 taste vector reads as
a weak artist-affinity signal.

Shared schema (producer here, consumer bin/taste_vector.py::blend_affinity):
  {"ts": "<utc iso>", "artists": ["<accent-folded lowercased artist>", ...],
   "note": "weak artist-affinity signal for the M2 taste vector"}
The taste vector weights each overlap artist 0.05x. Missing or
unreadable overlap degrades gracefully (empty affinity, noted) — a draft
never requires it. Verified 2026-09-26: writer and reader use the same
schema and path; no publishing happens (draft-only).
"""
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from album_match import fold_accents

GOAL = os.path.expanduser("~/workspace/goals/album-recommender-music-digest")
ROLLUPS = os.path.join(GOAL, "hidden_files", "sampler", "rollups")
SOURCE = os.path.join(GOAL, "hidden_files", "taste-blend-source.json")
DRAFTS = os.path.join(GOAL, "hidden_files", "taste-blend-drafts.md")
OVERLAP = os.path.join(GOAL, "hidden_files", "taste-blend-overlap.json")

# Canonical weekly rollups only (YYYY-Www.json). Window-suffixed sidecars
# (YYYY-Www.Nd.json, e.g. `rollup.py 1` health checks) overlap the canonical
# window, so counting them double-counts the same listening.
CANONICAL_ROLLUP_RE = re.compile(r"\d{4}-W\d{2}\.json$")


def canonical_rollups(reverse=False):
    return sorted(
        (p for p in glob.glob(os.path.join(ROLLUPS, "*.json"))
         if CANONICAL_ROLLUP_RE.search(os.path.basename(p))),
        reverse=reverse)


COMPLETION_PCT = 85.0  # same threshold sampler/rollup.py calls completed
STARTED_PCT = 10.0     # L12 "started" floor: below this is poll-window noise


def norm(s):
    # Fold accents and dash/quote variants: rollup rows and source
    # playlist credits do not always spell a name the same way
    # ("Björk" vs "Bjork", "85–92" vs "85-92"). Plain lowercasing split
    # one track into two aggregation entries across weeks and missed
    # the overlap artist entirely, weakening the taste-vector signal.
    s = fold_accents(s or "")
    for variant, plain in (("–", "-"), ("—", "-"), ("−", "-"),
                           ("’", "'"), ("‘", "'")):
        s = s.replace(variant, plain)
    return " ".join(s.strip().lower().split())


def overlap_artists(his, theirs):
    """Artists present on both sides, accent-folded (see norm)."""
    his_artists = {norm(a) for t in his for a in t["artists"] if a}
    their_artists = {norm(a) for t in theirs for a in t["artists"] if a}
    return his_artists & their_artists


def his_recent_tracks(n=5):
    """Top tracks across the last 4 canonical weekly rollups.

    Aggregates every rollup in the window before ranking: completed
    tracks (>=85% max progress) first, then tracks heard in more
    distinct weeks, then total sample hits, then max progress. The
    previous version returned the first n tracks of the newest rollup,
    so older weeks were never consulted when the newest had n tracks,
    a track sampled at a few percent ranked the same as a completed
    one, and dedupe by title alone collapsed same-title tracks by
    different artists. Tracks that never reached the 10% started
    floor in any week are excluded — a queued track sampled near 0%
    is not listening and must not feed the overlap signal.
    """
    agg = {}
    for recency, path in enumerate(canonical_rollups(reverse=True)[:4]):
        try:
            with open(path) as f:
                roll = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        for t in roll.get("top_tracks", []):
            title = (t.get("track") or "").strip()
            if not title:
                continue
            artists = t.get("artists") or []
            key = (norm(title),
                   tuple(norm(a) for a in artists if a))
            entry = agg.get(key)
            if entry is None:
                entry = agg[key] = {
                    "title": title, "artists": artists,
                    "max_progress_pct": None, "hits": 0,
                    "weeks_seen": 0, "_weeks": set(), "_recency": recency,
                    "source": "his recent listening (sampler)",
                }
            pct = t.get("max_progress_pct")
            if pct is not None and (entry["max_progress_pct"] is None
                                    or pct > entry["max_progress_pct"]):
                entry["max_progress_pct"] = pct
            entry["hits"] += t.get("hits") or 0
            entry["_weeks"].add(recency)
            entry["weeks_seen"] = len(entry["_weeks"])

    def rank(e):
        pct = e["max_progress_pct"] or 0
        return (pct >= COMPLETION_PCT, e["weeks_seen"], e["hits"],
                pct, -e["_recency"])

    ranked = sorted(
        (e for e in agg.values()
         if (e["max_progress_pct"] or 0) >= STARTED_PCT),
        key=rank, reverse=True)
    out = []
    for e in ranked[:n]:
        e = dict(e)
        del e["_recency"], e["_weeks"]
        out.append(e)
    return out


def source_tracks(uri, n=5):
    """Fetch up to n tracks from the source playlist via spotify-api."""
    r = subprocess.run(["spotify-api", "experience", "--id", uri],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return None, f"spotify-api failed: {r.stderr.strip()[:150]}"
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None, "non-JSON response"
    out = []
    for section in data.get("sections", []):
        for it in section.get("items", []):
            if it.get("title") and it.get("spotify_uri", "").startswith("spotify:track:"):
                out.append({"title": it["title"],
                            "artists": [it.get("subtitle")] if it.get("subtitle") else [],
                            "spotify_uri": it["spotify_uri"],
                            "source": "source playlist"})
            if len(out) >= n:
                break
        if len(out) >= n:
            break
    return out, None


def main():
    his = his_recent_tracks()
    try:
        with open(SOURCE) as f:
            src = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        src = None
    theirs, their_note = [], None
    if src and src.get("playlist_uri"):
        theirs, err = source_tracks(src["playlist_uri"])
        if err:
            their_note = err
            theirs = []
    overlap = set()
    if his and theirs:
        overlap = overlap_artists(his, theirs)
        if overlap:
            with open(OVERLAP, "w") as f:
                json.dump({"ts": datetime.now(timezone.utc).isoformat(),
                           "artists": sorted(overlap),
                           "note": "weak artist-affinity signal for the M2 taste vector"},
                          f, indent=1)
    blend = his + theirs
    lines = [f"{i+1}. “{t['title']}” — {', '.join(t['artists']) or 'unknown artist'} "
             f"({t['source']})" for i, t in enumerate(blend)]
    src_line = (f"{src['type']}: {src['name']}" if src
                else "[source not set — Wesley, name a friend's playlist or pick an artist]")
    draft_text = (
        f"Taste blend — {datetime.now(timezone.utc).date().isoformat()}\n"
        f"His side: recent listening. Their side: {src_line}.\n\n"
        + ("\n".join(lines) if lines else "[not enough listening data yet — blend pending]")
        + (f"\n\nOverlap artists (taste-vector signal): {', '.join(sorted(overlap))}"
           if overlap else "")
        + "\n\nDRAFT ONLY — nothing sent, no playlist created. Wesley approves/sends."
    )
    if their_note:
        draft_text += f"\n[source fetch issue: {their_note}]"
    os.makedirs(os.path.dirname(DRAFTS), exist_ok=True)
    with open(DRAFTS, "a") as f:
        f.write(f"\n## {datetime.now(timezone.utc).date().isoformat()}\n{draft_text}\n")
    print(json.dumps({
        "draft": draft_text,
        "his_tracks": len(his), "their_tracks": len(theirs),
        "overlap_artists": sorted(overlap),
        "source": src or "STUBBED",
        "note": "DRAFT ONLY — nothing was sent.",
    }, indent=1))


if __name__ == "__main__":
    main()
