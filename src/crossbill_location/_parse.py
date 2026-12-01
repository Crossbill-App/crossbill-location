from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]


def parse_document(data: bytes) -> _Element:
    """The root element of one spine document.

    HTML named entities are rewritten to numeric character references before a strict
    XML parse. Raises EpubError when the document is still not well-formed.
    """
    raise NotImplementedError


def rewrite_named_entities(data: bytes) -> bytes:
    """Replace HTML named entities with numeric character references.

    CDATA sections and comments are left as written.
    """
    raise NotImplementedError
