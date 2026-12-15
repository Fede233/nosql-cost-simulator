"""Uniform distribution over a fixed-size cluster."""

from dataclasses import dataclass
from math import prod

from .models import Statistics

Shard = tuple[str, ...]
Sharding = dict[str, Shard]


@dataclass(frozen=True)
class Distribution:
    documents_per_server: float
    distinct_per_server: float
    working_servers: int
    documents_per_worker: float


def distribution(table: str, shard: Shard, stats: Statistics) -> Distribution:
    documents = stats.count(table)
    distinct = prod(stats.distinct(key) for key in shard)
    workers = min(stats.servers, distinct)
    return Distribution(
        documents / stats.servers,
        distinct / stats.servers,
        workers,
        documents / workers,
    )
