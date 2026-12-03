import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Self, cast
from urllib.parse import quote, unquote

from crossbill_location._hub import Book, ParsedBook, Point, Span, parsed, tree_point
from crossbill_location._match import (
    Found,
    comparison_form,
    edge_whitespace,
    find,
    find_caret,
)
from crossbill_location._result import (
    Confidence,
    ParseError,
    Resolved,
    UnformattableError,
    UnresolvedError,
)
from crossbill_location._tree import (
    Element,
    attribute,
    common_ancestor,
    descendants,
    document_root,
    element_index,
    local_name,
    parent_of,
)

# Characters of rendered text that format writes on each side of a quote.
CONTEXT_LENGTH = 40

# UTF-16 surrogates, which a context cut between the two halves of a pair may hold alone,
# and which never occur in parsed text.
_SURROGATES = re.compile("[\ud800-\udfff]")

# An id that a selector holds as written, as the Web Reader accepts one.
_PLAIN_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


@dataclass(frozen=True, slots=True)
class Locations:
    """A Locator's `locations` object."""

    progression: float | None = None
    position: int | None = None
    total_progression: float | None = None
    css_selector: str | None = None
    fragments: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class Text:
    """A Locator's `text` object: the quote and the text on its two sides."""

    before: str | None = None
    highlight: str | None = None
    after: str | None = None


@dataclass(frozen=True, slots=True)
class Locator:
    """A Readium Locator: a resource of the publication and a place in it."""

    href: str
    type: str | None = None
    title: str | None = None
    locations: Locations = field(default_factory=Locations)
    text: Text = field(default_factory=Text)

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> Self:
        """Read the Readium JSON object. Unknown keys are dropped, and null is no value.

        Raises ParseError for a value that is not an object, a missing href, an ill-typed
        field or a progression that is not a finite number.
        """
        value: object = data
        if _object(value) is None:
            raise ParseError(f"A Locator is a JSON object, not {type(value).__name__}")
        href = _field(data, "href", _string)
        if href is None:
            raise ParseError("A Locator needs an href")
        locations = _field(data, "locations", _object) or {}
        text = _field(data, "text", _object) or {}
        return cls(
            href=href,
            type=_field(data, "type", _string),
            title=_field(data, "title", _string),
            locations=Locations(
                progression=_field(locations, "progression", _number),
                position=_field(locations, "position", _integer),
                total_progression=_field(locations, "totalProgression", _number),
                css_selector=_field(locations, "cssSelector", _string),
                fragments=_field(locations, "fragments", _strings),
            ),
            text=Text(
                before=_field(text, "before", _string),
                highlight=_field(text, "highlight", _string),
                after=_field(text, "after", _string),
            ),
        )

    def to_json(self) -> dict[str, object]:
        """The Readium JSON object, without the fields that have no value."""
        locations = _present(
            progression=self.locations.progression,
            position=self.locations.position,
            totalProgression=self.locations.total_progression,
            cssSelector=self.locations.css_selector,
            fragments=None if self.locations.fragments is None else list(self.locations.fragments),
        )
        text = _present(
            before=self.text.before, highlight=self.text.highlight, after=self.text.after
        )
        return _present(
            href=self.href,
            type=self.type,
            title=self.title,
            locations=locations or None,
            text=text or None,
        )


def resolve(book: Book, locator: Locator) -> Resolved[Point]:
    """The start of the quote, the caret, or the place of the progression.

    Raises UnresolvedError when the href names no spine document, the text is not in it,
    or the Locator carries neither text nor a progression.
    """
    found = resolve_range(book, locator)
    return Resolved(found.value.start, found.confidence)


def resolve_range(book: Book, locator: Locator) -> Resolved[Span]:
    """The quote from its first visible character to its last, or an empty span at the
    caret or at the place of the progression.

    A text resolve takes time proportional to the length of the spine document, which it
    searches from the start every time. When the spine lists the same file more than
    once, the href names its first listing. Lone UTF-16 surrogates in the text, left by a
    context cut inside a surrogate pair, are dropped.
    Raises UnresolvedError when the href names no spine document, the text is not in it,
    the progression is not a finite number, or the Locator carries neither text nor a
    progression.
    """
    parsed_book = parsed(book)
    document = _Document(parsed_book, _spine_index(parsed_book, locator.href), locator.href)
    text = locator.text
    before, highlight, after = (
        _SURROGATES.sub("", part or "") for part in (text.before, text.highlight, text.after)
    )
    if comparison_form(highlight):
        return document.quote(highlight, before, after)
    if comparison_form(before):
        return document.caret(before, after, forward=True)
    if comparison_form(after):
        return document.caret(after, "", forward=False)
    if locator.locations.progression is not None:
        if not math.isfinite(locator.locations.progression):
            raise UnresolvedError(f"{locator.href}: the progression is not a finite number")
        point = document.at_progression(locator.locations.progression)
        return Resolved(Span(point, point), Confidence.APPROXIMATE)
    raise UnresolvedError(f"{locator.href}: the Locator has neither text nor a progression")


def format(point: Point) -> Locator:
    """A Locator with an empty highlight between the text before and after the point.

    Raises TypeError for a Point the library did not make.
    """
    return format_range(Span(point, point))


def format_range(span: Span) -> Locator:
    """A Locator that quotes the span's text with up to 40 characters on each side.

    Raises UnformattableError when the ends are in different spine documents, and
    TypeError for a Point the library did not make.
    """
    start, end = tree_point(span.start), tree_point(span.end)
    if start.spine_index != end.spine_index:
        raise UnformattableError(
            f"The span runs from spine item {start.spine_index + 1} to {end.spine_index + 1}, "
            "but a Locator addresses one resource"
        )
    book = start.book
    first, last = book.document_range(start.spine_index)
    resource = book.resources[start.spine_index]
    length = last - first
    before = book.text(max(first, start.offset - CONTEXT_LENGTH), start.offset)
    after = book.text(end.offset, min(last, end.offset + CONTEXT_LENGTH))
    return Locator(
        href=quote(resource.path, safe="/"),
        type=resource.media_type,
        locations=Locations(
            progression=(start.offset - first) / length if length else 0.0,
            css_selector=_selector(common_ancestor(start.boundary.element, end.boundary.element)),
        ),
        text=Text(before[-CONTEXT_LENGTH:], span.text(), after[:CONTEXT_LENGTH]),
    )


class _Document:
    """One spine document of a book, searched by its rendered text."""

    def __init__(self, book: ParsedBook, spine_index: int, href: str) -> None:
        self._book = book
        self._spine_index = spine_index
        self._href = href
        self._start, self._end = book.document_range(spine_index)
        self._text = book.counted_text(self._start, self._end)

    def quote(self, highlight: str, before: str, after: str) -> Resolved[Span]:
        found = self._find(highlight, before, after)
        span = Span(
            self._book.point_at(self._start + found.start),
            self._book.point_after(self._start + found.end - 1),
        )
        return Resolved(span, _confidence(found))

    def caret(self, anchor: str, following: str, *, forward: bool) -> Resolved[Span]:
        """The caret where anchor ends (forward) or starts: next to its outermost visible
        character and past as much of the document's whitespace there as anchor ends or
        starts with. Following is the text after anchor.
        """
        found = find_caret(self._text, anchor, following, forward=forward)
        if found is None:
            raise self._absent(anchor)
        whitespace = edge_whitespace(anchor, end=forward)
        offset = self._book.past_whitespace(
            self._spine_index, self._start + found.start, whitespace, forward=forward
        )
        point = self._book.point_in_document(self._spine_index, offset)
        return Resolved(Span(point, point), _confidence(found))

    def at_progression(self, progression: float) -> Point:
        """The point at that share of the document, clamped to 0 to 1, by book.point_at."""
        share = min(max(progression, 0.0), 1.0)
        offset = self._start + round(share * (self._end - self._start))
        return self._book.point_in_document(self._spine_index, offset)

    def _find(self, quote: str, before: str, after: str) -> Found:
        found = find(self._text, quote, before, after)
        if found is None:
            raise self._absent(quote)
        return found

    def _absent(self, quote: str) -> UnresolvedError:
        return UnresolvedError(f"{self._href}: the text {quote!r} is not in the document")


def _confidence(found: Found) -> Confidence:
    return Confidence.EXACT if found.only else Confidence.AMBIGUOUS


def _spine_index(book: ParsedBook, href: str) -> int:
    """The spine document an href names by its container path, percent-encoded or not."""
    path = href.split("#", 1)[0].split("?", 1)[0].lstrip("/")
    paths = [resource.path for resource in book.resources]
    for candidate in (unquote(path), path):
        if candidate in paths:
            spine_index = paths.index(candidate)
            if book.documents[spine_index] is None:
                raise UnresolvedError(f"{href}: spine item {spine_index + 1} is not a document")
            return spine_index
    raise UnresolvedError(f"{href}: no spine item has this container path")


def _selector(element: Element) -> str:
    """The selector the Web Reader writes: an id or body at the root, then nth-child steps."""
    element_id = attribute(element, "id")
    if element_id is not None and _unique_plain_id(element, element_id):
        return f"#{element_id}"
    name = local_name(element)
    parent = parent_of(element)
    if name == "body" or parent is None:
        return name
    return f"{_selector(parent)} > {name}:nth-child({element_index(element) + 1})"


def _unique_plain_id(element: Element, element_id: str) -> bool:
    if _PLAIN_ID.fullmatch(element_id) is None:
        return False
    nodes = descendants(document_root(element))
    return sum(1 for node in nodes if attribute(node, "id") == element_id) == 1


def _present(**fields: object) -> dict[str, object]:
    return {name: value for name, value in fields.items() if value is not None}


def _field[T](data: Mapping[str, object], key: str, read: Callable[[object], T | None]) -> T | None:
    value = data.get(key)
    if value is None:
        return None
    typed = read(value)
    if typed is None:
        raise ParseError(f"The Locator field {key!r} has an ill-typed value: {value!r}")
    return typed


def _string(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _strings(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list):
        return None
    items = cast(list[object], value)
    strings = tuple(item for item in items if isinstance(item, str))
    return strings if len(strings) == len(items) else None


def _object(value: object) -> Mapping[str, object] | None:
    if not isinstance(value, Mapping):
        return None
    entries = cast(Mapping[object, object], value)
    if not all(isinstance(key, str) for key in entries):
        return None
    return cast(Mapping[str, object], entries)
