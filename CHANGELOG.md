# Changelog

Versions follow semantic versioning, with one addition: any change that can move an offset in any book is a major version, because callers store offsets and must recompute them when they upgrade.

## 1.0.0 - 2026-12-01

First release.

### Added

- `Book.from_bytes` reads an EPUB: the container, the package document and the spine, and parses every XHTML spine document as strict XML after rewriting HTML named entities. An unreadable archive or a document that is not well-formed raises `EpubError`.
- `book.length`, `point.offset` and the `Offset` type: character offsets under the rendered-text rule. Whitespace runs collapse to one character within a run and count zero at block edges, `pre` counts raw, `<br>` counts one, images and other embedded elements count zero, `head`, `script`, `style` and elements with a `hidden` attribute count zero, and Unicode default ignorable code points, such as the soft hyphen, count zero.
- `Point` and `Span`: places in a book, ordered by document position without ties.
- `crossbill_location.xpoint`: `XPointer` and `XPointerRange`, parsed from KOReader's strings and kept as written, and `resolve` and `resolve_range`, which follow crengine's rules for text nodes and collapsed offsets. An xpointer with a bare or missing `DocFragment` names the first spine item.
- `Resolved` and `Confidence`: every resolve reports how closely it matched. An offset past the end of its text node is clamped and reported as `ADJUSTED`.
- `LocationError` and its subclasses `ParseError`, `UnresolvedError` and `EpubError`.
