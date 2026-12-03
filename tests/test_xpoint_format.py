from collections.abc import Iterator
from itertools import islice
from typing import cast

import pytest
from book_helpers import XHTML, book, point, root
from corpus_pins import CORPUS, corpus_book
from epub_archive import ManifestItem, epub_archive

from crossbill_location._hub import Book, ParsedBook, Point, Span, TreePoint, parsed
from crossbill_location._result import Confidence, UnformattableError
from crossbill_location._tree import Boundary, Element, element_children, gap_texts, local_name
from crossbill_location.xpoint import XPointer, format, format_range, resolve

Place = tuple[str, int, int]


def formatted(markup: str, place: Place) -> str:
    parsed_book = book(markup)
    return str(format(point(parsed_book, *place)))


def formatted_range(markup: str, start: Place, end: Place) -> tuple[str, str]:
    parsed_book = book(markup)
    found = format_range(Span(point(parsed_book, *start), point(parsed_book, *end)))
    return str(found.start), str(found.end)


def body_point(parsed_book: ParsedBook, gap: int, position: int, spine_index: int = 0) -> TreePoint:
    body = element_children(root(parsed_book, spine_index))[0]
    return TreePoint(parsed_book, spine_index, Boundary(body, gap, position))


@pytest.mark.parametrize(
    ("markup", "place", "expected"),
    [
        pytest.param('<p id="p">Hello</p>', ("p", 0, 3), "p/text().3", id="only child"),
        pytest.param(
            '<p>a</p><p id="p">bc</p>', ("p", 0, 1), "p[2]/text().1", id="index among same names"
        ),
        pytest.param(
            '<div>x</div><p id="p">ab</p><div>y</div>',
            ("p", 0, 1),
            "p/text().1",
            id="no index when the name is unique among siblings",
        ),
        pytest.param(
            '<div><p id="p">x</p></div><p>y</p>',
            ("p", 0, 1),
            "div/p/text().1",
            id="index counted per parent",
        ),
        pytest.param(
            '<p id="p">a<b>x</b>cd</p>', ("p", 1, 1), "p/text()[2].1", id="second text node"
        ),
        pytest.param(
            '<p id="p">\n  <b>x</b>yz</p>',
            ("p", 1, 1),
            "p/text().1",
            id="leading whitespace gap is no text node",
        ),
        pytest.param('<p id="p">a   b</p>', ("p", 0, 4), "p/text().2", id="collapsed run"),
        pytest.param(
            '<p id="p">a   b</p>', ("p", 0, 2), "p/text().2", id="inside a run is after its space"
        ),
        pytest.param('<p id="p">a   b</p>', ("p", 0, 1), "p/text().1", id="before a run"),
        pytest.param('<pre id="p">a   b</pre>', ("p", 0, 4), "pre/text().4", id="raw inside pre"),
        pytest.param(
            '<pre><code id="c">a  b</code></pre>',
            ("c", 0, 3),
            "pre/code/text().3",
            id="raw inside an inline element in pre",
        ),
        pytest.param('<p id="p">a&#173;b</p>', ("p", 0, 2), "p/text().2", id="soft hyphen counts"),
    ],
)
def test_point_in_visible_text_is_spelled_as_crengine_writes_it(
    markup: str, place: Place, expected: str
) -> None:
    assert formatted(markup, place) == f"/body/DocFragment/body/{expected}"


def test_doc_fragment_gets_an_index_when_the_book_has_several_spine_items() -> None:
    parsed_book = book("<p>a</p>", '<p id="p">bc</p>')

    assert str(format(point(parsed_book, "p", 0, 1, spine_index=1))) == (
        "/body/DocFragment[2]/body/p/text().1"
    )


def test_text_directly_in_body_has_a_path_of_body_only() -> None:
    parsed_book = book("ab<p>c</p>de")

    assert str(format(body_point(parsed_book, 1, 1))) == "/body/DocFragment/body/text()[2].1"


@pytest.mark.parametrize(
    ("markup", "place", "expected"),
    [
        pytest.param('<p id="p">ab</p>', ("p", 0, 0), "p/text().0", id="start of text"),
        pytest.param('<p id="p">ab</p>', ("p", 0, 2), "p/text().2", id="end of text"),
        pytest.param(
            '<div id="d"><p>a</p> <p>b</p></div>',
            ("d", 1, 1),
            "div/p[2]/text().0",
            id="whitespace-only text node skipped",
        ),
        pytest.param(
            '<p>a</p><div id="d"><p>b</p></div>',
            ("d", 0, 0),
            "div/p/text().0",
            id="element boundary moves into the next text",
        ),
        pytest.param(
            '<p>a<script id="s">x()</script>b</p>',
            ("s", 0, 1),
            "p/text()[2].0",
            id="script skipped",
        ),
        pytest.param(
            '<p>a<span id="h" hidden="">x</span>b</p>',
            ("h", 0, 1),
            "p/text()[2].0",
            id="hidden element skipped",
        ),
        pytest.param(
            '<p>a<span id="s">&#173;</span>b</p>',
            ("s", 0, 1),
            "p/text()[2].0",
            id="node of ignorable code points skipped",
        ),
        pytest.param('<p>a<img id="i"/>b</p>', ("i", 0, 0), "p/text()[2].0", id="image"),
        pytest.param('<p>a<br id="b"/>b</p>', ("b", 0, 0), "p/text()[2].0", id="line break"),
        pytest.param(
            '<p>ab</p><p><img id="i"/></p>',
            ("i", 0, 0),
            "p[1]/text().2",
            id="back to the end of the previous text at the end of a document",
        ),
    ],
)
def test_single_point_lands_in_visible_text(markup: str, place: Place, expected: str) -> None:
    assert formatted(markup, place) == f"/body/DocFragment/body/{expected}"


def test_point_in_head_moves_forward_into_body() -> None:
    document = (
        f'<html xmlns="{XHTML}"><head><title id="t">T</title></head><body><p>ab</p></body></html>'
    )
    data = epub_archive([ManifestItem("a", "a.xhtml")], ["a"], {"OEBPS/a.xhtml": document})
    parsed_book = parsed(Book.from_bytes(data))

    found = format(point(parsed_book, "t", 0, 1))

    assert str(found) == "/body/DocFragment/body/p/text().0"


def test_point_in_a_document_without_visible_text_raises_unformattable_error() -> None:
    parsed_book = book('<p><img id="i"/></p>', "<p>ab</p>")

    with pytest.raises(UnformattableError):
        format(point(parsed_book, "i", 0, 0))


def test_element_name_outside_the_xpointer_grammar_raises_unformattable_error() -> None:
    parsed_book = book('<my_tag id="p">ab</my_tag>')

    with pytest.raises(UnformattableError, match="my_tag"):
        format(point(parsed_book, "p", 0, 1))


def test_point_the_library_did_not_make_raises_type_error() -> None:
    with pytest.raises(TypeError):
        format(cast(Point, object()))


TWO_PARAGRAPHS = '<p id="p">ab</p><p id="q">cd</p>'


@pytest.mark.parametrize(
    ("markup", "start", "end", "expected"),
    [
        pytest.param(
            TWO_PARAGRAPHS, ("p", 0, 1), ("q", 0, 1), ("p[1]/text().1", "p[2]/text().1"), id="stay"
        ),
        pytest.param(
            TWO_PARAGRAPHS,
            ("p", 0, 2),
            ("q", 0, 1),
            ("p[2]/text().0", "p[2]/text().1"),
            id="start at the end of text moves to the next text",
        ),
        pytest.param(
            '<p id="p">ab  </p><p id="q">cd</p>',
            ("p", 0, 3),
            ("q", 0, 1),
            ("p[2]/text().0", "p[2]/text().1"),
            id="start at the collapsed end of text moves to the next text",
        ),
        pytest.param(
            TWO_PARAGRAPHS,
            ("p", 0, 1),
            ("q", 0, 0),
            ("p[1]/text().1", "p[1]/text().2"),
            id="end at the start of text moves to the previous text",
        ),
        pytest.param(
            '<div id="d"><img/></div><p id="p">ab</p><div id="e"><img/></div>',
            ("d", 0, 0),
            ("e", 1, 0),
            ("p/text().0", "p/text().2"),
            id="ends off text move forward and back",
        ),
        pytest.param(
            TWO_PARAGRAPHS,
            ("p", 0, 2),
            ("p", 0, 2),
            ("p[1]/text().2", "p[1]/text().2"),
            id="zero length at the end of text stays",
        ),
        pytest.param(
            '<p id="p">a<img id="i"/>b</p>',
            ("i", 0, 0),
            ("i", 0, 0),
            ("p/text()[2].0", "p/text()[2].0"),
            id="zero length off text lands like a single point",
        ),
    ],
)
def test_range_ends_land_in_visible_text(
    markup: str, start: Place, end: Place, expected: tuple[str, str]
) -> None:
    prefix = "/body/DocFragment/body/"

    assert formatted_range(markup, start, end) == (prefix + expected[0], prefix + expected[1])


def test_range_ends_in_different_spine_documents() -> None:
    parsed_book = book('<p id="p">ab</p>', '<p id="q">cd</p>')
    span = Span(point(parsed_book, "p", 0, 1), point(parsed_book, "q", 0, 1, spine_index=1))

    found = format_range(span)

    assert str(found.start) == "/body/DocFragment[1]/body/p/text().1"
    assert str(found.end) == "/body/DocFragment[2]/body/p/text().1"


@pytest.mark.parametrize(
    ("markup", "start", "end"),
    [
        pytest.param('<p id="p">a<img/>b</p>', ("p", 0, 1), ("p", 1, 0), id="only an image"),
        pytest.param('<p id="p">a<br/>b</p>', ("p", 0, 1), ("p", 1, 0), id="only a line break"),
        pytest.param(
            '<p id="p">ab</p><p id="q"><img/></p>',
            ("q", 0, 0),
            ("q", 1, 0),
            id="no visible text at or after the start",
        ),
        pytest.param(
            '<p id="p">ab</p><p id="q"><img/></p>',
            ("p", 0, 2),
            ("q", 1, 0),
            id="start at the end of the last text",
        ),
        pytest.param(
            '<p id="p"><img/></p><p id="q">ab</p>',
            ("p", 0, 0),
            ("p", 1, 0),
            id="no visible text at or before the end",
        ),
    ],
)
def test_range_without_visible_text_raises_unformattable_error(
    markup: str, start: Place, end: Place
) -> None:
    with pytest.raises(UnformattableError):
        formatted_range(markup, start, end)


@pytest.mark.parametrize(
    ("bodies", "text"),
    [
        pytest.param(("<p>Hello</p>",), "/body/DocFragment/body/p/text().3", id="single item"),
        pytest.param(
            ("<p>a</p>", "<div><p>x</p><p>a  b<i>c</i>d</p></div>"),
            "/body/DocFragment[2]/body/div/p[2]/text()[2].1",
            id="nested with second text node",
        ),
        pytest.param(
            ("<p>a</p>", "<p>a  b c</p>"),
            "/body/DocFragment[2]/body/p/text().4",
            id="collapsed offset",
        ),
        pytest.param(
            ("<p>a</p>", "<pre>a  b</pre>"), "/body/DocFragment[2]/body/pre/text().3", id="pre"
        ),
    ],
)
def test_formatting_a_resolved_koreader_xpointer_gives_the_same_string(
    bodies: tuple[str, ...], text: str
) -> None:
    parsed_book = book(*bodies)

    assert str(format(resolve(parsed_book, XPointer.parse(text)).value)) == text


# Every seventh sample keeps the corpus test fast. Most gaps give three samples, and seven
# shares no factor with three, so starts, middles and ends are all picked.
SAMPLE_STRIDE = 7


def gap_samples(element: Element) -> Iterator[Boundary]:
    """The start, middle and end of every gap under an element."""
    for child in element_children(element):
        yield from gap_samples(child)
    for gap, text in enumerate(gap_texts(element)):
        for position in sorted({0, len(text) // 2, len(text)}):
            yield Boundary(element, gap, position)


def gap_ends(point: TreePoint) -> tuple[TreePoint, TreePoint]:
    boundary = point.boundary
    length = len(gap_texts(boundary.element)[boundary.gap])
    return (
        TreePoint(point.book, point.spine_index, Boundary(boundary.element, boundary.gap, 0)),
        TreePoint(point.book, point.spine_index, Boundary(boundary.element, boundary.gap, length)),
    )


def in_visible_text(point: TreePoint) -> bool:
    """In body, in text with more than whitespace that counts more than zero."""
    element = point.boundary.element
    in_body = any(local_name(node) == "body" for node in (element, *element.iterancestors()))
    text = gap_texts(element)[point.boundary.gap]
    start, end = gap_ends(point)
    return in_body and text.strip(" \t\n\r") != "" and start.offset != end.offset


def shows_text(parsed_book: ParsedBook, spine_index: int) -> bool:
    document = root(parsed_book, spine_index)
    start = TreePoint(parsed_book, spine_index, Boundary(document, 0, 0))
    end = TreePoint(parsed_book, spine_index, Boundary(document, len(gap_texts(document)) - 1, 0))
    return start.offset != end.offset


def check_round_trip(point: TreePoint) -> None:
    try:
        written = format(point)
    except UnformattableError:
        assert not shows_text(point.book, point.spine_index)
        return
    found = resolve(point.book, written)
    assert found.confidence is Confidence.EXACT
    assert format(found.value) == written
    assert isinstance(found.value, TreePoint)
    assert found.value.spine_index == point.spine_index
    if in_visible_text(point):
        assert found.value.offset == point.offset


@pytest.mark.parametrize("name", sorted(path.name for path in CORPUS.glob("*.epub")))
def test_corpus_points_format_to_xpointers_that_resolve_back(name: str) -> None:
    parsed_book = corpus_book(name)
    for spine_index, document in enumerate(parsed_book.documents):
        if document is None:
            continue
        for boundary in islice(gap_samples(document), None, None, SAMPLE_STRIDE):
            check_round_trip(TreePoint(parsed_book, spine_index, boundary))
