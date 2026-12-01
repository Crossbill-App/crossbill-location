import re
from dataclasses import dataclass
from typing import Self

from crossbill_location._hub import Book, Point, Span
from crossbill_location._result import ParseError, Resolved


@dataclass(frozen=True, slots=True)
class Step:
    """One element step of an xpointer path, counted among siblings of the same name."""

    name: str
    index: int


@dataclass(frozen=True, slots=True)
class TextPosition:
    """A position after `text()[node]`.

    The node index counts only text nodes holding a non-whitespace character. The offset
    counts code points of that node's text with whitespace runs collapsed to one space,
    as crengine stores it.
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
    raise NotImplementedError


def resolve_range(book: Book, value: XPointerRange) -> Resolved[Span]:
    """Raises UnresolvedError when either end names no place or the end comes first."""
    raise NotImplementedError
