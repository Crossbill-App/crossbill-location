"""Rewrite tests/corpus/pins.json from the current library.

Run it only for a deliberate change to the offset rule or the parser, which is a major
version bump. The diff of pins.json then shows every offset that moved.
"""

from corpus_pins import CORPUS, BookPins, Pin, corpus_book, dump_pins, path_of
from tree_helpers import boundaries_in_order

from crossbill_location._hub import ParsedBook, TreePoint

# Every 997th boundary in document order, a prime stride so the sample does not fall
# into a rhythm with the markup, plus the first and last boundary of every document.
STRIDE = 997


def book_pins(book: ParsedBook) -> BookPins:
    pins: list[Pin] = []
    for spine_index, root in enumerate(book.documents):
        if root is None:
            continue
        boundaries = list(boundaries_in_order(root))
        sampled = [*boundaries[::STRIDE], boundaries[-1]]
        pins.extend(
            Pin(
                spine_index,
                path_of(boundary.element),
                boundary.gap,
                boundary.offset,
                TreePoint(book, spine_index, boundary).offset,
            )
            for boundary in sampled
        )
    return BookPins(book.length, tuple(pins))


def main() -> None:
    dump_pins({path.name: book_pins(corpus_book(path.name)) for path in CORPUS.glob("*.epub")})


if __name__ == "__main__":
    main()
