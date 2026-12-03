import pytest
from lxml import etree
from tree_helpers import boundaries_in_order

from crossbill_location._tree import Element, gaps_from

NESTED = "<r>a<p>b<!-- c --><i/>d<b><i>e</i></b></p><?pi x?><q/>f<p></p></r>"


def gaps_in_order(root: Element) -> list[tuple[Element, int]]:
    boundaries = boundaries_in_order(root)
    return list(dict.fromkeys((boundary.element, boundary.gap) for boundary in boundaries))


GAPS = gaps_in_order(etree.fromstring(NESTED))


@pytest.mark.parametrize("position", range(len(GAPS)))
def test_forward_walk_yields_the_later_gaps_in_document_order(position: int) -> None:
    element, gap = GAPS[position]

    assert list(gaps_from(element, gap, forward=True)) == GAPS[position + 1 :]


@pytest.mark.parametrize("position", range(len(GAPS)))
def test_backward_walk_yields_the_earlier_gaps_nearest_first(position: int) -> None:
    element, gap = GAPS[position]

    assert list(gaps_from(element, gap, forward=False)) == GAPS[:position][::-1]
