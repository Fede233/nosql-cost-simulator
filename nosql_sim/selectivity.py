"""Translate logical rows into physical documents using retail statistics."""

from dataclasses import dataclass
from math import prod

from .models import Statistics
from .planner.logical import Selection
from .planner.schema_lookup import Location


@dataclass(frozen=True)
class Matches:
    rows: float
    documents: float
    products: float


def matches(query: Selection, location: Location, stats: Statistics) -> Matches:
    filters = query.filters
    # Divide the cardinality once to preserve exact integer matches such as
    # 20,000,000 stock entries / 100,000 products = 200 entries per lookup.
    denominator = prod(stats.distinct(k) for k in filters if k != "brand")
    rows = stats.count(query.table) / denominator
    if "brand" in filters:
        if filters["brand"] == "Apple":
            rows = rows * stats.apple_products / stats.products
        else:
            rows /= stats.brands
    # A client buys the same products repeatedly. Distinct products determine
    # how many parent documents are touched when orderLines is an array.
    products = min(rows, stats.products)
    if "IDP" in filters:
        products = min(products, 1)
    elif query.table == "OrderLine" and "IDC" in filters:
        products = min(products, stats.products_per_client)

    if location.is_array:
        documents = products
    elif location.replicated:
        documents = location.collection.documents * rows / stats.products
    else:
        documents = rows
    return Matches(rows, documents, products)
