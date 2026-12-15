import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from challenge.main import DEFAULT_WORKLOAD, run, winners
from nosql_sim.models import build_catalog, load_catalog


class ChallengeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.comparison = run(cls.catalog)

    def test_client_lookup_volume(self):
        plan = self.comparison.plans["C1"]["DB1"]
        self.assertEqual((plan.rows, plan.row_bytes), (400, 72))
        self.assertEqual(plan.stages[0].contacted, 1)
        self.assertEqual(plan.cost.external, 80 + 400 * 72)
        self.assertEqual(plan.cost.ram_total, 1_000_000 + 400 * 356)
        self.assertAlmostEqual(plan.cost.seconds, 0.000334496, places=12)

    def test_client_in_embedded_order_lines(self):
        plan = self.comparison.plans["C1"]["DB5"]
        self.assertEqual(plan.stages[0].documents_read, 20)
        self.assertEqual(plan.stages[0].index, ("orderLines.IDC",))
        self.assertEqual(plan.rows, 400)
        self.assertEqual(plan.cost.external, 1000 * 80 + 400 * 72)
        self.assertEqual(plan.cost.ram_total, 1000 * 1_000_000 + 20 * 13_441_140)

    def test_client_correlation_is_configurable(self):
        catalog = build_catalog(replace(self.catalog.stats, products_per_client=10))
        plan = run(catalog).plans["C1"]["DB5"]
        self.assertEqual(plan.stages[0].documents_read, 10)
        self.assertEqual(plan.rows, 400)

    def test_local_aggregation_by_warehouse(self):
        plan = self.comparison.plans["C2"]["DB1"]
        self.assertEqual(plan.rows, 200)
        self.assertEqual(plan.cost.internal, 0)
        self.assertEqual(plan.stages[0].workers, 200)
        self.assertEqual(plan.stages[0].local_groups, 1)
        self.assertEqual(plan.cost.external, 40 * (1000 + 200))

    def test_nested_stocks_span_all_groups_per_worker(self):
        plan = self.comparison.plans["C2"]["DB2"]
        stage = plan.stages[0]
        self.assertEqual(stage.documents_read / stage.workers, 100)
        self.assertEqual(stage.local_groups, 200)
        self.assertEqual(stage.shuffle_messages, 200_000)
        self.assertEqual(plan.cost.internal, 8_000_000)
        self.assertEqual(plan.cost.ram_total, 2_754_000_000 + 2 * 200_000 * 40 * 2)
        self.assertEqual(plan.cost.external, 48_000)
        self.assertEqual(plan.cost.euros, self.comparison.plans["C2"]["DB1"].cost.euros)

    def test_daily_totals_and_ties(self):
        self.assertEqual(self.comparison.frequencies, {"C1": 100_000, "C2": 100})
        self.assertEqual(
            winners(self.comparison.daily),
            {"seconds": ["DB1"], "kg_co2e": ["DB2"], "euros": ["DB1", "DB2", "DB3", "DB4"]},
        )
        db1 = self.comparison.daily["DB1"]
        self.assertAlmostEqual(db1.seconds, 33.55840032)
        self.assertAlmostEqual(db1.kg_co2e, 11.7425856)
        self.assertAlmostEqual(db1.euros, 0.0318208)
        for db, cost in self.comparison.daily.items():
            for metric in ("seconds", "kg_co2e", "euros"):
                expected = sum(
                    getattr(plans[db].cost, metric) * self.comparison.frequencies[name]
                    for name, plans in self.comparison.plans.items()
                )
                self.assertAlmostEqual(getattr(cost, metric), expected)

    def custom(self, **overrides):
        config = json.loads(DEFAULT_WORKLOAD.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "custom.json"
            path.write_text(json.dumps(config | overrides), encoding="utf-8")
            return run(self.catalog, path)

    def test_change_workload(self):
        stock_only = self.custom(runs_per_day={"C1": 0, "C2": 1})
        self.assertEqual(stock_only.daily["DB1"], self.comparison.plans["C2"]["DB1"].cost)
        self.assertEqual(winners(stock_only.daily)["seconds"], ["DB1", "DB4", "DB5"])

    def test_change_sharding(self):
        shards = json.loads(DEFAULT_WORKLOAD.read_text(encoding="utf-8"))["sharding"]
        shards["Stock"] = ["IDP"]
        plan = self.custom(sharding=shards).plans["C2"]["DB1"]
        self.assertEqual(plan.cost.internal, 8_000_000)

    def test_invalid_workload_is_rejected(self):
        for config in [
            {"runs_per_day": {"C1": 10}},
            {"runs_per_day": {"C1": 1, "C2": -1}},
            {"runs_per_day": {"C1": 1, "C2": True}},
            {"sharding": {}},
        ]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.custom(**config)
