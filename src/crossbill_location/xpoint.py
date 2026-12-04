import re
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from functools import reduce
from itertools import pairwise
from typing import Self

from crossbill_location._hub import Book, ParsedBook, Point, Span, TreePoint, parsed, tree_point
from crossbill_location._result import (
    Confidence,
    ParseError,
    Resolved,
    UnformattableError,
    UnresolvedError,
)
from crossbill_location._tree import (
    Boundary,
    Element,
    child_by_name,
    children_named,
    gap_texts,
    gaps_from,
    lineage,
    local_name,
    start_boundary,
)


@dataclass(frozen=True, slots=True)
class Step:
    """One element step of an xpointer path, counted among siblings of the same name."""

    name: str
    index: int


@dataclass(frozen=True, slots=True)
class TextPosition:
    """A position after `text()[node]`.

    The node index counts crengine's text nodes of the element: every non-empty gap except
    a whitespace-only gap before its first child element. The offset counts code points of
    that node's text with whitespace runs collapsed to one space outside pre, as crengine
    stores it.
    """

    node: int
    offset: int


@dataclass(frozen=True, slots=True)
class ElementOffset:
    """An offset written directly after an element step, as in `img.0`."""

    offset: int


type Tail = TextPosition | ElementOffset | None


_INDEX = r"[1-9][0-9]*"
_OFFSET = r"(?:0|[1-9][0-9]*)"
_NAME = r"[A-Za-z][A-Za-z0-9-]*"
_STEP = rf"(?P<name>{_NAME})(?:\[(?P<index>{_INDEX})\])?"
_FRAGMENT = rf"/body/DocFragment(?:\[(?P<fragment>{_INDEX})\])?"
_PATH = rf"/body(?:/{_NAME}(?:\[{_INDEX}\])?)*"
_TEXT_TAIL = rf"/text\(\)(?:\[(?P<node>{_INDEX})\])?\.(?P<text_offset>{_OFFSET})"
_ELEMENT_TAIL = rf"\.(?P<element_offset>{_OFFSET})"

# The possessive ?+ keeps a matched fragment: without it, /body/DocFragment[3]/div
# would backtrack and match as a plain path with a step named DocFragment.
_XPOINTER_PATTERN = re.compile(
    rf"(?:{_FRAGMENT})?+(?P<path>{_PATH})(?:{_TEXT_TAIL}|{_ELEMENT_TAIL})?"
)
_STEP_PATTERN = re.compile(_STEP)


def _index(digits: str | None) -> int:
    return 1 if digits is None else int(digits)


def _parse_path(path: str) -> tuple[Step, ...]:
    return tuple(
        Step(match["name"], _index(match["index"])) for match in _STEP_PATTERN.finditer(path)
    )


def _parse_tail(match: re.Match[str]) -> Tail:
    if match["text_offset"] is not None:
        return TextPosition(_index(match["node"]), int(match["text_offset"]))
    if match["element_offset"] is not None:
        return ElementOffset(int(match["element_offset"]))
    return None


def _parse(text: str) -> tuple[int, tuple[Step, ...], Tail]:
    match = _XPOINTER_PATTERN.fullmatch(text)
    if match is None:
        raise ParseError(f"Not a KOReader xpointer: {text!r}")
    return _index(match["fragment"]), _parse_path(match["path"]), _parse_tail(match)


class XPointer:
    """A KOReader xpointer. The parsed string is kept as written and is its identity."""

    __slots__ = ("_doc_fragment", "_path", "_tail", "_text")

    def __init__(self, text: str) -> None:
        """Raises ParseError on a malformed xpointer."""
        self._text = text
        self._doc_fragment, self._path, self._tail = _parse(text)

    @classmethod
    def parse(cls, text: str) -> Self:
        return cls(text)

    @property
    def doc_fragment(self) -> int:
        """The 1-based spine item. A bare or missing DocFragment is 1."""
        return self._doc_fragment

    @property
    def path(self) -> tuple[Step, ...]:
        return self._path

    @property
    def tail(self) -> Tail:
        return self._tail

    def __str__(self) -> str:
        return self._text

    def __repr__(self) -> str:
        return f"XPointer({self._text!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, XPointer):
            return NotImplemented
        return self._text == other._text

    def __hash__(self) -> int:
        return hash(self._text)


@dataclass(frozen=True, slots=True)
class XPointerRange:
    start: XPointer
    end: XPointer


def resolve(book: Book, value: XPointer) -> Resolved[Point]:
    """Raises UnresolvedError when the xpointer names no place in this book."""
    parsed_book = parsed(book)
    spine_index = value.doc_fragment - 1
    element = reduce(
        lambda parent, step: _child(parent, step, value),
        value.path,
        _spine_document(parsed_book, spine_index, value),
    )
    boundary, confidence = _boundary(element, value)
    return Resolved(TreePoint(parsed_book, spine_index, boundary), confidence)


def resolve_range(book: Book, value: XPointerRange) -> Resolved[Span]:
    """Raises UnresolvedError when either end names no place or the end comes first."""
    start, end = resolve(book, value.start), resolve(book, value.end)
    if end.value < start.value:
        raise UnresolvedError(f"The range ends before it starts: {value.start} to {value.end}")
    return Resolved(Span(start.value, end.value), min(start.confidence, end.confidence))


def format(point: Point) -> XPointer:
    """The text-form xpointer that KOReader writes for a point.

    A point outside visible text moves to the start of the next visible text node in its
    spine document, or else to the end of the previous one. Raises UnformattableError when
    its spine document has no visible text or an element on its path has a name the
    xpointer grammar does not hold, and TypeError for a Point the library did not make.
    """
    found = tree_point(point)
    place = _inside(found) or _nearest(found, forward=True) or _nearest(found, forward=False)
    return _spell(_landed(place, found, f"for a point at offset {found.offset}"))


def format_element(point: Point) -> XPointer:
    """The element-form xpointer of a point directly before an element's first content.

    It is the path to that element without a text position, such as
    /body/DocFragment[3]/body/div/h2, and it resolves back to the same point. Unlike format
    it needs no visible text, so it also names a place in a document that holds only an
    image. Raises UnformattableError when the point is anywhere else, when its element is
    outside the body or when an element on its path has a name the xpointer grammar does
    not hold, and TypeError for a Point the library did not make.
    """
    found = tree_point(point)
    if found.boundary != start_boundary(found.boundary.element):
        raise UnformattableError(
            f"The point at offset {found.offset} is not directly before an element's first content"
        )
    body = _body(found)
    if body is None or body not in lineage(found.boundary.element):
        raise UnformattableError(
            f"The point at offset {found.offset} is outside the body of spine item "
            f"{found.spine_index + 1}"
        )
    return _written(_element_path(found))


def format_range(span: Span) -> XPointerRange:
    """The text-form xpointers that KOReader writes for a span.

    The start moves forward to the next visible text and the end back to the previous one,
    also from the edge of a text node that the span covers none of. A span whose two ends
    are the same point formats both as that one point. Raises UnformattableError when an
    end finds no visible text on its side or the span covers none.
    """
    start, end = tree_point(span.start), tree_point(span.end)
    if start == end:
        single = format(start)
        return XPointerRange(single, single)
    first = _landed(
        _covering(_inside(start), forward=True) or _nearest(start, forward=True),
        start,
        f"after a start at offset {start.offset}",
    )
    last = _landed(
        _covering(_inside(end), forward=False) or _nearest(end, forward=False),
        end,
        f"before an end at offset {end.offset}",
    )
    if last.point < first.point:
        raise UnformattableError(
            f"The span from offset {start.offset} to {end.offset} covers no visible text"
        )
    return XPointerRange(_spell(first), _spell(last))


# crengine collapses runs of these four code points, and only these, within one text node.
_CRENGINE_WHITESPACE = frozenset(" \t\n\r")


def _spine_document(book: ParsedBook, spine_index: int, value: XPointer) -> Element:
    if spine_index >= len(book.documents):
        raise UnresolvedError(f"{value}: the book has {len(book.documents)} spine items")
    document = book.documents[spine_index]
    if document is None:
        raise UnresolvedError(f"{value}: spine item {value.doc_fragment} is not a document")
    return document


def _child(parent: Element, step: Step, value: XPointer) -> Element:
    child = child_by_name(parent, step.name, step.index)
    if child is None:
        raise UnresolvedError(
            f"{value}: <{local_name(parent)}> has no child <{step.name}> number {step.index}"
        )
    return child


def _boundary(element: Element, value: XPointer) -> tuple[Boundary, Confidence]:
    match value.tail:
        case None | ElementOffset(0):
            return start_boundary(element), Confidence.EXACT
        case ElementOffset(offset):
            raise UnresolvedError(f"{value}: offset {offset} on an element has no known meaning")
        case TextPosition(node, offset):
            return _text_boundary(element, node, offset, value)


def _text_boundary(
    element: Element, node: int, offset: int, value: XPointer
) -> tuple[Boundary, Confidence]:
    text_nodes = _crengine_text_nodes(element)
    if node > len(text_nodes):
        raise UnresolvedError(f"{value}: the element has {len(text_nodes)} text nodes")
    gap, text = text_nodes[node - 1]
    raw_positions = _raw_positions(element, text)
    if offset < len(raw_positions):
        return Boundary(element, gap, raw_positions[offset]), Confidence.EXACT
    return Boundary(element, gap, len(text)), Confidence.ADJUSTED


def _crengine_text_nodes(element: Element) -> tuple[tuple[int, str], ...]:
    """The gaps crengine keeps as text nodes, with their gap index.

    crengine drops an empty gap and a whitespace-only gap before the first child element,
    and keeps every other gap, whitespace-only ones included.
    """
    return tuple(
        (gap, text)
        for gap, text in enumerate(gap_texts(element))
        if text and (gap > 0 or not _blank(text))
    )


def _blank(text: str) -> bool:
    """The text holds only crengine whitespace."""
    return set(text) <= _CRENGINE_WHITESPACE


def _in_pre(element: Element) -> bool:
    return any(local_name(node) == "pre" for node in lineage(element))


def _raw_positions(element: Element, text: str) -> Sequence[int]:
    """The raw position of each offset crengine stores in a text node, then its end.

    Inside pre every raw position is an offset; elsewhere whitespace runs collapse.
    """
    return range(len(text) + 1) if _in_pre(element) else _collapsed_starts(text)


def _collapsed_starts(text: str) -> tuple[int, ...]:
    """The raw position where each collapsed code point starts, then the end of the text.

    A whitespace run collapses to one code point that starts at the run's first one.
    """
    starts = (
        position
        for position, character in enumerate(text)
        if character not in _CRENGINE_WHITESPACE
        or position == 0
        or text[position - 1] not in _CRENGINE_WHITESPACE
    )
    return (*starts, len(text))


# crengine's text nodes of an element in the body, by gap: their number and text. An element
# outside the body has none that an xpointer can name.
type _TextNodes = dict[int, tuple[int, str]]


@dataclass(frozen=True, slots=True)
class _Place:
    """A point inside a visible text node, where an xpointer can name it.

    The offset counts the collapsed code points that start before the point, so a point
    inside a whitespace run lies after the run's one space; inside pre it is the raw one.
    The length is the node's offset at its end, and several tells whether the element has
    more than one text node.
    """

    point: TreePoint
    number: int
    several: bool
    offset: int
    length: int


def _place(point: TreePoint, nodes: _TextNodes) -> _Place:
    number, text = nodes[point.boundary.gap]
    raw_positions = _raw_positions(point.boundary.element, text)
    offset = bisect_left(raw_positions, point.boundary.offset)
    return _Place(point, number, len(nodes) > 1, offset, len(raw_positions) - 1)


def _landed(place: _Place | None, point: TreePoint, purpose: str) -> _Place:
    if place is None:
        raise UnformattableError(
            f"Spine item {point.spine_index + 1} has no visible text {purpose}"
        )
    return place


def _covering(place: _Place | None, *, forward: bool) -> _Place | None:
    """The place unless a range end there covers none of its node.

    A start (forward) covers none at the node's end, an end (backward) none at its start.
    """
    if place is None or place.offset == (place.length if forward else 0):
        return None
    return place


def _inside(point: TreePoint) -> _Place | None:
    """The point itself when it lies in a visible text node."""
    boundary = point.boundary
    nodes = _text_nodes(boundary.element, _body(point))
    return _place(point, nodes) if _visible(point, boundary.element, boundary.gap, nodes) else None


def _nearest(point: TreePoint, *, forward: bool) -> _Place | None:
    """The start of the first visible text node after the point's gap (forward), or the end
    of the last one before it.
    """
    body = _body(point)
    known: dict[Element, _TextNodes] = {}
    for element, gap in gaps_from(point.boundary.element, point.boundary.gap, forward=forward):
        if element not in known:
            known[element] = _text_nodes(element, body)
        nodes = known[element]
        if _visible(point, element, gap, nodes):
            position = 0 if forward else len(nodes[gap][1])
            found = TreePoint(point.book, point.spine_index, Boundary(element, gap, position))
            return _place(found, nodes)
    return None


def _body(point: TreePoint) -> Element | None:
    document = point.book.documents[point.spine_index]
    return None if document is None else child_by_name(document, "body", 1)


def _text_nodes(element: Element, body: Element | None) -> _TextNodes:
    if body is None or body not in lineage(element):
        return {}
    numbered = enumerate(_crengine_text_nodes(element), start=1)
    return {gap: (number, text) for number, (gap, text) in numbered}


def _visible(point: TreePoint, element: Element, gap: int, nodes: _TextNodes) -> bool:
    """A text node at the gap holds more than crengine whitespace and counts more than zero
    in the book's offsets.
    """
    if gap not in nodes or _blank(nodes[gap][1]):
        return False
    text = nodes[gap][1]
    index = point.book.index
    start = index.offset_of(point.spine_index, Boundary(element, gap, 0))
    return start != index.offset_of(point.spine_index, Boundary(element, gap, len(text)))


def _spell(place: _Place) -> XPointer:
    """The xpointer of a place, with an index only where a name or text() repeats."""
    text = f"text()[{place.number}]" if place.several else "text()"
    return _written(f"{_element_path(place.point)}/{text}.{place.offset}")


def _element_path(point: TreePoint) -> str:
    """The path to the element of a point in the body, with an index only where a name
    repeats among siblings.

    DocFragment carries the 1-based spine index only when the book has several spine items.
    """
    several = len(point.book.documents) > 1
    fragment = f"DocFragment[{point.spine_index + 1}]" if several else "DocFragment"
    below_body = list(pairwise(lineage(point.boundary.element)))[-2::-1]
    steps = "".join(f"/{_step(node, parent)}" for node, parent in below_body)
    return f"/body/{fragment}/body{steps}"


def _written(text: str) -> XPointer:
    try:
        return XPointer(text)
    except ParseError as error:
        raise UnformattableError(f"An element name has no xpointer form: {text!r}") from error


def _step(element: Element, parent: Element) -> str:
    name = local_name(element)
    same_name = children_named(parent, name)
    return name if len(same_name) == 1 else f"{name}[{same_name.index(element) + 1}]"
