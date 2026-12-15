import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from nosql_sim.__main__ import main


class CommandLineTests(unittest.TestCase):
    def test_default_outputs_daily_comparison(self):
        with redirect_stdout(io.StringIO()) as out:
            main([])
        self.assertIn("Daily workload estimates", out.getvalue())
        self.assertIn("DB1, DB2, DB3, DB4", out.getvalue())

    def test_json_for_all_stages(self):
        with redirect_stdout(io.StringIO()) as out:
            main(["all", "--json"])
        data = json.loads(out.getvalue())
        self.assertEqual(set(data), {"td01", "td02", "td03", "challenge"})
        self.assertEqual(data["td03"]["Q7"]["DB4"][0]["rows"], 1)
        self.assertEqual(data["challenge"]["queries"]["C2"]["DB2"]["cost"]["internal"], 8000000)

    def test_bad_arguments(self):
        with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as caught:
            main(["td01", "--workload", "bad.json"])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--workload", error.getvalue())
