from importlib.resources import files

import crossbill_location
from crossbill_location import LocationError, UnformattableError


def test_package_ships_inline_type_marker() -> None:
    assert files("crossbill_location").joinpath("py.typed").is_file()


def test_package_exports_the_formatting_error() -> None:
    assert "UnformattableError" in crossbill_location.__all__
    assert issubclass(UnformattableError, LocationError)
