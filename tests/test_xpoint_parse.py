import pytest

from crossbill_location._result import ParseError
from crossbill_location.xpoint import ElementOffset, Step, TextPosition, XPointer

BODY = Step("body", 1)


def test_doc_fragment_index_names_the_spine_item() -> None:
    assert XPointer.parse("/body/DocFragment[3]/body/p/text().14").doc_fragment == 3


def test_bare_doc_fragment_names_the_first_spine_item() -> None:
    assert XPointer.parse("/body/DocFragment/body/main/p[20]/text().0").doc_fragment == 1


def test_missing_doc_fragment_names_the_first_spine_item() -> None:
    assert XPointer.parse("/body/div/p[3]").doc_fragment == 1


def test_path_starts_at_body_with_or_without_doc_fragment() -> None:
    with_fragment = XPointer.parse("/body/DocFragment[3]/body/div/p[2]")
    without_fragment = XPointer.parse("/body/div/p[2]")

    expected = (BODY, Step("div", 1), Step("p", 2))
    assert with_fragment.path == expected
    assert without_fragment.path == expected


def test_step_without_index_is_the_first_of_its_name() -> None:
    assert XPointer.parse("/body/DocFragment[3]/body/p").path == (BODY, Step("p", 1))


def test_text_position_reads_node_index_and_offset() -> None:
    value = XPointer.parse("/body/DocFragment[3]/body/p[2]/text()[2].14")

    assert value.path == (BODY, Step("p", 2))
    assert value.tail == TextPosition(node=2, offset=14)


def test_text_without_index_is_the_first_text_node() -> None:
    assert XPointer.parse("/body/DocFragment[3]/body/p/text().0").tail == TextPosition(1, 0)


def test_text_position_directly_in_body() -> None:
    value = XPointer.parse("/body/DocFragment[2]/body/text().5")

    assert value.path == (BODY,)
    assert value.tail == TextPosition(1, 5)


def test_offset_after_an_element_step_is_an_element_offset() -> None:
    value = XPointer.parse("/body/DocFragment[3]/body/p[5]/img.0")

    assert value.path == (BODY, Step("p", 5), Step("img", 1))
    assert value.tail == ElementOffset(0)


def test_element_without_offset_has_no_tail() -> None:
    assert XPointer.parse("/body/DocFragment[14]/body/a").tail is None


@pytest.mark.parametrize(
    "text",
    [
        "/body/DocFragment[3]/body/p[2]/text()[2].14",
        "/body/DocFragment/body/main/p[20]/text().0",
        "/body/div/p[3]",
        "/body/DocFragment[3]/body/p[5]/img.0",
    ],
)
def test_string_form_is_the_parsed_text_as_written(text: str) -> None:
    assert str(XPointer.parse(text)) == text


def test_equal_strings_give_equal_xpointers_with_equal_hashes() -> None:
    first = XPointer.parse("/body/DocFragment[3]/body/p/text().14")
    second = XPointer.parse("/body/DocFragment[3]/body/p/text().14")

    assert first == second
    assert hash(first) == hash(second)


def test_different_spellings_of_one_place_are_different_xpointers() -> None:
    bare = XPointer.parse("/body/DocFragment/body/p/text().14")
    indexed = XPointer.parse("/body/DocFragment[1]/body/p/text().14")

    assert bare != indexed


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="empty"),
        pytest.param("p/text().1", id="relative path"),
        pytest.param("/body/DocFragment[3]", id="fragment without path"),
        pytest.param("/body/DocFragment[3]/div/p", id="path not starting at body"),
        pytest.param("/body/DocFragment[0]/body/p", id="zero fragment index"),
        pytest.param("/body/p[0]", id="zero step index"),
        pytest.param("/body/p/text()[0].1", id="zero text node index"),
        pytest.param("/body/p/text()", id="text without offset"),
        pytest.param("/body/p/text().", id="empty offset"),
        pytest.param("/body/p.-1", id="negative offset"),
        pytest.param("/body/p//text().1", id="empty step"),
        pytest.param("/body/p/text().1\n", id="trailing newline"),
        pytest.param(" /body/p", id="leading space"),
        pytest.param("/body/p[٣]", id="non-ascii digit"),
        pytest.param("/body/p[01]", id="leading zero in index"),
        pytest.param("/body/p/text().007", id="leading zero in offset"),
    ],
)
def test_malformed_xpointer_raises_parse_error(text: str) -> None:
    with pytest.raises(ParseError):
        XPointer.parse(text)
