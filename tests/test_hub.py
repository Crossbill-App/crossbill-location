import operator
import pickle
import re
from collections.abc import Callable
from itertools import pairwise

import pytest
from epub_archive import ManifestItem, epub_archive
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]
from tree_helpers import boundaries_in_order, element_by_id

from crossbill_location._hub import Book, Offset, ParsedBook, Point, Span, TreePoint, parsed
from crossbill_location._result import EpubError
from crossbill_location._tree import Boundary

XHTML = "http://www.w3.org/1999/xhtml"


def xhtml(body: str) -> bytes:
    return f'<html xmlns="{XHTML}"><body>{body}</body></html>'.encode()


def epub(*bodies: str) -> bytes:
    ids = [f"c{number}" for number in range(len(bodies))]
    return epub_archive(
        [ManifestItem(id_, f"{id_}.xhtml") for id_ in ids],
        ids,
        {f"OEBPS/{id_}.xhtml": xhtml(body) for id_, body in zip(ids, bodies, strict=True)},
    )


def book(*bodies: str) -> ParsedBook:
    return parsed(Book.from_bytes(epub(*bodies)))


def root(book: ParsedBook, spine_index: int = 0) -> _Element:
    document = book.documents[spine_index]
    assert document is not None
    return document


def point(book: ParsedBook, element_id: str, gap: int, position: int) -> TreePoint:
    return TreePoint(book, 0, Boundary(element_by_id(root(book), element_id), gap, position))


def public_names(cls: type) -> set[str]:
    return {name for name in dir(cls) if not name.startswith("_")}


def test_book_length_counts_every_spine_document() -> None:
    assert Book.from_bytes(epub("<p>ab</p>", "<p>c</p>")).length == 3


def test_non_document_spine_item_counts_zero() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("cover", "cover.svg", "image/svg+xml")],
        ["cover", "a"],
        {"OEBPS/a.xhtml": xhtml("<p>ab</p>"), "OEBPS/cover.svg": b"<svg/>"},
    )

    assert Book.from_bytes(data).length == 2


def test_malformed_spine_document_raises_epub_error_naming_its_path() -> None:
    data = epub_archive([ManifestItem("a", "a.xhtml")], ["a"], {"OEBPS/a.xhtml": b"<p><b></p>"})

    with pytest.raises(EpubError, match=re.escape("OEBPS/a.xhtml")):
        Book.from_bytes(data)


def test_unreadable_archive_raises_epub_error() -> None:
    with pytest.raises(EpubError):
        Book.from_bytes(b"not a zip archive")


def test_public_book_and_point_types_expose_no_tree() -> None:
    assert public_names(Book) == {"from_bytes", "length"}
    assert public_names(Point) == {"book", "offset"}


def test_book_the_library_did_not_make_raises_type_error() -> None:
    class ForeignBook(Book):
        @property
        def length(self) -> Offset:
            return Offset(0)

    with pytest.raises(TypeError):
        parsed(ForeignBook())


def test_point_offset_counts_from_the_start_of_the_book() -> None:
    assert point(book('<p id="p">Hello</p>'), "p", 0, 3).offset == 3


def test_point_carries_its_book() -> None:
    parsed_book = book('<p id="p">Hello</p>')

    assert point(parsed_book, "p", 0, 3).book is parsed_book


def test_points_at_one_boundary_are_equal_with_equal_hashes() -> None:
    parsed_book = book('<p id="p">Hello</p>')
    first, second = point(parsed_book, "p", 0, 3), point(parsed_book, "p", 0, 3)

    assert first == second
    assert hash(first) == hash(second)
    assert first != point(parsed_book, "p", 0, 4)


SHARED_OFFSETS = '<p id="p">a <img/> b</p><p id="q">c<script id="s">x</script>d</p>'


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param(("p", 0, 2), ("p", 1, 0), id="two sides of an image"),
        pytest.param(("p", 1, 2), ("q", 0, 0), id="end of a block and start of the next"),
        pytest.param(("q", 0, 1), ("s", 0, 0), id="before uncounted content and inside it"),
        pytest.param(("s", 0, 1), ("q", 1, 0), id="inside uncounted content and after it"),
    ],
)
def test_points_sharing_an_offset_are_still_strictly_ordered(
    before: tuple[str, int, int], after: tuple[str, int, int]
) -> None:
    parsed_book = book(SHARED_OFFSETS)
    first, second = point(parsed_book, *before), point(parsed_book, *after)

    assert first.offset == second.offset
    assert first < second


def test_child_element_lies_between_the_parent_gaps_around_it() -> None:
    parsed_book = book('<div id="d">x<p id="p">y</p>z</div>')
    points = [
        point(parsed_book, "d", 0, 1),
        point(parsed_book, "p", 0, 0),
        point(parsed_book, "p", 0, 1),
        point(parsed_book, "d", 1, 0),
    ]

    assert all(first < second for first, second in pairwise(points))


def test_later_spine_item_comes_after_an_earlier_one() -> None:
    parsed_book = book("<p>a</p>", "<p>b</p>")
    end_of_first = TreePoint(parsed_book, 0, Boundary(root(parsed_book, 0), 1, 0))
    start_of_second = TreePoint(parsed_book, 1, Boundary(root(parsed_book, 1), 0, 0))

    assert end_of_first < start_of_second


def test_every_boundary_in_document_order_gives_strictly_increasing_points() -> None:
    parsed_book = book(
        "<h1>T</h1><div>a <p>b<br/>c</p> <img/> d<!-- c --></div><pre> e\n</pre>",
        "<p>f<script>g()</script> <span hidden=''>h</span>i</p>",
    )
    points = [
        TreePoint(parsed_book, spine_index, boundary)
        for spine_index in range(2)
        for boundary in boundaries_in_order(root(parsed_book, spine_index))
    ]

    assert all(first < second for first, second in pairwise(points))


@pytest.mark.parametrize(
    "compare",
    [operator.lt, operator.le, operator.gt, operator.ge],
    ids=["<", "<=", ">", ">="],
)
def test_ordering_points_of_different_books_raises_value_error(
    compare: Callable[[Point, Point], bool],
) -> None:
    first = point(book('<p id="p">a</p>'), "p", 0, 0)
    second = point(book('<p id="p">a</p>'), "p", 0, 0)

    with pytest.raises(ValueError, match=r".+"):
        compare(first, second)


def test_points_of_different_books_are_never_equal() -> None:
    first = point(book('<p id="p">a</p>'), "p", 0, 0)
    second = point(book('<p id="p">a</p>'), "p", 0, 0)

    assert first != second


def test_ordering_a_point_against_another_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        _ = point(book('<p id="p">a</p>'), "p", 0, 0) < object()


def test_point_outside_the_book_raises_value_error_when_built() -> None:
    with pytest.raises(ValueError, match=r".+"):
        point(book('<p id="p">a</p>'), "p", 0, 2)


def test_point_cannot_be_pickled() -> None:
    with pytest.raises(TypeError):
        pickle.dumps(point(book('<p id="p">a</p>'), "p", 0, 0))


def test_span_runs_forward_or_has_zero_length() -> None:
    parsed_book = book('<p id="p">ab</p>')
    start, end = point(parsed_book, "p", 0, 0), point(parsed_book, "p", 0, 2)

    assert Span(start, end).end is end
    assert Span(start, start).start is start


def test_reversed_span_raises_value_error() -> None:
    parsed_book = book('<p id="p">ab</p>')

    with pytest.raises(ValueError, match=r".+"):
        Span(point(parsed_book, "p", 0, 2), point(parsed_book, "p", 0, 0))


def test_span_of_points_from_different_books_raises_value_error() -> None:
    first = point(book('<p id="p">a</p>'), "p", 0, 0)
    second = point(book('<p id="p">a</p>'), "p", 0, 1)

    with pytest.raises(ValueError, match=r".+"):
        Span(first, second)


def test_span_from_points_in_unknown_order_after_sorting() -> None:
    parsed_book = book('<p id="p">ab</p>')
    later, earlier = point(parsed_book, "p", 0, 2), point(parsed_book, "p", 0, 0)

    assert Span(*sorted([later, earlier])) == Span(earlier, later)
