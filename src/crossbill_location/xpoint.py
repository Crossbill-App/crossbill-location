import re
from dataclasses import dataclass
from functools import reduce
from itertools import chain
from typing import Self

from crossbill_location._hub import Book, ParsedBook, Point, Span, TreePoint, parsed
from crossbill_location._result import Confidence, ParseError, Resolved, UnresolvedError
from crossbill_location._tree import Boundary, Element, child_by_name, gap_texts, local_name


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
            return Boundary(element, 0, 0), Confidence.EXACT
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
    raw_positions = tuple(range(len(text) + 1)) if _in_pre(element) else _collapsed_starts(text)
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
        if text and (gap > 0 or not set(text) <= _CRENGINE_WHITESPACE)
    )


def _in_pre(element: Element) -> bool:
    return any(local_name(node) == "pre" for node in chain([element], element.iterancestors()))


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
