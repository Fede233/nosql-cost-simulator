"""TD02: compare alternative shard keys, local indexes and full scans."""

from pathlib import Path

from nosql_sim.costs import Plan
from nosql_sim.models import Catalog, Database
from nosql_sim.planner.plans import plan_query
from nosql_sim.planner.sql_parser import parse, read_queries
from nosql_sim.sharding import Sharding

SQL_FILE = Path(__file__).with_name("td02.sql")
BASE = {"Product": ("IDP",), "Stock": ("IDP",), "OrderLine": ("IDP",)}


def strategies(name: str, db: Database) -> list[tuple[Sharding, bool]]:
    """Each option specifies the collection shard keys and whether to use an index."""
    options = [(BASE, True)]
    if name == "Q1" and "Stock" in db.collections:
        options += [(BASE | {"Stock": shard}, True) for shard in [("IDW",), ("IDP", "IDW")]]
    if (name == "Q2" and "Product" in db.collections) or (name, db.name) == ("Q5", "DB2"):
        options.append((BASE | {"Product": ("brand",)}, True))
    if (name, db.name) in {("Q4", "DB2"), ("Q5", "DB3")}:
        options.append((BASE, False))
    if name in {"Q4", "Q5"} and {"Product", "Stock"} <= db.collections.keys():
        # All four combinations of routed and broadcast accesses.
        return [
            (BASE | {"Stock": (stock,), "Product": (product,)}, True)
            for stock in ("IDW", "IDP")
            for product in ("IDP", "brand")
        ]
    return options


def run(catalog: Catalog) -> dict[str, dict[str, list[Plan]]]:
    plans = {}
    for name, sql in read_queries(SQL_FILE).items():
        query = parse(sql, catalog)
        plans[name] = {
            db.name: [
                plan_query(query, catalog, db, shards, indexed=indexed)
                for shards, indexed in strategies(name, db)
            ]
            for db in catalog.databases.values()
        }
    return plans
