from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice, pairwise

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


def start_boundary(element: Element) -> Boundary:
    """The boundary before the first code point of an element's first gap."""
    return Boundary(element, 0, 0)


def end_boundary(element: Element) -> Boundary:
    """The boundary after the last code point of an element's last gap."""
    gaps = gap_texts(element)
    return Boundary(element, len(gaps) - 1, len(gaps[-1]))


def attribute(element: Element, name: str) -> str | None:
    """The value of an attribute without a namespace, or None when the element lacks it."""
    return element.get(name)


def parent_of(element: Element) -> Element | None:
    """The element's parent element, or None for the root."""
    return element.getparent()


def document_root(element: Element) -> Element:
    """The root element of the tree the element belongs to."""
    return element.getroottree().getroot()


def descendants(element: Element) -> Iterator[Element]:
    """The element and every element below it, in document order."""
    return element.iter(etree.Element)


def element_index(element: Element) -> int:
    """The 0-based position of an element among its parent's child elements."""
    above = parent_of(element)
    if above is None:
        raise ValueError("The root element has no position among siblings")
    return element_children(above).index(element)


def lineage(element: Element) -> tuple[Element, ...]:
    """The element, then its ancestors up to the root."""
    return (element, *element.iterancestors())


def common_ancestor(first: Element, second: Element) -> Element:
    """The deepest element that holds both elements, either one included.

    Raises ValueError for elements of different trees.
    """
    holding_second = set(lineage(second))
    for element in lineage(first):
        if element in holding_second:
            return element
    raise ValueError("Elements of different trees have no common ancestor")


def children_named(parent: Element, name: str) -> tuple[Element, ...]:
    """The parent's child elements with a local name, in document order."""
    return tuple(parent.iterchildren(f"{{*}}{name}"))


def child_by_name(parent: Element, name: str, index: int) -> Element | None:
    """The index-th child element with a local name, counted from 1, or None."""
    matches = children_named(parent, name)
    return matches[index - 1] if 1 <= index <= len(matches) else None


def gaps_from(element: Element, gap: int, *, forward: bool) -> Iterator[tuple[Element, int]]:
    """Every gap of the document after (forward) or before one gap of an element.

    The gaps come nearest first, in document order or its reverse.
    """
    yield from islice(_gaps_onward(element, gap, forward=forward), 1, None)
    for child, parent in pairwise(lineage(element)):
        next_gap = element_index(child) + 1 if forward else element_index(child)
        yield from _gaps_onward(parent, next_gap, forward=forward)


def _gaps_onward(element: Element, gap: int, *, forward: bool) -> Iterator[tuple[Element, int]]:
    """One gap of an element, then the element's later or earlier gaps and those below them."""
    yield element, gap
    children = element_children(element)
    next_gaps = range(gap + 1, len(children) + 1) if forward else range(gap - 1, -1, -1)
    for next_gap in next_gaps:
        child = children[next_gap - 1] if forward else children[next_gap]
        yield from _gaps_onward(
            child, 0 if forward else len(element_children(child)), forward=forward
        )
        yield element, next_gap
