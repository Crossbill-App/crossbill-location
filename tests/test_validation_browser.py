import pytest
from book_helpers import epub

from crossbill_location.readium import Text
from crossbill_location.xpoint import XPointer
from validation.browser import BookDom, parse_document, selection_text

HREF = "OEBPS/c0.xhtml"


@pytest.mark.parametrize(
    ("dom", "start", "end", "expected"),
    [
        pytest.param("a b c", 2, 3, Text("a ", "b", " c"), id="plain"),
        pytest.param(
            "a\n b \n c", 1, 6, Text("a ", "b", " c"), id="edge whitespace goes to the contexts"
        ),
        pytest.param(
            "  a\t\tb\ufeffc  ",
            2,
            9,
            Text("", "a bc", ""),
            id="collapsed, BOM gone, far ends trimmed",
        ),
        pytest.param(
            "x" * 50 + "q" + "y" * 50, 50, 51, Text("x" * 40, "q", "y" * 40), id="40 of context"
        ),
        pytest.param("a\u00a0b", 1, 3, Text("a ", "b", ""), id="no-break space is whitespace"),
    ],
)
def test_selection_text_is_what_the_web_reader_sends(
    dom: str, start: int, end: int, expected: Text
) -> None:
    assert selection_text(dom, start, end) == expected


def test_a_whitespace_only_selection_sends_nothing() -> None:
    assert selection_text("a \n b", 1, 4) is None


def selection(body: str, start: str, end: str) -> Text | None:
    return BookDom(epub(body)).selection(HREF, XPointer(start), XPointer(end))


def test_ends_are_placed_by_their_xpointers_in_the_dom_text() -> None:
    body = "<p>One <b>two</b>\n   three</p><p>four</p>"

    found = selection(
        body, "/body/DocFragment/body/p[1]/b/text().0", "/body/DocFragment/body/p[1]/text()[2].6"
    )

    assert found == Text("One ", "two three", "four")


def test_a_comment_does_not_split_a_text_node() -> None:
    found = selection(
        "<p>ab<!-- note -->cd</p>",
        "/body/DocFragment/body/p/text().1",
        "/body/DocFragment/body/p/text().3",
    )

    assert found == Text("a", "bc", "d")


def test_a_leading_whitespace_only_gap_is_not_a_text_node() -> None:
    found = selection(
        "<div>\n  <p>x</p>tail end</div>",
        "/body/DocFragment/body/div/text().5",
        "/body/DocFragment/body/div/text().8",
    )

    assert found == Text("xtail ", "end", "")


def test_offsets_in_pre_count_raw_code_points() -> None:
    found = selection(
        "<pre>a  b  c</pre>",
        "/body/DocFragment/body/pre/text().3",
        "/body/DocFragment/body/pre/text().4",
    )

    assert found == Text("a ", "b", " c")


def test_an_element_form_end_is_the_start_of_the_element() -> None:
    found = selection(
        '<p>ab</p><p><img src="x.png"/>cd</p>',
        "/body/DocFragment/body/p[1]/text().1",
        "/body/DocFragment/body/p[2]/img.0",
    )

    assert found == Text("a", "b", "cd")


def test_named_html_entities_are_text() -> None:
    found = selection(
        "<p>a&nbsp;b&eacute;c</p>",
        "/body/DocFragment/body/p/text().2",
        "/body/DocFragment/body/p/text().4",
    )

    assert found == Text("a ", "bé", "c")


def test_an_xpointer_outside_the_document_raises() -> None:
    with pytest.raises(LookupError):
        selection(
            "<p>a</p>", "/body/DocFragment/body/p[2]/text().0", "/body/DocFragment/body/p/text().1"
        )


def test_named_entities_are_defined_outside_cdata_sections_only() -> None:
    document = parse_document(b"<p>&eacute;<![CDATA[&eacute;]]><!-- &nope; --></p>")

    assert document.text == "\u00e9&eacute;"
