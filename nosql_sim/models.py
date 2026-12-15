"""Load the retail workload and estimate physical document sizes."""

import json
from dataclasses import dataclass, fields
from pathlib import Path

from . import constants as c

# In the source checkout data sits at the root. The wheel bundles it in the package.
DATA = Path(__file__).with_name("data")
if not DATA.is_dir():
    DATA = DATA.parent.parent / "data"

DATABASES = ("DB1", "DB2", "DB3", "DB4", "DB5")


@dataclass(frozen=True)
class Statistics:
    servers: int
    products: int
    clients: int
    warehouses: int
    order_lines: int
    products_per_client: int
    categories_per_product: int
    brands: int
    apple_products: int
    order_dates: int

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{field.name} must be a positive integer")
        if self.products_per_client > min(self.products, self.order_lines / self.clients):
            raise ValueError("Too many distinct products per client")
        if max(self.brands, self.apple_products) > self.products:
            raise ValueError("Brand statistics exceed the product count")
        if not 1 <= self.categories_per_product <= 5:
            raise ValueError("Expected 1 to 5 categories per product")

    def count(self, table: str) -> int:
        return {
            "Client": self.clients,
            "Product": self.products,
            "OrderLine": self.order_lines,
            "Warehouse": self.warehouses,
            "Stock": self.products * self.warehouses,
        }[table]

    @property
    def distinct_values(self) -> dict[str, int]:
        return {
            "IDP": self.products,
            "IDC": self.clients,
            "IDW": self.warehouses,
            "brand": self.brands,
            "date": self.order_dates,
        }

    def distinct(self, key: str) -> int:
        return self.distinct_values[key]

    def length(self, name: str) -> float:
        return {
            "categories": self.categories_per_product,
            "stocks": self.warehouses,
            "orderLines": self.order_lines / self.products,
        }[name]


@dataclass(frozen=True)
class Size:
    keys: float
    bytes: float


def measure(name: str, node: dict, stats: Statistics) -> Size:
    """Count leaf fields, multiplying array elements by their expected frequency."""
    kind = node["type"]
    if kind == "object":
        parts = [measure(k, v, stats) for k, v in node["properties"].items()]
        return Size(sum(p.keys for p in parts), sum(p.bytes for p in parts))
    if kind == "array":
        one = measure(name, node["items"], stats)
        n = stats.length(name)
        return Size(n * one.keys, n * one.bytes)
    if kind in ("integer", "number"):
        value = c.INTEGER_SIZE
    elif kind != "string":
        raise ValueError(f"Unsupported field type {kind!r} for {name}")
    elif name in c.LONG_STRING_KEYS:
        value = c.LONG_STRING_SIZE
    elif node.get("format") == "date":
        value = c.DATE_SIZE
    else:
        value = c.STRING_SIZE
    return Size(1, c.KEY_SIZE + value)


@dataclass(frozen=True)
class Collection:
    name: str
    schema: dict
    documents: int
    size: Size

    @property
    def gb(self) -> float:
        return self.documents * self.size.bytes / c.BYTES_PER_GB


@dataclass(frozen=True)
class Database:
    name: str
    collections: dict[str, Collection]

    @property
    def gb(self) -> float:
        return sum(collection.gb for collection in self.collections.values())


@dataclass(frozen=True)
class Catalog:
    stats: Statistics
    databases: dict[str, Database]

    @property
    def reference(self) -> dict[str, Collection]:
        """DB1 stores each queried entity in its own collection."""
        return self.databases["DB1"].collections


def load_catalog(directory: Path = DATA) -> Catalog:
    data = json.loads((directory / "statistics.json").read_text(encoding="utf-8"))
    return build_catalog(Statistics(**data), directory / "schemas")


def build_catalog(stats: Statistics, schemas: Path = DATA / "schemas") -> Catalog:
    """Apply one consistent set of counts to all five layouts."""
    databases = {}
    for db in DATABASES:
        path = schemas / f"{db}.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        collections = {
            name: Collection(name, node, stats.count(name), measure(name, node, stats))
            for name, node in schema["properties"].items()
        }
        databases[db] = Database(db, collections)
    return Catalog(stats, databases)
