"""The cases of xpoint-cfi's test_text_anchor.py, through readium.resolve_range.

Each text sits in one paragraph, or in pre where its whitespace matters, so an offset is
the index into the text. Where the readium codec decided otherwise (one confidence for a
match nothing else could be, no fuzzy matching, the selector ignored), a test asserts
the new rule for the same scenario.
"""

import pytest
from book_helpers import book
from readium_helpers import text_locator
from text_helpers import NBSP, SOFT_HYPHEN

from crossbill_location._hub import Span
from crossbill_location._result import Confidence, Resolved, UnresolvedError
from crossbill_location.readium import Locations, resolve_range

TEXT = "The cat sat on the mat. The cat sat on the hat. The end."
PARAGRAPH = f"<p>{TEXT}</p>"


def anchored(
    body: str,
    highlight: str | None = None,
    before: str | None = None,
    after: str | None = None,
    *,
    locations: Locations | None = None,
) -> Resolved[Span]:
    return resolve_range(book(body), text_locator(highlight, before, after, locations=locations))


def offsets(found: Resolved[Span]) -> tuple[int, int]:
    return found.value.start.offset, found.value.end.offset


def test_unique_quote_with_both_contexts() -> None:
    found = anchored(PARAGRAPH, "on the mat", "The cat sat ", ". The cat")

    assert found.confidence is Confidence.EXACT
    assert found.value.text() == "on the mat"


def test_unique_quote_with_one_context() -> None:
    assert anchored(PARAGRAPH, "The end", "on the hat. ").confidence is Confidence.EXACT


def test_unique_quote_without_usable_context() -> None:
    found = anchored(PARAGRAPH, "The end")

    assert found.confidence is Confidence.EXACT
    assert found.value.text() == "The end"


def test_repeated_phrase_is_disambiguated_by_the_following_context() -> None:
    found = anchored(PARAGRAPH, "The cat sat", after="on the hat")

    assert found.confidence is Confidence.EXACT
    assert found.value.start.offset == TEXT.index("The cat sat", 1)


def test_repeated_phrase_is_disambiguated_by_the_preceding_context() -> None:
    found = anchored(PARAGRAPH, "The cat sat", "on the mat.")

    assert found.value.start.offset == TEXT.index("The cat sat", 1)


def test_repeated_phrase_without_context_is_ambiguous_and_takes_the_first() -> None:
    found = anchored(PARAGRAPH, "The cat sat")

    assert found.confidence is Confidence.AMBIGUOUS
    assert found.value.start.offset == 0


def test_context_that_fits_neither_occurrence_still_returns_the_first() -> None:
    found = anchored(PARAGRAPH, "The cat sat", "nothing like this")

    assert found.confidence is Confidence.AMBIGUOUS
    assert found.value.start.offset == 0


def test_context_truncated_at_the_start_of_the_text_still_counts() -> None:
    found = anchored(PARAGRAPH, "cat sat on the mat", "Once upon a time. The ")

    assert found.confidence is Confidence.EXACT


def test_whitespace_differences_do_not_prevent_a_match() -> None:
    found = anchored("<pre>Hello\n   brave   new\tworld.</pre>", "brave new world")

    assert found.confidence is Confidence.EXACT
    assert found.value.text() == "brave   new\tworld"


def test_soft_hyphens_in_the_document_do_not_prevent_a_match() -> None:
    text = f"a hy{SOFT_HYPHEN}phen{SOFT_HYPHEN}ated word here"

    found = anchored(f"<p>{text}</p>", "hyphenated word")

    assert found.value.text() == "hyphenated word"
    assert offsets(found) == (2, 17)


def test_no_break_spaces_match_ordinary_spaces() -> None:
    found = anchored(f"<p>chapter{NBSP}one begins</p>", "chapter one")

    assert found.value.text() == f"chapter{NBSP}one"


def test_astral_characters_keep_the_offsets_in_code_points() -> None:
    text = f"before {chr(0x1F600)} quote after"

    found = anchored(f"<p>{text}</p>", "quote")

    assert found.value.text() == "quote"
    assert found.value.start.offset == text.index("quote")


def test_empty_highlight_anchors_exactly_where_before_ends() -> None:
    found = anchored(PARAGRAPH, "", "The cat sat ", "on the mat")

    assert offsets(found) == (TEXT.index("on the mat"),) * 2
    assert found.confidence is Confidence.EXACT


def test_empty_highlight_anchors_on_the_space_when_before_stops_short_of_it() -> None:
    found = anchored(PARAGRAPH, "", "The cat sat", " on the mat")

    assert offsets(found) == (TEXT.index(" on the mat"),) * 2


def test_empty_highlight_with_only_a_leading_context() -> None:
    found = anchored(PARAGRAPH, "", "on the hat. ")

    assert offsets(found) == (TEXT.index("The end"),) * 2
    assert found.confidence is Confidence.EXACT


def test_point_anchor_survives_a_context_whose_whitespace_differs() -> None:
    found = anchored("<pre>Hello   brave world</pre>", "", "Hello")

    assert offsets(found) == (5, 5)


def test_empty_highlight_with_only_a_following_context() -> None:
    found = anchored(PARAGRAPH, "", after="The end.")

    assert offsets(found) == (TEXT.index("The end"),) * 2


def test_empty_highlight_and_no_context_is_an_error() -> None:
    with pytest.raises(UnresolvedError, match="neither text nor a progression"):
        anchored(PARAGRAPH, "")


def test_empty_highlight_with_context_that_is_absent_is_an_error() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        anchored(PARAGRAPH, "", "nothing like this at all")


def test_quote_with_a_small_edit_is_not_found() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        anchored(PARAGRAPH, "The cot sat on the mat")


def test_quote_that_is_nowhere_near_the_text_is_rejected() -> None:
    with pytest.raises(UnresolvedError, match="not in the document"):
        anchored(PARAGRAPH, "an entirely unrelated sentence about shipping")


NESTED = '<p>alpha<span id="s">beta</span>gamma</p>'
SELECTED = Locations(css_selector="#s")


def test_a_quote_filling_the_selected_element_exactly_still_matches() -> None:
    found = anchored(NESTED, "beta", locations=SELECTED)

    assert offsets(found) == (5, 9)
    assert found.confidence is Confidence.EXACT


@pytest.mark.parametrize(
    ("quote", "expected"),
    [("betag", (5, 10)), ("abeta", (4, 9))],
    ids=["past the end", "before the start"],
)
def test_a_quote_reaching_past_the_selected_element_matches_as_written(
    quote: str, expected: tuple[int, int]
) -> None:
    found = anchored(NESTED, quote, locations=SELECTED)

    assert offsets(found) == expected
    assert found.confidence is Confidence.EXACT


def test_a_quote_at_the_end_of_the_text_matches_to_the_last_character() -> None:
    assert offsets(anchored(NESTED, "gamma")) == (9, 14)


def test_a_point_may_anchor_at_the_end_of_the_selected_element() -> None:
    found = anchored(NESTED, "", "alphabeta", locations=SELECTED)

    assert offsets(found) == (9, 9)
