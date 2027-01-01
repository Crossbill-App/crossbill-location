import operator
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import NewType, NoReturn, final
from urllib.parse import unquote

from crossbill_location._epub import SpineItem, read_spine
from crossbill_location._match import same_text
from crossbill_location._offsets import OffsetIndex
from crossbill_location._parse import parse_document
from crossbill_location._result import EpubError, UnresolvedError
from crossbill_location._tree import (
    Boundary,
    Element,
    element_index,
    end_boundary,
    lineage,
    start_boundary,
)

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

    @property
    @abstractmethod
    def block_edges(self) -> tuple[Offset, ...]:
        """The offsets between two characters where one or more block edges lie, such as
        the edge between two paragraphs, in order.

        Every document edge is one of them. The start and the end of the book are not.
        """

    @property
    @abstractmethod
    def document_edges(self) -> tuple[Offset, ...]:
        """The offsets between two characters of different spine documents, in order.

        The start and the end of the book are not among them.
        """

    @abstractmethod
    def point_at(self, offset: Offset) -> "Point":
        """The point directly before the character with that index.

        Of all points that share the offset it is the last in document order. For the
        book's length it is the end of the book. Raises ValueError for an offset outside
        0 to the book's length, and for every offset of a book whose spine holds no
        document, since such a book has no points.
        """

    @abstractmethod
    def span_at(self, start: Offset, end: Offset) -> "Span":
        """The span that holds exactly the characters from one offset up to another.

        It starts at the point point_at gives and ends directly after its last character,
        so a span that ends where a spine document ends stays in that document. For two
        equal offsets both ends are the point point_at gives. Raises ValueError for an
        offset outside 0 to the book's length, for an end before the start, and for a book
        whose spine holds no document.
        """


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
        return start.book.text(start.offset, end.offset)

    def matches(self, expected: str) -> bool:
        """Whether the span's text equals expected.

        The comparison ignores whitespace and invisible code points, and treats composed
        and decomposed characters as equal. A span without text matches empty text.
        Raises TypeError for a Point that the library did not make.
        """
        return same_text(self.text(), expected)


@dataclass(frozen=True, slots=True)
class Resource:
    """A spine item's path in the container and its media type."""

    path: str
    media_type: str


@final
@dataclass(frozen=True, slots=True, eq=False)
class ParsedBook(Book):
    """The only kind of Book the library makes: its trees and their offset index."""

    resources: tuple[Resource, ...]
    documents: tuple[Element | None, ...]
    index: OffsetIndex

    @classmethod
    def parse(cls, data: bytes) -> "ParsedBook":
        spine = read_spine(data)
        documents = tuple(_parse_spine_item(item) for item in spine)
        resources = tuple(Resource(item.path, item.media_type) for item in spine)
        return cls(resources, documents, OffsetIndex.build(documents))

    @property
    def length(self) -> Offset:
        return Offset(self.index.length)

    @property
    def block_edges(self) -> tuple[Offset, ...]:
        return tuple(Offset(edge) for edge in self.index.block_edges)

    @property
    def document_edges(self) -> tuple[Offset, ...]:
        return tuple(Offset(edge) for edge in self.index.document_edges)

    def point_at(self, offset: int) -> "TreePoint":
        _check_offset(offset, self.length)
        if offset == self.length:
            return self._end()
        spine_index, before, _ = self.index.around(offset)
        return TreePoint(self, spine_index, before)

    def point_after(self, offset: int) -> "TreePoint":
        """The point directly after the character with that index, the first of all points
        at the next offset.

        Raises ValueError for an offset outside 0 to below the book's length.
        """
        _check_offset(offset, self.length - 1)
        spine_index, _, after = self.index.around(offset)
        return TreePoint(self, spine_index, after)

    def span_at(self, start: int, end: int) -> Span:
        first = self.point_at(start)
        _check_offset(end, self.length, lowest=start)
        return Span(first, first if start == end else self.point_after(end - 1))

    def point_in_document(self, spine_index: int, offset: int) -> "TreePoint":
        """The point at an offset of a spine document that lies in that document.

        Inside the document it is the point point_at gives. At the document's end, where
        point_at gives a point of a later document, it is the point directly after the
        document's last character, and in a document without text its first point.
        Raises ValueError when the spine item is not a document or the offset is outside it.
        """
        start, end = self.index.document_range(spine_index)
        _check_offset(offset, end, lowest=start)
        if offset < end:
            return self.point_at(offset)
        if start < end:
            return self.point_after(end - 1)
        root = self.documents[spine_index]
        if root is None:
            raise ValueError(f"Spine item {spine_index} is not a document")
        return TreePoint(self, spine_index, start_boundary(root))

    def document_named(self, href: str) -> tuple[int, Element]:
        """The spine document an href names by its container path, and its spine index.

        The path is percent-decoded first and else literal, after dropping a fragment, a
        query and a leading slash. Of several listings of one file it is the first.
        Raises UnresolvedError when no spine item has the path or the item is not a document.
        """
        path = href.split("#", 1)[0].split("?", 1)[0].lstrip("/")
        paths = [resource.path for resource in self.resources]
        for candidate in (unquote(path), path):
            if candidate in paths:
                spine_index = paths.index(candidate)
                document = self.documents[spine_index]
                if document is None:
                    raise UnresolvedError(f"{href}: spine item {spine_index + 1} is not a document")
                return spine_index, document
        raise UnresolvedError(f"{href}: no spine item has this container path")

    def document_range(self, spine_index: int) -> tuple[Offset, Offset]:
        """The offsets where a spine document starts and ends.

        Raises ValueError when the spine item is not a document.
        """
        start, end = self.index.document_range(spine_index)
        return Offset(start), Offset(end)

    def counted_text(self, start: int, end: int) -> str:
        """The rendered text between two offsets with exactly one code point per offset:
        code point i is at offset start + i.

        Unlike text(), it has no newline for a block edge.
        """
        return self.index.counted_text(start, end)

    def text(self, start: int, end: int) -> str:
        """The rendered text between two offsets, as span.text() gives it.

        Unlike counted_text(), it has one newline where one or more block edges lie
        between two characters, so its code points do not line up with offsets.
        """
        return self.index.text(start, end)

    def past_whitespace(
        self, spine_index: int, offset: int, count: int, *, forward: bool
    ) -> Offset:
        """The offset past up to count characters of rendered whitespace from an offset,
        forward or backward, without leaving the spine document.

        The whitespace is counted as text() renders it, a block edge as one newline.
        Raises ValueError when the spine item is not a document.
        """
        return Offset(self.index.past_whitespace(spine_index, offset, count, forward=forward))

    def _end(self) -> "TreePoint":
        for spine_index in reversed(range(len(self.documents))):
            document = self.documents[spine_index]
            if document is not None:
                return TreePoint(self, spine_index, end_boundary(document))
        raise ValueError("The book has no spine document, so it has no points")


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


def _check_offset(offset: int, highest: int, *, lowest: int = 0) -> None:
    if not lowest <= offset <= highest:
        raise ValueError(f"Offset {offset} is outside {lowest} to {highest}")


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
    ancestry = reversed(lineage(boundary.element))
    steps = (2 * element_index(element) + 1 for element in list(ancestry)[1:])
    return (*steps, 2 * boundary.gap, boundary.offset)
