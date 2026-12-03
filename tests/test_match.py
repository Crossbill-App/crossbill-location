from itertools import pairwise, product

import pytest
from corpus_pins import CORPUS_NAMES, corpus_book

from crossbill_location._match import (
    Found,
    Mapped,
    comparison_form,
    edge_whitespace,
    find,
    find_caret,
)

# Code points that stress the mapping: a base letter, combining marks of two classes, a
# precomposed letter, characters that decompose to two combining marks, a Hangul
# syllable, whitespace, a no-break space and ignorable code points.
TRICKY = "a\u0308\u0323\u00e9\u0344\u0f73\ud55c \u00a0\u00ad\u034f"


def test_mapped_form_is_the_comparison_form() -> None:
    for length in range(4):
        for characters in product(TRICKY, repeat=length):
            text = "".join(characters)
            assert Mapped.of(text).form == comparison_form(text), text


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_mapped_form_of_corpus_text_is_its_comparison_form(name: str) -> None:
    parsed_book = corpus_book(name)
    text = parsed_book.counted_text(0, parsed_book.length)

    assert Mapped.of(text).form == comparison_form(text)


def test_each_code_point_of_the_form_maps_to_its_cluster() -> None:
    mapped = Mapped.of("e\u0301 x\u0323\u0308\u00adb")

    assert mapped.form == "e\u0301x\u0323\u0308b"
    assert mapped.starts == (0, 0, 3, 3, 3, 7)
    assert mapped.ends == (2, 2, 6, 6, 6, 8)


def test_mapped_clusters_run_forward() -> None:
    mapped = Mapped.of(TRICKY * 2)

    assert all(a <= b for a, b in pairwise(mapped.starts))
    assert all(start < end for start, end in zip(mapped.starts, mapped.ends, strict=True))


def test_occurrences_start_and_end_on_cluster_edges() -> None:
    mapped = Mapped.of("e\u0301e")

    assert list(mapped.occurrences("e")) == [2]


def test_find_maps_the_quote_back_to_the_text() -> None:
    assert find("a  b\u00adc d", "bc", "a", "d") == find("a  b\u00adc d", "b c", "", "")


def test_find_of_an_absent_quote_is_none() -> None:
    assert find("abc", "abd", "", "") is None


def test_find_of_a_quote_without_visible_characters_raises_value_error() -> None:
    with pytest.raises(ValueError, match="without visible characters"):
        find("abc", " \u00ad ", "", "")


def test_a_caret_may_lie_inside_a_cluster_where_its_form_splits() -> None:
    text = "क्ष"

    assert find_caret(text, "क", "", forward=True) == Found(1, 1, only=True)
    assert find_caret(text, "्ष", "", forward=False) == Found(1, 1, only=True)


def test_a_caret_anchor_may_start_inside_a_cluster_on_its_far_side() -> None:
    assert find_caret("éx y", "́x", "", forward=True) == Found(3, 3, only=True)


def test_edge_whitespace_leaves_out_ignorable_code_points() -> None:
    assert edge_whitespace("foo \u200b", end=True) == 1
    assert edge_whitespace("\u200b  bar", end=False) == 2
