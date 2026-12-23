"""형태 비교·궁합·통계 페이지의 신고 자료 집계 검증."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from combo_facts import AVOID_PAIRS, FORM_FACT_SLUGS, _months, amount_pairs, avoid_rows, form_facts, pick_years, sizes, together  # noqa: E402

BY = {i["id"]: i for i in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
PAIRS = json.loads((ROOT / "data/interactions.json").read_text(encoding="utf-8"))["pairs"]


def page(name):
    return (ROOT / f"{name}.html").read_text(encoding="utf-8")


class ComboFactTests(unittest.TestCase):
    def test_years_skip_sparse_ones(self):
        ps = [{"registeredAt": f"{y}-01-01"} for y in (2022, 2023, 2024, 2025, 2026) for _ in range(100)] + [{"registeredAt": "2027-01-01"}] * 5
        self.assertEqual(pick_years(ps), ["2022", "2024", "2026"])

    def test_form_facts_shares_and_skew(self):
        ps = [{"id": f"{y}{i}", "registeredAt": f"{y}-01-01", "company": "가" if i < 50 else f"회사{i}"} for y in (2024, 2026) for i in range(100)]
        forms = [("분말", {p["id"] for p in ps if p["registeredAt"] < "2025" and int(p["id"][4:]) >= 80 or p["registeredAt"] > "2025" and int(p["id"][4:]) < 60}), ("캡슐", {"202499"})]
        r = form_facts("vitamin-c-forms", "vitamin-c", ps, forms)
        self.assertEqual(r["rows"][0]["shares"], [20, 60])
        self.assertEqual(r["skew"], {"label": "분말", "year": "2026", "n": 60, "top": 50})
        self.assertEqual(r["unknown"], 200 - 80)
        self.assertIsNone(form_facts("iron-forms", "iron", ps, forms))

    def test_months(self):
        self.assertEqual([_months(x) for x in ("제조일로부터 18개월까지", "2년", "", None, "별도 표기")], [18, 24, None, None, None])

    def test_together_groups_b_vitamins_and_skips_multivitamin_and_export(self):
        ps = [{"name": "a", "ingredients": ["vitamin-b1", "vitamin-b6", "zinc"]}, {"name": "수출용", "ingredients": ["zinc", "iron"]}, {"name": "b", "ingredients": ["multivitamin", "zinc", "iron"]}]
        self.assertEqual(together(ps, BY), {"total": 1, "rows": [{"pair": ("vitamin-b-complex", "zinc"), "n": 1}]})
        self.assertEqual(sizes(ps, BY), {"total": 2, "rows": [{"label": "2~4종", "n": 2, "pct": 100}]})

    def test_amount_pairs(self):
        a = lambda i, v, d=True: {"id": i, "amount": v, "unit": "mg", "daily": d}
        r = amount_pairs([{"amounts": [a("zinc", 8.5), a("vitamin-c", 100)]}] * 2 + [{"amounts": [a("zinc", 8.5), a("vitamin-c", 100, False)]}, {"amounts": [a("vitamin-b1", 1), a("vitamin-b6", 1)]}], BY)
        self.assertEqual(r, [{"pair": ("vitamin-c", "zinc"), "n": 2, "mode": ((100, "mg"), (8.5, "mg")), "mode_pct": 100}])

    def test_avoid_pairs_are_registered_cautions(self):
        self.assertEqual(len(avoid_rows([], PAIRS, BY)["rows"]), len(AVOID_PAIRS))

    def test_magnesium_hydroxide_is_not_oxide(self):
        f = next(x for x in json.loads((ROOT / "data/form-compares.json").read_text(encoding="utf-8"))["items"] if x["slug"] == "magnesium-forms")["forms"][0]
        self.assertIsNone(re.search(f["match"], "수산화마그네슘"))
        self.assertIsNotNone(re.search(f["match"], "비타민, 산화마그네슘"))

    def test_pages(self):
        for name, sid in [(f"compare/{s}", "trend") for s in FORM_FACT_SLUGS] + [("compatibility", "sec-facts"), ("compatibility-chart", "together"), ("amount-stats", "pairs"), ("guide/do-not-take-together", "facts")]:
            m = re.search(rf'<section id="{sid}".*?</section>', page(name), re.S)
            self.assertIsNotNone(m, name)
            self.assertNotRegex(m[0], r"None|1위|최고|인기 |추천", name)
        self.assertNotIn('id="trend"', page("compare/iron-forms"))


if __name__ == "__main__":
    unittest.main()
