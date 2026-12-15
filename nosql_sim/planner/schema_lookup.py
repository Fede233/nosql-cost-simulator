"""Resolve logical table fields to exact paths in the five retail schemas."""

from dataclasses import dataclass

from ..models import Collection, Database

NESTED = {"Product": "product", "Stock": "stocks", "OrderLine": "orderLines"}


@dataclass(frozen=True)
class Location:
    table: str
    collection: Collection
    path: str = ""

    @property
    def is_array(self) -> bool:
        return (
            bool(self.path) and self.collection.schema["properties"][self.path]["type"] == "array"
        )

    @property
    def replicated(self) -> bool:
        return bool(self.path) and not self.is_array

    def field_path(self, key: str) -> str:
        # The parent IDP is shared by every embedded stock or order line.
        if self.path and not (self.is_array and key == "IDP"):
            return f"{self.path}.{key}"
        return key

    def field(self, key: str) -> dict:
        node = self.collection.schema
        if self.field_path(key) != key:
            node = node["properties"][self.path]
            if self.is_array:
                node = node["items"]
        if key not in node["properties"]:
            raise ValueError(f"Unknown field {self.table}.{key}")
        return node["properties"][key]


def locate(table: str, db: Database) -> Location:
    if table in db.collections:
        return Location(table, db.collections[table])
    path = NESTED.get(table)
    for collection in db.collections.values():
        if path in collection.schema["properties"]:
            return Location(table, collection, path)
    raise ValueError(f"Cannot locate {table} in {db.name}")
