# Changelog

Versions follow semantic versioning, with one addition: any change that can move an offset in any book is a major version, because callers store offsets and must recompute them when they upgrade.

## 1.5.0 - 2027-01-01

### Added

- `Book.block_edges` and `Book.document_edges` list the offsets between two characters where one or more block edges lie, such as the edge between two paragraphs, and those between two spine documents. Each offset is listed once, in order, and every document edge is also a block edge. The start and the end of the book are not listed.

- `Book.span_at(start, end)` gives the span that holds the characters between two offsets. It ends directly after its last character, so a span that ends where a spine document ends stays in that document, and so does the end `xpoint.format_range` writes for it. With `point_at(end)` as its end, such a span reaches into the next document, and `format_range` raises `UnformattableError` or writes an end in that document. `format_range` still moves an end outside visible text, such as one after a `<br>`, back to the previous visible text.

## 1.4.0 - 2026-12-04

### Added

- `crossbill_location.href.resolve(book, href)` gives the point a link into the book leads to, as a table of contents writes one. The href names a spine document by its container path, as a Readium Locator's `href` does, and may carry a fragment. Without a fragment the point is the start of the document's `body`. A fragment names the first element with that `id`, or else the first `<a>` with that `name`, percent-decoded first and else literal, and the point is directly before the element's first content. Both are `EXACT`. A fragment the document lacks gives the start of the `body` as `APPROXIMATE`. An href that names no spine item, or a spine item that is not a document, raises `UnresolvedError`.

- `crossbill_location.xpoint.format_element(point)` writes the element-form xpointer of a point directly before an element's first content: the path to the element without a text position, such as `/body/DocFragment[3]/body/div/h2`. A step and `DocFragment` carry an index by the rules of `format`. It needs no visible text, so it also names a place in a document that holds only an image, and `resolve` gives the same point back as `EXACT`. Every point `href.resolve` returns has this form, unless its element is outside the `body`. A point anywhere else, an element outside the `body`, or an element name the xpointer grammar does not hold raises `UnformattableError`.

## 1.3.1 - 2026-12-03

### Fixed

- `Book.from_bytes` raises `EpubError` for an archive that opens but holds a damaged file: a container file, package document or spine item whose stored bytes fail their checksum or do not decompress. Before, `zipfile.BadZipFile`, `zlib.error` or `EOFError` escaped.

## 1.3.0 - 2026-12-03

### Added

- `crossbill_location.readium`: `Locator`, with its `Locations` and `Text`, a typed mirror of the Readium Locator JSON. `Locator.from_json` raises `ParseError` for a value that is not an object, a missing `href`, an ill-typed field or a progression that is not a finite number, drops unknown keys and reads `null` as no value; `to_json` writes the fields that have a value.
- `readium.resolve` and `resolve_range` find the Locator's quote in the rendered text of the spine document that `href` names, comparing in the comparison form of `span.matches`. The match runs from its first visible character to its last, so whitespace at the quote's edges is never part of it. A quote that occurs once is `EXACT`; of several occurrences, the one with `before` directly before it and `after` directly after it is `EXACT` when it is the only one that fits, and otherwise the first fitting occurrence, or else the first one, is `AMBIGUOUS`. A context cut short by the document's start or end fits when its shorter side matches. An empty highlight is a caret where `before` ends, after the whitespace it ends with, or where `after` starts. A Locator without text resolves by its progression to `book.point_at` of that share of the document, as `APPROXIMATE`; a progression that is not a finite number raises `UnresolvedError`. A context may be cut anywhere on its far side, also inside a character cluster or a UTF-16 surrogate pair, and a caret may lie inside a cluster. A quote or context that is not in the document raises `UnresolvedError`; there is no fuzzy matching. `cssSelector` and `fragments` are ignored.
- `href` names a spine document by its container path, percent-decoded first and else literal, after dropping a fragment, a query and a leading `/`. When the spine lists the same file more than once, the `href` names its first listing. Any other `href`, or one that names a spine item that is not a document, raises `UnresolvedError`.
- `readium.format` and `format_range` write `href` (the container path, percent-encoded), `type` (the spine item's media type), `locations.progression` (the start's share of its document), `locations.cssSelector` (the deepest element holding both ends, as `#id` for a unique id that needs no escaping, else `tag:nth-child(n)` steps from an id or `body`) and `text`: the span's text with up to 40 characters of its document's rendered text on each side, or an empty highlight for a point. A span across spine documents raises `UnformattableError`.
- `book.point_at(offset)` gives the point directly before the character at that offset, the last in document order of all points at the offset, or the end of the book for the book's length. `book.point_at(o).offset == o`; an offset outside 0 to `book.length` raises `ValueError`, and so does every offset, 0 included, of a book whose spine holds no document.

## 1.2.0 - 2026-12-03

### Added

- `span.text()` gives the text between a span's two points as the offset rule counts it: one character per offset, with a whitespace sequence collapsed to one space, `pre` text as written and `<br>` as a newline. Images, `head`, `script`, `style`, hidden elements and ignorable code points give nothing. One newline joins two pieces of text that one or more block edges separate, including the edge between two spine documents, and the text never starts or ends with such a newline. A span whose two ends share an offset gives "".
- `span.matches(expected)` tells whether `expected` is the span's text, comparing both in Unicode decomposed form (NFD) with ignorable code points and all whitespace removed, so line breaks, no-break spaces and soft hyphens in `expected` do not matter.

## 1.1.0 - 2026-12-03

### Added

- `crossbill_location.xpoint.format` and `format_range` write the text-form xpointer that KOReader writes, so `format(resolve(book, x).value)` gives back a KOReader text-form string unchanged when it resolves as `EXACT` into visible text. A step, `text()` and `DocFragment` carry an index only when crengine writes one, and the offset counts crengine's collapsed code points, raw inside `pre`.
- A point outside visible text moves to the start of the next visible text node in its spine document, or else to the end of the previous one. A span's start moves forward and its end moves back, also from the edge of a text node that the span covers none of. Visible text holds more than whitespace and counts more than zero, so `script`, `style`, hidden elements, images and line breaks never hold an xpointer.
- `UnformattableError`, a `LocationError` raised only by formatting: when a point's spine document has no visible text, when a span end finds none on its side, when a span covers none, or when an element on the path has a name the xpointer grammar does not hold. A span whose ends are two different points at the same offset covers no visible text.

## 1.0.0 - 2026-12-01

First release.

### Added

- `Book.from_bytes` reads an EPUB: the container, the package document and the spine, and parses every XHTML spine document as strict XML after rewriting HTML named entities. An unreadable archive or a document that is not well-formed raises `EpubError`.
- `book.length`, `point.offset` and the `Offset` type: character offsets under the rendered-text rule. Whitespace runs collapse to one character within a run and count zero at block edges, `pre` counts raw, `<br>` counts one, images and other embedded elements count zero, `head`, `script`, `style` and elements with a `hidden` attribute count zero, and Unicode default ignorable code points, such as the soft hyphen, count zero.
- `Point` and `Span`: places in a book, ordered by document position without ties.
- `crossbill_location.xpoint`: `XPointer` and `XPointerRange`, parsed from KOReader's strings and kept as written, and `resolve` and `resolve_range`, which follow crengine's rules for text nodes and collapsed offsets. An xpointer with a bare or missing `DocFragment` names the first spine item.
- `Resolved` and `Confidence`: every resolve reports how closely it matched. An offset past the end of its text node is clamped and reported as `ADJUSTED`.
- `LocationError` and its subclasses `ParseError`, `UnresolvedError` and `EpubError`.
