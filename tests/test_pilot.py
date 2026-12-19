import json
from pathlib import Path
import unittest
from pilot_rules import evaluate, PILOT, replace, Decimal

class PilotTests(unittest.TestCase):
    def test_original(self):
        key = json.loads((Path(__file__).resolve().parents[1]/"pilot/reference/answer_key.json").read_text())
        result = evaluate(PILOT)
        self.assertEqual(result["shortlist"], key["shortlist"])
        for name, bid in result["bids"].items():
            for field in ("values", "labels"):
                self.assertEqual(bid[field], key["bids"][name][field])
        self.assertEqual(result["bids"]["C"]["status"], "review")

    def test_clarification(self):
        self.assertEqual(evaluate([*PILOT[:2], replace(PILOT[2], warranty_months=36)])["shortlist"], ["C"])

    def test_boundary(self):
        a = replace(PILOT[0], unit_usd=Decimal("900"), delivery_days=30)
        self.assertEqual(evaluate([a])["shortlist"], ["A"])
        self.assertEqual(evaluate([replace(a, unit_usd=Decimal("900.01"))])["shortlist"], [])

    def test_tie(self):
        result = evaluate([PILOT[0], replace(PILOT[0], vendor="D")])
        self.assertTrue(result["tie"])
        self.assertEqual(result["shortlist"], ["A","D"])

    def test_missing_price(self):
        self.assertEqual(evaluate([replace(PILOT[0], unit_usd=None)])["bids"]["A"]["status"], "review")

    def test_no_eligible(self):
        self.assertEqual(evaluate(PILOT[1:])["shortlist"], [])

    def test_order(self):
        self.assertEqual(evaluate(reversed(PILOT)), evaluate(PILOT))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            evaluate([PILOT[0],PILOT[0]])
