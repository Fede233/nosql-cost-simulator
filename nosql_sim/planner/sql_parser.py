"""Parse the small SQL subset used by the retail exercises.

The SQL describes the workload. It is never passed to a database.
"""

import re
from pathlib import Path

from ..models import Catalog
from .logical import Aggregate, Join, Query, Selection, TopProducts

# All references must be qualified. This prevents a name in an embedded
# supplier, for instance, from being mistaken for the product name.
REF = r"\w+\.\w+"
BASIC = re.compile(
    r"SELECT (.+?) FROM (\w+) (\w+)"
    rf"(?: JOIN (\w+) (\w+) ON ({REF})\s*=\s*({REF}))?"
    r"(?: WHERE (.+?))?"
    rf"(?: GROUP BY ({REF}))?",
    re.I,
)
CONDITION = re.compile(rf"""({REF})\s*=\s*(\$\w+|\d+|'[\w-]+'|"[\w-]+")""")
SUM = re.compile(rf"SUM\s*\(\s*({REF})\s*\) AS (\w+)", re.I)
TOP = re.compile(
    r"SELECT (.+?) FROM Product (\w+) JOIN \(\s*(SELECT .+?)\s*\) (\w+)"
    rf" ON ({REF})\s*=\s*({REF}) ORDER BY ({REF}) DESC LIMIT ([1-9]\d*)",
    re.I,
)


def read_queries(path: Path) -> dict[str, str]:
    """Read statements preceded by a line containing only -- and their ID."""
    result = {}
    content = path.read_text(encoding="utf-8").strip()
    parts = re.split(r"^--[ \t]+(\w+)[ \t]*$", content, flags=re.M)
    if parts[0].strip() or len(parts) == 1:
        raise ValueError(f"{path.name}: expected a query name such as -- C1")
    for name, sql in zip(parts[1::2], parts[2::2], strict=True):
        if name in result or not sql.strip():
            raise ValueError(f"{path.name}: duplicate or empty query {name}")
        result[name] = sql.strip()
    return result


def _resolve(ref: str, aliases: dict[str, str], catalog: Catalog) -> tuple[str, str]:
    if not re.fullmatch(REF, ref):
        raise ValueError(f"Expected a qualified column, got {ref!r}")
    alias, key = ref.split(".")
    table = aliases.get(alias)
    if table is None:
        raise ValueError(f"Unknown alias {alias}")
    if key == "idClient" and table == "OrderLine":
        key = "IDC"
    if key not in catalog.reference[table].schema["properties"]:
        raise ValueError(f"Unknown column {ref}")
    return table, key


def _basic(sql: str, catalog: Catalog) -> tuple[Selection | Join | Aggregate, str | None]:
    found = BASIC.fullmatch(sql)
    if not found:
        raise ValueError("Unsupported SQL. Check aliases, clauses and limits.")
    fields, table, alias, other, other_alias, left, right, where, group = found.groups()
    aliases = {alias: table}
    if other:
        if other_alias == alias or {table, other} != {"Stock", "Product"} or group:
            raise ValueError("Only a Product-Stock join with distinct aliases is supported")
        aliases[other_alias] = other
    if table not in catalog.reference:
        raise ValueError(f"Unknown table {table}")

    filters = {name: {} for name in aliases.values()}
    for condition in re.split(" AND ", where, flags=re.I) if where else []:
        pair = CONDITION.fullmatch(condition)
        if not pair:
            raise ValueError(f"Expected an equality predicate, got {condition!r}")
        entity, key = _resolve(pair[1], aliases, catalog)
        if key in filters[entity] or key not in catalog.stats.distinct_values:
            raise ValueError(f"No selectivity model for condition {condition!r}")
        filters[entity][key] = pair[2].strip("'\"")

    items = [field.strip() for field in fields.split(",")]
    if group:
        agg = SUM.fullmatch(items[-1])
        if len(items) != 2 or items[0] != group or not agg:
            raise ValueError("Expected the grouping key followed by SUM(column) AS name")
        _, key = _resolve(group, aliases, catalog)
        _, measure = _resolve(agg[1], aliases, catalog)
        if (table, key, measure) not in {
            ("OrderLine", "IDP", "quantity"),
            ("Stock", "IDW", "quantity"),
        }:
            raise ValueError(
                "Only quantity by product (OrderLine) or warehouse (Stock) is supported"
            )
        if key in filters[table]:
            raise ValueError("Filtering the grouping key is outside the course workload")
        return Aggregate(Selection(table, (key,), filters[table]), key, measure), agg[2]

    columns = {name: [] for name in aliases.values()}
    for item in items:
        entity, field = _resolve(item, aliases, catalog)
        columns[entity].append(field)
    selections = {
        name: Selection(name, tuple(columns[name]), filters[name]) for name in aliases.values()
    }
    if not other:
        return selections[table], None

    if {_resolve(ref, aliases, catalog) for ref in (left, right)} != {
        ("Stock", "IDP"),
        ("Product", "IDP"),
    }:
        raise ValueError("Join both tables on IDP")
    filtered = [name for name, conditions in filters.items() if conditions]
    if len(filtered) != 1:
        raise ValueError("A join requires filters on exactly one side")
    outer = filtered[0]
    inner = other if outer == table else table
    return Join(selections[outer], selections[inner], "IDP"), None


def parse(sql: str, catalog: Catalog) -> Query:
    sql = " ".join(sql.strip().removesuffix(";").split())
    top = TOP.fullmatch(sql)
    if not top:
        return _basic(sql, catalog)[0]

    fields, alias, subquery, sub_alias, left, right, order, limit = top.groups()
    grouped, total = _basic(subquery, catalog)
    if not isinstance(grouped, Aggregate) or grouped.source.table != "OrderLine":
        raise ValueError("Top products requires order lines grouped by product")
    if alias == sub_alias or {left, right} != {f"{alias}.IDP", f"{sub_alias}.IDP"}:
        raise ValueError("Expected a join on the product identifier")
    items = [item.strip() for item in fields.split(",")]
    if order != f"{sub_alias}.{total}" or items[-1] != order:
        raise ValueError("Select and order by the sum alias")
    columns = tuple(_resolve(item, {alias: "Product"}, catalog)[1] for item in items[:-1])
    if not columns:
        raise ValueError("Expected product details in the projection")
    return TopProducts(grouped, columns, int(limit))
