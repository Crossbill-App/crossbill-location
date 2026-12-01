import pytest

from crossbill_location._parse import parse_document
from crossbill_location._result import EpubError


def text_of(data: bytes) -> str:
    text = parse_document(data).xpath("string()")
    assert isinstance(text, str)
    return text


def test_html_named_entity_is_decoded() -> None:
    assert text_of(b"<p>a&nbsp;b</p>") == "a\u00a0b"


def test_html_named_entity_is_decoded_in_an_attribute_value() -> None:
    assert parse_document(b'<a title="a&nbsp;b"/>').get("title") == "a\u00a0b"


def test_html_named_entity_may_stand_for_two_code_points() -> None:
    assert text_of(b"<p>&NotEqualTilde;</p>") == "\u2242\u0338"


def test_xml_predefined_entities_are_decoded() -> None:
    assert text_of(b"<p>&amp;&lt;&gt;&quot;&apos;</p>") == "&<>\"'"


def test_escaped_ampersand_before_an_entity_name_stays_literal() -> None:
    assert text_of(b"<p>&amp;nbsp;</p>") == "&nbsp;"


def test_entity_inside_cdata_stays_literal() -> None:
    assert text_of(b"<p><![CDATA[&nbsp;]]></p>") == "&nbsp;"


def test_entity_inside_a_comment_stays_literal() -> None:
    assert parse_document(b"<p><!-- &nbsp; --></p>")[0].text == " &nbsp; "


def test_entity_declared_in_the_document_is_expanded() -> None:
    assert text_of(b'<!DOCTYPE p [<!ENTITY foo "bar">]><p>&foo;</p>') == "bar"


def test_xhtml_doctype_parses_without_loading_its_dtd() -> None:
    data = (
        b'<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN"'
        b' "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">'
        b"<html><p>&nbsp;</p></html>"
    )

    assert text_of(data) == "\u00a0"


def test_document_without_xml_declaration_is_utf_8() -> None:
    assert text_of("<p>ä</p>".encode()) == "ä"


def test_declared_encoding_is_followed() -> None:
    assert text_of(b'<?xml version="1.0" encoding="iso-8859-1"?><p>\xe4</p>') == "ä"


def test_utf_8_byte_order_mark_is_accepted() -> None:
    assert text_of(b"\xef\xbb\xbf" + "<p>ä</p>".encode()) == "ä"


def test_utf_16_with_byte_order_mark_is_accepted() -> None:
    assert text_of("<p>ä</p>".encode("utf-16")) == "ä"


def test_names_keep_their_namespace_and_case() -> None:
    root = parse_document(b'<svg xmlns="http://www.w3.org/2000/svg"><linearGradient/></svg>')

    assert root[0].tag == "{http://www.w3.org/2000/svg}linearGradient"


def test_whitespace_only_text_and_tails_are_kept() -> None:
    root = parse_document(b"<div>\n  <p>a</p>\n</div>")

    assert root.text == "\n  "
    assert root[0].tail == "\n"


def test_newline_directly_after_pre_start_tag_is_kept() -> None:
    assert text_of(b"<pre>\nx</pre>") == "\nx"


def test_markup_is_kept_as_written_without_html_repair() -> None:
    root = parse_document(b"<p>a<div>b</div></p>")

    assert [child.tag for child in root] == ["div"]


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"<p><b></p>", id="not well-formed"),
        pytest.param(b"", id="empty"),
        pytest.param(b"<p>&foo;</p>", id="undefined entity"),
        pytest.param(b"<p>&nbsp</p>", id="entity without semicolon"),
        pytest.param(
            b'<!DOCTYPE p [<!ENTITY ext SYSTEM "file:///etc/hostname">]><p>&ext;</p>',
            id="external entity",
        ),
        pytest.param(b"<a>" * 300 + b"</a>" * 300, id="nesting deeper than 256"),
        pytest.param("<p>&nbsp;</p>".encode("utf-16"), id="named entity in utf-16"),
    ],
)
def test_unparseable_document_raises_epub_error(data: bytes) -> None:
    with pytest.raises(EpubError):
        parse_document(data)
