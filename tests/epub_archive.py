import io
import zipfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

XHTML = "application/xhtml+xml"
PACKAGE_PATH = "OEBPS/content.opf"


@dataclass(frozen=True)
class ManifestItem:
    id: str
    href: str
    media_type: str = XHTML


def zip_archive(files: Mapping[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def container_xml(*package_paths: str) -> str:
    rootfiles = "".join(
        f'<rootfile full-path="{path}" media-type="application/oebps-package+xml"/>'
        for path in package_paths
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        f"<rootfiles>{rootfiles}</rootfiles>"
        "</container>"
    )


def package_document(
    manifest: Sequence[ManifestItem], spine: Sequence[str], nonlinear: Collection[str] = ()
) -> str:
    items = "".join(
        f'<item id="{item.id}" href="{item.href}" media-type="{item.media_type}"/>'
        for item in manifest
    )
    itemrefs = "".join(
        f'<itemref idref="{idref}" linear="no"/>'
        if idref in nonlinear
        else f'<itemref idref="{idref}"/>'
        for idref in spine
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package version="3.0" xmlns="http://www.idpf.org/2007/opf">'
        f"<manifest>{items}</manifest>"
        f"<spine>{itemrefs}</spine>"
        "</package>"
    )


def epub_archive(
    manifest: Sequence[ManifestItem],
    spine: Sequence[str],
    files: Mapping[str, str | bytes],
    *,
    package_path: str = PACKAGE_PATH,
    nonlinear: Collection[str] = (),
) -> bytes:
    """An EPUB whose files are given by their full archive paths."""
    return zip_archive(
        {
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": container_xml(package_path),
            package_path: package_document(manifest, spine, nonlinear),
            **files,
        }
    )
