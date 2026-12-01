from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SpineItem:
    path: str
    media_type: str
    data: bytes


def read_spine(data: bytes) -> tuple[SpineItem, ...]:
    """Every spine item in spine order, non-document items included.

    Raises EpubError when the archive, its container file or its package document
    cannot be read, or when a spine item names no manifest item or no archive file.
    """
    raise NotImplementedError
