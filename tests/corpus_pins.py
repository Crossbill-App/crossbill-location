import json
from dataclasses import dataclass
from functools import reduce
from pathlib import Path
from typing import cast

from crossbill_location import Book
from crossbill_location._hub import ParsedBook, parsed
from crossbill_location._tree import Boundary, Element, element_children, element_index

CORPUS = Path(__file__).parent / "corpus"
PINS = CORPUS / "pins.json"
CORPUS_NAMES = sorted(path.name for path in CORPUS.glob("*.epub"))


@dataclass(frozen=True, slots=True)
class Pin:
    """The offset of one boundary, addressed by element indexes from its document's root."""

    spine_index: int
    path: tuple[int, ...]
    gap: int
    position: int
    offset: int


@dataclass(frozen=True, slots=True)
class BookPins:
    length: int
    pins: tuple[Pin, ...]


def corpus_book(name: str) -> ParsedBook:
    return parsed(Book.from_bytes((CORPUS / name).read_bytes()))


def path_of(element: Element) -> tuple[int, ...]:
    below_root = [element, *element.iterancestors()][-2::-1]
    return tuple(element_index(node) for node in below_root)


def boundary_at(book: ParsedBook, pin: Pin) -> Boundary:
    root = book.documents[pin.spine_index]
    assert root is not None
    element = reduce(lambda parent, index: element_children(parent)[index], pin.path, root)
    return Boundary(element, pin.gap, pin.position)


def load_pins() -> dict[str, BookPins]:
    raw: dict[str, dict[str, object]] = json.loads(PINS.read_text())
    return {name: _book_pins(entry) for name, entry in raw.items()}


def dump_pins(pins: dict[str, BookPins]) -> None:
    raw = {
        name: {
            "length": book.length,
            "pins": [
                [pin.spine_index, list(pin.path), pin.gap, pin.position, pin.offset]
                for pin in book.pins
            ],
        }
        for name, book in sorted(pins.items())
    }
    PINS.write_text(json.dumps(raw, indent=1) + "\n")


def _book_pins(entry: dict[str, object]) -> BookPins:
    length = entry["length"]
    assert isinstance(length, int)
    return BookPins(length, tuple(_pin(_items(row)) for row in _items(entry["pins"])))


def _pin(row: list[object]) -> Pin:
    spine_index, path, gap, position, offset = row
    assert isinstance(spine_index, int)
    assert isinstance(gap, int)
    assert isinstance(position, int)
    assert isinstance(offset, int)
    return Pin(spine_index, tuple(_int(index) for index in _items(path)), gap, position, offset)


def _items(value: object) -> list[object]:
    assert isinstance(value, list)
    return cast(list[object], value)


def _int(value: object) -> int:
    assert isinstance(value, int)
    return value
