import re
from html.entities import html5

from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._result import EpubError

_XML_PREDEFINED = frozenset({"amp", "lt", "gt", "quot", "apos"})

_NUMERIC_REFERENCES = {
    name.removesuffix(";").encode("ascii"): "".join(f"&#x{ord(c):X};" for c in text).encode("ascii")
    for name, text in html5.items()
    if name.endswith(";") and name.removesuffix(";") not in _XML_PREDEFINED
}

# The pattern is ASCII, so it finds entities only in ASCII-compatible encodings such as
# UTF-8. In UTF-16 nothing matches, and a named entity there stays undefined.
_CDATA_COMMENT_OR_ENTITY = re.compile(
    rb"<!\[CDATA\[.*?\]\]>|<!--.*?-->|&(?P<name>[A-Za-z][A-Za-z0-9]*);", re.DOTALL
)


def parse_document(data: bytes) -> _Element:
    """The root element of one spine document.

    HTML named entities are rewritten to numeric character references before a strict
    XML parse. Raises EpubError when the document is still not well-formed.
    """
    parser = etree.XMLParser(
        # lxml-stubs types this as bool, while lxml also accepts "internal".
        resolve_entities="internal",  # pyright: ignore[reportArgumentType]
        load_dtd=False,
        no_network=True,
        huge_tree=False,
    )
    try:
        return etree.fromstring(_rewrite_named_entities(data), parser)
    except etree.XMLSyntaxError as error:
        raise EpubError(f"Spine document is not well-formed XML: {error}") from error


def _rewrite_named_entities(data: bytes) -> bytes:
    """Replace HTML named entities with numeric character references.

    CDATA sections and comments are left as written.
    """
    return _CDATA_COMMENT_OR_ENTITY.sub(_numeric_reference, data)


def _numeric_reference(match: re.Match[bytes]) -> bytes:
    name = match["name"]
    if name is None:
        return match[0]
    return _NUMERIC_REFERENCES.get(name, match[0])
