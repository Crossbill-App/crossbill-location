from urllib.parse import unquote

from crossbill_location._hub import Book, Point, TreePoint, parsed
from crossbill_location._result import Confidence, Resolved
from crossbill_location._tree import (
    Element,
    attribute,
    child_by_name,
    descendants,
    local_name,
    start_boundary,
)


def resolve(book: Book, href: str) -> Resolved[Point]:
    """The place a link into the book leads to, as a table of contents writes one.

    The href names a spine document by its container path, as a Readium Locator does, and
    may carry a fragment. Without a fragment the place is the start of the document's
    body. A fragment names the first element with that id, or else the first anchor with
    that name, percent-decoded first and else literal; the place is directly before the
    element's first content. A fragment the document lacks gives the start of the body
    as APPROXIMATE.
    Raises UnresolvedError when the href names no spine document, and TypeError for a
    Book the library did not make.
    """
    parsed_book = parsed(book)
    spine_index, document = parsed_book.document_named(href)
    fragment = href.partition("#")[2]
    target = _target(document, fragment) if fragment else None
    confidence = Confidence.APPROXIMATE if fragment and target is None else Confidence.EXACT
    start = start_boundary(_body(document) if target is None else target)
    return Resolved(TreePoint(parsed_book, spine_index, start), confidence)


def _body(document: Element) -> Element:
    body = child_by_name(document, "body", 1)
    return document if body is None else body


def _target(document: Element, fragment: str) -> Element | None:
    for name in dict.fromkeys((unquote(fragment), fragment)):
        for found in (_with_id(document, name), _anchor_named(document, name)):
            if found is not None:
                return found
    return None


def _with_id(document: Element, name: str) -> Element | None:
    return next(
        (element for element in descendants(document) if attribute(element, "id") == name), None
    )


def _anchor_named(document: Element, name: str) -> Element | None:
    return next(
        (
            element
            for element in descendants(document)
            if local_name(element) == "a" and attribute(element, "name") == name
        ),
        None,
    )
