"""Physical alternatives for the Product-Stock joins in TD02."""

from dataclasses import replace

from ..costs import Plan
from ..models import Database, Size, Statistics
from ..planner.logical import Join, Selection
from ..planner.schema_lookup import locate
from ..projection import projection
from ..selectivity import matches
from ..sharding import Sharding
from .filter import read_stage, select


def nested_loop(outer: Plan, lookup: Plan, iterations: float, row_bytes: float) -> Plan:
    """Perform the outer query once and repeat each inner operation per key."""
    inner = tuple(replace(s, iterations=s.iterations * iterations) for s in lookup.stages)
    notes = [part for part in (outer.note, "nested loop", lookup.note) if part]
    return Plan(iterations * lookup.rows, row_bytes, outer.stages + inner, ", ".join(notes))


def join(
    query: Join, db: Database, sharding: Sharding, stats: Statistics, *, indexed: bool = True
) -> Plan:
    outer, inner = query.outer, query.inner
    left, right = locate(outer.table, db), locate(inner.table, db)
    left_shard = sharding[left.collection.name]
    left_size = projection(left, outer.columns, stats)
    right_size = projection(right, inner.columns, stats)
    output = Size(left_size.keys + right_size.keys, left_size.bytes + right_size.bytes)

    if left.collection is right.collection:
        # One stock entry per warehouse per product, even at zero quantity.
        matched = matches(outer, left, stats)
        rows = matched.rows * stats.warehouses if outer.table == "Product" else matched.rows
        if right.is_array:
            # DB2 can return the product fields once alongside its stock array.
            # The request still names each projected field only once.
            packed = Size(output.keys, left_size.bytes + stats.warehouses * right_size.bytes)
            stage = read_stage(
                left,
                outer.filters,
                matched,
                left_shard,
                stats,
                packed,
                matched.documents,
                indexed=indexed,
            )
            return Plan(rows, output.bytes, (stage,), "embedded join, unpack stocks")
        stage = read_stage(
            left, outer.filters, matched, left_shard, stats, output, rows, indexed=indexed
        )
        return Plan(rows, output.bytes, (stage,), "embedded join")

    columns = tuple(dict.fromkeys((*outer.columns, query.key)))
    first = select(replace(outer, columns=columns), left, left_shard, stats)
    lookup = Selection(inner.table, inner.columns, {query.key: f"${query.key}"})
    second = select(lookup, right, sharding[right.collection.name], stats)
    return nested_loop(first, second, first.rows, output.bytes)
