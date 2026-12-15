"""Check estimated cardinalities against SQL on a small, balanced retail dataset."""

import sqlite3
import unittest
from contextlib import closing

from challenge import main as challenge
from coursework import td02_filters_and_joins as td02
from coursework import td03_aggregations as td03
from nosql_sim.models import Statistics, build_catalog
from nosql_sim.planner.sql_parser import read_queries


def populate(connection):
    # Four products, each in all three warehouses, including zero-stock entries.
    connection.executescript("""
        CREATE TABLE Product (IDP INTEGER, name TEXT, price REAL, brand TEXT);
        CREATE TABLE Stock (IDP INTEGER, IDW INTEGER, quantity INTEGER, location TEXT);
        CREATE TABLE OrderLine (IDC INTEGER, IDP INTEGER, date TEXT, quantity INTEGER);
    """)
    for p in range(4):
        brand = "Apple" if p < 2 else "Example"
        connection.execute(
            "INSERT INTO Product VALUES (?, ?, ?, ?)", (p, f"Item {p}", 10 + p, brand)
        )
        for w in range(3):
            connection.execute("INSERT INTO Stock VALUES (?, ?, ?, ?)", (p, w, p + w, "A"))
    # Each client orders the same two products on both dates.
    for i in range(4):
        for p in (i, (i + 1) % 4):
            for day in ("2026-01-01", "2026-01-02"):
                connection.execute(
                    "INSERT INTO OrderLine VALUES (?, ?, ?, ?)", (125 + i, p, day, p + 1)
                )


class ReferenceTests(unittest.TestCase):
    def test_all_queries_on_balanced_data(self):
        catalog = build_catalog(
            Statistics(
                servers=2,
                products=4,
                clients=4,
                warehouses=3,
                order_lines=16,
                products_per_client=2,
                categories_per_product=2,
                brands=2,
                apple_products=2,
                order_dates=2,
            )
        )
        sql = (
            read_queries(td02.SQL_FILE)
            | read_queries(td03.SQL_FILE)
            | read_queries(challenge.DIRECTORY / "queries.sql")
        )
        plans = td02.run(catalog) | td03.run(catalog)
        workload = challenge.run(catalog)
        for name, dbs in workload.plans.items():
            plans[name] = {key: [plan] for key, plan in dbs.items()}
        params = {"IDC": 125, "IDW": 0, "IDP": 0, "date": "2026-01-01"}
        with closing(sqlite3.connect(":memory:")) as connection:
            populate(connection)
            for name, statement in sql.items():
                rows = connection.execute(statement, params).fetchall()
                self.assertTrue(rows)
                for db, options in plans[name].items():
                    for plan in options:
                        with self.subTest(query=name, db=db, plan=plan.description):
                            self.assertEqual(len(rows), plan.rows)
            client = connection.execute(sql["C1"], params).fetchall()
            self.assertEqual(
                len({row[0] for row in client}),
                workload.plans["C1"]["DB5"].stages[0].documents_read,
            )
            totals = connection.execute(sql["C2"]).fetchall()
            self.assertEqual(dict(totals), {0: 6, 1: 10, 2: 14})
            self.assertEqual(
                workload.plans["C2"]["DB2"].stages[0].shuffle_messages, 2 * len(totals)
            )
