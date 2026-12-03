from collections.abc import Iterator
from itertools import combinations, islice

import pytest
from book_helpers import book, document_ends, point, sampled_points
from corpus_pins import CORPUS_NAMES, corpus_book

from crossbill_location._hub import ParsedBook, Span, TreePoint


def whole(parsed_book: ParsedBook) -> Span:
    """A span from the start of the first spine document to the end of the last."""
    last = len(parsed_book.documents) - 1
    return Span(document_ends(parsed_book, 0)[0], document_ends(parsed_book, last)[1])


def text(*bodies: str) -> str:
    return whole(book(*bodies)).text()


@pytest.mark.parametrize(
    ("markup", "expected"),
    [
        pytest.param("<p>  a \n\t b  </p>", "a b", id="whitespace collapses to one space"),
        pytest.param("<p>a <b> b</b></p>", "a b", id="whitespace collapses across inlines"),
        pytest.param("<pre> a\n\t b</pre>", " a\n\t b", id="pre is raw"),
        pytest.param("<p>a<br/>b</p>", "a\nb", id="br gives a newline"),
        pytest.param('<p>a<img src="x.png" alt="alt"/>b</p>', "ab", id="image gives nothing"),
        pytest.param(
            "<p>a<script>x()</script><style>p {}</style><span hidden=''>h</span>b</p>",
            "ab",
            id="uncounted elements give nothing",
        ),
        pytest.param("<p>a&#173;b&#x200B;c&#xFEFF;</p>", "abc", id="ignorables give nothing"),
        pytest.param("<p>a</p><p>b</p>", "a\nb", id="one newline between blocks"),
        pytest.param(
            "<div><p>a</p><div><p></p> </div></div><p>b</p>",
            "a\nb",
            id="one newline across nested and empty blocks",
        ),
        pytest.param("<div><div><p>a</p></div></div>", "a", id="no newline at either end"),
        pytest.param("<div>a <p>b</p> c</div>", "a\nb\nc", id="block inside text"),
        pytest.param("<p>a<br/></p><p>b</p>", "a\n\nb", id="br at a block end keeps its newline"),
        pytest.param("<p>&#160;a</p>", "\u00a0a", id="no-break space is text"),
    ],
)
def test_span_text_follows_the_offset_rule(markup: str, expected: str) -> None:
    assert text(markup) == expected


def test_text_crosses_spine_documents_with_one_newline() -> None:
    assert text("<p>a</p>", "<div><p>b</p></div>") == "a\nb"


def test_text_starts_and_ends_at_the_points_inside_text() -> None:
    parsed_book = book('<p id="p">abc</p><p id="q">def</p>')

    assert Span(point(parsed_book, "p", 0, 1), point(parsed_book, "q", 0, 2)).text() == "bc\nde"


def test_span_starting_at_a_block_end_has_no_leading_newline() -> None:
    parsed_book = book('<p id="p">a</p><p id="q">b</p>')

    assert Span(point(parsed_book, "p", 0, 1), point(parsed_book, "q", 0, 1)).text() == "b"


def test_zero_length_span_has_no_text() -> None:
    parsed_book = book('<p id="p">ab</p>')
    start = point(parsed_book, "p", 0, 1)

    assert Span(start, start).text() == ""


def test_span_between_two_points_at_the_same_offset_has_no_text() -> None:
    parsed_book = book('<p id="p">a</p><p id="q">b</p>')

    assert Span(point(parsed_book, "p", 0, 1), point(parsed_book, "q", 0, 0)).text() == ""


def test_text_length_is_the_offset_difference_plus_one_per_newline_between_blocks() -> None:
    span = whole(book("<h1>T</h1><div>a <p>b<br/>c</p> d</div>", "<pre>e\n</pre>"))

    assert span.text() == "T\na\nb\nc\nd\ne\n"
    assert len(span.text()) == span.end.offset - span.start.offset + 4


@pytest.mark.parametrize(
    "expected",
    [
        pytest.param("Noël was\nhere", id="same text"),
        pytest.param("Noël was here", id="space for the block newline"),
        pytest.param("Noël washere", id="nothing for the block newline"),
        pytest.param("Noël\u00a0was here", id="no-break space"),
        pytest.param("  No ël  was here ", id="extra whitespace"),
        pytest.param("No\u00adël was here", id="soft hyphen"),
        pytest.param("Noe\u0308l was here", id="decomposed character"),
    ],
)
def test_matches_ignores_whitespace_ignorables_and_composition(expected: str) -> None:
    assert whole(book("<p>Noël was</p><p>here</p>")).matches(expected)


def test_matches_compares_a_decomposed_book_with_composed_text() -> None:
    assert whole(book("<p>Noe\u0308l</p>")).matches("Noël")


def test_matches_ignores_an_ignorable_code_point_between_combining_marks() -> None:
    assert whole(book("<p>a\u0308\u0323</p>")).matches("a\u0308\u00ad\u0323")
    assert whole(book("<p>a\u0308\u034f\u0323</p>")).matches("a\u0323\u0308")


def test_matches_empty_text_for_a_span_without_text() -> None:
    assert whole(book("<p><img src='a.png'/></p>")).matches(" ")


@pytest.mark.parametrize(
    "expected",
    [
        pytest.param("Noel was here", id="missing diacritic"),
        pytest.param("Noël was her", id="missing letter"),
        pytest.param("Noël was here.", id="extra punctuation"),
    ],
)
def test_matches_rejects_different_text(expected: str) -> None:
    assert not whole(book("<p>Noël was</p><p>here</p>")).matches(expected)


OFFSET_STRIDE = 101
COARSE_POINTS = 20
NEARBY_STRIDE = 13


def ordered_triples(points: list[TreePoint]) -> Iterator[tuple[TreePoint, TreePoint, TreePoint]]:
    """Triples of far apart points across the book, then of points near each other."""
    yield from combinations(points[:: max(1, len(points) // COARSE_POINTS)], 3)
    yield from islice(zip(points, points[1:], points[5:], strict=False), None, None, NEARBY_STRIDE)


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_text_has_one_character_per_offset(name: str) -> None:
    parsed_book = corpus_book(name)

    for offset in range(0, parsed_book.length, OFFSET_STRIDE):
        assert len(parsed_book.index.text(offset, offset + 1)) == 1


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_text_of_two_adjoining_spans_joins_into_the_text_of_both(name: str) -> None:
    for a, b, c in ordered_triples(sorted(sampled_points(corpus_book(name)))):
        first, second, both = Span(a, b).text(), Span(b, c).text(), Span(a, c).text()
        assert both in (first + second, f"{first}\n{second}")
        assert len(both) >= c.offset - a.offset
