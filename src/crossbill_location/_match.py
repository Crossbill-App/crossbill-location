import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Self

from crossbill_location._ignorable import IGNORABLES

# Printable ASCII, tab, newline and carriage return, not followed by a code point that might
# join the last one's cluster. In comparison_form each of these code points is either its
# own cluster and its own form, or whitespace that the form drops.
_ASCII_RUN = re.compile(r"[\t\n\r -~]+(?![^\x00-\x7f])")

# Below U+0300 every code point has canonical combining class 0 and decomposes, if at all,
# to a sequence that starts with one.
_FIRST_COMBINING = "\u0300"


def comparison_form(text: str) -> str:
    """The text without ignorable code points, decomposed (NFD), without any whitespace.

    Ignorable code points go first, because one between two combining marks would keep
    NFD from putting the marks in canonical order.
    """
    return "".join(unicodedata.normalize("NFD", IGNORABLES.sub("", text)).split())


def same_text(first: str, second: str) -> bool:
    """Whether two texts have the same comparison form."""
    return comparison_form(first) == comparison_form(second)


@dataclass(frozen=True, slots=True)
class Mapped:
    """A text's comparison form, with where each of its code points comes from.

    The text splits into clusters: a code point whose decomposition starts with
    canonical combining class 0, then the code points up to the next such one. NFD
    reorders code points only within a cluster, so each code point of the form comes
    from one cluster, and cluster i of the form runs from starts[i] to ends[i] in the
    text. Ignorable code points belong to no cluster.
    """

    form: str
    starts: tuple[int, ...]
    ends: tuple[int, ...]

    @classmethod
    def of(cls, text: str) -> Self:
        built = _Builder()
        position = 0
        for run in _ASCII_RUN.finditer(text):
            built.add_clusters(text, position, run.start())
            built.add_ascii(run.start(), run[0])
            position = run.end()
        built.add_clusters(text, position, len(text))
        return cls("".join(built.form), tuple(built.starts), tuple(built.ends))

    def occurrences(self, needle: str, *, edges: bool = True) -> Iterator[int]:
        """Where a non-empty needle in comparison form starts, on cluster edges at both of
        its ends unless edges is false.
        """
        index = self.form.find(needle)
        while index != -1:
            if not edges or (self._edge(index) and self._edge(index + len(needle))):
                yield index
            index = self.form.find(needle, index + 1)

    def caret(self, text: str, index: int, *, forward: bool) -> int | None:
        """The place in the text, mapped by this form, at a place of the form: directly
        after the code point before index (forward), or directly before the one at index.

        On a cluster edge that is the end or start of a cluster. Inside a cluster it is
        where the cluster's text splits into the two parts of its form, or None when no
        place does.
        """
        if self._edge(index):
            return self.ends[index - 1] if forward else self.starts[index]
        start, end = self.starts[index], self.ends[index]
        first, last = bisect_left(self.starts, start), bisect_right(self.starts, start)
        if forward:
            head = self.form[first:index]
            return next(
                (cut for cut in range(start + 1, end) if comparison_form(text[start:cut]) == head),
                None,
            )
        tail = self.form[index:last]
        return next(
            (cut for cut in range(end - 1, start, -1) if comparison_form(text[cut:end]) == tail),
            None,
        )

    def _edge(self, index: int) -> bool:
        return index in (0, len(self.form)) or self.starts[index] != self.starts[index - 1]


@dataclass(slots=True)
class _Builder:
    form: list[str] = field(default_factory=list[str])
    starts: list[int] = field(default_factory=list[int])
    ends: list[int] = field(default_factory=list[int])

    def add_clusters(self, text: str, first: int, last: int) -> None:
        for start, end, cluster in _clusters(text, first, last):
            piece = comparison_form(cluster)
            self.form.append(piece)
            self.starts.extend([start] * len(piece))
            self.ends.extend([end] * len(piece))

    def add_ascii(self, start: int, run: str) -> None:
        """Add a run of ASCII text, where each code point other than whitespace is a
        cluster and its own comparison form.
        """
        kept = [index for index, character in enumerate(run, start) if character > " "]
        self.form.append("".join(run.split()))
        self.starts.extend(kept)
        self.ends.extend(index + 1 for index in kept)


@dataclass(frozen=True, slots=True)
class Found:
    """Where a quote is in a text, and whether it is the only candidate."""

    start: int
    end: int
    only: bool


def find(text: str, quote: str, before: str, after: str) -> Found | None:
    """The quote in the text, compared in comparison form, or None when it is absent.

    The quote starts and ends on cluster edges. Of several occurrences, the one with
    before ending directly before it and after starting directly after it is chosen.
    A context may start or end anywhere, also inside a cluster, and a context cut short
    by the text's start or end fits when its shorter side matches; an empty context fits
    everywhere. When not exactly one occurrence fits, the first fitting one, or else the
    first one, is chosen and the result is not the only candidate. Raises ValueError for
    a quote without comparison form.
    """
    needle = _needle(quote)
    mapped = Mapped.of(text)
    chosen = _choose(mapped.form, list(mapped.occurrences(needle)), needle, before, after)
    if chosen is None:
        return None
    index, only = chosen
    return Found(mapped.starts[index], mapped.ends[index + len(needle) - 1], only)


def find_caret(text: str, anchor: str, following: str, *, forward: bool) -> Found | None:
    """The caret directly after the anchor's last visible code point (forward), or
    directly before its first, as an empty Found, or None when the anchor is absent.

    The anchor is a context cut from a longer text, so its far side may lie anywhere,
    also inside a cluster. Its caret side lies on a cluster edge, or inside a cluster
    where the cluster's text splits into the two parts of its form. Following is the text
    after the anchor, which picks among occurrences as find's after does. Raises
    ValueError for an anchor without comparison form.
    """
    needle = _needle(anchor)
    mapped = Mapped.of(text)
    carets: dict[int, int] = {}
    for index in mapped.occurrences(needle, edges=False):
        caret = mapped.caret(text, index + len(needle) if forward else index, forward=forward)
        if caret is not None:
            carets[index] = caret
    chosen = _choose(mapped.form, list(carets), needle, "", following)
    if chosen is None:
        return None
    index, only = chosen
    return Found(carets[index], carets[index], only)


def _needle(quote: str) -> str:
    needle = comparison_form(quote)
    if not needle:
        raise ValueError("A quote without visible characters cannot be searched for")
    return needle


def _choose(
    form: str, found: list[int], needle: str, before: str, after: str
) -> tuple[int, bool] | None:
    """The chosen occurrence and whether it is the only candidate, or None for none."""
    if not found:
        return None
    lead, trail = comparison_form(before), comparison_form(after)
    fitting = [
        index
        for index in found
        if _lead_fits(form, index, lead) and _trail_fits(form, index + len(needle), trail)
    ]
    return (fitting or found)[0], len(found) == 1 or len(fitting) == 1


def edge_whitespace(text: str, *, end: bool) -> int:
    """How many whitespace code points the text ends (end) or starts with, ignorable code
    points left out.
    """
    visible = IGNORABLES.sub("", text)
    return len(visible) - len(visible.rstrip() if end else visible.lstrip())


def _lead_fits(form: str, index: int, lead: str) -> bool:
    """Whether lead ends at index, or the form's start cuts it short there."""
    return form.endswith(lead, 0, index) or (0 < index < len(lead) and lead.endswith(form[:index]))


def _trail_fits(form: str, index: int, trail: str) -> bool:
    """Whether trail starts at index, or the form's end cuts it short there."""
    rest = len(form) - index
    return form.startswith(trail, index) or (
        0 < rest < len(trail) and trail.startswith(form[index:])
    )


def _clusters(text: str, first: int, last: int) -> Iterator[tuple[int, int, str]]:
    """Each cluster's start and end in the text and its code points, ignorables left out,
    from one cluster start up to another.
    """
    start: int | None = None
    end = 0
    pieces: list[str] = []
    for position, character in enumerate(text[first:last], first):
        if IGNORABLES.match(character):
            continue
        if start is not None and _starts_cluster(character):
            yield start, end, "".join(pieces)
            start, pieces = None, []
        if start is None:
            start = position
        pieces.append(character)
        end = position + 1
    if start is not None:
        yield start, end, "".join(pieces)


def _starts_cluster(character: str) -> bool:
    if character < _FIRST_COMBINING:
        return True
    return unicodedata.combining(unicodedata.normalize("NFD", character)[0]) == 0
