import unittest

from challenge.main import DIRECTORY
from coursework.td03_aggregations import SQL_FILE
from nosql_sim.models import load_catalog
from nosql_sim.planner.logical import Aggregate, Selection
from nosql_sim.planner.sql_parser import parse, read_queries


class ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.challenge = read_queries(DIRECTORY / "queries.sql")
        cls.top = read_queries(SQL_FILE)["Q7"]

    def test_challenge_queries(self):
        c1 = parse(self.challenge["C1"], self.catalog)
        self.assertEqual(c1, Selection("OrderLine", ("IDP", "date", "quantity"), {"IDC": "$IDC"}))
        c2 = parse(self.challenge["C2"], self.catalog)
        self.assertEqual(c2, Aggregate(Selection("Stock", ("IDW",), {}), "IDW", "quantity"))

    def test_reject_unknown_fields_functions_and_clauses(self):
        c2 = self.challenge["C2"]
        for invalid in [
            c2.replace("S.quantity", "S.fake"),
            c2.replace("SUM", "MYFUNC"),
            c2.replace("S.quantity", "X.quantity"),
            c2.replace(";", " LIMIT 1;"),
            c2.replace("S.quantity", "S.IDP"),
            c2.replace("Stock", "Stocks"),
            "SELECT P.fake FROM Product P",
            "SELECT S.IDP FROM Stock S WHERE S.IDW > 10",
            "SELECT S.IDP FROM Stock S WHERE S.IDW = 1 AND S.IDW = 2",
            "SELECT IDP FROM Stock S",
            "SELECT S.IDP FROM Stock S; SELECT S.IDW FROM Stock S",
        ]:
            with self.subTest(sql=invalid), self.assertRaises(ValueError):
                parse(invalid, self.catalog)

    def test_client_alias_in_course_handout(self):
        q = parse(self.top.replace("O.IDC", "O.idClient"), self.catalog)
        self.assertEqual(q.aggregate.source.filters, {"IDC": "125"})
        self.assertEqual(q.limit, 1)

    def test_reject_broken_top_queries(self):
        for invalid in [
            self.top.replace("GROUP BY O.", "GROUP BY C."),
            self.top.replace("OL.IDP", "C.IDP"),
            self.top.replace("DESC", "ASC"),
            self.top.replace("ORDER BY OL.NB", "ORDER BY OL.IDP"),
        ]:
            with self.subTest(sql=invalid), self.assertRaises(ValueError):
                parse(invalid, self.catalog)
