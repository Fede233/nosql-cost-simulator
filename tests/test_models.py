import json
import unittest
from dataclasses import replace

from coursework.td01_data_modeling import run
from nosql_sim.models import DATA, Size, load_catalog
from nosql_sim.planner.schema_lookup import locate
from nosql_sim.sharding import distribution


class StorageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.stats = cls.catalog.stats

    def test_collection_sizes(self):
        for db, table, keys, size in [
            ("DB1", "Stock", 4, 152),
            ("DB1", "Product", 15, 1140),
            ("DB1", "OrderLine", 7, 356),
            ("DB1", "Warehouse", 3, 132),
            ("DB1", "Client", 7, 512),
            ("DB2", "Product", 615, 27540),
            ("DB3", "Stock", 19, 1292),
            ("DB4", "OrderLine", 22, 1496),
            ("DB5", "Product", 240015, 13441140),
        ]:
            with self.subTest(db=db, table=table):
                self.assertEqual(
                    self.catalog.databases[db].collections[table].size, Size(keys, size)
                )

    def test_database_totals(self):
        expected = [1432.2740264, 1431.8740264, 1454.9600264, 5992.1600264, 1352.2740264]
        for db, gb in zip(self.catalog.databases.values(), expected, strict=True):
            self.assertAlmostEqual(db.gb, gb)

    def test_all_properties_required_and_arrays_homogeneous(self):
        def check(node):
            if node["type"] == "object":
                self.assertCountEqual(node["required"], node["properties"])
                for child in node["properties"].values():
                    check(child)
            elif node["type"] == "array":
                self.assertIsInstance(node["items"], dict)
                check(node["items"])

        for path in (DATA / "schemas").glob("*.json"):
            check(json.loads(path.read_text(encoding="utf-8")))

    def test_shard_averages_distinguish_inactive_servers(self):
        self.assertEqual(len(run(self.catalog)["sharding"]), 6)
        dist = distribution("Stock", ("IDW",), self.stats)
        self.assertEqual(dist.documents_per_server, 20000)
        self.assertEqual(dist.distinct_per_server, 0.2)
        self.assertEqual(dist.working_servers, 200)
        self.assertEqual(dist.documents_per_worker, 100000)

    def test_field_resolution_uses_the_logical_entity(self):
        db = self.catalog.databases["DB3"]
        product = locate("Product", db)
        self.assertIs(
            product.field("name"),
            db.collections["Stock"].schema["properties"]["product"]["properties"]["name"],
        )
        with self.assertRaises(ValueError):
            locate("Stock", db).field("name")
        self.assertEqual(
            locate("OrderLine", self.catalog.databases["DB5"]).field("IDP"), {"type": "integer"}
        )

    def test_invalid_statistics(self):
        for opts in [{"servers": 0}, {"products_per_client": 401}, {"categories_per_product": 6}]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                replace(self.stats, **opts)
