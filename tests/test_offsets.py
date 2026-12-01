from itertools import pairwise

import pytest
from tree_helpers import boundaries_in_order, element_by_id

from crossbill_location._offsets import OffsetIndex
from crossbill_location._parse import parse_document
from crossbill_location._tree import Boundary, Element, gap_texts

XHTML = "http://www.w3.org/1999/xhtml"
SVG = "http://www.w3.org/2000/svg"
MATHML = "http://www.w3.org/1998/Math/MathML"


def document(markup: str) -> Element:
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
        pytest.param("<p>a&#173;b</p>", 2, id="30 R16 soft hyphen counts zero"),
        pytest.param("<p>a &#173; b</p>", 3, id="31 R16 R6 one sequence across a soft hyphen"),
        pytest.param("<pre>a&#xFEFF;b</pre>", 2, id="32 R16 R8 ignorable inside pre"),
        pytest.param("<p>&#x200B; a</p>", 1, id="33 R16 R7 ignorable at run start"),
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


@pytest.mark.parametrize(
    "code_point",
    [0x00AD, 0x200B, 0x200D, 0x2060, 0xFEFF, 0xFE0F, 0x1D173, 0xE0001],
    ids=lambda code_point: f"U+{code_point:04X}",
)
def test_ignorable_code_point_counts_zero(code_point: int) -> None:
    assert length(f"<p>a&#{code_point};b</p>") == 2


@pytest.mark.parametrize(
    "code_point", [0x00AC, 0x200A, 0x2010], ids=lambda code_point: f"U+{code_point:04X}"
)
def test_code_point_next_to_the_ignorable_ranges_counts_one(code_point: int) -> None:
    assert length(f"<p>a&#{code_point};b</p>") == 3


def test_run_of_only_ignorable_code_points_counts_zero() -> None:
    assert length("<p>&#173;&#x200B;</p>") == 0


def gap_offsets(markup: str, element_id: str, gap: int) -> list[int]:
    """The offset of every position in one gap, from its start to its end."""
    root = document(markup)
    index = OffsetIndex.build([root])
    element = element_by_id(root, element_id)
    positions = range(len(gap_texts(element)[gap]) + 1)
    return [index.offset_of(0, Boundary(element, gap, position)) for position in positions]


@pytest.mark.parametrize(
    ("markup", "element_id", "gap", "expected"),
    [
        pytest.param('<p id="p">Hello</p>', "p", 0, [0, 1, 2, 3, 4, 5], id="plain text"),
        pytest.param(
            '<p id="p">a   b</p>', "p", 0, [0, 1, 2, 2, 2, 3], id="first space carries the one"
        ),
        pytest.param(
            '<p id="p">  a  </p>', "p", 0, [0, 0, 0, 1, 1, 1], id="edge spaces carry none"
        ),
        pytest.param(
            '<p id="p">a <b id="b"> b</b></p>', "p", 0, [0, 1, 2], id="sequence across elements"
        ),
        pytest.param(
            '<p>a <b id="b"> b</b></p>', "b", 0, [2, 2, 3], id="later gap starts after the space"
        ),
        pytest.param('<p id="p">a <b> </b></p>', "p", 0, [0, 1, 1], id="sequence at run end"),
        pytest.param('<p id="p">a<br/>b</p>', "p", 0, [0, 1], id="before br"),
        pytest.param('<p id="p">a<br/>b</p>', "p", 1, [2, 3], id="after br"),
        pytest.param('<p id="p">a <img/> b</p>', "p", 0, [0, 1, 2], id="before image"),
        pytest.param('<p id="p">a <img/> b</p>', "p", 1, [2, 3, 4], id="after image"),
        pytest.param(
            '<body id="body"><p>a</p>\n  <p>b</p></body>',
            "body",
            1,
            [1, 1, 1, 1],
            id="whitespace between blocks",
        ),
        pytest.param('<p id="p">a<!-- c -->b</p>', "p", 0, [0, 1, 2], id="comment joins a gap"),
        pytest.param('<pre id="p">  x\n</pre>', "p", 0, [0, 1, 2, 3, 4], id="pre is identity"),
        pytest.param(
            '<p id="p">a&#173;b</p>', "p", 0, [0, 1, 1, 2], id="two sides of a soft hyphen"
        ),
        pytest.param(
            '<p id="p">a &#173; b</p>',
            "p",
            0,
            [0, 1, 2, 2, 2, 3],
            id="first space carries the one across a soft hyphen",
        ),
    ],
)
def test_boundary_offset(markup: str, element_id: str, gap: int, expected: list[int]) -> None:
    assert gap_offsets(markup, element_id, gap) == expected


@pytest.mark.parametrize(
    ("markup", "element_id", "expected"),
    [
        pytest.param('<p>a<script id="s">x()</script>b</p>', "s", [1, 1, 1, 1], id="script"),
        pytest.param(
            '<head><title id="t">T</title></head><body><p>a</p></body>', "t", [0, 0], id="head"
        ),
        pytest.param(
            f'<p>a<svg xmlns="{SVG}"><text id="t">xy</text></svg>b</p>', "t", [1, 1, 1], id="svg"
        ),
        pytest.param(
            '<p>a <video><p id="v">x</p></video> b</p>', "v", [2, 2], id="block inside video"
        ),
        pytest.param('<p>a<span id="h" hidden="">xy</span>b</p>', "h", [1, 1, 1], id="hidden"),
        pytest.param('<p>a<br id="r">x</br>b</p>', "r", [1, 1], id="inside br is before its one"),
    ],
)
def test_points_inside_uncounted_content_share_the_element_offset(
    markup: str, element_id: str, expected: list[int]
) -> None:
    assert gap_offsets(markup, element_id, 0) == expected


def test_block_end_gap_between_and_next_block_start_share_an_offset() -> None:
    root = document('<div id="d"><p id="a">a</p><p id="b">b</p></div>')
    index = OffsetIndex.build([root])

    boundaries = [
        Boundary(element_by_id(root, "a"), 0, 1),
        Boundary(element_by_id(root, "d"), 1, 0),
        Boundary(element_by_id(root, "b"), 0, 0),
    ]
    assert [index.offset_of(0, boundary) for boundary in boundaries] == [1, 1, 1]


def test_second_document_starts_at_the_length_of_the_first() -> None:
    first, second = document("<p>a</p>"), document("<p>b</p>")

    assert OffsetIndex.build([first, second]).offset_of(1, Boundary(second, 0, 0)) == 1


def test_non_document_spine_item_keeps_spine_indexes_in_place() -> None:
    first, last = document("<p>ab</p>"), document("<p>c</p>")

    assert OffsetIndex.build([first, None, last]).offset_of(2, Boundary(last, 0, 0)) == 2


def test_end_of_document_is_its_length() -> None:
    root = document("<p>abc</p>")
    end = Boundary(root, len(gap_texts(root)) - 1, len(gap_texts(root)[-1]))

    assert OffsetIndex.build([root]).offset_of(0, end) == 3


def test_offsets_step_by_zero_or_one_and_reach_every_integer_up_to_the_length() -> None:
    roots = [
        document(
            "<h1>Title</h1><p>a  <b> b</b> c<br/>d <img src='x'/> e<!-- note --> f</p>"
            "<pre> x\n y</pre><div>g <p>h</p> i<script>x()</script></div>"
        ),
        document(
            f"<p hidden=''>z</p><p>&#160; j <svg xmlns='{SVG}'><text>t</text></svg> k</p>"
            "<p>l&#173;m &#xFEFF; n</p>"
        ),
    ]
    index = OffsetIndex.build(roots)

    offsets = [
        index.offset_of(spine_index, boundary)
        for spine_index, root in enumerate(roots)
        for boundary in boundaries_in_order(root)
    ]
    assert {after - before for before, after in pairwise(offsets)} <= {0, 1}
    assert offsets[0] == 0
    assert offsets[-1] == index.length
    assert set(offsets) == set(range(index.length + 1))


@pytest.mark.parametrize(
    ("gap", "position"),
    [
        pytest.param(1, 0, id="gap past the element's gaps"),
        pytest.param(-1, 0, id="negative gap"),
        pytest.param(0, 6, id="position past the gap text"),
        pytest.param(0, -1, id="negative position"),
    ],
)
def test_boundary_outside_its_element_raises_value_error(gap: int, position: int) -> None:
    root = document('<p id="p">Hello</p>')
    index = OffsetIndex.build([root])

    with pytest.raises(ValueError, match=r".+"):
        index.offset_of(0, Boundary(element_by_id(root, "p"), gap, position))


def test_element_of_another_spine_document_raises_value_error() -> None:
    first, second = document("<p>a</p>"), document("<p>b</p>")
    index = OffsetIndex.build([first, second])

    with pytest.raises(ValueError, match=r".+"):
        index.offset_of(0, Boundary(second, 0, 0))


def test_element_of_another_parse_of_the_same_bytes_raises_value_error() -> None:
    index = OffsetIndex.build([document("<p>a</p>")])

    with pytest.raises(ValueError, match=r".+"):
        index.offset_of(0, Boundary(document("<p>a</p>"), 0, 0))


@pytest.mark.parametrize("spine_index", [1, -1], ids=["past the spine", "negative"])
def test_spine_index_outside_the_spine_raises_value_error(spine_index: int) -> None:
    root = document("<p>a</p>")

    with pytest.raises(ValueError, match=r".+"):
        OffsetIndex.build([root]).offset_of(spine_index, Boundary(root, 0, 0))


def test_spine_index_of_a_non_document_item_raises_value_error() -> None:
    root = document("<p>a</p>")

    with pytest.raises(ValueError, match=r".+"):
        OffsetIndex.build([None, root]).offset_of(0, Boundary(root, 0, 0))
