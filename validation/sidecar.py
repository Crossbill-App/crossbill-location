"""Read a KOReader metadata.epub.lua sidecar, a Lua table literal, without running Lua."""

import re
from dataclasses import dataclass

type LuaKey = str | int
type LuaValue = str | int | float | bool | dict[LuaKey, LuaValue]


class SidecarError(ValueError):
    """The sidecar is not a Lua table literal of the kind KOReader writes."""


@dataclass(frozen=True, slots=True)
class Highlight:
    """One annotation with a range: its two xpointers and the text KOReader stored."""

    pos0: str
    pos1: str
    text: str | None


@dataclass(frozen=True, slots=True)
class Sidecar:
    """The highlights, and every xpointer string in a pos0, pos1, page or last_xpointer."""

    highlights: tuple[Highlight, ...]
    xpointers: tuple[str, ...]


def read_sidecar(source: str) -> Sidecar:
    """Raises SidecarError for a malformed sidecar or one without an annotations table."""
    data = parse_lua(source)
    if not isinstance(data, dict) or not isinstance(annotations := data.get("annotations"), dict):
        raise SidecarError("The sidecar has no annotations table")
    entries = [
        entry
        for _, entry in sorted(
            (key, value) for key, value in annotations.items() if isinstance(key, int)
        )
        if isinstance(entry, dict)
    ]
    highlights = tuple(
        Highlight(pos0, pos1, text if isinstance(text, str) else None)
        for entry in entries
        if isinstance(pos0 := entry.get("pos0"), str)
        and isinstance(pos1 := entry.get("pos1"), str)
        and ((text := entry.get("text")) is None or isinstance(text, str))
    )
    places = [entry.get(key) for entry in entries for key in ("pos0", "pos1", "page")]
    places.append(data.get("last_xpointer"))
    xpointers = tuple(
        place for place in places if isinstance(place, str) and place.startswith("/body")
    )
    return Sidecar(highlights, xpointers)


def parse_lua(source: str) -> LuaValue:
    """The value of the Lua chunk that KOReader's sidecar dump writes.

    The chunk is `return <value>`, after `--` comment lines. A value is a table of
    `["key"] = value` and `[n] = value` entries, each followed by a comma, a double-quoted
    string, a decimal number, true or false. A string escapes `"` and a backslash with a
    backslash, a newline as a backslash and a newline, and a control character as a
    decimal byte; its bytes are decoded as UTF-8.
    Raises SidecarError for anything else, rather than reading Lua the dump does not write.
    """
    reader = _Reader(source)
    reader.skip_comments()
    reader.expect("return")
    value = reader.value()
    reader.expect_end()
    return value


_COMMENTS = re.compile(r"(?:\s*--[^\n]*)*")
_SPACE = re.compile(r"\s*")
_NUMBER = re.compile(r"-?\d+(?P<fraction>\.\d+)?(?P<exponent>[eE][+-]?\d+)?")
_WORDS: dict[str, LuaValue] = {"true": True, "false": False}
_ESCAPE = re.compile(r'\\(?:(?P<decimal>\d{1,3})|(?P<newline>\n)|(?P<plain>["\\]))')
_BYTE_MAX = 255


class _Reader:
    def __init__(self, source: str) -> None:
        self._source = source
        self._at = 0

    def skip_comments(self) -> None:
        comments = _COMMENTS.match(self._source, self._at)
        if comments is not None:
            self._at = comments.end()

    def value(self) -> LuaValue:
        self._skip()
        if self._source.startswith("{", self._at):
            return self._table()
        if self._source.startswith('"', self._at):
            return self._string()
        for word, value in _WORDS.items():
            if self._source.startswith(word, self._at):
                self._at += len(word)
                return value
        return self._number()

    def expect(self, token: str) -> None:
        if not self.next_is(token):
            raise self._error(f"expected {token!r}")
        self._at += len(token)

    def expect_end(self) -> None:
        self._skip()
        if self._at != len(self._source):
            raise self._error("expected the end of the chunk")

    def next_is(self, token: str) -> bool:
        self._skip()
        return self._source.startswith(token, self._at)

    def _table(self) -> dict[LuaKey, LuaValue]:
        self.expect("{")
        table: dict[LuaKey, LuaValue] = {}
        while not self.next_is("}"):
            self.expect("[")
            key = self.value()
            if not isinstance(key, str | int) or isinstance(key, bool):
                raise self._error("a table key must be a string or an integer")
            self.expect("]")
            self.expect("=")
            table[key] = self.value()
            self.expect(",")
        self.expect("}")
        return table

    def _string(self) -> str:
        self._at += 1
        out = bytearray()
        while self._at < len(self._source):
            char = self._source[self._at]
            if char == '"':
                self._at += 1
                try:
                    return out.decode("utf-8")
                except UnicodeDecodeError as error:
                    raise self._error("a string is not UTF-8") from error
            if char == "\n":
                break
            if char == "\\":
                out += self._escape()
            else:
                out += char.encode("utf-8", "surrogateescape")
                self._at += 1
        raise self._error("unfinished string")

    def _escape(self) -> bytes:
        escape = _ESCAPE.match(self._source, self._at)
        if escape is None:
            raise self._error("an escape the sidecar dump does not write")
        self._at = escape.end()
        if escape["decimal"] is not None:
            if int(escape["decimal"]) > _BYTE_MAX:
                raise self._error("decimal escape above 255")
            return bytes([int(escape["decimal"])])
        if escape["newline"] is not None:
            return b"\n"
        return escape["plain"].encode("ascii")

    def _number(self) -> int | float:
        number = _NUMBER.match(self._source, self._at)
        if number is None:
            raise self._error("expected a value")
        self._at = number.end()
        if number["fraction"] is None and number["exponent"] is None:
            return int(number[0])
        return float(number[0])

    def _skip(self) -> None:
        space = _SPACE.match(self._source, self._at)
        if space is not None:
            self._at = space.end()

    def _error(self, problem: str) -> SidecarError:
        return SidecarError(f"Sidecar character {self._at}: {problem}")
