# crossbill-location

A Python library that takes an EPUB as bytes and answers position questions about it, such as resolving a KOReader xpointer, computing a character offsets from beginning of the book and doing conversions between Koreader xpointers and Readium locators.


## Usage

```python
from crossbill_location import Book
from crossbill_location.xpoint import (
    XPointer,
    XPointerRange,
    format,
    format_element,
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
format_element(point)  # "/body/DocFragment[3]/body/p[2]" for a point where an element starts

book.point_at(span.start.offset)  # the point directly before the character at that offset
book.span_at(120, 180)  # the span of those characters, ending directly after the last one
book.block_edges  # the offsets between paragraphs and other blocks
book.document_edges  # the offsets between spine documents
```

The `readium` module reads and writes Readium Locators, as the Web Reader sends them:

```python
from crossbill_location import readium

locator = readium.Locator.from_json(payload)  # raises ParseError
found = readium.resolve_range(book, locator)  # raises UnresolvedError
found.value.text()  # the quoted text, from its first visible character to its last
found.confidence  # EXACT, AMBIGUOUS, or APPROXIMATE for a progression without text

readium.format_range(span).to_json()  # href, type, progression, cssSelector and text
readium.format(point)  # an empty highlight between the text before and after the point
```

`resolve` and `resolve_range` search for `text.highlight` in the rendered text of the spine document that `href` names, comparing as `span.matches` does. `text.before` and `text.after` decide between several occurrences. An empty highlight is a caret where `before` ends, or where `after` starts. A Locator without text resolves by its progression. A quote that is not in the document raises `UnresolvedError`; there is no fuzzy matching. `href` is the spine item's container path, percent-encoded or literal, with any fragment, query or leading `/` dropped.

The `href` module resolves a link into the book, as a table of contents writes one:

```python
from crossbill_location import href

found = href.resolve(book, "OEBPS/Text/ch3.xhtml#sec2")  # raises UnresolvedError
found.value.offset  # where the element with id "sec2" starts
found.confidence  # Confidence.APPROXIMATE when the document has no such element
```

The path names a spine document as a Locator's `href` does. A fragment names the first element with that `id`, or else the first `<a>` with that `name`. Without a fragment, or with one the document lacks, the point is the start of the document's `body`.

`format` writes the xpointer KOReader writes. A point outside visible text, such as on an image or between paragraphs, moves to the start of the next text in its spine document, or to the end of the previous text when none follows.

`format_element` writes the path to an element without a text position, for a point directly before the element's first content. It needs no visible text, so it also works in a document that holds only an image. Any other point raises `UnformattableError`.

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

### Validating against a private corpus

`make validate-corpus CORPUS=<folder>` checks the library against real books and the highlights KOReader made in them. The folder holds one `*.sdr` folder per book, each with exactly one `.epub` and its KOReader sidecar `metadata.epub.lua`:

```text
<folder>/
  any-name.sdr/
    any-name.epub
    metadata.epub.lua
```

For every book it checks:

| Check | Passes when |
|---|---|
| xpointer round trip | Every text-form `pos0`, `pos1`, `page` and `last_xpointer` resolves as `EXACT` and `xpoint.format` gives back the same string. Element forms such as `img.0` are counted, not checked. |
| xpointer range round trip | Each highlight's `pos0` and `pos1` do the same through `resolve_range` and `format_range`. |
| highlight text | `span.matches` accepts the text KOReader stored. |
| locator round trip | `readium.format_range` of the span, resolved again with `readium.resolve_range`, is not `APPROXIMATE`, matches the stored text, can be written with `xpoint.format_range`, and is `EXACT` at the same offsets or at the same offsets less edge whitespace. `AMBIGUOUS` is listed but does not fail. |
| browser-style quote | The same, for the Locator text the Web Reader sends for that selection: the body's DOM text with each whitespace run collapsed, the quote trimmed, and 40 characters of context. |

A highlight whose ends lie in different spine documents is skipped by the last two checks. The command prints counts per book and in total, and the xpointers of every failed or ambiguous result. It never prints book text, titles or file names: a book is named by its number in the sorted folder list. It exits with 1 when a check fails and with 2 without a folder of `*.sdr` folders. The `validation` package is not part of the published package.
