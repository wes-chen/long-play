# Sampler: now-playing listening telemetry

The sampler is long-play's implicit-feedback stream. It watches what actually
gets played and turns it into the album-level signal the engine scores on.

## What it captures

Nine daily Spotify playback snapshots (7–10am, 3–5pm, 7pm and 9pm PT, all days):
track, artists, progress, playing/paused, playback context. From these, the
rollup derives:

- **Album play counts** — via the watchlist (track → album mapping) and
  album-context snapshots. The user–album interaction matrix starts here.
- **Completion proxies** — a track whose max observed progress clears 85%
  counts as completed. Skips and bounces are first-class data: negatives are
  structural, not just down-weights.
- **Recommended-album detection** — samples matching the current week's albums
  are flagged as watch hits. This is the listening-capacity signal: are the
  assignments actually getting played?
- **Time-of-day sessions** — hour-of-day histogram (PT) feeding the CTX scorer:
  commute vs. locked-in work listening matched against album duration profiles.
- **Listening capacity** — per-window absorption of the watched (assigned)
  albums: how many picks got any sampled play (`capacity` section, L12).
  A lower bound — polls are snapshot-only — so it tunes the pick count
  and drip cadence as a floor, never a verdict.

## Files

- `poll.py` — the hourly poll. Calls `spotify-api now-playing`, appends one
  JSON line to the private samples log. Dumb by design; never crashes the cron.
- `build_watchlist.py` — resolves the current week's albums to their track
  URIs (`python3 build_watchlist.py 1`). Re-run when the week changes.
  Search is artist-scoped (`--artist` with a bare-title query — the old
  "{album} by {artist}" query text misdirected the backend and hid
  records). Albums search cannot surface at all are pinned to verified
  URIs in `pinned_albums.json` (currently Ride's Nowhere only; a pin is
  added only after the album's track list is verified via experience).
  Fail-closed: a build that resolves zero albums exits nonzero and leaves
  the existing watchlist untouched, so a transient resolver failure can
  never wipe the working watchlist (and `bin/rollover.py` refuses to
  advance on that failure). An album that resolves but returns an empty
  track listing counts as unresolved for the same reason — it attributes
  nothing and must not inflate the watched-album denominator.
- `rollup.py` — aggregates the trailing N days (`python3 rollup.py 7`):
  per-track and per-album stats, watch hits, peak hours. `top_tracks`
  (truncated to 15) ranks completed tracks first, then sample hits, so a
  completion sampled once is never truncated out of the list consumers
  rank by completion. The 7-day run writes
  the canonical `rollups/YYYY-Www.json`; any other N writes a sidecar
  `rollups/YYYY-Www.Nd.json` so short-window runs never clobber the weekly
  aggregate.

## Privacy

Raw listening data **never enters this repo**. The poll script writes only to
the private state dir on the VM:

```
~/workspace/goals/album-recommender-music-digest/hidden_files/sampler/
    samples.jsonl    raw snapshots (private)
    watchlist.json   track -> album map for watched weeks (derived from the public syllabus)
    rollups/         weekly aggregates (private)
```

Only code and the public week/album lists are committed here.

## Schedule

Nine daily polls (all days, no weekend exit): 07:19, 08:19, 09:19, 10:19,
15:19, 16:19, 17:19, 19:19, 21:19 PT — each pulls the repo and runs
`poll.py`. One weekly rollup, Monday 06:00 PT.

The poll windows feed the CTX session model (`../reference/ctx-session-model.md`),
which buckets the `hour_of_day_pt` histogram into morning (7–11am),
afternoon (3–6pm), and evening (7–10pm) sessions.

## Listening capacity (L12)

Each rollup's `capacity` section measures watched-album absorption for the
window: albums/tracks touched vs. the watchlist, normalized to a per-week
rate. Touched = at least one sampled track at any progress; started = at
least one track reaching 10% (filters poll-window noise); completed = at
least one track reaching 85%. Edition-mismatch watch hits (a different
edition's track URI, attributed by name) count the same as exact-URI
plays, merged per watched track so both editions of one track count once
(in capacity and in the per-album completion rows alike).
Polls are snapshot-only, so every number is
a lower bound — the model reads it as a floor for the pick count (currently
5/week) and drip cadence.

Status 2026-12-07 (canonical 7-day rollup W50, run 2026-12-07): 0 of 5 watched albums
touched (59 watched tracks, 0 started, 0 completed); capacity 0.0/week.
Second sub-1.0 canonical rollup in a row after W48 (0.0/week; W47 was
1.0/week) — but no canonical W49 rollup exists, so this is not yet three
consecutive calendar weeks and the capacity side of the revisit bar below
is not met. The W43 read still stands as a caution: 2 of 5 touched
at 0.4% max progress — fleeting starts, not absorption — so read touched-rate
alongside started. Pick count explicitly HELD at 5 — the revisit bar also
needs the explicit feedback log to agree, and it holds no dated reaction
rows yet, so the capacity read alone is a floor, not a verdict, and the
feedback loop is still ramping.
Revisit bar: reduce the pick count only if `capacity_albums_per_week` stays
< 1.0 for three consecutive 7-day rollups AND the explicit feedback log
agrees (skipped/bounced-off rows outnumber played/loved).

## Known limits (v1)

- No recently-played history endpoint in the Spotify CLI, so sampling is
  snapshot-only: anything played between polls is invisible.
- Album attribution depends on the watchlist or album-context playback;
  playlist listening to unwatched albums stays track-level. Album-context
  rows carry the first credited artist, so they join the taste tags like
  watch rows do (a compilation's first credit may not match a tag).
- Completion is a proxy (max observed progress), not a true play-through event.
