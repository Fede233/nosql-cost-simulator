"""Map, local reduction, shuffle and global reduction."""

from dataclasses import replace

from .. import constants as c
from ..costs import Cost, Plan
from ..models import Database, Size, Statistics
from ..planner.logical import Aggregate, Selection, TopProducts
from ..planner.schema_lookup import Location, locate
from ..projection import PAIR, projection
from ..selectivity import Matches, matches
from ..sharding import Shard, Sharding
from .filter import read_stage, select
from .join import nested_loop

NO_DETAILS = Size(0, 0)


def group_count(group: str, matched: Matches, stats: Statistics) -> float:
    if group == "IDP":
        return matched.products
    return min(stats.distinct(group), matched.rows)


def aggregate(
    query: Aggregate,
    location: Location,
    shard: Shard,
    stats: Statistics,
    extra: Size = NO_DETAILS,
) -> Plan:
    """Return one partial sum per local key and one final sum per global key."""
    source = query.source
    matched = matches(source, location, stats)
    groups = group_count(query.group, matched, stats)
    key_size = projection(location, (query.group,), stats)
    output = Size(key_size.keys + 1 + extra.keys, key_size.bytes + PAIR + extra.bytes)
    scan = read_stage(location, source.filters, matched, shard, stats, output, groups)
    workers = scan.workers
    local_only = workers == 1 or all(k == query.group or k in source.filters for k in shard)
    # A parent can span many groups. In DB2 each Product contains all warehouses.
    local_groups = groups / workers if local_only else min(groups, matched.rows / workers)
    messages = 0 if local_only else workers * local_groups
    internal = messages * output.bytes
    # Global reductions may run on different machines from the scan.
    receivers = min(stats.servers, groups)
    reduce_pair = output.bytes * c.REDUCE_PASSES
    reduction = Cost(
        internal=internal,
        ram_total=(local_groups * workers + messages) * reduce_pair,
        ram_critical=(local_groups + messages / receivers) * reduce_pair,
    )
    measure = location.field_path(query.measure)
    group = location.field_path(query.group)
    stage = replace(
        scan,
        operation=f"sum({measure}) by {group}",
        cost=scan.cost + reduction,
        local_groups=local_groups,
        shuffle_messages=messages,
    )
    return Plan(groups, output.bytes, (stage,))


def top_products(query: TopProducts, db: Database, sharding: Sharding, stats: Statistics) -> Plan:
    """Rank the grouped sums at the application, then fetch any missing details."""
    lines = locate("OrderLine", db)
    products = locate("Product", db)
    together = lines.collection is products.collection
    details = projection(products, query.columns, stats)
    grouped = aggregate(
        query.aggregate,
        lines,
        sharding[lines.collection.name],
        stats,
        details if together else NO_DETAILS,
    )
    kept = min(query.limit, grouped.rows)
    final_bytes = details.bytes + PAIR
    if together:
        return Plan(kept, final_bytes, grouped.stages, f"top {query.limit}, embedded product")
    lookup = select(
        Selection("Product", query.columns, {"IDP": "$IDP"}),
        products,
        sharding[products.collection.name],
        stats,
    )
    result = nested_loop(grouped, lookup, kept, final_bytes)
    return replace(result, note=f"top {query.limit}, {result.note}")
