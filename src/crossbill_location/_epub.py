import posixpath
import zipfile
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from io import BytesIO
from urllib.parse import unquote

from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._result import EpubError

_CONTAINER_PATH = "META-INF/container.xml"
_CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
_OPF = "{http://www.idpf.org/2007/opf}"


@dataclass(frozen=True, slots=True)
class SpineItem:
    path: str
    media_type: str
    data: bytes


def read_spine(data: bytes) -> tuple[SpineItem, ...]:
    """Every spine item in spine order, non-document items included.

    Raises EpubError when the archive, its container file or its package document
    cannot be read, when a spine item names no manifest item or no archive file, or
    when a file it reads is damaged.
    """
    with _open_archive(data) as archive:
        package_path = _package_path(_read_xml(archive, _CONTAINER_PATH))
        package = _read_xml(archive, package_path)
        folder = posixpath.dirname(package_path)
        manifest = _manifest(package)
        spine = tuple(
            _spine_item(archive, folder, _manifest_item(manifest, idref))
            for idref in _spine_idrefs(package)
        )
    if not spine:
        raise EpubError("The spine lists no items")
    return spine


def _open_archive(data: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as error:
        raise EpubError("Not a zip archive") from error


def _read_file(archive: zipfile.ZipFile, path: str) -> bytes:
    try:
        return archive.read(path)
    except KeyError as error:
        raise EpubError(f"No file {path!r} in the archive") from error
    except (zipfile.BadZipFile, zlib.error, EOFError) as error:
        raise EpubError(f"The archive's file {path!r} is damaged: {error}") from error


def _read_xml(archive: zipfile.ZipFile, path: str) -> _Element:
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    try:
        return etree.fromstring(_read_file(archive, path), parser)
    except etree.XMLSyntaxError as error:
        raise EpubError(f"{path!r} is not well-formed XML: {error}") from error


def _required(element: _Element, attribute: str) -> str:
    value = element.get(attribute)
    if value is None:
        raise EpubError(f"<{etree.QName(element).localname}> has no {attribute} attribute")
    return value


def _package_path(container: _Element) -> str:
    rootfile = container.find(f"{_CONTAINER}rootfiles/{_CONTAINER}rootfile")
    if rootfile is None:
        raise EpubError(f"{_CONTAINER_PATH} names no package document")
    return _required(rootfile, "full-path")


def _manifest(package: _Element) -> Mapping[str, _Element]:
    return {_required(item, "id"): item for item in package.iterfind(f"{_OPF}manifest/{_OPF}item")}


def _manifest_item(manifest: Mapping[str, _Element], idref: str) -> _Element:
    item = manifest.get(idref)
    if item is None:
        raise EpubError(f"The spine names {idref!r}, which the manifest does not hold")
    return item


def _spine_idrefs(package: _Element) -> tuple[str, ...]:
    return tuple(
        _required(itemref, "idref") for itemref in package.iterfind(f"{_OPF}spine/{_OPF}itemref")
    )


def _archive_path(folder: str, href: str) -> str:
    """The archive path of an href relative to the package document's folder."""
    path = posixpath.normpath(posixpath.join(folder, unquote(href)))
    if path == ".." or path.startswith("../"):
        raise EpubError(f"{href!r} points outside the archive")
    return path


def _spine_item(archive: zipfile.ZipFile, folder: str, item: _Element) -> SpineItem:
    path = _archive_path(folder, _required(item, "href"))
    return SpineItem(path, _required(item, "media-type"), _read_file(archive, path))
