import pytest
from book_helpers import book, document_ends, point
from corpus_pins import CORPUS_NAMES, corpus_book


def test_point_at_is_directly_before_the_character() -> None:
    parsed_book = book('<p id="p">abc</p>')

    assert parsed_book.point_at(1) == point(parsed_book, "p", 0, 1)


def test_point_at_a_chapter_start_is_the_start_of_that_chapter() -> None:
    parsed_book = book('<p id="p">ab</p>', '<p id="q">cd</p>')

    found = parsed_book.point_at(2)

    assert found == point(parsed_book, "q", 0, 0, spine_index=1)
    assert found > point(parsed_book, "p", 0, 2)


def test_point_at_is_the_last_of_the_points_that_share_the_offset() -> None:
    parsed_book = book('<p id="p">a<img id="i" src="x.png"/>&#173;  <b id="b">b</b></p>')
    image = point(parsed_book, "i", 0, 0)

    found = parsed_book.point_at(1)

    assert found.offset == image.offset == 1
    assert found > image
    assert found == point(parsed_book, "p", 1, 1)


def test_point_at_a_collapsed_space_is_before_its_first_code_point() -> None:
    parsed_book = book('<p id="p">a   b</p>')

    assert parsed_book.point_at(1) == point(parsed_book, "p", 0, 1)
    assert parsed_book.point_at(2) == point(parsed_book, "p", 0, 4)


def test_point_at_a_line_break_is_inside_the_break() -> None:
    parsed_book = book('<p id="p">a<br id="br"/>b</p>')

    found = parsed_book.point_at(1)

    assert found == point(parsed_book, "br", 0, 0)
    assert parsed_book.point_after(1) == point(parsed_book, "p", 1, 0)


def test_point_at_the_book_length_is_the_end_of_the_book() -> None:
    parsed_book = book("<p>ab</p>", "<p>cd</p>", "<p><img src='x.png'/></p>")

    assert parsed_book.point_at(parsed_book.length) == document_ends(parsed_book, 2)[1]


def test_point_after_is_the_first_point_after_the_character() -> None:
    parsed_book = book('<p id="p">ab</p><p id="q">c</p>')

    assert parsed_book.point_after(1) == point(parsed_book, "p", 0, 2)


@pytest.mark.parametrize("offset", [-1, 4])
def test_point_at_outside_the_book_raises_value_error(offset: int) -> None:
    with pytest.raises(ValueError, match="outside"):
        book("<p>abc</p>").point_at(offset)


OFFSET_STRIDE = 37


@pytest.mark.parametrize("name", CORPUS_NAMES)
def test_corpus_point_at_has_the_offset_asked_for(name: str) -> None:
    parsed_book = corpus_book(name)

    for offset in [*range(0, parsed_book.length, OFFSET_STRIDE), parsed_book.length]:
        assert parsed_book.point_at(offset).offset == offset
