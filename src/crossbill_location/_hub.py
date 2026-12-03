import operator
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import NewType, NoReturn, final

from crossbill_location._epub import SpineItem, read_spine
from crossbill_location._match import same_text
from crossbill_location._offsets import OffsetIndex
from crossbill_location._parse import parse_document
from crossbill_location._result import EpubError
from crossbill_location._tree import Boundary, Element, element_index

Offset = NewType("Offset", int)

_DOCUMENT_MEDIA_TYPES = frozenset({"application/xhtml+xml", "text/html"})

type _Key = tuple[int, ...]


class Book(ABC):
    """A parsed EPUB. Immutable and safe to share between threads."""

    __slots__ = ()

    @classmethod
    def from_bytes(cls, data: bytes) -> "Book":
        """Raises EpubError when the bytes are not a readable EPUB."""
        return ParsedBook.parse(data)

    @property
    @abstractmethod
    def length(self) -> Offset: ...


class Point(ABC):
    """One place in one book, ordered by document position.

    Ordering points of different books raises ValueError; such points are never equal.
    """

    __slots__ = ()

    @property
    @abstractmethod
    def book(self) -> Book: ...

    @property
    @abstractmethod
    def offset(self) -> Offset: ...

    @abstractmethod
    def __eq__(self, other: object) -> bool: ...

    @abstractmethod
    def __hash__(self) -> int: ...

    @abstractmethod
    def __lt__(self, other: object) -> bool: ...

    @abstractmethod
    def __le__(self, other: object) -> bool: ...

    @abstractmethod
    def __gt__(self, other: object) -> bool: ...

    @abstractmethod
    def __ge__(self, other: object) -> bool: ...


@dataclass(frozen=True, slots=True)
class Span:
    """Two points of one book, start not after end.

    Raises ValueError for a reversed pair or points of different books.
    """

    start: Point
    end: Point

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("A span runs forward, but its end comes before its start")

    def text(self) -> str:
        """The rendered text between the two points.

        It holds the characters the offsets count, with whitespace collapsed to one space,
        and one newline where one or more block edges lie between two characters.
        Raises TypeError for a Point that the library did not make.
        """
        start, end = tree_point(self.start), tree_point(self.end)
        return start.book.index.text(start.offset, end.offset)

    def matches(self, expected: str) -> bool:
        """Whether the span's text equals expected.

        The comparison ignores whitespace and invisible code points, and treats composed
        and decomposed characters as equal. A span without text matches empty text.
        Raises TypeError for a Point that the library did not make.
        """
        return same_text(self.text(), expected)


@final
@dataclass(frozen=True, slots=True, eq=False)
class ParsedBook(Book):
    """The only kind of Book the library makes: its trees and their offset index."""

    documents: tuple[Element | None, ...]
    index: OffsetIndex

    @classmethod
    def parse(cls, data: bytes) -> "ParsedBook":
        documents = tuple(_parse_spine_item(item) for item in read_spine(data))
        return cls(documents, OffsetIndex.build(documents))

    @property
    def length(self) -> Offset:
        return Offset(self.index.length)


@final
class TreePoint(Point):
    """A point at one boundary of one spine document."""

    __slots__ = ("_book", "_boundary", "_key", "_offset", "_spine_index")

    def __init__(self, book: ParsedBook, spine_index: int, boundary: Boundary) -> None:
        """Raises ValueError when the boundary is not a place in that spine document."""
        self._book = book
        self._spine_index = spine_index
        self._boundary = boundary
        self._offset = Offset(book.index.offset_of(spine_index, boundary))
        self._key = (spine_index, *_position_key(boundary))

    @property
    def book(self) -> ParsedBook:
        return self._book

    @property
    def offset(self) -> Offset:
        return self._offset

    @property
    def spine_index(self) -> int:
        return self._spine_index

    @property
    def boundary(self) -> Boundary:
        return self._boundary

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TreePoint):
            return NotImplemented
        return self._book is other._book and self._key == other._key

    def __hash__(self) -> int:
        return hash(self._key)

    def __lt__(self, other: object) -> bool:
        return self._compare(other, operator.lt)

    def __le__(self, other: object) -> bool:
        return self._compare(other, operator.le)

    def __gt__(self, other: object) -> bool:
        return self._compare(other, operator.gt)

    def __ge__(self, other: object) -> bool:
        return self._compare(other, operator.ge)

    def __reduce__(self) -> NoReturn:
        raise TypeError("A point cannot be pickled: store its offset or an external format")

    def _compare(self, other: object, compare: Callable[[_Key, _Key], bool]) -> bool:
        if not isinstance(other, TreePoint):
            return NotImplemented
        if other._book is not self._book:
            raise ValueError("Points of different books have no order")
        return compare(self._key, other._key)


def parsed(book: Book) -> ParsedBook:
    """Raises TypeError for a Book that the library did not make."""
    if not isinstance(book, ParsedBook):
        raise TypeError(f"{type(book).__name__} is not a Book made by Book.from_bytes")
    return book


def tree_point(point: Point) -> TreePoint:
    """Raises TypeError for a Point that the library did not make."""
    if not isinstance(point, TreePoint):
        raise TypeError(f"{type(point).__name__} is not a Point made by this library")
    return point


def _parse_spine_item(item: SpineItem) -> Element | None:
    if item.media_type not in _DOCUMENT_MEDIA_TYPES:
        return None
    try:
        return parse_document(item.data)
    except EpubError as error:
        raise EpubError(f"{item.path}: {error}") from error


def _position_key(boundary: Boundary) -> _Key:
    """A key that sorts boundaries of one document in document order.

    Each element below the root adds the odd step 2i + 1 for its index i among its
    siblings, and the boundary ends with the even step 2g for its gap g, then its
    position. Gap g lies before child g and after child g - 1, and 2g sorts the same way
    against 2g + 1 and 2g - 1.
    """
    ancestry = reversed([boundary.element, *boundary.element.iterancestors()])
    steps = (2 * element_index(element) + 1 for element in list(ancestry)[1:])
    return (*steps, 2 * boundary.gap, boundary.offset)
