import pytest
from book_helpers import book, point, xhtml
from epub_archive import ManifestItem, epub_archive

from crossbill_location._hub import Book, parsed
from crossbill_location._result import Confidence, UnresolvedError
from crossbill_location.xpoint import XPointer, XPointerRange, resolve, resolve_range


def xpointer(path: str, fragment: int = 1) -> XPointer:
    return XPointer.parse(f"/body/DocFragment[{fragment}]/body/{path}")


def test_text_position_resolves_exactly() -> None:
    parsed_book = book('<p id="p">Hello</p>')

    found = resolve(parsed_book, xpointer("p/text().3"))

    assert found.value == point(parsed_book, "p", 0, 3)
    assert found.value.offset == 3
    assert found.confidence is Confidence.EXACT


def test_doc_fragment_names_the_spine_item() -> None:
    parsed_book = book("<p>ab</p>", '<p id="p">cd</p>')

    found = resolve(parsed_book, xpointer("p/text().1", fragment=2))

    assert found.value == point(parsed_book, "p", 0, 1, spine_index=1)
    assert found.value.offset == 3


@pytest.mark.parametrize(
    "text",
    ["/body/DocFragment/body/p/text().1", "/body/p/text().1"],
    ids=["bare DocFragment", "missing DocFragment"],
)
def test_xpointer_without_fragment_index_names_the_first_spine_item(text: str) -> None:
    parsed_book = book('<p id="p">ab</p>', "<p>cd</p>")

    assert resolve(parsed_book, XPointer.parse(text)).value == point(parsed_book, "p", 0, 1)


def test_step_index_counts_only_siblings_of_the_same_name() -> None:
    parsed_book = book('<div>x</div><p>a</p><div>y</div><p id="p">bc</p>')

    assert resolve(parsed_book, xpointer("p[2]/text().1")).value == point(parsed_book, "p", 0, 1)


@pytest.mark.parametrize(
    ("markup", "path", "gap", "position"),
    [
        pytest.param('<p id="p">a<b>x</b>cd</p>', "p/text()[2].1", 1, 1, id="second text gap"),
        pytest.param(
            '<p id="p">\n  <b>x</b>yz</p>', "p/text().1", 1, 1, id="leading whitespace gap skipped"
        ),
        pytest.param(
            '<p id="p">a<b>x</b> <i>y</i>z</p>',
            "p/text()[3].0",
            2,
            0,
            id="whitespace gap between children counts",
        ),
        pytest.param(
            '<p id="p"><b>x</b><i>y</i>z</p>', "p/text().0", 2, 0, id="empty gaps never count"
        ),
    ],
)
def test_text_node_index_follows_crengine_text_nodes(
    markup: str, path: str, gap: int, position: int
) -> None:
    parsed_book = book(markup)

    assert resolve(parsed_book, xpointer(path)).value == point(parsed_book, "p", gap, position)


@pytest.mark.parametrize(
    ("markup", "path", "element_id", "position"),
    [
        pytest.param('<p id="p">a   b</p>', "p/text().2", "p", 4, id="collapsed spaces"),
        pytest.param('<p id="p">a\n\t b</p>', "p/text().2", "p", 4, id="collapsed mixed run"),
        pytest.param('<pre id="p">a   b</pre>', "pre/text().2", "p", 2, id="raw inside pre"),
        pytest.param(
            '<pre><code id="c">a  b</code></pre>',
            "pre/code/text().2",
            "c",
            2,
            id="raw inside an inline element in pre",
        ),
    ],
)
def test_text_offset_counts_crengine_collapsed_text_and_lands_on_raw_text(
    markup: str, path: str, element_id: str, position: int
) -> None:
    parsed_book = book(markup)

    found = resolve(parsed_book, xpointer(path)).value

    assert found == point(parsed_book, element_id, 0, position)


@pytest.mark.parametrize(
    ("markup", "path", "element_id"),
    [
        pytest.param('<p>a</p><p id="p">b</p>', "p[2]", "p", id="element only"),
        pytest.param('<p>a <img id="i"/> b</p>', "p/img.0", "i", id="offset on an image"),
        pytest.param('<div><hr/><hr id="h"/></div>', "div/hr[2].0", "h", id="offset on a rule"),
    ],
)
def test_element_position_is_the_start_inside_the_element(
    markup: str, path: str, element_id: str
) -> None:
    parsed_book = book(markup)

    found = resolve(parsed_book, xpointer(path))

    assert found.value == point(parsed_book, element_id, 0, 0)
    assert found.confidence is Confidence.EXACT


def test_text_offset_counts_a_soft_hyphen_as_crengine_keeps_it() -> None:
    parsed_book = book('<p id="p">a&#173;b</p>')

    found = resolve(parsed_book, xpointer("p/text().2")).value

    assert found == point(parsed_book, "p", 0, 2)
    assert found.offset == 1


def test_offset_past_the_text_node_is_clamped_to_its_end() -> None:
    parsed_book = book('<p id="p">abc</p>')

    found = resolve(parsed_book, xpointer("p/text().7"))

    assert found.value == point(parsed_book, "p", 0, 3)
    assert found.confidence is Confidence.ADJUSTED


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("/body/DocFragment[3]/body/p/text().0", id="fragment past the spine"),
        pytest.param("/body/DocFragment[1]/body/p[9]/text().0", id="missing step"),
        pytest.param("/body/DocFragment[1]/body/p/text()[2].0", id="text node past the gaps"),
        pytest.param("/body/DocFragment[1]/body/div/text().0", id="element without text"),
        pytest.param("/body/DocFragment[1]/body/p.3", id="non-zero offset on an element"),
    ],
)
def test_xpointer_naming_no_place_raises_unresolved_error(text: str) -> None:
    parsed_book = book("<p>ab</p><div><p>c</p></div>", "<p>d</p>")

    with pytest.raises(UnresolvedError):
        resolve(parsed_book, XPointer.parse(text))


def test_fragment_naming_a_non_document_spine_item_raises_unresolved_error() -> None:
    data = epub_archive(
        [ManifestItem("cover", "cover.svg", "image/svg+xml"), ManifestItem("a", "a.xhtml")],
        ["cover", "a"],
        {"OEBPS/cover.svg": b"<svg/>", "OEBPS/a.xhtml": xhtml("<p>ab</p>")},
    )

    with pytest.raises(UnresolvedError):
        resolve(parsed(Book.from_bytes(data)), xpointer("p/text().0", fragment=1))


def test_range_resolves_to_a_span_between_both_ends() -> None:
    parsed_book = book('<p id="p">Hello world</p>')

    found = resolve_range(
        parsed_book, XPointerRange(xpointer("p/text().0"), xpointer("p/text().5"))
    )

    assert found.value.start == point(parsed_book, "p", 0, 0)
    assert found.value.end == point(parsed_book, "p", 0, 5)
    assert found.confidence is Confidence.EXACT


def test_range_may_have_zero_length() -> None:
    parsed_book = book('<p id="p">Hello</p>')
    end = xpointer("p/text().2")

    span = resolve_range(parsed_book, XPointerRange(end, end)).value

    assert span.start == span.end


def test_range_confidence_is_the_worse_of_its_two_ends() -> None:
    parsed_book = book('<p id="p">Hello</p>')

    found = resolve_range(
        parsed_book, XPointerRange(xpointer("p/text().1"), xpointer("p/text().9"))
    )

    assert found.confidence is Confidence.ADJUSTED


def test_reversed_range_raises_unresolved_error() -> None:
    parsed_book = book("<p>Hello</p>")

    with pytest.raises(UnresolvedError):
        resolve_range(parsed_book, XPointerRange(xpointer("p/text().4"), xpointer("p/text().1")))


def test_range_with_an_end_that_names_no_place_raises_unresolved_error() -> None:
    parsed_book = book("<p>Hello</p>")

    with pytest.raises(UnresolvedError):
        resolve_range(parsed_book, XPointerRange(xpointer("p/text().1"), xpointer("p[2]/text().0")))
