import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from itertools import accumulate, batched, chain, groupby, pairwise
from typing import Self

from crossbill_location._ignorable import IGNORABLE, IGNORABLES
from crossbill_location._tree import (
    Boundary,
    Element,
    element_children,
    gap_texts,
    local_name,
    namespace,
)

_XHTML = "http://www.w3.org/1999/xhtml"
_SVG = "http://www.w3.org/2000/svg"
_MATHML = "http://www.w3.org/1998/Math/MathML"

_BLOCKS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "caption",
        "center",
        "dd",
        "details",
        "dialog",
        "dir",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hgroup",
        "hr",
        "html",
        "legend",
        "li",
        "main",
        "menu",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    ]
)
_EMBEDDED = frozenset({"img", "audio", "video", "object", "canvas", "iframe", "embed"})
_UNCOUNTED = frozenset({"head", "script", "style"})
_MATHML_ANNOTATIONS = frozenset({"annotation", "annotation-xml"})

_WHITESPACE = r"[ \t\n\r]"
_WHITESPACE_CODE_POINT = re.compile(_WHITESPACE)

_LEADING_IGNORABLES = re.compile(f"{IGNORABLE}*")
# A whitespace sequence may hold ignorable code points, which do not split it, or else
# a run of ignorable code points on its own.
_SEQUENCE_OR_IGNORABLES = re.compile(
    f"(?P<sequence>{_WHITESPACE}(?:{_WHITESPACE}|{IGNORABLE})*)|{IGNORABLE}+"
)

# XML forbids U+0000 in a document, so it never occurs in parsed text and can stand for
# an embedded element inside the joined text of a run.
_EMBEDDED_MARK = "\0"

type _Span = tuple[int, int]


class _Atom(Enum):
    """An element that adds no text of its own to the run it sits in."""

    EMBEDDED = auto()
    LINE_BREAK = auto()
    INVISIBLE = auto()


@dataclass(frozen=True, slots=True)
class _Text:
    element: Element
    gap: int
    text: str
    raw: bool


@dataclass(frozen=True, slots=True)
class _Placed:
    element: Element
    atom: _Atom


class _RunBoundary:
    pass


_RUN_BOUNDARY = _RunBoundary()

type _Token = _Text | _Placed | _RunBoundary


@dataclass(frozen=True, slots=True)
class _Gap:
    """One gap of a counted element: where it starts and which code points count zero."""

    start: int
    length: int
    dropped: tuple[_Span, ...]

    def offset(self, position: int) -> int:
        dropped = sum(min(end, position) - start for start, end in self.dropped if start < position)
        return self.start + position - dropped


@dataclass(frozen=True, slots=True)
class _DocumentIndex:
    root: Element
    gaps: dict[Element, tuple[_Gap, ...]]
    placed: dict[Element, int]
    end: int

    def offset_of(self, boundary: Boundary) -> int:
        element = boundary.element
        if element.getroottree().getroot() is not self.root:
            raise ValueError("The boundary's element is not in this spine document")
        gaps = self.gaps.get(element)
        if gaps is None:
            _check_position(boundary, tuple(len(text) for text in gap_texts(element)))
            return next(
                self.placed[node]
                for node in chain([element], element.iterancestors())
                if node in self.placed
            )
        _check_position(boundary, tuple(gap.length for gap in gaps))
        return gaps[boundary.gap].offset(boundary.offset)


class OffsetIndex:
    """The offset rule applied once to every spine document of a book."""

    def __init__(
        self, documents: Sequence[_DocumentIndex | None], text: str, breaks: Sequence[int]
    ) -> None:
        """Code point i of the text sits at offset i. Breaks are the sorted block edges."""
        self._documents = tuple(documents)
        self._text = text
        self._breaks = tuple(breaks)

    @classmethod
    def build(cls, documents: Sequence[Element | None]) -> Self:
        """Index the documents in spine order. None stands for a non-document item."""
        indexes: list[_DocumentIndex | None] = []
        text: list[str] = []
        breaks: set[int] = set()
        start = 0
        for root in documents:
            index = None if root is None else _index_document(root, start, text, breaks)
            indexes.append(index)
            start = start if index is None else index.end
        return cls(indexes, "".join(text), sorted(breaks))

    @property
    def length(self) -> int:
        return len(self._text)

    def offset_of(self, spine_index: int, boundary: Boundary) -> int:
        """Raises ValueError when the boundary is not a place in that spine document."""
        if not 0 <= spine_index < len(self._documents):
            raise ValueError(f"Spine index {spine_index} is outside the spine")
        document = self._documents[spine_index]
        if document is None:
            raise ValueError(f"Spine item {spine_index} is not a document")
        return document.offset_of(boundary)

    def text(self, start: int, end: int) -> str:
        """The rendered text between two offsets of the book.

        One newline joins the text on the two sides of one or more breaks.
        """
        inner = self._breaks[bisect_right(self._breaks, start) : bisect_left(self._breaks, end)]
        return "\n".join(self._text[first:last] for first, last in pairwise([start, *inner, end]))


def _check_position(boundary: Boundary, gap_lengths: Sequence[int]) -> None:
    if not 0 <= boundary.gap < len(gap_lengths):
        raise ValueError(f"Gap {boundary.gap} is outside the element's {len(gap_lengths)} gaps")
    if not 0 <= boundary.offset <= gap_lengths[boundary.gap]:
        raise ValueError(f"Offset {boundary.offset} is outside gap {boundary.gap}")


def _html_name(element: Element) -> str | None:
    """The element's name when it is in the XHTML namespace or in none."""
    return local_name(element) if namespace(element) in (_XHTML, None) else None


def _is_embedded(element: Element) -> bool:
    return _html_name(element) in _EMBEDDED or (
        namespace(element) == _SVG and local_name(element) == "svg"
    )


def _is_uncounted(element: Element) -> bool:
    return (
        _html_name(element) in _UNCOUNTED
        or element.get("hidden") is not None
        or (namespace(element) == _MATHML and local_name(element) in _MATHML_ANNOTATIONS)
    )


def _tokens(element: Element, raw: bool) -> Iterator[_Token]:
    """The element's contribution to the text, in document order."""
    name = _html_name(element)
    if _is_embedded(element):
        yield _Placed(element, _Atom.EMBEDDED)
    elif _is_uncounted(element):
        yield _Placed(element, _Atom.INVISIBLE)
    elif name == "br":
        yield _Placed(element, _Atom.LINE_BREAK)
    else:
        inner_raw = raw or name == "pre"
        if name in _BLOCKS:
            yield _RUN_BOUNDARY
        gaps = gap_texts(element)
        for gap, (text, child) in enumerate(zip(gaps, element_children(element), strict=False)):
            yield _Text(element, gap, text, inner_raw)
            yield from _tokens(child, inner_raw)
        yield _Text(element, len(gaps) - 1, gaps[-1], inner_raw)
        if name in _BLOCKS:
            yield _RUN_BOUNDARY


def _ends_run(token: _Token) -> bool:
    return token is _RUN_BOUNDARY or (isinstance(token, _Placed) and token.atom is _Atom.LINE_BREAK)


def _with_dropped_spans(tokens: Iterator[_Token]) -> Iterator[tuple[_Token, tuple[_Span, ...]]]:
    """Each token with the spans of its text that count zero."""
    for ends_run, group in groupby(tokens, key=_ends_run):
        run = tuple(group)
        if ends_run:
            yield from ((token, ()) for token in run)
        else:
            yield from _run_with_dropped_spans(run)


def _run_text(token: _Token) -> str:
    if isinstance(token, _Text):
        return token.text
    if isinstance(token, _Placed) and token.atom is _Atom.EMBEDDED:
        return _EMBEDDED_MARK
    return ""


def _run_with_dropped_spans(
    run: Sequence[_Token],
) -> Iterator[tuple[_Token, tuple[_Span, ...]]]:
    """A run never mixes raw and collapsing text, because pre starts and ends a run."""
    pieces = [_run_text(token) for token in run]
    joined = "".join(pieces)
    raw = any(isinstance(token, _Text) and token.raw for token in run)
    dropped = tuple(_raw_dropped_spans(joined) if raw else _dropped_spans(joined))
    starts = accumulate((len(piece) for piece in pieces), initial=0)
    for token, start, piece in zip(run, starts, pieces, strict=False):
        yield token, _clip(dropped, start, start + len(piece))


def _raw_dropped_spans(joined: str) -> Iterator[_Span]:
    """The code points of a raw run that count zero: its ignorable code points."""
    return (match.span() for match in IGNORABLES.finditer(joined))


def _dropped_spans(joined: str) -> Iterator[_Span]:
    """The code points of a collapsing run's joined text that count zero.

    Ignorable code points count zero. A whitespace sequence counts one, carried by its
    first code point, when something other than ignorable code points sits on both of its
    sides in the run: a counted code point or an embedded element's mark. Otherwise all of
    it counts zero.
    """
    leading = _LEADING_IGNORABLES.match(joined)
    counted_before = leading.end() if leading else 0
    for match in _SEQUENCE_OR_IGNORABLES.finditer(joined):
        start, end = match.span()
        counts = match["sequence"] is not None and start > counted_before and end < len(joined)
        first_dropped = start + 1 if counts else start
        if first_dropped < end:
            yield first_dropped, end


def _clip(spans: Sequence[_Span], start: int, end: int) -> tuple[_Span, ...]:
    """The parts of spans within start and end, relative to start."""
    return tuple(
        (max(span_start, start) - start, min(span_end, end) - start)
        for span_start, span_end in spans
        if span_start < end and span_end > start
    )


def _rendered(token: _Text, dropped: tuple[_Span, ...]) -> str:
    """The code points of a text that count one, a collapsed whitespace sequence as a space.

    Outside raw text, a whitespace code point that counts is the one that carries its
    whole sequence, so each of them stands for a collapsed sequence.
    """
    cuts = [0, *chain.from_iterable(dropped), len(token.text)]
    kept = "".join(token.text[start:end] for start, end in batched(cuts, 2))
    return kept if token.raw else _WHITESPACE_CODE_POINT.sub(" ", kept)


def _index_document(root: Element, start: int, text: list[str], breaks: set[int]) -> _DocumentIndex:
    """Index one document from an offset, adding its rendered text and block edges."""
    tokens = chain([_RUN_BOUNDARY], _tokens(root, raw=False), [_RUN_BOUNDARY])
    gaps: dict[Element, list[_Gap]] = {}
    placed: dict[Element, int] = {}
    offset = start
    for token, dropped in _with_dropped_spans(tokens):
        if isinstance(token, _Text):
            gaps.setdefault(token.element, []).append(_Gap(offset, len(token.text), dropped))
            text.append(_rendered(token, dropped))
            offset += len(text[-1])
        elif isinstance(token, _Placed):
            placed[token.element] = offset
            if token.atom is _Atom.LINE_BREAK:
                text.append("\n")
                offset += 1
        else:
            breaks.add(offset)
    return _DocumentIndex(
        root,
        {element: tuple(element_gaps) for element, element_gaps in gaps.items()},
        placed,
        offset,
    )
