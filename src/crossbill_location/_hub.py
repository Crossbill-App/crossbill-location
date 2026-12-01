from dataclasses import dataclass
from functools import total_ordering
from typing import NewType, Self

from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._tree import Boundary

Offset = NewType("Offset", int)


class Book:
    """A parsed EPUB. Immutable and safe to share between threads."""

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        raise NotImplementedError

    @property
    def length(self) -> Offset:
        raise NotImplementedError


@total_ordering
class Point:
    """One place in one book, ordered by document position."""

    @property
    def book(self) -> Book:
        raise NotImplementedError

    @property
    def offset(self) -> Offset:
        raise NotImplementedError

    def __eq__(self, other: object) -> bool:
        raise NotImplementedError

    def __lt__(self, other: object) -> bool:
        """Raises ValueError for points of different books."""
        raise NotImplementedError

    def __hash__(self) -> int:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Span:
    """Two points of one book, start not after end.

    Raises ValueError for a reversed pair or points of different books.
    """

    start: Point
    end: Point


def spine_document(book: Book, spine_index: int) -> _Element | None:
    """The tree of one spine item, or None when the item is not a document."""
    raise NotImplementedError


def make_point(book: Book, spine_index: int, boundary: Boundary) -> Point:
    raise NotImplementedError
