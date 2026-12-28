import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402

DATA = json.loads((ROOT / "data/nutrient-gaps.json").read_text(encoding="utf-8"))
BY_ID = {i["id"]: i for i in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}


class NutrientGapsTests(unittest.TestCase):
    def test_values_match_source(self):   # KOSIS DT_11702_N240 2024년 화면과 대조한 값
        got = {r["name"]: (r["all"], r["men"], r["women"]) for r in DATA["items"]}
        self.assertEqual(len(got), 14)
        self.assertEqual(got["비타민C"], (73.5, 72.6, 74.4))
        self.assertEqual(got["철"], (51.7, 38.5, 66.3))
        self.assertEqual(got["칼슘"], (71.0, 70.0, 71.9))

    def test_order_excludes_other_basis(self):
        names = [r["name"] for r in B.gap_rows(DATA)]
        self.assertEqual(names[:3], ["비타민A", "비타민C", "칼슘"])
        self.assertEqual(len(names), 12)
        self.assertFalse({"에너지", "지방"} & set(names))

    def test_validate(self):
        B.validate_nutrient_gaps(DATA, BY_ID)
        with self.assertRaises(SystemExit):
            B.validate_nutrient_gaps({"items": [{"name": "x", "id": "no-such", "all": 1, "men": 1, "women": 1}]}, BY_ID)
        with self.assertRaises(SystemExit):
            B.validate_nutrient_gaps({"items": [{"name": "x", "all": 9, "men": 1, "women": 2}]}, BY_ID)

    def test_ingredient_line(self):
        core = {"gaps": DATA}
        self.assertIn("71.0%", B.nutrient_gap_line(core, "calcium"))
        self.assertIn("결핍 진단이 아닙니다", B.nutrient_gap_line(core, "iron"))
        self.assertEqual(B.nutrient_gap_line(core, "vitamin-d"), "")

    def test_page(self):
        html = (ROOT / "nutrient-gaps.html").read_text(encoding="utf-8")
        for r in B.gap_rows(DATA):
            self.assertIn(f"{r['all']}%", html)
        for s in DATA["_meta"]["sources"]:
            self.assertIn(s["url"].replace("&", "&amp;"), html)
        for word in ("치료", "예방", "결핍률"):
            self.assertNotIn(word, html.split("<main", 1)[1].split("</main>", 1)[0])


if __name__ == "__main__":
    unittest.main()
