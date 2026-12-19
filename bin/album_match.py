#!/usr/bin/env python3
"""Canonical album-title matcher, shared by the tracklist resolver
(bin/album_tracks.py) and the sampler watchlist builder
(sampler/build_watchlist.py).

Rule: two titles name the same album when their token lists are equal
after stripping trailing edition markers (Deluxe / remaster / Special
Edition / a year attached to a remaster, ...). A small fuzzy allowance
covers typos and punctuation variants. Two guards keep the fuzzy
allowance from rescuing a different record:

- prefix extension: one title extends the other with non-edition tokens
  ("1000 gecs" vs "1000 gecs and the Tree of Clues", "Oil of Every
  Pearl's Un-Insides" vs "... Non-Stop Remix Album") — a sequel, a
  remix album, or a compilation, never the requested album;
- sequel token: the titles differ only in a trailing sequel token
  ("Kick I" vs "Kick II" / "Kick iiii").

History: the 2026-11-30 Week 10 recovery found three poisoned caches
and a poisoned watchlist, all from substring/prefix matching — "kick-i"
in "kick-iiii", "1000 gecs" in "1000 gecs and the Tree of Clues". The
caches were hand-corrected that day; this matcher is the fix so the
next similarly-named week cannot poison them again. A remix-titled
record is deliberately NOT an edition marker: "remix"/"remixes" never
strips, so the SOPHIE remix album stays a different record. When in
doubt the matcher returns False and the caller fails loudly — a missed
resolve surfaces the same day, a wrong resolve poisons cues, durations,
and watch-hit attribution for a whole week.
"""
import re
import unicodedata
from difflib import SequenceMatcher

# Minimum SequenceMatcher ratio (on edition-stripped, normalized titles)
# to accept a search result that is neither equal to nor an
# edition-variant of the requested album name.
TITLE_MATCH_THRESHOLD = 0.82

# Trailing tokens that mark a reissue of the same album, not a different
# record. "remix"/"remixes" and "live" are deliberately absent: a remix
# album or a live album is a different record with different tracks.
EDITION_TOKENS = {
    "deluxe", "remaster", "remastered", "remastering", "expanded",
    "anniversary", "special", "edition", "reissue", "bonus", "tracks",
    "explicit", "clean", "digital", "tour", "collection", "definitive",
    "legacy", "super", "platinum",
}

# Tokens that mark a sequel rather than an edition: "Kick I" vs "Kick II".
SEQUEL_TOKENS = {
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
}

YEAR_RE = re.compile(r"^(19|20)\d\d$")


# Letters NFKD does not decompose into an ASCII base + combining mark.
_FOLD = {"æ": "ae", "ø": "o", "ð": "d", "þ": "th", "ß": "ss",
         "ł": "l", "đ": "d", "œ": "oe"}


def fold_accents(s):
    """Lowercase-ready ASCII fold: "Björk" -> "Bjork", "Ágætis" -> "Agaetis".

    Without this, the [^a-z0-9] token split below deletes accented letters
    outright ("Jóga" -> "j", "ga"), so an accented title never token-matches
    its unaccented spelling and short titles fall under the fuzzy threshold.
    """
    s = "".join(_FOLD.get(c, c) for c in (s or ""))
    s = "".join(_FOLD.get(c.lower(), c) if c.isupper() else c for c in s)
    return "".join(c for c in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(c))


def _tokens(s):
    return re.sub(r"[^a-z0-9]+", " ", fold_accents(s).lower()).split()


def _strip_edition(tokens):
    """Drop trailing edition markers, and a year attached to them.

    Only trailing tokens strip, and a year strips only when an edition
    token was stripped with it ("Loveless (2012 Remaster)" -> "Loveless",
    but a year that IS the title — "1999" — never strips, and a year
    with no edition marker beside it stays put).
    """
    out = list(tokens)
    stripped = 0
    while len(out) > 1 and out[-1] in EDITION_TOKENS:
        out.pop()
        stripped += 1
    if stripped and len(out) > 1 and YEAR_RE.match(out[-1]):
        out.pop()
    return out


def titles_match(requested, found):
    """True when a Spotify result title plausibly names the requested album.

    Compares token lists after edition-stripping. Accepts exact matches
    and edition variants ("Deluxe"/remaster/special-edition suffixes on
    either side) plus close fuzzy matches; rejects a different album
    outright — including one that merely extends the requested title.
    """
    rt = _strip_edition(_tokens(requested))
    ft = _strip_edition(_tokens(found))
    if not rt or not ft:
        return False
    if rt == ft:
        return True
    # One side extends the other with non-edition tokens: a sequel, a
    # remix album, a compilation — a different record. The fuzzy
    # fallback must never rescue this case.
    if rt == ft[:len(rt)] or ft == rt[:len(ft)]:
        return False
    # Differ only in a trailing sequel token ("kick i" vs "kick ii").
    if (len(rt) == len(ft) and rt[:-1] == ft[:-1] and rt[-1] != ft[-1]
            and rt[-1] in SEQUEL_TOKENS and ft[-1] in SEQUEL_TOKENS):
        return False
    return SequenceMatcher(None, " ".join(rt), " ".join(ft)).ratio() \
        >= TITLE_MATCH_THRESHOLD
