from dataclasses import dataclass
from typing import Self

from crossbill_location._hub import Book, Point, Span
from crossbill_location._result import Resolved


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


class XPointer:
    """A KOReader xpointer. The parsed string is kept as written and is its identity."""

    def __init__(self, text: str) -> None:
        """Raises ParseError on a malformed xpointer."""
        raise NotImplementedError

    @classmethod
    def parse(cls, text: str) -> Self:
        raise NotImplementedError

    @property
    def doc_fragment(self) -> int:
        """The 1-based spine item. A bare or missing DocFragment is 1."""
        raise NotImplementedError

    @property
    def path(self) -> tuple[Step, ...]:
        raise NotImplementedError

    @property
    def tail(self) -> Tail:
        raise NotImplementedError

    def __str__(self) -> str:
        raise NotImplementedError

    def __eq__(self, other: object) -> bool:
        raise NotImplementedError

    def __hash__(self) -> int:
        raise NotImplementedError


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
