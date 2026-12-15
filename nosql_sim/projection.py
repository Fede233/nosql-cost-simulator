"""Calculate request and response sizes with the same leaf sizes as TD01."""

from .constants import INTEGER_SIZE, KEY_SIZE
from .models import Size, Statistics, measure
from .planner.schema_lookup import Location

PAIR = KEY_SIZE + INTEGER_SIZE


def projection(location: Location, columns: tuple[str, ...], stats: Statistics) -> Size:
    parts = [measure(key, location.field(key), stats) for key in columns]
    return Size(sum(p.keys for p in parts), sum(p.bytes for p in parts))


def request_bytes(
    location: Location, filters: dict[str, str], output: Size, stats: Statistics
) -> float:
    return projection(location, tuple(filters), stats).bytes + output.keys * PAIR
