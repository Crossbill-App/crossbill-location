import pytest
from corpus_pins import CORPUS, BookPins, boundary_at, corpus_book, load_pins

from crossbill_location._hub import TreePoint

PINNED = load_pins()


def test_every_corpus_book_is_pinned() -> None:
    assert set(PINNED) == {path.name for path in CORPUS.glob("*.epub")}


@pytest.mark.parametrize(("name", "pinned"), sorted(PINNED.items()), ids=sorted(PINNED))
def test_corpus_offsets_match_their_pins(name: str, pinned: BookPins) -> None:
    book = corpus_book(name)

    offsets = [
        TreePoint(book, pin.spine_index, boundary_at(book, pin)).offset for pin in pinned.pins
    ]

    assert book.length == pinned.length
    assert offsets == [pin.offset for pin in pinned.pins]
