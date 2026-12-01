from collections.abc import Iterator

from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._tree import Boundary, element_children, gap_texts


def element_by_id(root: _Element, element_id: str) -> _Element:
    return next(element for element in root.iter(etree.Element) if element.get("id") == element_id)


def boundaries_in_order(element: _Element) -> Iterator[Boundary]:
    """Every boundary under an element, in document order."""
    children = element_children(element)
    for gap, text in enumerate(gap_texts(element)):
        if gap > 0:
            yield from boundaries_in_order(children[gap - 1])
        for position in range(len(text) + 1):
            yield Boundary(element, gap, position)
