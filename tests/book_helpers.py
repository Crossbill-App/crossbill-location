from collections.abc import Iterator
from itertools import islice

from epub_archive import ManifestItem, epub_archive
from tree_helpers import element_by_id, gap_samples

from crossbill_location._hub import Book, ParsedBook, TreePoint, parsed
from crossbill_location._tree import Boundary, Element, gap_texts

XHTML = "http://www.w3.org/1999/xhtml"


def xhtml(body: str) -> bytes:
    return f'<html xmlns="{XHTML}"><body>{body}</body></html>'.encode()


def epub(*bodies: str) -> bytes:
    """An EPUB with one XHTML spine document per body, in order."""
    ids = [f"c{number}" for number in range(len(bodies))]
    return epub_archive(
        [ManifestItem(id_, f"{id_}.xhtml") for id_ in ids],
        ids,
        {f"OEBPS/{id_}.xhtml": xhtml(body) for id_, body in zip(ids, bodies, strict=True)},
    )


def book(*bodies: str) -> ParsedBook:
    return parsed(Book.from_bytes(epub(*bodies)))


def root(book: ParsedBook, spine_index: int = 0) -> Element:
    document = book.documents[spine_index]
    assert document is not None
    return document


def point(
    book: ParsedBook, element_id: str, gap: int, position: int, spine_index: int = 0
) -> TreePoint:
    element = element_by_id(root(book, spine_index), element_id)
    return TreePoint(book, spine_index, Boundary(element, gap, position))


def document_ends(book: ParsedBook, spine_index: int) -> tuple[TreePoint, TreePoint]:
    """The points at the start and at the end of one spine document."""
    document = root(book, spine_index)
    return (
        TreePoint(book, spine_index, Boundary(document, 0, 0)),
        TreePoint(book, spine_index, Boundary(document, len(gap_texts(document)) - 1, 0)),
    )


# Every seventh sample keeps a corpus test fast. Most gaps give three samples, and seven
# shares no factor with three, so starts, middles and ends are all picked.
SAMPLE_STRIDE = 7


def sampled_points(book: ParsedBook) -> Iterator[TreePoint]:
    """Every seventh sampled boundary of the book, in document order."""
    points = (
        TreePoint(book, spine_index, boundary)
        for spine_index, document in enumerate(book.documents)
        if document is not None
        for boundary in gap_samples(document)
    )
    return islice(points, None, None, SAMPLE_STRIDE)
