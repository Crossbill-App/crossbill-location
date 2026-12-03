from crossbill_location.xpoint import XPointer


def xpointer_text(path: str, fragment: int = 1) -> str:
    """An xpointer's text, from a path below the body of a spine document."""
    return f"/body/DocFragment[{fragment}]/body/{path}"


def xpointer(path: str, fragment: int = 1) -> XPointer:
    return XPointer.parse(xpointer_text(path, fragment))
