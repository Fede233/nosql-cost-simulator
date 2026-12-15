"""Pick the physical operators for a logical retail query."""

from ..costs import Plan
from ..models import Catalog, Database
from ..operators.aggregate import aggregate, top_products
from ..operators.filter import select
from ..operators.join import join
from ..sharding import Sharding
from .logical import Aggregate, Join, Query, Selection
from .schema_lookup import locate


def plan_query(
    query: Query, catalog: Catalog, db: Database, sharding: Sharding, *, indexed: bool = True
) -> Plan:
    stats = catalog.stats
    if isinstance(query, Selection):
        location = locate(query.table, db)
        return select(query, location, sharding[location.collection.name], stats, indexed=indexed)
    if isinstance(query, Join):
        return join(query, db, sharding, stats, indexed=indexed)
    if isinstance(query, Aggregate):
        location = locate(query.source.table, db)
        return aggregate(query, location, sharding[location.collection.name], stats)
    return top_products(query, db, sharding, stats)
