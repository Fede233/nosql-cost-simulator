"""Cost each query independently, then compare the full daily workload."""

import json
from dataclasses import dataclass
from math import isclose
from pathlib import Path

from nosql_sim.costs import Cost, Plan
from nosql_sim.models import Catalog
from nosql_sim.planner.plans import plan_query
from nosql_sim.planner.sql_parser import parse, read_queries
from nosql_sim.sharding import Sharding

DIRECTORY = Path(__file__).parent
DEFAULT_WORKLOAD = DIRECTORY / "workload.json"
METRICS = ("seconds", "kg_co2e", "euros")


@dataclass(frozen=True)
class Comparison:
    frequencies: dict[str, int]
    plans: dict[str, dict[str, Plan]]
    daily: dict[str, Cost]


def winners(costs: dict[str, Cost]) -> dict[str, list[str]]:
    """Keep every tie, comparing unrounded estimates for each metric."""
    result = {}
    for metric in METRICS:
        values = {name: getattr(cost, metric) for name, cost in costs.items()}
        best = min(values.values())
        result[metric] = [db for db, value in values.items() if isclose(value, best, rel_tol=1e-12)]
    return result


def load_workload(
    path: Path, catalog: Catalog, queries: dict[str, str]
) -> tuple[dict[str, int], Sharding]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or set(config) != {"runs_per_day", "sharding"}:
        raise ValueError("Workload must contain runs_per_day and sharding")
    frequencies = config["runs_per_day"]
    if not isinstance(frequencies, dict) or set(frequencies) != set(queries):
        raise ValueError("Provide one daily frequency for each SQL query")
    if any(type(n) is not int or n < 0 for n in frequencies.values()):
        raise ValueError("Daily frequencies must be non-negative integers")

    shards = config["sharding"]
    if not isinstance(shards, dict) or set(shards) != set(catalog.reference):
        raise ValueError("Provide a shard key for each collection in DB1")
    for name, keys in shards.items():
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
            raise ValueError(f"Expected a list of shard keys for {name}")
        if len(set(keys)) != len(keys):
            raise ValueError(f"Duplicate shard key for {name}")
        fields = catalog.reference[name].schema["properties"]
        for key in keys:
            if key not in fields or key not in catalog.stats.distinct_values:
                raise ValueError(f"Unsupported shard key {name}.{key}")
    return frequencies, {name: tuple(keys) for name, keys in shards.items()}


def run(catalog: Catalog, workload: Path = DEFAULT_WORKLOAD) -> Comparison:
    queries = read_queries(DIRECTORY / "queries.sql")
    frequencies, sharding = load_workload(workload, catalog, queries)
    plans = {}
    daily = {name: Cost() for name in catalog.databases}
    for name, sql in queries.items():
        query = parse(sql, catalog)
        plans[name] = {}
        for db in catalog.databases.values():
            plan = plan_query(query, catalog, db, sharding)
            plans[name][db.name] = plan
            daily[db.name] += plan.cost * frequencies[name]
    return Comparison(frequencies, plans, daily)
