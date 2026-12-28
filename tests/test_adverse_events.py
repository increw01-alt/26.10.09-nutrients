import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402

DATA = json.loads((ROOT / "data/adverse-events.json").read_text(encoding="utf-8"))
BY_ID = {i["id"]: i for i in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}


class AdverseEventsTests(unittest.TestCase):
    def test_totals_match_source(self):   # 식약처 2024년 12월 공개용 파일의 합계와 대조
        self.assertEqual({y["year"]: y["total"] for y in DATA["years"]}, {2018: 964, 2019: 1132, 2020: 1196, 2021: 1344, 2022: 1117, 2023: 1434, 2024: 2316})
        self.assertEqual(sum(DATA["symptoms"].values()), 3616)
        self.assertEqual(sum(DATA["care"].values()), 2316)
        got = [r["2024"] for r in DATA["types"]]
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertGreaterEqual(min(got), 50)

    def test_validate(self):
        B.validate_adverse(DATA, BY_ID)
        bad = copy.deepcopy(DATA)
        bad["years"][0]["men"] += 1
        with self.assertRaises(SystemExit):
            B.validate_adverse(bad, BY_ID)

    def test_page_keeps_caution(self):
        html = (ROOT / "adverse-events.html").read_text(encoding="utf-8")
        main = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertLess(main.index('id="caution"'), main.index('id="types"'))
        for text in ("의심되는", "위험한 순서가 아니라", "1577-2488", "2,316건"):
            self.assertIn(text, main)
        for word in ("위험 순위", "data-query", "coupang", "linkprice"):
            self.assertNotIn(word, main)


if __name__ == "__main__":
    unittest.main()
