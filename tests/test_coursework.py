import unittest

from coursework import td02_filters_and_joins as td02
from coursework import td03_aggregations as td03
from nosql_sim.models import DATABASES, load_catalog


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = load_catalog()
        cls.plans = td02.run(catalog) | td03.run(catalog)

    def test_logical_output_independent_of_layout_and_access(self):
        expected = {
            "Q1": (1, 112),
            "Q2": (50, 224),
            "Q3": (4_000_000_000 / 365, 40),
            "Q4": (100000, 112),
            "Q5": (10000, 264),
            "Q6": (100, 244),
            "Q7": (1, 244),
        }
        self.assertEqual(set(self.plans), set(expected))
        for name, cases in self.plans.items():
            self.assertCountEqual(cases, DATABASES)
            for db, plans in cases.items():
                self.assertTrue(plans)
                for plan in plans:
                    with self.subTest(query=name, db=db, plan=plan.description):
                        self.assertEqual((plan.rows, plan.row_bytes), expected[name])
                        self.assertGreater(plan.cost.seconds, 0)
                        for stage in plan.stages:
                            self.assertLessEqual(stage.workers, stage.contacted)

    def test_composite_key_narrows_reads(self):
        options = self.plans["Q1"]["DB1"]
        self.assertEqual([p.stages[0].documents_read for p in options], [200, 100000, 1])
        self.assertEqual(options[-1].cost.external, 80 + 112)

    def test_replicated_products_are_deduplicated(self):
        for db, copies in [("DB3", 10000), ("DB4", 2000000)]:
            plan = self.plans["Q2"][db][0]
            self.assertEqual(plan.rows, 50)
            self.assertEqual(plan.stages[0].rows_sent, copies)
            self.assertEqual(plan.stages[0].message_bytes, 244)

    def test_stock_join_alternatives(self):
        plans = self.plans["Q4"]["DB1"]
        self.assertEqual(len(plans), 4)
        self.assertEqual(
            {tuple(s.contacted for s in p.stages) for p in plans},
            {(1, 1), (1, 1000), (1000, 1), (1000, 1000)},
        )
        for p in plans:
            outer, lookup = p.stages
            self.assertEqual(lookup.iterations, 100000)
            self.assertEqual(p.cost, outer.cost + lookup.cost * 100000)

    def test_embedded_join_transmits_one_array_per_product(self):
        plan = self.plans["Q5"]["DB2"][1]
        (stage,) = plan.stages
        self.assertEqual(stage.contacted, 1)
        self.assertEqual(stage.rows_sent, 50)
        self.assertEqual(stage.message_bytes, 224 + 200 * 40)
        self.assertEqual(plan.rows, 10000)

    def test_full_scan_and_index(self):
        indexed, scan = self.plans["Q5"]["DB3"]
        self.assertEqual(indexed.stages[0].documents_read, 10000)
        self.assertEqual(scan.stages[0].documents_read, 20_000_000)
        self.assertFalse(scan.stages[0].index)
        self.assertEqual(scan.cost.ram_total, 20_000_000 * 1292)

    def test_grouping_by_shard_avoids_shuffle(self):
        by_client, by_product = self.plans["Q6"]["DB1"]
        self.assertEqual(by_client.cost.internal, 4_000_000_000)
        self.assertEqual(by_product.cost.internal, 0)
        self.assertAlmostEqual(by_product.cost.seconds, 0.10168888)

    def test_q7_limits_after_grouping(self):
        for cases in self.plans["Q7"].values():
            for plan in cases:
                self.assertEqual(plan.stages[0].rows_sent, 20)
                self.assertEqual(plan.rows, 1)
                self.assertEqual(plan.cost.internal, 0)
        self.assertEqual(self.plans["Q7"]["DB3"][0].stages[-1].rows_sent, 200)
