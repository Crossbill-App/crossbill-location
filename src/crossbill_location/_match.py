import unicodedata

from crossbill_location._ignorable import IGNORABLES


def comparison_form(text: str) -> str:
    """The text without ignorable code points, decomposed (NFD), without any whitespace.

    Ignorable code points go first, because one between two combining marks would keep
    NFD from putting the marks in canonical order.
    """
    return "".join(unicodedata.normalize("NFD", IGNORABLES.sub("", text)).split())


def same_text(first: str, second: str) -> bool:
    """Whether two texts have the same comparison form."""
    return comparison_form(first) == comparison_form(second)
