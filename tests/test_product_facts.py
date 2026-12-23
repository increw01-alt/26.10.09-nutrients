"""핵심 성분 페이지의 신고 제품 집계 검증."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from product_facts import FACT_IDS, make_bins, product_facts, times_per_day  # noqa: E402


def prod(ing, amounts=(), **kw):
    return {"name": "제품", "shape": "정", "intake": "1일 1회, 1회 1정", "function": "", "ingredients": ing, "amounts": list(amounts), **kw}


def amt(iid, v, unit="mg", daily=True, label="x"):
    return {"id": iid, "label": label, "amount": v, "unit": unit, "daily": daily}


BY = {"vitamin-c": {"name": "비타민 C", "dosage": {"limit": {"mg": 2000}}}, "omega-3": {"name": "오메가3"}, "red-ginseng": {"name": "홍삼"}, "collagen": {"name": "콜라겐"}, "zinc": {"name": "아연"}}


class BinTests(unittest.TestCase):
    def test_bins_do_not_overlap_and_cover_everything(self):
        vals = [30, 99, 100, 100, 500, 1000, 1500, 2000, 3000]
        bins = make_bins(vals, [(100, "eq"), (1000, "eq"), (2000, "le")], "mg")
        self.assertEqual([(b["label"], b["n"]) for b in bins],
                         [("100mg 미만", 2), ("100mg", 2), ("100 초과~1,000mg 미만", 1), ("1,000mg", 1), ("1,000 초과~2,000mg", 2), ("2,000mg 초과", 1)])
        self.assertEqual(sum(b["n"] for b in bins), len(vals))

    def test_ge_boundary_and_empty_bins(self):
        bins = make_bins([3, 24, 25], [(3, "eq"), (10, "le"), (25, "ge")], "mg")
        self.assertEqual([(b["label"], b["n"]) for b in bins], [("3mg", 1), ("10 초과~25mg 미만", 1), ("25mg 이상", 1)])


class FactTests(unittest.TestCase):
    def test_times_per_day(self):
        self.assertEqual(times_per_day("1일 2회, 1회 1포"), 2)
        self.assertEqual(times_per_day("하루 1회 1캡슐"), 1)
        self.assertIsNone(times_per_day("1일 2~3회 섭취"))
        self.assertIsNone(times_per_day(""))

    def test_amount_facts(self):
        ps = [prod(["vitamin-c", "zinc"], [amt("vitamin-c", 100), amt("zinc", 8.5)]), prod(["vitamin-c"], [amt("vitamin-c", .1, "g")]), prod(["vitamin-c"], [amt("vitamin-c", 3, "g")], shape="분말"),
              prod(["vitamin-c"], [amt("vitamin-c", 500, daily=False)]), prod(["vitamin-c"], [amt("vitamin-c", 100)], name="비타민C 수출용")]
        e = product_facts(ps, BY)["vitamin-c"]
        a = e["amount"]
        self.assertEqual((e["total"], a["n"], a["mode"], a["mode_pct"]), (4, 3, 100, 67))   # 수출용·하루 기준 미확인은 세지 않는다
        self.assertEqual(a["limit"], {"value": 2000, "over": 1})
        self.assertEqual((a["high"]["n"], a["high"]["shape"]), (1, ("분말", 100)))
        self.assertEqual(a["co"], [("zinc", 1, 33)])

    def test_sum_labels_only(self):
        ps = [prod(["omega-3"], [amt(None, 600, label="EPA와 DHA의 합")]), prod(["omega-3"], [amt(None, 1000, label="EPA 및 DHA 함유 유지")]), prod(["omega-3"], [amt("omega-3", 70, label="DHA")]),
              prod(["red-ginseng"], [amt(None, 3, label="진세노사이드 Rg1, Rb1 및 Rg3의 합")]), prod(["red-ginseng"], [amt(None, 40, label="진세노사이드 Rg3(S와 R의 합)")]),
              prod(["ginseng"], [amt(None, 5, label="진세노사이드 Rg1, Rb1 및 Rg3의 합")])]
        f = product_facts(ps, BY)
        self.assertEqual((f["omega-3"]["amount"]["n"], f["omega-3"]["amount"]["mode"]), (1, 600))
        self.assertEqual((f["red-ginseng"]["amount"]["n"], f["red-ginseng"]["amount"]["mode"]), (1, 3))

    def test_function_share(self):
        ps = [prod(["collagen", "hyaluronic-acid"], function="피부보습에 도움을 줄 수 있음"), prod(["collagen"], function="뼈의 형성과 유지에 필요")]
        fn = product_facts(ps, BY)["collagen"]["function"]
        self.assertEqual((fn["n"], fn["pct"], fn["also"]), (1, 50, ("hyaluronic-acid", 1)))


class PageTests(unittest.TestCase):
    def test_every_core_page_has_the_section(self):
        for iid in FACT_IDS:
            html = (ROOT / f"i/{iid}.html").read_text(encoding="utf-8")
            m = re.search(r'<section id="sec-products".*?</section>', html, re.S)
            self.assertIsNotNone(m, iid)
            self.assertNotRegex(m[0], r"None|nan|최고|1위|추천", iid)   # 순위·우열을 말하지 않는다
            self.assertNotIn("affiliate", m[0], iid)
        zinc = (ROOT / "i/zinc.html").read_text(encoding="utf-8")
        n = re.search(r"하루 함량이 확인된 제품 ([\d,]+)건", zinc)[1]
        self.assertRegex((ROOT / "amount-stats.html").read_text(encoding="utf-8"), rf'id="zinc"[^>]*>.*?<td>{n}건</td>')   # 통계 페이지와 같은 수
        self.assertNotIn('id="sec-products"', (ROOT / "i/garlic.html").read_text(encoding="utf-8"))

    def test_wide_table_does_not_stretch_the_page(self):
        self.assertRegex((ROOT / "i/vitamin-b-complex.html").read_text(encoding="utf-8"), r'id="ingredient-main" class="min-w-0 ')   # 없으면 모바일에서 표가 페이지 폭을 민다


if __name__ == "__main__":
    unittest.main()
