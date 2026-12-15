"""Query shapes accepted by the course planner."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Selection:
    table: str
    columns: tuple[str, ...]
    filters: dict[str, str]


@dataclass(frozen=True)
class Join:
    outer: Selection
    inner: Selection
    key: str


@dataclass(frozen=True)
class Aggregate:
    source: Selection
    group: str
    measure: str


@dataclass(frozen=True)
class TopProducts:
    aggregate: Aggregate
    columns: tuple[str, ...]
    limit: int


Query = Selection | Join | Aggregate | TopProducts
