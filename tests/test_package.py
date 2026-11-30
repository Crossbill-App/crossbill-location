from importlib.resources import files


def test_package_ships_inline_type_marker() -> None:
    assert files("crossbill_location").joinpath("py.typed").is_file()
