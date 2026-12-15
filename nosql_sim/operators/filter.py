"""Shard routing, local lookup and physical scans shared by all operators."""

from math import prod

from ..constants import INDEX_READ
from ..costs import Cost, Plan, Stage
from ..models import Size, Statistics
from ..planner.logical import Selection
from ..planner.schema_lookup import Location
from ..projection import projection, request_bytes
from ..selectivity import Matches, matches
from ..sharding import Shard, distribution


def read_stage(
    location: Location,
    filters: dict[str, str],
    matched: Matches,
    shard: Shard,
    stats: Statistics,
    output: Size,
    sent: float,
    *,
    indexed: bool = True,
) -> Stage:
    collection = location.collection
    spread = distribution(collection.name, shard, stats)
    routed = all(key in filters for key in shard)
    contacted = 1 if routed else stats.servers
    # Routing selects a machine. A local index then locates documents there.
    index = (shard if routed else tuple(filters)) if indexed and filters else ()
    if index:
        if routed:
            workers = 1
            # A local shard-key index leaves any other predicates to a post-filter.
            read = (
                collection.documents / prod(stats.distinct(k) for k in shard)
                if set(filters) != set(shard)
                else matched.documents
            )
        else:
            workers = min(spread.working_servers, max(1, matched.documents))
            if shard == ("IDP",):
                workers = min(workers, max(1, matched.products))
            read = matched.documents
    else:
        workers = 1 if routed else spread.working_servers
        read = spread.documents_per_worker * workers

    request = request_bytes(location, filters, output, stats)
    index_bytes = INDEX_READ if index else 0
    data_bytes = read * collection.size.bytes
    cost = Cost(
        external=contacted * request + sent * output.bytes,
        ram_total=contacted * index_bytes + data_bytes,
        ram_critical=index_bytes + data_bytes / workers,
    )
    return Stage(
        operation="filter",
        collection=collection.name,
        shard=shard,
        index=index if routed else tuple(location.field_path(key) for key in index),
        contacted=contacted,
        workers=workers,
        documents_read=read,
        rows_sent=sent,
        request_bytes=request,
        message_bytes=output.bytes,
        cost=cost,
    )


def select(
    query: Selection, location: Location, shard: Shard, stats: Statistics, *, indexed: bool = True
) -> Plan:
    matched = matches(query, location, stats)
    output = projection(location, query.columns, stats)
    sent = matched.rows
    note = ""
    wire = output
    if location.replicated:
        # Without a separate Product collection, the application receives copies.
        # Keep the identifier until deduplication, even when it is not projected.
        sent = matched.documents
        if "IDP" not in query.columns and "IDP" not in query.filters:
            wire = projection(location, (*query.columns, "IDP"), stats)
        note = "deduplicate by IDP"
    stage = read_stage(location, query.filters, matched, shard, stats, wire, sent, indexed=indexed)
    return Plan(matched.rows, output.bytes, (stage,), note)
