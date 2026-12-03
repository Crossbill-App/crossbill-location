# crossbill-location

A Python library that takes an EPUB as bytes and answers position questions about it, such as resolving a KOReader xpointer or computing a character offset. It is part of Crossbill but does not depend on the Crossbill application.

## Usage

```python
from crossbill_location import Book
from crossbill_location.xpoint import (
    XPointer,
    XPointerRange,
    format,
    format_range,
    resolve,
    resolve_range,
)

book = Book.from_bytes(epub_bytes)  # raises EpubError
book.length  # characters in the whole book

start = XPointer.parse("/body/DocFragment[3]/body/p[2]/text().14")  # raises ParseError
found = resolve(book, start)  # raises UnresolvedError
found.value.offset  # characters from the start of the book
found.confidence  # Confidence.EXACT

end = XPointer.parse("/body/DocFragment[3]/body/p[2]/text().40")
span = resolve_range(book, XPointerRange(start, end)).value
span.end.offset - span.start.offset  # characters between the two points
span.text()  # the text between the two points, one newline between blocks
span.matches(highlight_text)  # True when the texts match, ignoring whitespace

str(format(found.value))  # "/body/DocFragment[3]/body/p[2]/text().14"; raises UnformattableError
format_range(span)  # XPointerRange(start, end), each end moved into visible text if outside it
```

`format` writes the xpointer KOReader writes. A point outside visible text, such as on an image or between paragraphs, moves to the start of the next text in its spine document, or to the end of the previous text when none follows.

An offset counts the text a reader sees: whitespace runs collapse to one character, text in `pre` counts as written, `<br>` counts one, and images and invisible characters such as the soft hyphen count zero. A change that can move any offset is a major version.

`span.text()` holds one character per offset, plus one newline wherever a block edge separates two pieces of text. `span.matches` compares that text with another, such as the text KOReader stored for a highlight, after removing all whitespace and invisible characters and decomposing accented letters, so formatting differences do not count.

## Development

Requires [uv](https://docs.astral.sh/uv/) and Node.js 24 (for the duplication check).

```sh
make help               # list all targets
make check              # everything CI runs
make test               # pytest
make lint               # ruff check, pyright and import-linter
make format             # ruff format
make format-check       # ruff format --check
make duplication-check  # jscpd
make pin-corpus         # rewrite the pinned corpus offsets after a deliberate offset change
```
