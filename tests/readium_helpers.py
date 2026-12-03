from crossbill_location.readium import Locations, Locator, Text

FIRST_HREF = "OEBPS/c0.xhtml"


def text_locator(
    highlight: str | None = None,
    before: str | None = None,
    after: str | None = None,
    *,
    href: str = FIRST_HREF,
    locations: Locations | None = None,
) -> Locator:
    """A Locator as a reader sends it, with text and maybe a selector or a progression."""
    return Locator(
        href,
        "application/xhtml+xml",
        locations=locations or Locations(),
        text=Text(before, highlight, after),
    )
