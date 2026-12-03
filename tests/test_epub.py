import io
import struct
import zipfile
import zlib

import pytest
from epub_archive import (
    PACKAGE_PATH,
    XHTML,
    ManifestItem,
    container_xml,
    epub_archive,
    package_document,
    zip_archive,
)

from crossbill_location._epub import SpineItem, read_spine
from crossbill_location._result import EpubError


def single_item_paths(href: str, archive_path: str, package_path: str = PACKAGE_PATH) -> list[str]:
    data = epub_archive(
        [ManifestItem("a", href)], ["a"], {archive_path: b"A"}, package_path=package_path
    )
    return [item.path for item in read_spine(data)]


def test_spine_items_come_in_spine_order_with_media_type_and_bytes() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("b", "b.xhtml")],
        ["b", "a"],
        {"OEBPS/a.xhtml": b"A", "OEBPS/b.xhtml": b"B"},
    )

    assert read_spine(data) == (
        SpineItem("OEBPS/b.xhtml", XHTML, b"B"),
        SpineItem("OEBPS/a.xhtml", XHTML, b"A"),
    )


def test_href_is_relative_to_the_package_document_folder() -> None:
    assert single_item_paths("text/a.xhtml", "OEBPS/text/a.xhtml") == ["OEBPS/text/a.xhtml"]


def test_package_document_at_archive_root() -> None:
    assert single_item_paths("a.xhtml", "a.xhtml", package_path="content.opf") == ["a.xhtml"]


def test_href_may_climb_out_of_the_package_document_folder() -> None:
    assert single_item_paths("../Text/a.xhtml", "Text/a.xhtml") == ["Text/a.xhtml"]


def test_percent_encoded_href_names_the_decoded_archive_path() -> None:
    assert single_item_paths("chapter%201.xhtml", "OEBPS/chapter 1.xhtml") == [
        "OEBPS/chapter 1.xhtml"
    ]


def test_non_document_spine_item_keeps_its_place() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("cover", "cover.svg", "image/svg+xml")],
        ["cover", "a"],
        {"OEBPS/a.xhtml": b"A", "OEBPS/cover.svg": b"<svg/>"},
    )

    assert [item.media_type for item in read_spine(data)] == ["image/svg+xml", XHTML]


def test_non_linear_spine_items_are_included() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("notes", "notes.xhtml")],
        ["a", "notes"],
        {"OEBPS/a.xhtml": b"A", "OEBPS/notes.xhtml": b"N"},
        nonlinear={"notes"},
    )

    assert [item.data for item in read_spine(data)] == [b"A", b"N"]


def test_manifest_items_outside_the_spine_are_left_out() -> None:
    data = epub_archive(
        [ManifestItem("a", "a.xhtml"), ManifestItem("css", "style.css", "text/css")],
        ["a"],
        {"OEBPS/a.xhtml": b"A", "OEBPS/style.css": b"p {}"},
    )

    assert [item.path for item in read_spine(data)] == ["OEBPS/a.xhtml"]


def test_first_rootfile_names_the_package_document() -> None:
    package = package_document([ManifestItem("a", "a.xhtml")], ["a"])
    data = zip_archive(
        {
            "META-INF/container.xml": container_xml("first.opf", "second.opf"),
            "first.opf": package,
            "second.opf": package.replace('href="a.xhtml"', 'href="b.xhtml"'),
            "a.xhtml": b"A",
            "b.xhtml": b"B",
        }
    )

    assert [item.path for item in read_spine(data)] == ["a.xhtml"]


def with_container(files: dict[str, str | bytes]) -> bytes:
    return zip_archive({"META-INF/container.xml": container_xml(PACKAGE_PATH), **files})


def with_package(manifest: list[ManifestItem], spine: list[str]) -> bytes:
    return with_container({PACKAGE_PATH: package_document(manifest, spine)})


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"not a zip archive", id="not a zip archive"),
        pytest.param(zip_archive({"OEBPS/a.xhtml": b"A"}), id="no container file"),
        pytest.param(
            zip_archive({"META-INF/container.xml": "<container"}), id="malformed container file"
        ),
        pytest.param(
            zip_archive({"META-INF/container.xml": container_xml()}),
            id="container without rootfile",
        ),
        pytest.param(with_container({}), id="missing package document"),
        pytest.param(with_container({PACKAGE_PATH: "<package"}), id="malformed package document"),
        pytest.param(with_package([], []), id="empty spine"),
        pytest.param(with_package([], ["a"]), id="spine idref without manifest item"),
        pytest.param(
            with_package([ManifestItem("a", "a.xhtml")], ["a"]), id="manifest href without file"
        ),
        pytest.param(
            with_package([ManifestItem("a", "../../a.xhtml")], ["a"]),
            id="href outside the archive",
        ),
    ],
)
def test_unreadable_epub_raises_epub_error(data: bytes) -> None:
    with pytest.raises(EpubError):
        read_spine(data)


def with_damaged_member(member: str, compression: int) -> bytes:
    """An EPUB whose index is intact and whose one member holds flipped bytes, so the
    archive opens and the member fails when it is read."""
    files = {
        "META-INF/container.xml": container_xml(PACKAGE_PATH),
        PACKAGE_PATH: package_document([ManifestItem("a", "a.xhtml")], ["a"]),
        "OEBPS/a.xhtml": "<html><body><p>" + "text " * 200 + "</p></body></html>",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    data = bytearray(buffer.getvalue())
    entry = zipfile.ZipFile(io.BytesIO(data)).getinfo(member)
    name_length, extra_length = struct.unpack_from("<HH", data, entry.header_offset + 26)
    start = entry.header_offset + 30 + name_length + extra_length
    for index in range(start, start + entry.compress_size):
        data[index] ^= 0xFF
    return bytes(data)


@pytest.mark.parametrize(
    ("member", "compression", "raised_by_zipfile"),
    [
        pytest.param("OEBPS/a.xhtml", zipfile.ZIP_STORED, zipfile.BadZipFile, id="spine item"),
        pytest.param("OEBPS/a.xhtml", zipfile.ZIP_DEFLATED, zlib.error, id="deflated spine item"),
        pytest.param(PACKAGE_PATH, zipfile.ZIP_DEFLATED, zlib.error, id="package document"),
    ],
)
def test_damaged_archive_member_raises_epub_error(
    member: str, compression: int, raised_by_zipfile: type[Exception]
) -> None:
    data = with_damaged_member(member, compression)
    with pytest.raises(raised_by_zipfile):
        zipfile.ZipFile(io.BytesIO(data)).read(member)

    with pytest.raises(EpubError):
        read_spine(data)
