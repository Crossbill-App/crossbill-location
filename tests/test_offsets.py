import pytest
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from crossbill_location._offsets import OffsetIndex
from crossbill_location._parse import parse_document

XHTML = "http://www.w3.org/1999/xhtml"
SVG = "http://www.w3.org/2000/svg"
MATHML = "http://www.w3.org/1998/Math/MathML"


def document(markup: str) -> _Element:
    """An XHTML document around markup that is wrapped in body unless it has its own."""
    content = markup if markup.startswith(("<head", "<body")) else f"<body>{markup}</body>"
    return parse_document(f'<html xmlns="{XHTML}">{content}</html>'.encode())


def length(*markups: str) -> int:
    return OffsetIndex.build([document(markup) for markup in markups]).length


@pytest.mark.parametrize(
    ("markup", "count"),
    [
        pytest.param("<p>Hello</p>", 5, id="1 R1 code points"),
        pytest.param("<p>  Hello   world </p>", 11, id="2 R6 R7 collapse and edges"),
        pytest.param(
            "<p><span>package</span> <span>main</span></p>", 12, id="3 R6 space between inlines"
        ),
        pytest.param("<p>a <b> b</b></p>", 3, id="4 R6 across text nodes"),
        pytest.param("<p>a <i> </i> b</p>", 3, id="5 R6 across three text nodes"),
        pytest.param("<body><p>a</p>\n  <p>b</p></body>", 2, id="6 R5 R7 between blocks"),
        pytest.param("<div>a <p>b</p> c</div>", 3, id="7 R5 R7 block inside text"),
        pytest.param("<p> </p>", 0, id="8 R7 whitespace-only run"),
        pytest.param("<p>a<br/>b</p>", 3, id="9 R9 br counts one"),
        pytest.param("<p>a <br/> b</p>", 3, id="10 R9 R7 br ends a run"),
        pytest.param("<p>a <br/></p>", 2, id="11 R9 R7 br at block end"),
        pytest.param("<pre>a<br/>b</pre>", 3, id="12 R9 R8 br inside pre"),
        pytest.param('<p>a<img src="x.png" alt="alt"/>b</p>', 2, id="13 R4 image counts zero"),
        pytest.param('<p>a <img src="x.png"/> b</p>', 4, id="14 R10 whitespace beside an image"),
        pytest.param('<p> <img src="x.png"/> a</p>', 2, id="15 R10 R7 image at run start"),
        pytest.param("<pre>  x\n  y </pre>", 8, id="16 R8 pre counts raw"),
        pytest.param("<pre><code>a\n</code></pre>", 2, id="17 R8 inline inside pre"),
        pytest.param("<div>a <pre> x</pre> b</div>", 4, id="18 R8 R7 pre inside text"),
        pytest.param("<p>a <!-- note --> b</p>", 3, id="19 R11 comment is invisible"),
        pytest.param("<p>a <script>x()</script> b</p>", 3, id="20 R3 R11 script is invisible"),
        pytest.param("<p>a<script>x()</script>b</p>", 2, id="21 R3 script counts zero"),
        pytest.param(
            "<p>a <video><p>x</p></video> b</p>", 4, id="22 R4 R10 R15 block inside embedded"
        ),
        pytest.param('<p>a<span hidden="hidden">x</span>b</p>', 2, id="23 R13 hidden"),
        pytest.param('<p>a<span aria-hidden="true">x</span>b</p>', 3, id="24 R12 aria-hidden"),
        pytest.param(
            f'<p>x <math xmlns="{MATHML}"><semantics><mi>y</mi>'
            "<annotation>z</annotation></semantics></math></p>",
            3,
            id="25 R14 MathML annotation",
        ),
        pytest.param("<p>a&amp;b&#160;c</p>", 5, id="26 R1 references"),
        pytest.param("<p>&#160; a</p>", 3, id="27 R6 no-break space is not whitespace"),
        pytest.param("<p>\U0001f600</p>", 1, id="28 R1 emoji is one code point"),
    ],
)
def test_worked_example_counts(markup: str, count: int) -> None:
    assert length(markup) == count


def test_worked_example_29_documents_join_in_spine_order() -> None:
    assert length("<p>a</p>", "<p>b</p>") == 2


def test_non_document_spine_item_counts_zero() -> None:
    assert OffsetIndex.build([document("<p>a</p>"), None, document("<p>b</p>")]).length == 2


def test_document_without_namespace_still_has_blocks() -> None:
    root = parse_document(b"<html><body><p>a</p> <p>b</p></body></html>")

    assert OffsetIndex.build([root]).length == 2


@pytest.mark.parametrize(
    "element",
    [
        "<img>x</img>",
        "<audio>x</audio>",
        "<video>x</video>",
        "<object>x</object>",
        "<canvas>x</canvas>",
        "<iframe>x</iframe>",
        "<embed>x</embed>",
        f'<svg xmlns="{SVG}"><title>x</title><text>x</text></svg>',
    ],
)
def test_embedded_element_and_its_content_count_zero(element: str) -> None:
    assert length(f"<p>a{element}b</p>") == 2


@pytest.mark.parametrize(
    ("markup", "count"),
    [
        pytest.param(
            "<head><title>T</title></head><body><p>a</p></body>", 1, id="R3 head counts zero"
        ),
        pytest.param("<p>a<style>p {}</style>b</p>", 2, id="R3 style in body counts zero"),
        pytest.param("<p>a<svg>x</svg>b</p>", 3, id="R4 svg outside the SVG namespace is text"),
        pytest.param("<p>a<br>x</br>b</p>", 3, id="R9 content of br counts zero"),
        pytest.param("<p>a <img/> <img/> b</p>", 5, id="R10 whitespace between two images"),
        pytest.param("<p>a <?pi x?> b</p>", 3, id="R11 processing instruction is invisible"),
        pytest.param(
            f'<p>x <math xmlns="{MATHML}"><semantics><mi>y</mi>'
            "<annotation-xml>z</annotation-xml></semantics></math></p>",
            3,
            id="R14 MathML annotation-xml",
        ),
        pytest.param("<p>a<script><br/></script>b</p>", 2, id="R15 br inside uncounted element"),
        pytest.param("<pre>a <p> b </p></pre>", 5, id="R8 block inside pre stays raw"),
        pytest.param("<pre>\nx</pre>", 2, id="R8 newline after pre start tag counts"),
        pytest.param("<p>a\t\n \r b</p>", 3, id="whitespace is space tab line feed return"),
        pytest.param("<p>a\u2003\u2003b</p>", 4, id="other unicode spaces never collapse"),
        pytest.param("<div>a <hr/> b</div>", 2, id="hr ends a run"),
        pytest.param("<p>a <wbr/> b</p>", 3, id="wbr is invisible"),
        pytest.param("<p>\u6f22<rp>(</rp><rt>kan</rt><rp>)</rp></p>", 6, id="ruby text counts"),
        pytest.param("<p><![CDATA[a   b]]></p>", 3, id="CDATA content is text"),
        pytest.param("<div>a <P> b</P></div>", 3, id="names are case-sensitive"),
        pytest.param(
            '<div>a <x:p xmlns:x="urn:x"> b</x:p></div>', 3, id="other namespace is not a block"
        ),
        pytest.param("<p><b> a </b></p>", 1, id="whitespace at inline edge in a block"),
    ],
)
def test_clause_counts(markup: str, count: int) -> None:
    assert length(markup) == count
