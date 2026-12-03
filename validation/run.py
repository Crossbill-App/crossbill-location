"""Run every check on a corpus folder of KOReader *.sdr folders and print the counts.

It prints counts, outcome names and xpointers only: never book text, titles or file
names. A book is named by its 1-based index among the *.sdr folders in sorted order.
"""

import sys
import zipfile
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from crossbill_location import Book, LocationError
from validation.browser import BookDom
from validation.checks import (
    CHECKS,
    XPOINTER,
    Outcome,
    failure,
    highlight_outcomes,
    xpointer_round_trip,
)
from validation.sidecar import read_sidecar

BOOK = "book"
USAGE = "Name a corpus folder of KOReader *.sdr folders: make validate-corpus CORPUS=<folder>"


@dataclass(frozen=True, slots=True)
class Result:
    """One check's outcome for one item, and the xpointers that name the item."""

    check: str
    outcome: Outcome
    where: str


def main(arguments: Sequence[str]) -> int:
    """0 when no check fails, 1 when one does, and 2 without a corpus folder of *.sdr."""
    if len(arguments) != 1 or not arguments[0]:
        print(USAGE, file=sys.stderr)
        return 2
    folders = sorted(Path(arguments[0]).glob("*.sdr"))
    if not folders:
        print(f"No *.sdr folder in the corpus folder. {USAGE}", file=sys.stderr)
        return 2
    total: Counter[tuple[str, Outcome]] = Counter()
    for number, folder in enumerate(folders, start=1):
        results = validate_book(folder)
        print(f"Book {number}")
        report(results)
        total.update((result.check, result.outcome) for result in results)
    print(f"Total, {len(folders)} books")
    print_counts(total)
    failures = sum(count for (_, outcome), count in total.items() if outcome.failed)
    print(f"{failures} failed" if failures else "Passed")
    return 1 if failures else 0


def validate_book(folder: Path) -> list[Result]:
    """Every check's result for one *.sdr folder."""
    epubs = list(folder.glob("*.epub"))
    sidecar_path = folder / "metadata.epub.lua"
    if len(epubs) != 1 or not sidecar_path.is_file():
        return [Result(BOOK, failure("needs one .epub and a metadata.epub.lua"), "")]
    try:
        data = epubs[0].read_bytes()
        book = Book.from_bytes(data)
        sidecar = read_sidecar(sidecar_path.read_text("utf-8", errors="surrogateescape"))
        dom = BookDom(data)
    except (LocationError, ValueError, OSError, zipfile.BadZipFile) as error:
        return [Result(BOOK, failure(f"unreadable ({type(error).__name__})"), "")]
    results = [
        Result(XPOINTER, xpointer_round_trip(book, text), text) for text in sidecar.xpointers
    ]
    for highlight in sidecar.highlights:
        where = f"{highlight.pos0} .. {highlight.pos1}"
        results.extend(
            Result(check, outcome, where)
            for check, outcome in highlight_outcomes(book, dom, highlight)
        )
    return results


def report(results: Sequence[Result]) -> None:
    print_counts(Counter((result.check, result.outcome) for result in results))
    for result in results:
        if result.outcome.listed:
            mark = "FAILED" if result.outcome.failed else "NOTE"
            print(f"  {mark} {result.check}, {result.outcome.name}: {result.where}")


def print_counts(counts: Counter[tuple[str, Outcome]]) -> None:
    for check in (BOOK, *CHECKS):
        outcomes = [(outcome, count) for (name, outcome), count in counts.items() if name == check]
        if outcomes:
            listed = ", ".join(
                f"{count} {outcome.name}"
                for outcome, count in sorted(outcomes, key=lambda item: -item[1])
            )
            print(f"  {check}: {listed}")
