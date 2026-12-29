import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402
import convert_foods as C  # noqa: E402
import food_facts as F  # noqa: E402

DATA = json.loads((ROOT / "data/food-nutrients.json").read_text(encoding="utf-8"))


class FoodFactsTests(unittest.TestCase):
    def test_parse_value(self):
        self.assertIsNone(C.parse_value("-"))          # 측정 안 함은 0 이 아니다
        self.assertIsNone(C.parse_value(None))
        self.assertEqual(C.parse_value("Tr"), 0.0)
        self.assertEqual(C.parse_value("(0.5)"), 0.5)
        self.assertEqual(C.parse_value("18.0"), 18.0)

    def test_ranked(self):
        foods = [{"name": "가", "kind": "main", "v": {"calcium": 70}}, {"name": "나", "kind": "main", "v": {"calcium": 700}}, {"name": "다", "kind": "main", "v": {}},
                 {"name": "라", "kind": "main", "v": {"calcium": 7}}, {"name": "마", "kind": "small", "v": {"calcium": 700}}]
        self.assertEqual(F.ranked(foods, "calcium", "main"), [{"name": "나", "amount": "700", "pct": 100}, {"name": "가", "amount": "70", "pct": 10}])
        self.assertEqual(F.ranked(foods, "calcium", "small"), [{"name": "마", "amount": "70", "pct": 10}])   # 10g 기준
        self.assertEqual(F.measured(foods, "calcium"), 3)

    def test_amount_rounding(self):
        self.assertEqual([F.amount(v) for v in (1279.34, 13.25, 0.821, 5.0)], ["1,279", "13.3", "0.82", "5"])

    def test_data_file(self):
        foods = DATA["foods"]
        self.assertEqual(len(foods), len(C.MAIN) + len(C.SMALL))
        self.assertEqual(len({f["name"] for f in foods}), len(foods))
        by = {f["code"]: f["v"] for f in foods}
        self.assertEqual((by[1580]["vitamin-c"], by[2556]["zinc"], by[565]["calcium"], by[2119]["omega-3"]), (122.62, 18.0, 64.0, 2400.0))   # 엑셀 원문과 대조한 값
        self.assertFalse(any(i in by[c] for c, i in C.EXCLUDE))
        self.assertNotIn("chromium", F.FOOD_DV)

    def test_notes_match_upper_limits(self):
        up = {x["id"]: x["dosage"]["upper"] for x in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        self.assertIn("2.4mg", up["iodine"])
        self.assertIn("0.4mg", up["selenium"])
        self.assertIn("(2.4mg)", F.NOTES["iodine"]); self.assertIn("(0.4mg)", F.NOTES["selenium"])

    def test_values_are_shown_in_mg(self):
        self.assertEqual([F.amount(1279, "㎍"), F.amount(13.25, "㎍ RAE"), F.amount(2.4, "㎍"), F.amount(5, "mg")], ["1.279", "0.0133", "0.0024", "5"])
        self.assertEqual([F.shown_dv(i) for i in ("vitamin-a", "vitamin-b12", "zinc")], [(0.7, "mg RAE"), (0.0024, "mg"), (8.5, "mg")])
        up = {x["id"]: x["dosage"]["upper"] for x in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        self.assertIn("0.4mg", up["selenium"])
        v = {f["name"]: f["v"] for f in DATA["foods"]}
        self.assertTrue(0.4 < v["브라질너트"]["selenium"] / 10 / 400 < 0.5)
        self.assertTrue(v["미역(말린 것)"]["iodine"] / 10 / 2400 > 0.5)

    def test_pages(self):
        hub = (ROOT / B.NUTRIENT_FOODS_PATH).read_text(encoding="utf-8")
        self.assertIn(B.NUTRIENT_FOODS_PATH, B.STATIC_PAGES)
        self.assertIn(DATA["_meta"]["source"], hub)
        for i in F.ORDER:
            self.assertIn(f'href="i/{i}#sec-foods"', hub)
            page = (ROOT / f"i/{i}.html").read_text(encoding="utf-8")
            self.assertIn('id="sec-foods"', page)
            self.assertIn(DATA["_meta"]["source"], page)
        self.assertNotIn('id="sec-foods"', (ROOT / "i/chromium.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
