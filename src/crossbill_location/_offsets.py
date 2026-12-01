import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from itertools import groupby
from typing import Self

from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._tree import Boundary, element_children, gap_texts, local_name, namespace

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

_WHITESPACE = re.compile(r"[ \t\n\r]+")

# XML forbids U+0000 in a document, so it never occurs in parsed text and can stand for
# an embedded element inside the joined text of a run.
_EMBEDDED_MARK = "\0"


class _Marker(Enum):
    RUN_BOUNDARY = auto()
    LINE_BREAK = auto()
    EMBEDDED = auto()


@dataclass(frozen=True, slots=True)
class _Text:
    text: str
    raw: bool


type _Token = _Text | _Marker


class OffsetIndex:
    """The offset rule applied once to every spine document of a book."""

    def __init__(self, length: int) -> None:
        self._length = length

    @classmethod
    def build(cls, documents: Sequence[_Element | None]) -> Self:
        """Index the documents in spine order. None stands for a non-document item."""
        return cls(sum(_document_length(root) for root in documents if root is not None))

    @property
    def length(self) -> int:
        return self._length

    def offset_of(self, spine_index: int, boundary: Boundary) -> int:
        raise NotImplementedError


def _html_name(element: _Element) -> str | None:
    """The element's name when it is in the XHTML namespace or in none."""
    return local_name(element) if namespace(element) in (_XHTML, None) else None


def _is_embedded(element: _Element) -> bool:
    return _html_name(element) in _EMBEDDED or (
        namespace(element) == _SVG and local_name(element) == "svg"
    )


def _is_uncounted(element: _Element) -> bool:
    return (
        _html_name(element) in _UNCOUNTED
        or element.get("hidden") is not None
        or (namespace(element) == _MATHML and local_name(element) in _MATHML_ANNOTATIONS)
    )


def _tokens(element: _Element, raw: bool) -> Iterator[_Token]:
    """The element's contribution to the text, in document order."""
    name = _html_name(element)
    if _is_embedded(element):
        yield _Marker.EMBEDDED
    elif _is_uncounted(element):
        return
    elif name == "br":
        yield _Marker.LINE_BREAK
    else:
        inner_raw = raw or name == "pre"
        if name in _BLOCKS:
            yield _Marker.RUN_BOUNDARY
        gaps = gap_texts(element)
        for gap, child in zip(gaps, element_children(element), strict=False):
            yield _Text(gap, inner_raw)
            yield from _tokens(child, inner_raw)
        yield _Text(gaps[-1], inner_raw)
        if name in _BLOCKS:
            yield _Marker.RUN_BOUNDARY


def _document_tokens(root: _Element) -> tuple[_Token, ...]:
    return (_Marker.RUN_BOUNDARY, *_tokens(root, raw=False), _Marker.RUN_BOUNDARY)


def _ends_run(token: _Token) -> bool:
    return token in (_Marker.RUN_BOUNDARY, _Marker.LINE_BREAK)


def _runs(tokens: Sequence[_Token]) -> Iterator[tuple[_Token, ...]]:
    for ends_run, run in groupby(tokens, key=_ends_run):
        if not ends_run:
            yield tuple(run)


def _document_length(root: _Element) -> int:
    tokens = _document_tokens(root)
    line_breaks = sum(1 for token in tokens if token is _Marker.LINE_BREAK)
    return line_breaks + sum(_run_length(run) for run in _runs(tokens))


def _run_length(run: Sequence[_Token]) -> int:
    """Counted code points of one run.

    A run never mixes raw and collapsing text, because the start and end of pre are run
    boundaries.
    """
    joined = "".join(token.text if isinstance(token, _Text) else _EMBEDDED_MARK for token in run)
    if any(isinstance(token, _Text) and token.raw for token in run):
        return len(joined.replace(_EMBEDDED_MARK, ""))
    segments = joined.split(_EMBEDDED_MARK)
    last = len(segments) - 1
    return sum(
        _segment_length(segment, embedded_before=i > 0, embedded_after=i < last)
        for i, segment in enumerate(segments)
    )


def _segment_length(text: str, *, embedded_before: bool, embedded_after: bool) -> int:
    """Counted code points of run text between two embedded elements or run edges.

    A whitespace sequence counts one when a counted code point or an embedded element
    sits on both of its sides, and zero otherwise.
    """
    sequences = list(_WHITESPACE.finditer(text))
    whitespace = sum(len(sequence[0]) for sequence in sequences)
    counted_sequences = sum(
        1
        for sequence in sequences
        if (sequence.start() > 0 or embedded_before)
        and (sequence.end() < len(text) or embedded_after)
    )
    return len(text) - whitespace + counted_sequences
