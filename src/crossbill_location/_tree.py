from dataclasses import dataclass

from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]


@dataclass(frozen=True, slots=True)
class Boundary:
    """A place between two code points of one spine document's tree.

    Gap 0 is the element's text before its first child node, and gap i is the tail
    of its i-th child node. Child nodes include comments and processing instructions,
    because their tails hold text. The offset counts code points of that gap's raw text.
    """

    element: _Element
    gap: int
    offset: int


def local_name(element: _Element) -> str:
    raise NotImplementedError


def element_children(element: _Element) -> tuple[_Element, ...]:
    """Child elements only, without comments or processing instructions."""
    raise NotImplementedError


def gap_text(element: _Element, gap: int) -> str:
    raise NotImplementedError
