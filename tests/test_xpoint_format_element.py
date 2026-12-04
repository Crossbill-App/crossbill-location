from itertools import islice
from typing import cast

import pytest
from book_helpers import SAMPLE_STRIDE, XHTML, book, point, root
from corpus_pins import CORPUS_NAMES, corpus_book
from epub_archive import ManifestItem, epub_archive

from crossbill_location import href
from crossbill_location._hub import Book, ParsedBook, Point, TreePoint, parsed
from crossbill_location._result import Confidence, Resolved, UnformattableError
from crossbill_location._tree import child_by_name, descendants, start_boundary
from crossbill_location.xpoint import format, format_element, resolve


def body_of(parsed_book: ParsedBook, spine_index: int = 0) -> TreePoint:
    body = child_by_name(root(parsed_book, spine_index), "body", 1)
    assert body is not None
    return TreePoint(parsed_book, spine_index, start_boundary(body))


@pytest.mark.parametrize(
    ("markup", "expected"),
    [
        pytest.param('<h2 id="e">ab</h2>', "/h2", id="only child"),
        pytest.param('<p>a</p><p id="e">bc</p>', "/p[2]", id="index among same names"),
        pytest.param(
            '<div>x</div><p id="e">ab</p><div>y</div>',
            "/p",
            id="no index when the name is unique among siblings",
        ),
        pytest.param('<div><p id="e">x</p></div><p>y</p>', "/div/p", id="index counted per parent"),
        pytest.param('<p>ab<a id="e"/>cd</p>', "/p/a", id="element inside text"),
        pytest.param('<p><img id="e"/></p>', "/p/img", id="element without content"),
    ],
)
def test_element_start_is_spelled_as_the_path_to_the_element(markup: str, expected: str) -> None:
    parsed_book = book(markup)

    written = format_element(point(parsed_book, "e", 0, 0))

    assert str(written) == f"/body/DocFragment/body{expected}"


def test_start_of_the_body_has_a_path_of_body_only() -> None:
    assert str(format_element(body_of(book("<p>ab</p>")))) == "/body/DocFragment/body"


def test_doc_fragment_gets_an_index_when_the_book_has_several_spine_items() -> None:
    parsed_book = book("<p>ab</p>", '<h2 id="e">cd</h2>')

    written = format_element(point(parsed_book, "e", 0, 0, spine_index=1))

    assert str(written) == "/body/DocFragment[2]/body/h2"


def test_element_form_resolves_back_to_the_same_point() -> None:
    parsed_book = book('<div><p>ab</p><div id="e"><p>cd</p></div></div>')
    start = point(parsed_book, "e", 0, 0)

    assert resolve(parsed_book, format_element(start)) == Resolved(start, Confidence.EXACT)


def test_document_without_visible_text_has_an_element_form() -> None:
    parsed_book = book('<p><img id="i"/></p>', "<p>ab</p>")

    with pytest.raises(UnformattableError):
        format(body_of(parsed_book))
    assert str(format_element(body_of(parsed_book))) == "/body/DocFragment[1]/body"


def test_the_point_a_link_leads_to_has_an_element_form() -> None:
    parsed_book = book("<p>ab</p>", '<div><h2 id="h">cd</h2></div>')

    assert [
        str(format_element(href.resolve(parsed_book, link).value))
        for link in ("OEBPS/c1.xhtml#h", "OEBPS/c1.xhtml", "OEBPS/c1.xhtml#missing")
    ] == [
        "/body/DocFragment[2]/body/div/h2",
        "/body/DocFragment[2]/body",
        "/body/DocFragment[2]/body",
    ]


@pytest.mark.parametrize(
    ("gap", "position"),
    [
        pytest.param(0, 1, id="inside the first text"),
        pytest.param(1, 0, id="after a child element"),
    ],
)
def test_point_elsewhere_raises_unformattable_error(gap: int, position: int) -> None:
    parsed_book = book('<p id="p">ab<i>c</i>de</p>')

    with pytest.raises(UnformattableError, match="not directly before"):
        format_element(point(parsed_book, "p", gap, position))


def test_element_outside_the_body_raises_unformattable_error() -> None:
    document = (
        f'<html xmlns="{XHTML}"><head><title id="t">T</title></head><body><p>ab</p></body></html>'
    )
    data = epub_archive([ManifestItem("a", "a.xhtml")], ["a"], {"OEBPS/a.xhtml": document})
    parsed_book = parsed(Book.from_bytes(data))

    with pytest.raises(UnformattableError, match="outside the body"):
        format_element(point(parsed_book, "t", 0, 0))


def test_element_name_outside_the_xpointer_grammar_raises_unformattable_error() -> None:
    parsed_book = book('<my_tag id="p">ab</my_tag>')

    with pytest.raises(UnformattableError, match="my_tag"):
        format_element(point(parsed_book, "p", 0, 0))


def test_point_the_library_did_not_make_raises_type_error() -> None:
    with pytest.raises(TypeError):
        format_element(cast(Point, object()))


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_elements_format_to_xpointers_that_resolve_back(name: str) -> None:
    parsed_book = corpus_book(name)
    for spine_index, document in enumerate(parsed_book.documents):
        body = None if document is None else child_by_name(document, "body", 1)
        if body is None:
            continue
        for element in islice(descendants(body), None, None, SAMPLE_STRIDE):
            start = TreePoint(parsed_book, spine_index, start_boundary(element))
            assert resolve(parsed_book, format_element(start)) == Resolved(start, Confidence.EXACT)
