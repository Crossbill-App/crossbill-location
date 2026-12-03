from dataclasses import dataclass
from enum import Enum
from functools import total_ordering


class LocationError(Exception):
    pass


class ParseError(LocationError):
    pass


class UnresolvedError(LocationError):
    pass


class EpubError(LocationError):
    pass


class UnformattableError(LocationError):
    pass


@total_ordering
class Confidence(Enum):
    EXACT = 4
    ADJUSTED = 3
    AMBIGUOUS = 2
    APPROXIMATE = 1

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Confidence):
            return NotImplemented
        return self.value < other.value


@dataclass(frozen=True, slots=True)
class Resolved[T]:
    value: T
    confidence: Confidence
