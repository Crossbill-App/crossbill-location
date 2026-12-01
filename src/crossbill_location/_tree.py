from dataclasses import dataclass

from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

# The element type of a parsed tree, named once so lxml stays an implementation detail of
# the modules that read and walk trees.
Element = _Element

# XML forbids U+0000 in a document, so it never occurs in parsed text and can mark
# where a child element splits an element's text into gaps.
_GAP_SEPARATOR = "\0"


@dataclass(frozen=True, slots=True)
class Boundary:
    """A place between two code points of one spine document's tree.

    Gap i of an element is its text between its i-th and (i+1)-th child elements, so an
    element with n child elements has n + 1 gaps. Comments and processing instructions do
    not split a gap: the text on their two sides belongs to the same gap. The offset counts
    code points into that gap's joined text.
    """

    element: Element
    gap: int
    offset: int


def local_name(element: Element) -> str:
    return etree.QName(element).localname


def namespace(element: Element) -> str | None:
    return etree.QName(element).namespace


def element_children(element: Element) -> tuple[Element, ...]:
    """Child elements only, without comments or processing instructions."""
    return tuple(element.iterchildren(etree.Element))


def gap_texts(element: Element) -> tuple[str, ...]:
    """The text of each gap of an element, one more than it has child elements."""
    elements = set(element_children(element))
    pieces = [
        (_GAP_SEPARATOR if child in elements else "") + (child.tail or "") for child in element
    ]
    return tuple((element.text or "").join(["", "".join(pieces)]).split(_GAP_SEPARATOR))


def element_index(element: Element) -> int:
    """The 0-based position of an element among its parent's child elements."""
    parent = element.getparent()
    if parent is None:
        raise ValueError("The root element has no position among siblings")
    return element_children(parent).index(element)


def child_by_name(parent: Element, name: str, index: int) -> Element | None:
    """The index-th child element with a local name, counted from 1, or None."""
    matches = [child for child in element_children(parent) if local_name(child) == name]
    return matches[index - 1] if 1 <= index <= len(matches) else None
