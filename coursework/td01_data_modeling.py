"""TD01: document sizes, database volumes and sharding strategies."""

from dataclasses import asdict

from nosql_sim.models import Catalog
from nosql_sim.sharding import distribution

STRATEGIES = (
    ("Stock", "IDP"),
    ("Stock", "IDW"),
    ("OrderLine", "IDC"),
    ("OrderLine", "IDP"),
    ("Product", "IDP"),
    ("Product", "brand"),
)


def run(catalog: Catalog) -> dict:
    databases = {}
    for name, db in catalog.databases.items():
        collections = {
            table: {
                "documents": col.documents,
                "keys": col.size.keys,
                "document_bytes": col.size.bytes,
                "gb": col.gb,
            }
            for table, col in db.collections.items()
        }
        databases[name] = {"gb": db.gb, "collections": collections}

    strategies = {
        f"{table} #{key}": asdict(distribution(table, (key,), catalog.stats))
        for table, key in STRATEGIES
    }
    return {"databases": databases, "sharding": strategies}
