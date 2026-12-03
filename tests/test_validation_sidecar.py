import pytest

from validation.sidecar import Highlight, SidecarError, parse_lua, read_sidecar


@pytest.mark.parametrize(
    ("literal", "expected"),
    [
        pytest.param(r'"a\"b\\c"', 'a"b\\c', id="quote and backslash"),
        pytest.param('"first\\\nsecond"', "first\nsecond", id="backslash and newline"),
        pytest.param(r'"caf\195\169"', "café", id="decimal escapes are UTF-8 bytes"),
        pytest.param(r'"\0651"', "A1", id="decimal stops at three digits"),
        pytest.param('"café"', "café", id="UTF-8 as written"),
    ],
)
def test_strings_read_the_escapes_the_dump_writes(literal: str, expected: str) -> None:
    assert parse_lua(f"return {literal}") == expected


def test_values_read_tables_numbers_and_booleans() -> None:
    source = """-- ./book.sdr/metadata.epub.lua
    return {
        ["a"] = {
            [1] = 1,
            [2] = -2.5,
            [3] = true,
            [4] = false,
        },
        ["name"] = 3e2,
        [7] = {},
    }
    """

    assert parse_lua(source) == {
        "a": {1: 1, 2: -2.5, 3: True, 4: False},
        "name": 300.0,
        7: {},
    }


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("{}", id="no return"),
        pytest.param('return "open', id="unfinished string"),
        pytest.param('return "a\nb"', id="newline in a string"),
        pytest.param(r'return "\300"', id="decimal escape above a byte"),
        pytest.param(r'return "\255"', id="bytes that are not UTF-8"),
        pytest.param("return { [1] = 1 [2] = 2 }", id="missing separator"),
        pytest.param("return { [true] = 1, }", id="boolean as a key"),
        pytest.param("return {} {}", id="text after the value"),
        pytest.param("return x", id="a name as a value"),
    ],
)
def test_malformed_lua_raises(source: str) -> None:
    with pytest.raises(SidecarError):
        parse_lua(source)


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(r'return "\n"', id="letter escape"),
        pytest.param(r'return "\x41"', id="hex escape"),
        pytest.param("return 'single'", id="single quotes"),
        pytest.param("return nil", id="nil"),
        pytest.param("return 0x1F", id="hex number"),
        pytest.param("return { 1, }", id="entry without a key"),
        pytest.param("return { name = 1, }", id="name as a key"),
        pytest.param('return { ["a"] = 1; }', id="semicolon separator"),
        pytest.param("return { -- note\n }", id="comment after return"),
    ],
)
def test_lua_the_dump_does_not_write_raises(source: str) -> None:
    with pytest.raises(SidecarError):
        parse_lua(source)


SIDECAR = r"""return {
    ["annotations"] = {
        [1] = {
            ["chapter"] = "One",
            ["page"] = "/body/DocFragment[2]/body/p/text().0",
            ["pos0"] = "/body/DocFragment[2]/body/p/text().0",
            ["pos1"] = "/body/DocFragment[2]/body/p[2]/text().4",
            ["text"] = "first line\
second line",
        },
        [2] = {
            ["page"] = "/body/DocFragment[3]/body/p/text().5",
            ["text"] = "a bookmark",
        },
        [3] = {
            ["pos0"] = "/body/DocFragment[4]/body/p/text().1",
            ["pos1"] = "/body/DocFragment[4]/body/p/text().2",
        },
    },
    ["last_xpointer"] = "/body/DocFragment[5]/body/p/text().0",
    ["percent_finished"] = 0.5,
    ["stats"] = {
        ["pages"] = 12,
    },
}
"""


def test_a_sidecar_pairs_pos0_pos1_and_text_per_annotation() -> None:
    assert read_sidecar(SIDECAR).highlights == (
        Highlight(
            "/body/DocFragment[2]/body/p/text().0",
            "/body/DocFragment[2]/body/p[2]/text().4",
            "first line\nsecond line",
        ),
        Highlight(
            "/body/DocFragment[4]/body/p/text().1", "/body/DocFragment[4]/body/p/text().2", None
        ),
    )


def test_a_sidecar_lists_every_xpointer_string() -> None:
    assert read_sidecar(SIDECAR).xpointers == (
        "/body/DocFragment[2]/body/p/text().0",
        "/body/DocFragment[2]/body/p[2]/text().4",
        "/body/DocFragment[2]/body/p/text().0",
        "/body/DocFragment[3]/body/p/text().5",
        "/body/DocFragment[4]/body/p/text().1",
        "/body/DocFragment[4]/body/p/text().2",
        "/body/DocFragment[5]/body/p/text().0",
    )


def test_a_sidecar_without_annotations_raises() -> None:
    with pytest.raises(SidecarError):
        read_sidecar('return { ["highlight"] = {} }')
