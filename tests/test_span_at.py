from itertools import pairwise

import pytest
from book_helpers import book, point
from corpus_pins import CORPUS_NAMES, corpus_book
from epub_archive import ManifestItem, epub_archive

from crossbill_location import Book, Span
from crossbill_location._hub import parsed
from crossbill_location.xpoint import format_range, resolve_range


def test_span_at_ends_directly_after_its_last_character() -> None:
    parsed_book = book('<p id="p">ab</p><p id="q">cd</p>')

    assert parsed_book.span_at(1, 2) == Span(
        point(parsed_book, "p", 0, 1), point(parsed_book, "p", 0, 2)
    )


def test_span_at_a_document_end_stays_in_that_document() -> None:
    parsed_book = book('<p id="p">ab</p>', "<p/>", "<p>cd</p>")

    span = parsed_book.span_at(0, 2)

    assert span.end == point(parsed_book, "p", 0, 2)
    assert span.end.offset == 2


def test_span_at_a_document_end_has_xpointers_that_end_in_that_document() -> None:
    parsed_book = book("<p>ab</p><p>cd</p>", "<p>ef</p>")

    written = format_range(parsed_book.span_at(2, 4))

    assert str(written.start) == "/body/DocFragment[1]/body/p[2]/text().0"
    assert str(written.end) == "/body/DocFragment[1]/body/p[2]/text().2"


def test_span_at_a_line_break_that_ends_a_document_keeps_its_offset_but_not_as_xpointer() -> None:
    parsed_book = book("<p>ab<br/></p>", "<p>cd</p>")

    span = parsed_book.span_at(0, 3)

    assert span.end.offset == 3
    assert str(format_range(span).end) == "/body/DocFragment[1]/body/p/text().2"


def test_span_at_in_a_book_without_documents_raises_value_error() -> None:
    cover_only = epub_archive(
        [ManifestItem("cover", "cover.svg", "image/svg+xml")],
        ["cover"],
        {"OEBPS/cover.svg": b"<svg/>"},
    )

    with pytest.raises(ValueError, match="no spine document"):
        parsed(Book.from_bytes(cover_only)).span_at(0, 0)


def test_span_at_one_offset_is_empty_at_point_at() -> None:
    parsed_book = book("<p>ab</p>", "<p>cd</p>")

    for offset in (0, 2, 4):
        place = parsed_book.point_at(offset)
        assert parsed_book.span_at(offset, offset) == Span(place, place)


@pytest.mark.parametrize(("start", "end"), [(-1, 2), (0, 4), (4, 4), (2, 1)])
def test_span_at_outside_the_book_or_reversed_raises_value_error(start: int, end: int) -> None:
    with pytest.raises(ValueError, match="outside"):
        book("<p>abc</p>").span_at(start, end)


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_blocks_round_trip_as_xpointer_ranges(name: str) -> None:
    parsed_book = corpus_book(name)

    for start, end in pairwise([0, *parsed_book.block_edges, parsed_book.length]):
        written = format_range(parsed_book.span_at(start, end))
        found = resolve_range(parsed_book, written).value

        assert written.start.doc_fragment == written.end.doc_fragment
        assert (found.start.offset, found.end.offset) == (start, end)
