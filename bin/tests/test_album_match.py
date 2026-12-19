#!/usr/bin/env python3
"""Unit tests: bin/album_match.titles_match — the shared album-title rule.

Regression cases are the 2026-11-30 Week 10 poisonings: a substring /
prefix test let "Kick I" resolve to "KicK iiii", "1000 gecs" to
"1000 gecs and the Tree of Clues", and "Oil of Every Pearl's
Un-Insides" to its Non-Stop Remix Album. All three must refuse, while
genuine edition variants (Deluxe / remaster / Special Edition) still
match.

Run: python3 bin/tests/test_album_match.py  (stdlib only)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from album_match import titles_match


def check_exact_and_case():
    assert titles_match("Kick I", "KICK i")
    assert titles_match("Loveless", "Loveless")
    assert titles_match("To Pimp A Butterfly", "To Pimp A Butterfly")
    print("ok - check_exact_and_case")


def check_edition_variants_match():
    assert titles_match("good kid, m.A.A.d city",
                        "good kid, m.A.A.d city (Deluxe)")
    assert titles_match("Loveless", "Loveless (2012 Remaster)")
    assert titles_match("Settle", "Settle (Special Edition)")
    assert titles_match("Nowhere", "Nowhere (Expanded)")
    # Edition marker on the requested side is stripped the same way.
    assert titles_match("Loveless (Deluxe)", "Loveless")
    print("ok - check_edition_variants_match")


def check_week10_poison_cases_refused():
    assert not titles_match("Kick I", "KicK iiii")
    assert not titles_match("1000 gecs",
                            "1000 gecs and the Tree of Clues")
    assert not titles_match(
        "Oil of Every Pearl's Un-Insides",
        "OIL OF EVERY PEARL'S UN-INSIDES NON-STOP REMIX ALBUM")
    print("ok - check_week10_poison_cases_refused")


def check_sequel_token_refused():
    assert not titles_match("Kick I", "Kick II")
    assert not titles_match("Kick II", "Kick I")
    assert not titles_match("Album", "Album 2")
    print("ok - check_sequel_token_refused")


def check_different_album_refused():
    assert not titles_match("To Pimp A Butterfly", "Section.80")
    assert not titles_match("Nowhere", "Other Album")
    assert not titles_match("Animals", "The Wall")
    print("ok - check_different_album_refused")


def check_fuzzy_typo_still_matches():
    # Near-miss spellings still pass; the guards only block extensions
    # and sequel tokens, not small edits.
    assert titles_match("Cosmogramma", "Cosmogrammma")
    assert titles_match("Mezzanine", "Mezzanine ")
    print("ok - check_fuzzy_typo_still_matches")


def check_year_title_never_strips_to_empty():
    # A year that IS the title must match itself, not strip to nothing.
    assert titles_match("1999", "1999")
    assert titles_match("1999", "1999 (Deluxe)")
    assert not titles_match("1999", "2000")
    print("ok - check_year_title_never_strips_to_empty")


def check_accented_titles_match_unaccented():
    # Accented letters used to be deleted by the token split ("Jóga" ->
    # "j ga"), so short accented titles never matched their unaccented
    # spelling. Folding must make them token-equal, in the shared matcher
    # and in poll.py's edition-fallback norm alike.
    assert titles_match("Déjà Vu", "Deja Vu")
    assert titles_match("Ágætis byrjun", "Agaetis byrjun")
    assert titles_match("Sæglópur", "Saeglopur")
    assert not titles_match("Déjà Vu", "Deja Vuuu Extended")
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "poll", os.path.join(os.path.dirname(__file__), "..", "..",
                             "sampler", "poll.py"))
    poll = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(poll)
    assert poll.norm_name("Jóga") == poll.norm_name("Joga") == "joga"
    assert poll.norm_name("Björk") == poll.norm_name("Bjork") == "bjork"
    print("ok - check_accented_titles_match_unaccented")


def check_empty_titles_refused():
    assert not titles_match("", "Loveless")
    assert not titles_match("Loveless", "")
    assert not titles_match("", "")
    print("ok - check_empty_titles_refused")


def main():
    for check in (check_exact_and_case,
                  check_edition_variants_match,
                  check_week10_poison_cases_refused,
                  check_sequel_token_refused,
                  check_different_album_refused,
                  check_fuzzy_typo_still_matches,
                  check_accented_titles_match_unaccented,
                  check_year_title_never_strips_to_empty,
                  check_empty_titles_refused):
        check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
