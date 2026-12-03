"""The Locator text the Web Reader's selectionLocator.ts sends for a KOReader highlight.

The validation reads each spine document itself, as a browser's DOM holds its text, and
places a highlight's two ends in it from their xpointers, as crengine reads them.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from html.entities import html5
from urllib.parse import unquote

from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location.readium import Text
from crossbill_location.xpoint import TextPosition, XPointer

# The Web Reader's context length in selectionLocator.ts, kept apart from the library's.
CONTEXT_LENGTH = 40

# What JavaScript's \s and trim() treat as whitespace.
JS_WHITESPACE = "\t\n\v\f\r " + "".join(
    chr(code)
    for code in (
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
        0xFEFF,
    )
)
_JS_WHITESPACE_RUN = re.compile(f"[{re.escape(JS_WHITESPACE)}]+")

_CRENGINE_WHITESPACE = frozenset(" \t\n\r")
# A comment or CDATA section, whose text stays as written, or else a named entity.
_COMMENT_CDATA_OR_ENTITY = re.compile(
    rb"<!--.*?-->|<!\[CDATA\[.*?\]\]>|&(?P<entity>[A-Za-z][A-Za-z0-9]*);", re.DOTALL
)
_XML_ENTITIES = frozenset({b"amp", b"lt", b"gt", b"quot", b"apos"})


def collapse(text: str) -> str:
    """selectionLocator.ts's collapse: U+FEFF removed, each whitespace run one space."""
    return _JS_WHITESPACE_RUN.sub(" ", text.replace("\ufeff", ""))


def selection_text(dom: str, start: int, end: int) -> Text | None:
    """The text selectionLocator.ts sends for the DOM range dom[start:end], or None when
    the range selects whitespace only.

    The quote is trimmed, its trimmed whitespace joins the context on its side, and each
    context keeps its 40 characters nearest the quote.
    """
    selected = dom[start:end]
    quote = selected.strip(JS_WHITESPACE)
    if not quote:
        return None
    leading = selected[: len(selected) - len(selected.lstrip(JS_WHITESPACE))]
    trailing = selected[len(selected.rstrip(JS_WHITESPACE)) :]
    before = collapse(dom[:start] + leading).lstrip(JS_WHITESPACE)[-CONTEXT_LENGTH:]
    after = collapse(trailing + dom[end:]).rstrip(JS_WHITESPACE)[:CONTEXT_LENGTH]
    return Text(before, collapse(quote), after)


@dataclass(frozen=True, slots=True)
class DomText:
    """A body's text as a browser's Range.toString() gives it: every text node in order.

    gaps maps an element and gap to where that gap's text starts and ends in it. Gap i of
    an element is its text after its i-th child element; comments do not split a gap.
    """

    text: str
    gaps: dict[tuple[_Element, int], tuple[int, int]]

    @classmethod
    def of(cls, body: _Element) -> "DomText":
        pieces: list[str] = []
        gaps: dict[tuple[_Element, int], tuple[int, int]] = {}
        length = 0
        for element, gap, piece in _pieces(body):
            start, _ = gaps.get((element, gap), (length, length))
            pieces.append(piece)
            length += len(piece)
            gaps[element, gap] = (start, length)
        return cls("".join(pieces), gaps)

    def index(self, root: _Element, pointer: XPointer) -> int:
        """Where an xpointer lies in the text, read as crengine reads it.

        Raises LookupError when the xpointer names no place in the document.
        """
        element = root
        for step in pointer.path:
            element = _children_named(element, step.name)[step.index - 1]
        tail = pointer.tail
        if not isinstance(tail, TextPosition):
            return self.gaps[element, 0][0]
        gap_count = len(_children_named(element, None)) + 1
        nodes = [
            (start, end)
            for gap, (start, end) in enumerate(self.gaps[element, g] for g in range(gap_count))
            if end > start and (gap > 0 or not set(self.text[start:end]) <= _CRENGINE_WHITESPACE)
        ]
        start, end = nodes[tail.node - 1]
        node_text = self.text[start:end]
        in_pre = any(
            etree.QName(node).localname == "pre" for node in (element, *element.iterancestors())
        )
        positions = range(len(node_text) + 1) if in_pre else _collapsed_starts(node_text)
        return start + (positions[tail.offset] if tail.offset < len(positions) else len(node_text))


class BookDom:
    """The DOM text of an EPUB's spine documents, each read on first use."""

    def __init__(self, epub: bytes) -> None:
        self._archive = zipfile.ZipFile(io.BytesIO(epub))
        self._documents: dict[str, tuple[_Element, DomText]] = {}

    def selection(self, href: str, start: XPointer, end: XPointer) -> Text | None:
        """The text selectionLocator.ts sends for a selection from start to end in the
        document at href, or None when it selects whitespace only.

        Raises LookupError when an xpointer names no place in the document.
        """
        if href not in self._documents:
            root = parse_document(self._archive.read(unquote(href)))
            self._documents[href] = root, DomText.of(_children_named(root, "body")[0])
        root, dom = self._documents[href]
        return selection_text(dom.text, dom.index(root, start), dom.index(root, end))


def parse_document(data: bytes) -> _Element:
    """A spine document parsed as XML, with HTML named entities defined outside comments
    and CDATA sections.
    """
    parser = etree.XMLParser(resolve_entities="internal", load_dtd=False, no_network=True)
    return etree.fromstring(_COMMENT_CDATA_OR_ENTITY.sub(_numeric_reference, data), parser)


def _numeric_reference(match: re.Match[bytes]) -> bytes:
    entity = match["entity"]
    if entity is None or entity in _XML_ENTITIES:
        return match[0]
    text = html5.get(entity.decode("ascii") + ";")
    if text is None:
        return match[0]
    return "".join(f"&#{ord(char)};" for char in text).encode("ascii")


def _pieces(element: _Element) -> Iterator[tuple[_Element, int, str]]:
    """Each text node below an element in document order, with its element and gap."""
    yield element, 0, element.text or ""
    gap = 0
    for child in element:
        if isinstance(child.tag, str):
            yield from _pieces(child)
            gap += 1
        yield element, gap, child.tail or ""


def _children_named(element: _Element, name: str | None) -> list[_Element]:
    """Child elements with a local name, or all child elements for None."""
    return [
        child
        for child in element.iterchildren(etree.Element)
        if name is None or etree.QName(child).localname == name
    ]


def _collapsed_starts(text: str) -> list[int]:
    """Where each code point of crengine's collapsed text starts in the raw text, then its
    end. A whitespace run collapses to its first code point.
    """
    starts = [
        position
        for position, char in enumerate(text)
        if char not in _CRENGINE_WHITESPACE
        or position == 0
        or text[position - 1] not in _CRENGINE_WHITESPACE
    ]
    return [*starts, len(text)]
