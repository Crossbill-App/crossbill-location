import pytest
from book_helpers import book
from corpus_pins import CORPUS_NAMES, corpus_book


def test_block_edges_lie_between_paragraphs() -> None:
    assert book("<p>ab</p><p>cde</p><p>f</p>").block_edges == (2, 5)


def test_several_block_edges_at_one_offset_are_listed_once() -> None:
    assert book("<div><p>ab</p></div><hr/><div><p>cd</p></div>").block_edges == (2,)


def test_the_edges_of_a_nested_block_are_block_edges() -> None:
    assert book("<ul><li>ab<ul><li>cd</li></ul>ef</li></ul>").block_edges == (2, 4)


def test_a_line_break_is_no_block_edge() -> None:
    assert book("<p>ab<br/>cd</p>").block_edges == ()


def test_document_edges_lie_between_spine_documents() -> None:
    assert book("<p>ab</p><p>c</p>", "<p>de</p>", "<p>f</p>").document_edges == (3, 5)


def test_a_document_edge_is_also_a_block_edge() -> None:
    assert book("<p>ab</p><p>c</p>", "<p>de</p>").block_edges == (2, 3)


def test_a_document_without_text_adds_no_edge_of_its_own() -> None:
    parsed_book = book("<p><img src='x.png'/></p>", "<p>ab</p>", "<p/>", "<p>cd</p>", "<p/>")

    assert parsed_book.document_edges == (2,)
    assert parsed_book.block_edges == (2,)


def test_a_book_without_text_has_no_edges() -> None:
    parsed_book = book("<p/>", "<p/>")

    assert parsed_book.block_edges == ()
    assert parsed_book.document_edges == ()


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_edges_run_forward_inside_the_book(name: str) -> None:
    parsed_book = corpus_book(name)

    for edges in (parsed_book.block_edges, parsed_book.document_edges):
        assert list(edges) == sorted(set(edges))
        assert edges[0] > 0
        assert edges[-1] < parsed_book.length
    assert set(parsed_book.document_edges) < set(parsed_book.block_edges)
