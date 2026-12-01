from collections.abc import Sequence
from typing import Self

from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._tree import Boundary


class OffsetIndex:
    """The offset rule applied once to every spine document of a book."""

    @classmethod
    def build(cls, documents: Sequence[_Element | None]) -> Self:
        """Index the documents in spine order. None stands for a non-document item."""
        raise NotImplementedError

    @property
    def length(self) -> int:
        raise NotImplementedError

    def offset_of(self, spine_index: int, boundary: Boundary) -> int:
        raise NotImplementedError
