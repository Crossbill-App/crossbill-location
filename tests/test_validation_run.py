from pathlib import Path

import pytest
from book_helpers import epub

from validation.run import main

BOOK = epub(
    "<p>Alpha beta gamma.</p><p>Delta <i>epsilon</i> zeta.</p>",
    "<p>Eta theta.</p>",
)

SIDECAR = r"""-- a synthetic sidecar
return {
    ["annotations"] = {
        [1] = {
            ["page"] = "/body/DocFragment[1]/body/p[1]/text().6",
            ["pos0"] = "/body/DocFragment[1]/body/p[1]/text().6",
            ["pos1"] = "/body/DocFragment[1]/body/p[1]/text().17",
            ["text"] = "beta gamma.",
        },
        [2] = {
            ["pos0"] = "/body/DocFragment[1]/body/p[1]/text().11",
            ["pos1"] = "/body/DocFragment[1]/body/p[2]/i/text().7",
            ["text"] = "gamma.\
Delta epsilon",
        },
        [3] = {
            ["pos0"] = "/body/DocFragment[1]/body/p[2]/text()[2].1",
            ["pos1"] = "/body/DocFragment[2]/body/p/text().3",
            ["text"] = "zeta.\
Eta",
        },
        [4] = {
            ["page"] = "/body/DocFragment[2]/body/p/text().4",
            ["text"] = "a bookmark",
        },
    },
    ["last_xpointer"] = "/body/DocFragment[2]/body/p/text().0",
}
"""


def corpus(folder: Path, sidecar: str) -> Path:
    sdr = folder / "book.sdr"
    sdr.mkdir()
    (sdr / "book.epub").write_bytes(BOOK)
    (sdr / "metadata.epub.lua").write_text(sidecar, "utf-8")
    return folder


def test_a_synthetic_corpus_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    status = main([str(corpus(tmp_path, SIDECAR))])

    output = capsys.readouterr().out
    assert status == 0, output
    assert "  xpointer round trip: 9 identical\n" in output
    assert "  highlight text: 3 matches\n" in output
    assert "  locator round trip: 2 EXACT, same offsets, 1 skipped" in output
    assert output.endswith("Passed\n")


def test_a_failure_prints_xpointers_but_no_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main([str(corpus(tmp_path, SIDECAR.replace("beta gamma.", "Unseen words")))])

    output = capsys.readouterr().out
    assert status == 1
    assert (
        "  FAILED highlight text, differs: "
        "/body/DocFragment[1]/body/p[1]/text().6 .. /body/DocFragment[1]/body/p[1]/text().17\n"
    ) in output
    assert "Unseen" not in output
    assert "Alpha" not in output
    assert "book.epub" not in output


@pytest.mark.parametrize("arguments", [[], [""]])
def test_without_a_corpus_folder_it_exits_with_2(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == 2
    assert "CORPUS=" in capsys.readouterr().err


def test_a_folder_without_sdr_folders_exits_with_2(tmp_path: Path) -> None:
    assert main([str(tmp_path)]) == 2


def test_a_book_that_is_not_a_zip_is_unreadable_and_named_by_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = corpus(tmp_path, SIDECAR)
    (folder / "book.sdr" / "book.epub").write_bytes(b"not a zip")

    status = main([str(folder)])

    output = capsys.readouterr().out
    assert status == 1
    assert "Book 1\n  book: 1 unreadable (" in output
    assert "book.epub" not in output


def test_a_sidecar_that_cannot_be_read_is_unreadable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = corpus(tmp_path, SIDECAR)
    sidecar = folder / "book.sdr" / "metadata.epub.lua"
    sidecar.chmod(0)

    try:
        status = main([str(folder)])
    finally:
        sidecar.chmod(0o644)

    output = capsys.readouterr().out
    assert status == 1
    assert "unreadable (PermissionError)" in output
    assert "metadata" not in output
