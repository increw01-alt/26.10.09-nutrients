"""scripts/amount_stats.py — 신고 제품의 하루 표시 함량 통계."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import amount_stats as A  # noqa: E402

BY_ID = {"zinc": {"name": "아연", "dosage": {"limit": {"mg": 35, "label": ""}}}, "vitamin-d": {"name": "비타민 D", "dosage": {"limit": {"mg": 0.1, "label": ""}}}, "vitamin-a": {"name": "비타민 A", "dosage": {}}}


def product(amount, unit="mg", iid="zinc", daily=True, name="제품"):
    return {"name": name, "amounts": [{"label": "아연", "amount": amount, "unit": unit, "per": 500.0, "perUnit": "mg", "daily": daily, "id": iid}]}


class AmountStatsTests(unittest.TestCase):
    def test_counts_only_confirmed_daily_domestic_products(self):
        ps = [product(8.5), product(8.5), product(2.55), product(50), product(8.5, daily=False), product(8.5, name="아연(전량수출용)"), {"name": "함량 없음"}]
        st = A.amount_stats(ps, BY_ID, 1)
        z = st["items"]["zinc"]
        self.assertEqual((st["products"], st["total"], st["exported"]), (4, 5, 1))
        self.assertEqual((z["n"], z["mode"], z["mode_pct"], z["below"], z["same"], z["above"], z["minimum"], z["over_limit"]), (4, 8.5, 50, 25, 50, 25, 25, 1))

    def test_units_are_unified_and_converted_vitamins_skipped(self):
        st = A.amount_stats([product(0.025, "mg", "vitamin-d"), product(25, "㎍", "vitamin-d"), product(700, "㎍", "vitamin-a"), product(1000, "IU", "vitamin-d")], BY_ID, 1)
        self.assertEqual(st["items"]["vitamin-d"]["n"], 2)
        self.assertEqual((st["items"]["vitamin-d"]["mode"], st["items"]["vitamin-d"]["unit"], st["items"]["vitamin-d"]["over_limit"]), (25, "㎍", 0))
        self.assertNotIn("vitamin-a", st["items"])

    def test_small_samples_are_left_out_and_percent_never_hides_exceptions(self):
        self.assertEqual(A.amount_stats([product(8.5)], BY_ID)["items"], {})
        self.assertEqual((A.pct(345, 346), A.pct(1, 900), A.pct(0, 9), A.pct(9, 9)), (99, 1, 0, 100))
        self.assertEqual((A.fmt(1000.0), A.fmt(8.5), A.fmt(94.5)), ("1,000", "8.5", "94.5"))

    def test_page_states_method_and_makes_no_ranking_claims(self):
        html = (ROOT / "amount-stats.html").read_text(encoding="utf-8")
        for w in ("집계 방법과 한계", "판매량이 아닙니다", "별표 2", "2025 한국인 영양소 섭취기준", 'id="zinc"'):
            self.assertIn(w, html)
        for w in ("최고의", "추천 제품", "1위"):
            self.assertNotIn(w, html)
        self.assertIn("../amount-stats.html#zinc", (ROOT / "i/zinc.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
