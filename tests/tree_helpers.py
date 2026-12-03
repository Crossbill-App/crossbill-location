from collections.abc import Iterator

from lxml import etree

from crossbill_location._tree import Boundary, Element, element_children, gap_texts


def element_by_id(root: Element, element_id: str) -> Element:
    return next(element for element in root.iter(etree.Element) if element.get("id") == element_id)


def boundaries_in_order(element: Element) -> Iterator[Boundary]:
    """Every boundary under an element, in document order."""
    children = element_children(element)
    for gap, text in enumerate(gap_texts(element)):
        if gap > 0:
            yield from boundaries_in_order(children[gap - 1])
        for position in range(len(text) + 1):
            yield Boundary(element, gap, position)


def gap_samples(element: Element) -> Iterator[Boundary]:
    """The start, middle and end of every gap under an element."""
    for child in element_children(element):
        yield from gap_samples(child)
    for gap, text in enumerate(gap_texts(element)):
        for position in sorted({0, len(text) // 2, len(text)}):
            yield Boundary(element, gap, position)
