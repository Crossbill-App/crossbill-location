"""The checks run for each xpointer string and each highlight of a sidecar."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from crossbill_location import (
    Book,
    Confidence,
    LocationError,
    Resolved,
    Span,
    UnformattableError,
    readium,
    xpoint,
)
from crossbill_location.xpoint import TextPosition, XPointer, XPointerRange
from validation.browser import BookDom
from validation.sidecar import Highlight

XPOINTER = "xpointer round trip"
RANGE = "xpointer range round trip"
TEXT = "highlight text"
LOCATOR = "locator round trip"
BROWSER = "browser-style quote"
CHECKS = (XPOINTER, RANGE, TEXT, LOCATOR, BROWSER)


@dataclass(frozen=True, slots=True)
class Outcome:
    """How one check ended for one item; listed outcomes are printed with the xpointers."""

    name: str
    failed: bool = False
    listed: bool = False


def failure(name: str) -> Outcome:
    return Outcome(name, failed=True, listed=True)


IDENTICAL = Outcome("identical")
ELEMENT_FORM = Outcome("element form")
MATCHES = Outcome("matches")
SAME_PLACE = Outcome("EXACT, same offsets")
TRIMMED = Outcome("EXACT, same offsets after trimming edge whitespace")
AMBIGUOUS = Outcome("AMBIGUOUS", listed=True)
NO_STORED_TEXT = Outcome("skipped, no stored text")
CROSSES_DOCUMENTS = Outcome("skipped, ends in different spine documents")
UNRESOLVED_RANGE = Outcome("skipped, range unresolved")
WHITESPACE_ONLY = Outcome("skipped, selects whitespace only")


def xpointer_round_trip(book: Book, text: str) -> Outcome:
    """A text-form xpointer resolves as EXACT and formats back to the same string."""
    try:
        pointer = XPointer(text)
    except LocationError:
        return failure("unparsable")
    if not isinstance(pointer.tail, TextPosition):
        return ELEMENT_FORM
    return _formats_back(_resolved(xpoint.resolve, book, pointer), xpoint.format, pointer)


def highlight_outcomes(
    book: Book, dom: BookDom, highlight: Highlight
) -> Iterator[tuple[str, Outcome]]:
    """Each highlight check with its outcome."""
    try:
        pair = XPointerRange(XPointer(highlight.pos0), XPointer(highlight.pos1))
    except LocationError:
        yield RANGE, failure("unparsable")
        yield from _unresolved()
        return
    found = _resolved(xpoint.resolve_range, book, pair)
    yield RANGE, _range_round_trip(pair, found)
    if found is None:
        yield from _unresolved()
        return
    span = found.value
    stored = highlight.text
    if stored is None:
        yield TEXT, NO_STORED_TEXT
    else:
        yield TEXT, MATCHES if span.matches(stored) else failure("differs")
    if pair.start.doc_fragment != pair.end.doc_fragment:
        yield LOCATOR, CROSSES_DOCUMENTS
        yield BROWSER, CROSSES_DOCUMENTS
        return
    locator = readium.format_range(span)
    yield LOCATOR, found_again(span, stored, locator)
    try:
        text = dom.selection(locator.href, pair.start, pair.end)
    except LookupError:
        yield BROWSER, failure("an end is not in the DOM text")
        return
    if text is None:
        yield BROWSER, WHITESPACE_ONLY
    else:
        browser = readium.Locator(href=locator.href, type=locator.type, text=text)
        yield BROWSER, found_again(span, stored, browser)


def _range_round_trip(pair: XPointerRange, found: Resolved[Span] | None) -> Outcome:
    """A highlight's text-form pair resolves as EXACT and formats back to the same pair."""
    if not all(isinstance(end.tail, TextPosition) for end in (pair.start, pair.end)):
        return ELEMENT_FORM
    return _formats_back(found, xpoint.format_range, pair)


def _unresolved() -> Iterator[tuple[str, Outcome]]:
    yield TEXT, failure("unresolved")
    yield LOCATOR, UNRESOLVED_RANGE
    yield BROWSER, UNRESOLVED_RANGE


def found_again(span: Span, stored: str | None, locator: readium.Locator) -> Outcome:
    """Where a Locator for a span resolves, compared with the span.

    It fails when it does not resolve, resolves as APPROXIMATE, holds other text than
    KOReader stored, cannot be written as an xpointer range, or is EXACT elsewhere.
    """
    try:
        found = readium.resolve_range(span.start.book, locator)
    except LocationError:
        return failure("unresolved")
    if found.confidence is Confidence.APPROXIMATE:
        return failure("APPROXIMATE")
    if stored is not None and not found.value.matches(stored):
        return failure("text differs")
    try:
        xpoint.format_range(found.value)
    except UnformattableError:
        return failure("not formattable as an xpointer range")
    if found.confidence is Confidence.AMBIGUOUS:
        return AMBIGUOUS
    return _place(span, found.value)


def _place(span: Span, found: Span) -> Outcome:
    if (found.start.offset, found.end.offset) == (span.start.offset, span.end.offset):
        return SAME_PLACE
    if (
        span.start <= found.start <= found.end <= span.end
        and not Span(span.start, found.start).text().strip()
        and not Span(found.end, span.end).text().strip()
    ):
        return TRIMMED
    return failure("EXACT, different place")


def _resolved[X, V](
    resolve: Callable[[Book, X], Resolved[V]], book: Book, value: X
) -> Resolved[V] | None:
    """What a value resolves to, or None when it does not resolve."""
    try:
        return resolve(book, value)
    except LocationError:
        return None


def _formats_back[T, V](
    found: Resolved[V] | None, format: Callable[[V], T], expected: T
) -> Outcome:
    if found is None:
        return failure("unresolved")
    if found.confidence is not Confidence.EXACT:
        return failure(f"resolved {found.confidence.name}")
    try:
        made = format(found.value)
    except UnformattableError:
        return failure("not formattable")
    return IDENTICAL if made == expected else failure("formats differently")
