import pytest
from book_helpers import book, named_book, point, root
from epub_archive import ManifestItem, epub_archive

from crossbill_location import Book
from crossbill_location._hub import ParsedBook, TreePoint
from crossbill_location._result import Confidence, Resolved, UnresolvedError
from crossbill_location._tree import child_by_name, start_boundary
from crossbill_location.href import resolve


def body_start(parsed_book: ParsedBook, spine_index: int = 0) -> TreePoint:
    body = child_by_name(root(parsed_book, spine_index), "body", 1)
    assert body is not None
    return TreePoint(parsed_book, spine_index, start_boundary(body))


def test_href_without_a_fragment_is_the_start_of_the_document_body() -> None:
    parsed_book = book("<p>ab</p>", "<p>cd</p>")

    found = resolve(parsed_book, "OEBPS/c1.xhtml")

    assert found == Resolved(body_start(parsed_book, 1), Confidence.EXACT)
    assert found.value.offset == 2


def test_an_empty_fragment_is_no_fragment() -> None:
    parsed_book = book("<p>ab</p>")

    assert resolve(parsed_book, "OEBPS/c0.xhtml#") == Resolved(
        body_start(parsed_book), Confidence.EXACT
    )


def test_fragment_names_the_point_before_the_first_content_of_the_element_with_that_id() -> None:
    parsed_book = book('<p>ab</p><h2 id="h">cd</h2>')

    found = resolve(parsed_book, "OEBPS/c0.xhtml#h")

    assert found == Resolved(point(parsed_book, "h", 0, 0), Confidence.EXACT)
    assert found.value.offset == 2


def test_fragment_names_an_anchor_by_its_name() -> None:
    parsed_book = book('<p>ab</p><p id="p"><a id="target" name="old"/>cd</p>')

    found = resolve(parsed_book, "OEBPS/c0.xhtml#old")

    assert found == Resolved(point(parsed_book, "target", 0, 0), Confidence.EXACT)


def test_only_an_anchor_is_named_by_its_name() -> None:
    parsed_book = book('<p>ab</p><p name="old">cd</p>')

    assert resolve(parsed_book, "OEBPS/c0.xhtml#old").confidence is Confidence.APPROXIMATE


def test_an_id_is_found_before_an_earlier_anchor_name() -> None:
    parsed_book = book('<p><a name="x"/>ab</p><p id="x">cd</p>')

    assert resolve(parsed_book, "OEBPS/c0.xhtml#x").value.offset == 2


def test_fragment_names_the_first_of_several_elements_with_the_id() -> None:
    parsed_book = book('<p id="x">ab</p><p id="x">cd</p>')

    assert resolve(parsed_book, "OEBPS/c0.xhtml#x").value.offset == 0


def test_fragment_is_percent_decoded() -> None:
    parsed_book = book('<p>ab</p><p id="café">cd</p>')

    found = resolve(parsed_book, "OEBPS/c0.xhtml#caf%C3%A9")

    assert found == Resolved(point(parsed_book, "café", 0, 0), Confidence.EXACT)


def test_fragment_names_the_decoded_id_before_a_literal_one() -> None:
    parsed_book = book('<p id="a%41">ab</p><p id="aA">cd</p>')

    assert resolve(parsed_book, "OEBPS/c0.xhtml#a%41").value.offset == 2


def test_fragment_names_a_literal_id_when_no_decoded_one_exists() -> None:
    parsed_book = book('<p>ab</p><p id="a%41">cd</p>')

    found = resolve(parsed_book, "OEBPS/c0.xhtml#a%41")

    assert found == Resolved(point(parsed_book, "a%41", 0, 0), Confidence.EXACT)


def test_fragment_is_searched_only_in_the_document_the_path_names() -> None:
    parsed_book = book('<p id="x">ab</p>', "<p>cd</p>")

    found = resolve(parsed_book, "OEBPS/c1.xhtml#x")

    assert found == Resolved(body_start(parsed_book, 1), Confidence.APPROXIMATE)


def test_fragment_that_the_document_lacks_is_the_approximate_start_of_its_body() -> None:
    parsed_book = book("<p>ab</p>", '<p id="p">cd</p>')

    found = resolve(parsed_book, "OEBPS/c1.xhtml#missing")

    assert found == Resolved(body_start(parsed_book, 1), Confidence.APPROXIMATE)


def test_document_without_a_body_starts_at_its_root() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml")],
        ["a"],
        {"OEBPS/a.xhtml": '<html xmlns="http://www.w3.org/1999/xhtml"/>'},
    )
    parsed_book = Book.from_bytes(data)

    assert resolve(parsed_book, "OEBPS/a.xhtml").value.offset == 0


@pytest.mark.parametrize(
    "href",
    [
        "OEBPS/Text/ch%201.xhtml#h",
        "OEBPS/Text/ch 1.xhtml#h",
        "/OEBPS/Text/ch%201.xhtml#h",
        "OEBPS/Text/ch%201.xhtml?x=1#h",
    ],
)
def test_path_is_the_container_path_encoded_or_literal(href: str) -> None:
    parsed_book = named_book({"Text/ch 1.xhtml": '<p>ab</p><h2 id="h">cd</h2>'})

    assert resolve(parsed_book, href).value.offset == 2


def test_href_that_names_no_spine_item_is_unresolved() -> None:
    with pytest.raises(UnresolvedError, match="no spine item"):
        resolve(book("<p>ab</p>"), "OEBPS/other.xhtml#h")


def test_href_of_a_spine_item_that_is_no_document_is_unresolved() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("i", "a.png", "image/png")],
        ["a", "i"],
        {"OEBPS/a.xhtml": "<html><body><p>ab</p></body></html>", "OEBPS/a.png": b"\x89PNG"},
    )

    with pytest.raises(UnresolvedError, match="not a document"):
        resolve(Book.from_bytes(data), "OEBPS/a.png")
