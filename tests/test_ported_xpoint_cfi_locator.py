"""The cases of xpoint-cfi's test_locator.py, on its sample book.

Where crossbill-location keeps xpoint-cfi's behaviour, a test makes the same assertion.
Where the readium codec decided otherwise (no fuzzy matching, the selector ignored, one
confidence for a match that nothing else could be, href by container path only), a test
asserts the new rule for the same scenario.
"""

import dataclasses
import unicodedata
from urllib.parse import unquote

import pytest
from book_helpers import book, document_ends, named_book
from readium_helpers import text_locator
from text_helpers import EMOJI, SOFT_HYPHEN
from xpoint_helpers import xpointer_text

from crossbill_location._hub import ParsedBook, Span
from crossbill_location._match import Mapped, comparison_form
from crossbill_location._result import Confidence, ParseError, Resolved, UnresolvedError
from crossbill_location.readium import (
    CONTEXT_LENGTH,
    Locations,
    Locator,
    Text,
    format,
    format_range,
    resolve,
    resolve_range,
)
from crossbill_location.xpoint import XPointer, XPointerRange
from crossbill_location.xpoint import format as xpoint_format
from crossbill_location.xpoint import format_range as xpoint_format_range
from crossbill_location.xpoint import resolve as xpoint_resolve
from crossbill_location.xpoint import resolve_range as xpoint_resolve_range

CHAP1 = (
    '<div id="intro">'
    "<p>Hello <i>brave</i> new <b>world</b>.</p>"
    "<p>Before<!--a comment-->after the comment.</p>"
    f"<p>An emoji {EMOJI} sits mid sentence.</p>"
    f"<p>A hy{SOFT_HYPHEN}phen{SOFT_HYPHEN}ated word appears here.</p>"
    "<p>The cat sat on the mat.</p>"
    "<p>The cat sat on the hat.</p>"
    "</div>"
)
CHAP2 = "<h1>Two</h1><p>Second chapter body.</p>"
CHAP1_HREF = "OEBPS/chap1.xhtml"
SCOPED = '<p>alpha<span id="s">beta</span>gamma</p>'


@pytest.fixture
def sample() -> ParsedBook:
    return named_book({"chap1.xhtml": CHAP1, "chap2.xhtml": CHAP2})


def span_of(parsed_book: ParsedBook, start: str, end: str) -> Span:
    found = xpoint_resolve_range(parsed_book, XPointerRange(XPointer(start), XPointer(end)))
    return found.value


def locator_of(parsed_book: ParsedBook, start: str, end: str) -> Locator:
    return format_range(span_of(parsed_book, start, end))


def round_trip(parsed_book: ParsedBook, start: str, end: str) -> Resolved[Span]:
    return resolve_range(parsed_book, locator_of(parsed_book, start, end))


def test_locator_carries_the_resource_href_and_media_type(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[1]/text()[3].1")
    )

    assert locator.href == CHAP1_HREF
    assert locator.type == "application/xhtml+xml"


def test_highlight_is_the_ranges_text(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[1]/text()[3].1")
    )

    assert locator.text.highlight == "Hello brave new world."


def test_context_windows_surround_the_quote(sample: ParsedBook) -> None:
    text = locator_of(
        sample, xpointer_text("div/p[5]/text().4"), xpointer_text("div/p[5]/text().7")
    ).text

    assert text.highlight == "cat"
    assert text.before is not None
    assert text.before.endswith("The ")
    assert text.after is not None
    assert text.after.startswith(" sat on the mat.")


def test_context_windows_are_bounded(sample: ParsedBook) -> None:
    text = locator_of(
        sample, xpointer_text("div/p[5]/text().4"), xpointer_text("div/p[5]/text().7")
    ).text

    assert len(text.before or "") <= CONTEXT_LENGTH
    assert len(text.after or "") <= CONTEXT_LENGTH


def test_css_selector_names_the_enclosing_element(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[5]/text().0"), xpointer_text("div/p[5]/text().3")
    )

    assert locator.locations.css_selector == "#intro > p:nth-child(5)"


def test_css_selector_of_a_cross_element_range_is_the_common_ancestor(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[2]/text().3")
    )

    assert locator.locations.css_selector == "#intro"


def test_progression_grows_through_the_resource(sample: ParsedBook) -> None:
    first = locator_of(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[1]/text().5")
    )
    last = locator_of(
        sample, xpointer_text("div/p[6]/text().0"), xpointer_text("div/p[6]/text().3")
    )

    assert first.locations.progression == 0.0
    assert last.locations.progression is not None
    assert 0.0 < last.locations.progression < 1.0


def test_single_point_locator_has_an_empty_highlight_between_its_contexts(
    sample: ParsedBook,
) -> None:
    text = format(xpoint_resolve(sample, XPointer(xpointer_text("div/p[1]/text().6"))).value).text

    assert text.highlight == ""
    assert text.before is not None
    assert text.before.endswith("Hello ")
    assert text.after is not None
    assert text.after.startswith("brave")


def test_locator_serializes_to_the_readium_json_shape(sample: ParsedBook) -> None:
    payload = locator_of(
        sample, xpointer_text("div/p[5]/text().4"), xpointer_text("div/p[5]/text().7")
    ).to_json()

    assert payload["href"] == CHAP1_HREF
    assert payload["type"] == "application/xhtml+xml"
    assert set(payload["locations"]) == {"progression", "cssSelector"}  # type: ignore[arg-type]
    assert set(payload["text"]) == {"before", "highlight", "after"}  # type: ignore[arg-type]
    assert "title" not in payload


def test_locator_dict_round_trips(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[5]/text().4"), xpointer_text("div/p[5]/text().7")
    )

    assert Locator.from_json(locator.to_json()) == locator


def test_locator_from_json_tolerates_missing_fields() -> None:
    assert Locator.from_json({"href": "a.xhtml"}) == Locator(
        "a.xhtml", None, None, Locations(), Text()
    )


@pytest.mark.parametrize(
    "data",
    [{"href": "a.xhtml", "locations": 7}, {"href": "a.xhtml", "text": {"highlight": 3}}],
    ids=["locations", "highlight"],
)
def test_locator_from_json_rejects_ill_typed_fields(data: dict[str, object]) -> None:
    with pytest.raises(ParseError, match="ill-typed"):
        Locator.from_json(data)


def test_locator_from_json_requires_an_href() -> None:
    with pytest.raises(ParseError, match="href"):
        Locator.from_json({"type": "application/xhtml+xml"})


def test_round_trip_returns_the_same_text(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[5]/text().0"), xpointer_text("div/p[5]/text().23")
    )

    assert found.value.text() == "The cat sat on the mat."
    assert found.confidence is Confidence.EXACT


def test_quote_at_the_start_of_the_resource_has_only_a_following_context(
    sample: ParsedBook,
) -> None:
    locator = locator_of(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[1]/text()[3].1")
    )
    found = resolve_range(sample, locator)

    assert locator.text.before == ""
    assert found.value.text() == "Hello brave new world."
    assert found.confidence is Confidence.EXACT


def test_round_trip_across_inline_elements(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[1]/text()[2].1"), xpointer_text("div/p[1]/text()[3].0")
    )

    assert found.value.text() == "new world"


def test_round_trip_across_paragraphs(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[5]/text().0"), xpointer_text("div/p[6]/text().7")
    )

    assert found.value.text() == "The cat sat on the mat.\nThe cat"


def test_round_trip_over_a_comment_in_the_content(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[2]/text().0"), xpointer_text("div/p[2]/text().18")
    )

    assert found.value.text() == "Beforeafter the co"
    assert found.confidence is Confidence.EXACT


def test_round_trip_after_an_astral_character(sample: ParsedBook) -> None:
    start, end = xpointer_text("div/p[3]/text().11"), xpointer_text("div/p[3]/text().15")

    assert locator_of(sample, start, end).text.highlight == "sits"
    assert round_trip(sample, start, end).value.text() == "sits"


def test_round_trip_spanning_an_astral_character(sample: ParsedBook) -> None:
    start, end = xpointer_text("div/p[3]/text().9"), xpointer_text("div/p[3]/text().15")

    assert locator_of(sample, start, end).text.highlight == f"{EMOJI} sits"
    assert round_trip(sample, start, end).value.text() == f"{EMOJI} sits"


def test_round_trip_preserves_the_xpointers_around_an_astral_character(sample: ParsedBook) -> None:
    start, end = xpointer_text("div/p[3]/text().11"), xpointer_text("div/p[3]/text().15")

    found = xpoint_format_range(round_trip(sample, start, end).value)

    assert (str(found.start), str(found.end)) == (start, end)


def test_round_trip_over_soft_hyphens(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[4]/text().2"), xpointer_text("div/p[4]/text().19")
    )

    assert found.value.text() == "hyphenated word"


def test_repeated_phrase_is_disambiguated_by_context(sample: ParsedBook) -> None:
    span = span_of(sample, xpointer_text("div/p[6]/text().0"), xpointer_text("div/p[6]/text().18"))
    locator = format_range(span)
    widened = dataclasses.replace(
        locator, locations=dataclasses.replace(locator.locations, css_selector="#intro")
    )

    found = resolve_range(sample, widened)

    assert found.confidence is Confidence.EXACT
    assert found.value.start == span.start


def test_repeated_phrase_without_context_is_reported_as_ambiguous(sample: ParsedBook) -> None:
    locator = text_locator(
        "The cat sat on the ", href=CHAP1_HREF, locations=Locations(css_selector="#intro")
    )

    found = resolve_range(sample, locator)

    assert found.confidence is Confidence.AMBIGUOUS
    assert (
        found.value.start
        == span_of(
            sample, xpointer_text("div/p[5]/text().0"), xpointer_text("div/p[5]/text().1")
        ).start
    )


def test_round_trip_in_the_second_spine_item(sample: ParsedBook) -> None:
    locator = locator_of(
        sample, "/body/DocFragment[2]/body/p/text().0", "/body/DocFragment[2]/body/p/text().6"
    )

    found = resolve_range(sample, locator)

    assert locator.href == "OEBPS/chap2.xhtml"
    assert xpoint_format(found.value.start).doc_fragment == 2
    assert found.value.text() == "Second"


def test_a_point_locator_round_trips_to_a_zero_length_range(sample: ParsedBook) -> None:
    point = xpoint_resolve(sample, XPointer(xpointer_text("div/p[1]/text().6"))).value

    found = resolve_range(sample, format(point)).value

    assert found.start == found.end
    assert found.text() == ""


@pytest.mark.parametrize("offset", [0, 3, 4, 7, 8, 11, 12, 22])
def test_a_point_locator_round_trips_to_the_same_offset(sample: ParsedBook, offset: int) -> None:
    written = xpointer_text(f"div/p[5]/text().{offset}")
    point = xpoint_resolve(sample, XPointer(written)).value

    found = resolve_range(sample, format(point)).value

    assert found.start == found.end
    assert str(xpoint_format(found.start)) == written


def test_a_quote_overrunning_the_selected_element_is_found_as_written() -> None:
    found = resolve_range(
        book(SCOPED), text_locator("betag", locations=Locations(css_selector="#s"))
    )

    assert found.confidence is Confidence.EXACT
    assert found.value.text() == "betag"


def test_a_quote_filling_the_selected_element_exactly_still_resolves() -> None:
    found = resolve_range(
        book(SCOPED), text_locator("beta", locations=Locations(css_selector="#s"))
    )

    assert found.confidence is Confidence.EXACT
    assert found.value.text() == "beta"


def test_locator_can_be_given_as_readium_json(sample: ParsedBook) -> None:
    payload = locator_of(
        sample, xpointer_text("div/p[5]/text().4"), xpointer_text("div/p[5]/text().7")
    ).to_json()

    assert resolve_range(sample, Locator.from_json(payload)).value.text() == "cat"


def test_an_unresolvable_selector_is_ignored(sample: ParsedBook) -> None:
    locator = Locator(
        CHAP1_HREF,
        locations=Locations(css_selector="#nothing-here > p:nth-child(99)"),
        text=Text("An emoji ", f"{EMOJI} sits", " mid"),
    )

    assert resolve_range(sample, locator).value.text() == f"{EMOJI} sits"


def test_a_locator_without_selector_resolves_by_its_quote(sample: ParsedBook) -> None:
    found = resolve_range(sample, text_locator("hyphenated word", href=CHAP1_HREF))

    assert found.value.text() == "hyphenated word"


@pytest.mark.parametrize(
    "href", [CHAP1_HREF, f"/{CHAP1_HREF}", f"{CHAP1_HREF}#frag", f"{CHAP1_HREF}?q=1"]
)
def test_href_may_carry_a_leading_slash_a_fragment_or_a_query(
    sample: ParsedBook, href: str
) -> None:
    found = resolve(sample, text_locator("Hello brave new world.", href=href))

    assert xpoint_format(found.value).doc_fragment == 1


def test_href_by_bare_file_name_is_unresolved(sample: ParsedBook) -> None:
    with pytest.raises(UnresolvedError, match="no spine item"):
        resolve(sample, text_locator("Hello brave new world.", href="chap1.xhtml"))


SPACED = "ch 1.xhtml"
ACCENTED = "chapître.xhtml"


@pytest.fixture
def odd_named() -> ParsedBook:
    return named_book(
        {SPACED: "<p>Hello brave new world.</p>", ACCENTED: "<p>Deuxieme chapitre ici.</p>"}
    )


def chapter_start(parsed_book: ParsedBook, fragment: int) -> Span:
    return span_of(
        parsed_book,
        f"/body/DocFragment[{fragment}]/body/p/text().0",
        f"/body/DocFragment[{fragment}]/body/p/text().{11 if fragment == 1 else 8}",
    )


def test_emitted_href_is_a_percent_encoded_uri(odd_named: ParsedBook) -> None:
    assert format(chapter_start(odd_named, 1).start).href == "OEBPS/ch%201.xhtml"
    assert format(chapter_start(odd_named, 2).start).href == "OEBPS/chap%C3%AEtre.xhtml"


def test_emitted_href_is_what_the_archive_path_encodes_to(odd_named: ParsedBook) -> None:
    href = format(chapter_start(odd_named, 1).start).href

    assert odd_named.resources[0].path == "OEBPS/ch 1.xhtml"
    assert unquote(href) == odd_named.resources[0].path


@pytest.mark.parametrize(
    ("href", "quote", "fragment"),
    [
        ("OEBPS/ch%201.xhtml", "Hello brave", 1),
        ("/OEBPS/ch%201.xhtml", "Hello brave", 1),
        ("OEBPS/ch%201.xhtml#frag", "Hello brave", 1),
        ("OEBPS/chap%C3%AEtre.xhtml", "Deuxieme", 2),
        ("OEBPS/ch 1.xhtml", "Hello brave", 1),
        ("OEBPS/chapître.xhtml", "Deuxieme", 2),
    ],
)
def test_href_resolves_encoded_or_literal(
    odd_named: ParsedBook, href: str, quote: str, fragment: int
) -> None:
    found = resolve(odd_named, text_locator(quote, href=href))

    assert xpoint_format(found.value).doc_fragment == fragment


@pytest.mark.parametrize("href", ["ch%201.xhtml", "chap%C3%AEtre.xhtml", "ch 1.xhtml"])
def test_href_without_its_folder_is_unresolved(odd_named: ParsedBook, href: str) -> None:
    with pytest.raises(UnresolvedError, match="no spine item"):
        resolve(odd_named, text_locator("Hello brave", href=href))


@pytest.mark.parametrize("fragment", [1, 2])
def test_odd_named_href_round_trips(odd_named: ParsedBook, fragment: int) -> None:
    locator = format_range(chapter_start(odd_named, fragment))

    found = resolve_range(odd_named, locator)

    assert xpoint_format(found.value.start).doc_fragment == fragment
    assert found.value.text() == locator.text.highlight


def test_the_searched_text_has_the_comparison_form_of_the_document(sample: ParsedBook) -> None:
    for spine_index in (0, 1):
        start, end = document_ends(sample, spine_index)
        characters = sample.counted_text(start.offset, end.offset)
        assert Mapped.of(characters).form == comparison_form(Span(start, end).text())


def test_round_trip_in_a_document_stored_as_nfd() -> None:
    nfd_book = book(unicodedata.normalize("NFD", "<p>Le café était très bon aujourd'hui.</p>"))

    found = resolve_range(nfd_book, text_locator("café était", "Le ", " très"))

    assert found.confidence is Confidence.EXACT
    assert unicodedata.normalize("NFC", found.value.text()) == "café était"


def test_unknown_href_is_rejected(sample: ParsedBook) -> None:
    with pytest.raises(UnresolvedError, match="spine item"):
        resolve(sample, text_locator("Hello", href="nowhere.xhtml"))


def test_quote_that_is_absent_is_rejected(sample: ParsedBook) -> None:
    locator = text_locator("a sentence that appears nowhere in this book at all", href=CHAP1_HREF)

    with pytest.raises(UnresolvedError, match="not in the document"):
        resolve_range(sample, locator)


def test_reverse_conversion_gives_a_span_that_formats_as_xpointers(sample: ParsedBook) -> None:
    found = round_trip(
        sample, xpointer_text("div/p[1]/text().0"), xpointer_text("div/p[1]/text().5")
    )

    assert isinstance(found.value, Span)
    assert xpoint_format_range(found.value).start.doc_fragment == 1
