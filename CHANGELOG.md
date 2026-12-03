# Changelog

Versions follow semantic versioning, with one addition: any change that can move an offset in any book is a major version, because callers store offsets and must recompute them when they upgrade.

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
