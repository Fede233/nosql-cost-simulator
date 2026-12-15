"""TD03: global and per-client top products under two order-line layouts."""

from pathlib import Path

from nosql_sim.costs import Plan
from nosql_sim.models import Catalog
from nosql_sim.planner.plans import plan_query
from nosql_sim.planner.sql_parser import parse, read_queries

SQL_FILE = Path(__file__).with_name("td03.sql")


def run(catalog: Catalog) -> dict[str, dict[str, list[Plan]]]:
    plans = {}
    for name, sql in read_queries(SQL_FILE).items():
        query = parse(sql, catalog)
        plans[name] = {}
        for db in catalog.databases.values():
            # DB5 stores lines inside products. There is no separate line shard key.
            options = ("IDC", "IDP") if "OrderLine" in db.collections else ("IDP",)
            plans[name][db.name] = [
                plan_query(
                    query,
                    catalog,
                    db,
                    {"Product": ("IDP",), "OrderLine": (key,), "Stock": ("IDP",)},
                )
                for key in options
            ]
    return plans
