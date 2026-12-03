import unicodedata
from collections.abc import Iterator
from itertools import islice

import pytest
from book_helpers import book, document_ends, has_text, named_book, point, sampled_points
from corpus_pins import CORPUS_NAMES, corpus_book
from epub_archive import ManifestItem, epub_archive
from readium_helpers import FIRST_HREF, text_locator

from crossbill_location import Book
from crossbill_location._hub import Offset, ParsedBook, Span, TreePoint, parsed
from crossbill_location._match import comparison_form
from crossbill_location._result import Confidence, ParseError, UnformattableError, UnresolvedError
from crossbill_location.readium import (
    Locations,
    Locator,
    Text,
    format,
    format_range,
    resolve,
    resolve_range,
)
from crossbill_location.xpoint import format_range as xpoint_format_range

FULL_JSON: dict[str, object] = {
    "href": "OEBPS/c0.xhtml",
    "type": "application/xhtml+xml",
    "title": "One",
    "locations": {
        "progression": 0.5,
        "position": 3,
        "totalProgression": 0.25,
        "cssSelector": "#p",
        "fragments": ["t=1"],
    },
    "text": {"before": "a ", "highlight": "b", "after": " c"},
}


def test_locator_reads_every_readium_field() -> None:
    assert Locator.from_json(FULL_JSON) == Locator(
        "OEBPS/c0.xhtml",
        "application/xhtml+xml",
        "One",
        Locations(0.5, 3, 0.25, "#p", ("t=1",)),
        Text("a ", "b", " c"),
    )


def test_locator_json_round_trips() -> None:
    assert Locator.from_json(FULL_JSON).to_json() == FULL_JSON


def test_locator_json_drops_unknown_keys_and_reads_null_as_no_value() -> None:
    locator = Locator.from_json(
        {"href": "a.xhtml", "type": None, "extra": 1, "locations": {"other": 2}, "text": None}
    )

    assert locator == Locator("a.xhtml")
    assert locator.to_json() == {"href": "a.xhtml"}


def test_locator_progression_may_be_an_integer() -> None:
    assert Locator.from_json({"href": "a", "locations": {"progression": 1}}).locations == (
        Locations(progression=1.0)
    )


@pytest.mark.parametrize(
    "data",
    [
        pytest.param({"href": 3}, id="href not a string"),
        pytest.param({"href": "a", "type": 3}, id="type not a string"),
        pytest.param({"href": "a", "title": []}, id="title not a string"),
        pytest.param({"href": "a", "locations": "x"}, id="locations not an object"),
        pytest.param({"href": "a", "locations": {"position": 1.5}}, id="position not an integer"),
        pytest.param({"href": "a", "locations": {"position": True}}, id="position a boolean"),
        pytest.param({"href": "a", "locations": {"progression": "0.5"}}, id="progression a string"),
        pytest.param(
            {"href": "a", "locations": {"progression": False}}, id="progression a boolean"
        ),
        pytest.param(
            {"href": "a", "locations": {"progression": float("nan")}}, id="progression not a number"
        ),
        pytest.param(
            {"href": "a", "locations": {"progression": float("inf")}}, id="progression infinite"
        ),
        pytest.param(
            {"href": "a", "locations": {"fragments": ["a", 1]}}, id="fragment not a string"
        ),
        pytest.param({"href": "a", "locations": {"cssSelector": 1}}, id="selector not a string"),
        pytest.param({"href": "a", "text": "x"}, id="text not an object"),
        pytest.param({"href": "a", "text": {"highlight": 3}}, id="highlight not a string"),
    ],
)
def test_locator_from_json_raises_parse_error_for_a_malformed_value(
    data: dict[str, object],
) -> None:
    with pytest.raises(ParseError):
        Locator.from_json(data)


SAMPLE = '<p id="p">Hello brave new world.</p><p id="q">The end.</p>'


def test_text_resolves_by_the_quote_even_with_a_progression() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(parsed_book, text_locator("brave", locations=Locations(progression=0.9)))

    assert found.value.text() == "brave"
    assert found.confidence is Confidence.EXACT


def test_a_progression_without_text_resolves_approximately() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(
        parsed_book, text_locator(" ", "\n", "", locations=Locations(progression=0.5))
    )

    assert found.value.start == found.value.end == parsed_book.point_at(15)
    assert found.confidence is Confidence.APPROXIMATE


def test_a_progression_of_one_stays_in_its_own_document() -> None:
    parsed_book = book("<p id='p'>first</p>", "<p>second</p>")

    found = resolve(parsed_book, text_locator(locations=Locations(progression=1.0)))

    assert found.value == point(parsed_book, "p", 0, 5)
    assert isinstance(found.value, TreePoint)
    assert found.value.spine_index == 0


def test_a_progression_in_a_document_without_text_stays_in_it() -> None:
    parsed_book = book("<p><img src='a.png'/></p>", "<p>second</p>")

    found = resolve(parsed_book, text_locator(locations=Locations(progression=0.5)))

    assert isinstance(found.value, TreePoint)
    assert (found.value.spine_index, found.value.offset) == (0, 0)


def test_a_caret_at_the_end_of_a_document_stays_in_it() -> None:
    parsed_book = book("<p id='p'>first</p>", "<p>second</p>")

    found = resolve(parsed_book, text_locator("", "first", ""))

    assert found.value == point(parsed_book, "p", 0, 5)


def test_a_locator_without_text_or_progression_is_unresolved() -> None:
    with pytest.raises(UnresolvedError, match="neither text nor a progression"):
        resolve(book(SAMPLE), text_locator(locations=Locations(css_selector="#p")))


def test_selector_and_fragments_are_ignored() -> None:
    parsed_book = book(SAMPLE)
    locator = Locator(
        FIRST_HREF,
        locations=Locations(css_selector="#q", fragments=("p",)),
        text=Text(highlight="brave"),
    )

    assert resolve_range(parsed_book, locator).value.text() == "brave"


def test_the_quote_is_searched_only_in_the_document_href_names() -> None:
    parsed_book = book("<p>first</p>", "<p>second</p>")

    with pytest.raises(UnresolvedError, match="not in the document"):
        resolve(parsed_book, text_locator("second"))


def test_the_quote_is_compared_in_comparison_form() -> None:
    parsed_book = book("<p>No&#173;e&#776;l was</p><p>here</p>")

    found = resolve_range(parsed_book, text_locator("Noël  was here"))

    assert found.value.text() == "Noe\u0308l was\nhere"
    assert found.confidence is Confidence.EXACT


def test_a_quote_cut_inside_a_decomposed_character_is_not_found() -> None:
    with pytest.raises(UnresolvedError):
        resolve(book("<p>Noël</p>"), text_locator("Noe"))


def test_an_absent_quote_is_unresolved_even_with_a_progression() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        resolve(
            book(SAMPLE),
            text_locator("Hello brave old world", locations=Locations(progression=0.1)),
        )


def test_the_match_leaves_out_whitespace_at_the_quote_edges() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(parsed_book, text_locator(" brave "))

    assert (found.value.start.offset, found.value.end.offset) == (6, 11)


def test_the_match_ends_directly_after_its_last_character() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(parsed_book, text_locator("world."))

    assert found.value.end == point(parsed_book, "p", 0, 22)
    assert found.value.end < parsed_book.point_at(found.value.end.offset)


def test_resolve_gives_the_start_of_the_match() -> None:
    parsed_book = book(SAMPLE)

    assert resolve(parsed_book, text_locator("new")).value == point(parsed_book, "p", 0, 12)


def test_a_caret_lands_where_before_ends() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(parsed_book, text_locator("", "Hello brave"))

    assert found.value.start is found.value.end
    assert found.value.start == point(parsed_book, "p", 0, 11)
    assert found.confidence is Confidence.EXACT


def test_a_caret_without_before_lands_where_after_starts() -> None:
    parsed_book = book(SAMPLE)

    found = resolve_range(parsed_book, text_locator(None, None, "The end"))

    assert found.value.start == point(parsed_book, "q", 0, 0)


def test_a_caret_after_a_repeated_before_is_decided_by_after() -> None:
    parsed_book = book('<p id="p">ab x ab y</p>')

    found = resolve_range(parsed_book, text_locator("", "ab", " y"))

    assert found.value.start == point(parsed_book, "p", 0, 7)
    assert found.confidence is Confidence.EXACT


def test_a_caret_after_a_repeated_before_without_deciding_after_is_ambiguous() -> None:
    parsed_book = book('<p id="p">ab x ab y</p>')

    found = resolve_range(parsed_book, text_locator("", "ab", " z"))

    assert found.value.start == point(parsed_book, "p", 0, 2)
    assert found.confidence is Confidence.AMBIGUOUS


def test_a_caret_formats_as_one_xpointer() -> None:
    parsed_book = book(SAMPLE)
    found = resolve_range(parsed_book, text_locator("", "Hello", " brave")).value

    formatted = xpoint_format_range(found)

    assert formatted.start == formatted.end


def test_a_caret_with_context_that_is_absent_is_unresolved() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        resolve(book(SAMPLE), text_locator("", "Goodbye"))


@pytest.mark.parametrize(
    ("progression", "offset"),
    [(0.0, 3), (0.5, 6), (0.7, 7), (1.0, 9), (-2.0, 3), (2.0, 9)],
    ids=["start", "middle", "rounded", "end", "clamped below", "clamped above"],
)
def test_a_progression_is_the_share_of_its_document(progression: float, offset: int) -> None:
    parsed_book = book("<p>abc</p>", "<p>defghi</p>")

    found = resolve(
        parsed_book,
        text_locator(href="OEBPS/c1.xhtml", locations=Locations(progression=progression)),
    )

    assert isinstance(found.value, TreePoint)
    assert (found.value.spine_index, found.value.offset) == (1, offset)
    assert found.confidence is Confidence.APPROXIMATE


REPEATED = "<p>one x two x two x end</p>"


@pytest.mark.parametrize(
    ("text", "start", "confidence"),
    [
        pytest.param(Text("q", "one", "q"), 0, Confidence.EXACT, id="once, context ignored"),
        pytest.param(Text("two ", "x", " end"), 16, Confidence.EXACT, id="context fits one"),
        pytest.param(Text("", "x", " end"), 16, Confidence.EXACT, id="after alone fits one"),
        pytest.param(Text("q", "x", "q"), 4, Confidence.AMBIGUOUS, id="context fits none"),
        pytest.param(Text(None, "x", None), 4, Confidence.AMBIGUOUS, id="no context"),
        pytest.param(Text("two ", "x", ""), 10, Confidence.AMBIGUOUS, id="context fits several"),
        pytest.param(
            Text("Once upon a time: one ", "x", " two"), 4, Confidence.EXACT, id="before cut short"
        ),
        pytest.param(
            Text("two ", "x", " end. The End"), 16, Confidence.EXACT, id="after cut short"
        ),
    ],
)
def test_confidence_follows_how_many_occurrences_fit(
    text: Text, start: int, confidence: Confidence
) -> None:
    parsed_book = book(REPEATED)

    found = resolve_range(parsed_book, Locator(FIRST_HREF, text=text))

    assert found.value.start.offset == start
    assert found.confidence is confidence


def test_formatting_quotes_the_span_with_context_from_its_document() -> None:
    parsed_book = book("<p>Before</p>", '<p id="p">Hello brave</p><p id="q">new world.</p>')

    locator = format_range(Span(point(parsed_book, "p", 0, 6, 1), point(parsed_book, "q", 0, 3, 1)))

    assert locator.text == Text("Hello ", "brave\nnew", " world.")


def test_formatting_keeps_up_to_40_characters_of_context() -> None:
    words = " ".join(f"w{number}" for number in range(40))
    parsed_book = book(f'<p id="p">{words}</p>')

    locator = format_range(Span(point(parsed_book, "p", 0, 50), point(parsed_book, "p", 0, 53)))

    assert locator.text == Text(words[10:50], words[50:53], words[53:93])


def test_a_point_formats_as_an_empty_highlight_between_its_contexts() -> None:
    parsed_book = book(SAMPLE)

    locator = format(point(parsed_book, "p", 0, 6))

    assert locator.text == Text("Hello ", "", "brave new world.\nThe end.")


def test_progression_is_the_start_offset_within_its_document() -> None:
    parsed_book = book("<p>abc</p>", '<p id="p">defg</p>')

    locator = format_range(Span(point(parsed_book, "p", 0, 1, 1), point(parsed_book, "p", 0, 3, 1)))

    assert locator.locations.progression == 0.25


def test_progression_in_a_document_without_text_is_zero() -> None:
    parsed_book = book("<p>abc</p>", "<p><img src='a.png'/></p>")

    assert format(document_ends(parsed_book, 1)[0]).locations.progression == 0.0


def test_format_writes_no_title_position_total_progression_or_fragments() -> None:
    parsed_book = book(SAMPLE)

    payload = format(point(parsed_book, "p", 0, 1)).to_json()

    assert set(payload) == {"href", "type", "locations", "text"}
    assert set(payload["locations"]) == {"progression", "cssSelector"}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("markup", "start", "end", "selector"),
    [
        pytest.param('<p id="p">ab</p>', ("p", 0, 0), ("p", 0, 1), "#p", id="own id"),
        pytest.param(
            '<div id="d"><p>a</p><p id="p">b</p></div>',
            ("p", 0, 0),
            ("p", 0, 1),
            "#p",
            id="id inside an id",
        ),
        pytest.param(
            '<div id="d"><p>a</p><p id="p.1">b</p></div>',
            ("p.1", 0, 0),
            ("p.1", 0, 1),
            "#d > p:nth-child(2)",
            id="id needing escaping",
        ),
        pytest.param(
            '<p id="x">a</p><p id="x">b</p>',
            ("x", 0, 0),
            ("x", 0, 1),
            "body > p:nth-child(1)",
            id="id that is not unique",
        ),
        pytest.param(
            '<p>a</p><div><p id="1">b</p></div>',
            ("1", 0, 0),
            ("1", 0, 1),
            "body > div:nth-child(2) > p:nth-child(1)",
            id="id starting with a digit",
        ),
        pytest.param('<p id="p">a</p><p id="q">b</p>', ("p", 0, 0), ("q", 0, 1), "body", id="body"),
        pytest.param(
            '<div id="d"><p id="p">a<b id="b">b</b></p></div>',
            ("p", 0, 0),
            ("b", 0, 1),
            "#p",
            id="deepest element holding both ends",
        ),
    ],
)
def test_css_selector_names_the_deepest_element_holding_both_ends(
    markup: str, start: tuple[str, int, int], end: tuple[str, int, int], selector: str
) -> None:
    parsed_book = book(markup)

    locator = format_range(Span(point(parsed_book, *start), point(parsed_book, *end)))

    assert locator.locations.css_selector == selector


def test_css_selector_above_the_body_is_the_root_name() -> None:
    parsed_book = book(SAMPLE)

    assert format(document_ends(parsed_book, 0)[0]).locations.css_selector == "html"


def test_type_is_the_spine_items_media_type() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.html", "text/html")],
        ["a"],
        {"OEBPS/a.html": b'<html><body><p id="p">ab</p></body></html>'},
    )
    parsed_book = parsed(Book.from_bytes(data))

    assert format(point(parsed_book, "p", 0, 1)).type == "text/html"


def test_href_is_the_container_path_percent_encoded() -> None:
    parsed_book = named_book({"Text/ch 1é.xhtml": '<p id="p">ab</p>'})

    assert format(point(parsed_book, "p", 0, 1)).href == "OEBPS/Text/ch%201%C3%A9.xhtml"


def test_a_span_across_spine_documents_is_unformattable() -> None:
    parsed_book = book('<p id="p">ab</p>', '<p id="q">cd</p>')

    with pytest.raises(UnformattableError, match="one resource"):
        format_range(Span(point(parsed_book, "p", 0, 1), point(parsed_book, "q", 0, 1, 1)))


@pytest.mark.parametrize(
    "href",
    [
        "OEBPS/Text/ch%201.xhtml",
        "OEBPS/Text/ch 1.xhtml",
        "/OEBPS/Text/ch%201.xhtml",
        "OEBPS/Text/ch%201.xhtml#p",
        "OEBPS/Text/ch%201.xhtml?x=1#p",
    ],
)
def test_href_names_the_container_path_encoded_or_literal(href: str) -> None:
    parsed_book = named_book({"Text/ch 1.xhtml": "<p>ab</p>"})

    assert resolve_range(parsed_book, text_locator("ab", href=href)).value.text() == "ab"


@pytest.mark.parametrize(
    "href", ["ch%201.xhtml", "Text/ch%201.xhtml", "OEBPS/Text/ch%202.xhtml", "OEBPS/Text"]
)
def test_any_other_href_is_unresolved(href: str) -> None:
    parsed_book = named_book({"Text/ch 1.xhtml": "<p>ab</p>"})

    with pytest.raises(UnresolvedError, match="no spine item"):
        resolve(parsed_book, text_locator("ab", href=href))


def test_href_of_a_spine_item_that_is_no_document_is_unresolved() -> None:
    data = epub_archive([ManifestItem("a", "a.png", "image/png")], ["a"], {"OEBPS/a.png": b"png"})

    with pytest.raises(UnresolvedError, match="not a document"):
        resolve(Book.from_bytes(data), text_locator("ab", href="OEBPS/a.png"))


SPANS_PER_BOOK = 40
SPAN_WIDTH = 5


def same_document_spans(parsed_book: ParsedBook) -> Iterator[Span]:
    """Spans between sampled points a few samples apart, both in one spine document that
    has text.
    """
    points = sorted(sampled_points(parsed_book))
    stride = max(1, len(points) // SPANS_PER_BOOK)
    pairs = islice(zip(points, points[SPAN_WIDTH:], strict=False), None, None, stride)
    return (
        Span(start, end)
        for start, end in pairs
        if start.spine_index == end.spine_index and has_text(parsed_book, start.spine_index)
    )


def visible(parsed_book: ParsedBook, span: Span) -> tuple[int, int]:
    """The span's offsets without the whitespace at its edges."""
    characters = parsed_book.counted_text(span.start.offset, span.end.offset)
    leading = len(characters) - len(characters.lstrip())
    return span.start.offset + leading, span.start.offset + len(characters.rstrip())


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_spans_resolve_back_to_the_same_text(name: str) -> None:
    parsed_book = corpus_book(name)

    for span in same_document_spans(parsed_book):
        found = resolve_range(parsed_book, format_range(span))
        assert found.confidence is not Confidence.APPROXIMATE
        assert comparison_form(found.value.text()) == comparison_form(span.text())
        if found.confidence is Confidence.EXACT:
            assert visible(parsed_book, found.value) == visible(parsed_book, span)


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_points_resolve_back_to_the_same_offset(name: str) -> None:
    parsed_book = corpus_book(name)

    for span in same_document_spans(parsed_book):
        found = resolve(parsed_book, format(span.start))
        assert found.confidence is Confidence.EXACT
        assert found.value.offset == span.start.offset


SCRIPTS = [
    pytest.param(
        "क्षत्रिय राजा ने कहा कि धर्म की रक्षा करना हमारा कर्तव्य है और सत्य ही ईश्वर है।",
        id="Hindi",
    ),
    pytest.param("ภาษาไทยเป็นภาษาที่มีวรรณยุกต์และสระที่อยู่ด้านบนและด้านล่างของพยัญชนะทุกตัว", id="Thai"),
    pytest.param(
        unicodedata.normalize(
            "NFD", "Tiếng Việt có nhiều dấu thanh và dấu phụ trên các nguyên âm của chữ."
        ),
        id="decomposed Vietnamese",
    ),
    pytest.param(
        "A family \U0001f468‍\U0001f469‍\U0001f467 and a heart ❤️ and"
        " a flag \U0001f3f3️‍\U0001f308 and a thumb \U0001f44d\U0001f3fd here.",
        id="emoji sequences",
    ),
]


@pytest.mark.parametrize("paragraph", SCRIPTS)
def test_every_formatted_point_resolves_back_when_exact(paragraph: str) -> None:
    parsed_book = book(f"<p>{paragraph}</p>")

    for offset in range(parsed_book.length + 1):
        found = resolve(parsed_book, format(parsed_book.point_at(offset)))
        if found.confidence is Confidence.EXACT:
            assert found.value.offset == offset


def test_a_context_cut_inside_a_surrogate_pair_still_resolves() -> None:
    parsed_book = book('<p id="p">x \U0001f600 Hello brave</p>')
    low_half = "\U0001f600".encode("utf-16-le", "surrogatepass")[2:].decode(
        "utf-16-le", "surrogatepass"
    )

    found = resolve(parsed_book, text_locator("", f"{low_half} Hello", " brave"))

    assert found.value == point(parsed_book, "p", 0, 9)
    assert found.confidence is Confidence.EXACT


def test_a_quote_with_a_context_cut_inside_a_cluster_fits() -> None:
    parsed_book = book("<p>éx ab y êx ab z</p>")

    found = resolve_range(parsed_book, text_locator("ab", "̂x ", " z"))

    assert found.value.start.offset == 13
    assert found.confidence is Confidence.EXACT


def test_a_quote_still_starts_on_a_cluster_edge() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        resolve(book("<p>éx</p>"), text_locator("́x"))


def test_a_caret_after_whitespace_and_an_ignorable_lands_after_the_whitespace() -> None:
    parsed_book = book('<p id="p">foo bar</p>')

    after_before = resolve(parsed_book, text_locator("", "foo \u200b", "bar"))
    before_after = resolve(parsed_book, text_locator(None, None, "\u200b bar"))

    assert after_before.value == point(parsed_book, "p", 0, 4)
    assert before_after.value == point(parsed_book, "p", 0, 3)


@pytest.mark.parametrize("progression", [float("nan"), float("inf"), float("-inf")])
def test_a_progression_that_is_not_finite_is_unresolved(progression: float) -> None:
    with pytest.raises(UnresolvedError, match="not a finite number"):
        resolve(book(SAMPLE), text_locator(locations=Locations(progression=progression)))


@pytest.mark.parametrize("key", ["progression", "totalProgression"])
def test_a_huge_integer_progression_raises_parse_error(key: str) -> None:
    with pytest.raises(ParseError, match="ill-typed"):
        Locator.from_json({"href": "a", "locations": {key: 10**400}})


@pytest.mark.parametrize("data", [[], "a.xhtml", None, 3])
def test_a_locator_that_is_not_an_object_raises_parse_error(data: object) -> None:
    with pytest.raises(ParseError, match="JSON object"):
        Locator.from_json(data)  # type: ignore[arg-type]


def test_href_names_the_decoded_path_before_a_literal_one() -> None:
    parsed_book = named_book({"a%20b.xhtml": "<p>literal</p>", "a b.xhtml": "<p>spaced</p>"})
    found = resolve_range(parsed_book, text_locator("spaced", href="OEBPS/a%20b.xhtml"))

    assert found.value.text() == "spaced"


def test_a_file_the_spine_lists_twice_resolves_into_its_first_listing() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml")],
        ["a", "a"],
        {"OEBPS/a.xhtml": b'<html><body><p id="p">ab</p></body></html>'},
    )

    found = resolve(Book.from_bytes(data), text_locator("ab", href="OEBPS/a.xhtml"))

    assert isinstance(found.value, TreePoint)
    assert found.value.spine_index == 0


def test_point_at_raises_value_error_in_a_book_without_documents() -> None:
    data = epub_archive([ManifestItem("a", "a.png", "image/png")], ["a"], {"OEBPS/a.png": b"png"})

    with pytest.raises(ValueError, match="no spine document"):
        Book.from_bytes(data).point_at(Offset(0))
