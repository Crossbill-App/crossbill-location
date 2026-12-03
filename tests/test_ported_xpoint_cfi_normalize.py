"""The cases of xpoint-cfi's test_normalize.py, on the comparison form and its map.

xpoint-cfi collapsed whitespace to one space and composed text (NFC). The comparison
form of span.matches removes all whitespace and decomposes text (NFD), so the tests of
those two rules assert the comparison form for the same input.
"""

import unicodedata
from itertools import pairwise

import pytest
from text_helpers import EMOJI, NBSP, SOFT_HYPHEN

from crossbill_location._match import Mapped, comparison_form

ZWSP = chr(0x200B)
BOM = chr(0xFEFF)
ACUTE = chr(0x301)


def test_whitespace_is_removed() -> None:
    assert comparison_form("  a\n\t b   c ") == "abc"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (f"soft{SOFT_HYPHEN}hyphen", "softhyphen"),
        (f"zero{ZWSP}width", "zerowidth"),
        (f"no{NBSP}break", "nobreak"),
        (f"{BOM}bom", "bom"),
        ("  spread   out  ", "spreadout"),
    ],
)
def test_comparison_form(raw: str, expected: str) -> None:
    assert comparison_form(raw) == expected


def test_map_of_a_whitespace_run() -> None:
    assert Mapped.of("a  b") == Mapped("ab", (0, 3), (1, 4))


@pytest.mark.parametrize(
    "raw",
    [
        "plain text",
        "  leading and trailing  ",
        "a\n\n\nb\tc",
        f"soft{SOFT_HYPHEN}hyphenated word",
        f"emoji {EMOJI} tail",
        f"no{NBSP}break{NBSP}spaces",
        unicodedata.normalize("NFD", "décomposed accents: à ê ö"),
        "märchen und hýphens",
        "",
        "   ",
    ],
)
def test_map_agrees_with_the_comparison_form(raw: str) -> None:
    assert Mapped.of(raw).form == comparison_form(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "plain text",
        "a  b   c",
        f"soft{SOFT_HYPHEN}hyphen {ZWSP}marks",
        f"emoji {EMOJI} tail",
        f"{NBSP}nbsp{NBSP}runs{NBSP}",
    ],
)
def test_map_has_one_cluster_per_form_position_in_order(raw: str) -> None:
    mapped = Mapped.of(raw)

    assert len(mapped.starts) == len(mapped.ends) == len(mapped.form)
    assert all(a <= b for a, b in pairwise(mapped.starts))
    assert all(end <= len(raw) for end in mapped.ends)


def test_map_points_at_the_code_point_that_produced_each_position() -> None:
    mapped = Mapped.of(f"ab{SOFT_HYPHEN}cd")

    assert mapped.form == "abcd"
    assert mapped.starts == (0, 1, 3, 4)


def test_astral_characters_occupy_exactly_one_position() -> None:
    mapped = Mapped.of(f"a{EMOJI}b")

    assert mapped.form == f"a{EMOJI}b"
    assert mapped.starts == (0, 1, 2)


def test_whitespace_run_maps_to_nothing() -> None:
    assert Mapped.of("a \t\n b") == Mapped("ab", (0, 5), (1, 6))


def test_decomposed_text_stays_decomposed_and_mappable() -> None:
    raw = unicodedata.normalize("NFD", "café")

    assert len(raw) == 5
    assert Mapped.of(raw) == Mapped(f"cafe{ACUTE}", (0, 1, 2, 3, 3), (1, 2, 3, 5, 5))


def test_composed_text_decomposes_onto_its_one_code_point() -> None:
    assert Mapped.of("café") == Mapped(f"cafe{ACUTE}", (0, 1, 2, 3, 3), (1, 2, 3, 4, 4))


def test_composed_and_decomposed_sources_map_alike() -> None:
    composed = Mapped.of(unicodedata.normalize("NFC", "naïve")).form
    decomposed = Mapped.of(unicodedata.normalize("NFD", "naïve")).form

    assert composed == decomposed == unicodedata.normalize("NFD", "naïve")
