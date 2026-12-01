from epub_archive import ManifestItem, epub_archive
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]
from tree_helpers import element_by_id

from crossbill_location._hub import Book, ParsedBook, TreePoint, parsed
from crossbill_location._tree import Boundary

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


def root(book: ParsedBook, spine_index: int = 0) -> _Element:
    document = book.documents[spine_index]
    assert document is not None
    return document


def point(
    book: ParsedBook, element_id: str, gap: int, position: int, spine_index: int = 0
) -> TreePoint:
    element = element_by_id(root(book, spine_index), element_id)
    return TreePoint(book, spine_index, Boundary(element, gap, position))
