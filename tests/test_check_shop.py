"""쇼핑 페이지 상품 점검(scripts/check_shop.py) — 네트워크 없이 판정과 보고서."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_shop as C  # noqa: E402

PAGE = '<meta property="og:title" content="[특가] 마그네슘 맥스 1박스"/><button type="button" class="btn_buy">구매하기</button>'


class CheckShopTests(unittest.TestCase):
    def test_judge_page(self):
        self.assertEqual(C.judge_page("마그네슘 맥스", 200, PAGE), "")
        self.assertIn("없습니다", C.judge_page("마그네슘 맥스", 404, ""))
        self.assertIn("다릅니다", C.judge_page("하루유산균19", 200, PAGE))
        self.assertIn("구매하기", C.judge_page("마그네슘 맥스", 200, PAGE.replace("구매하기", "일시품절")))
        self.assertIn("구매하기", C.judge_page("마그네슘 맥스", 200, PAGE.replace("<button", "<!--<button") + "-->"))

    def test_blocked_or_failed_is_not_reported_as_sold_out(self):
        for st in (0, 403, 503):
            self.assertTrue(C.judge_page("마그네슘 맥스", st, "").startswith("?"))
            self.assertTrue(C.judge_photo(st, "").startswith("?"))
        self.assertTrue(C.judge_page("마그네슘 맥스", 200, "<html></html>").startswith("?"))

    def test_judge_photo(self):
        self.assertEqual(C.judge_photo(200, "image/webp"), "")
        self.assertEqual(C.judge_photo(200, "text/html"), "사진이 없습니다")
        self.assertEqual(C.judge_photo(404, "text/html"), "사진이 없습니다")

    def test_run_never_requests_11st_pages_or_affiliate_links(self):
        asked = []

        class Session:
            def get(self, url, timeout):
                asked.append(url)
                raise OSError
        data = C.read_json(C.DATA_DIR / "shop-ranking.json")
        rows = C.run(Session(), data, pause=0)
        self.assertEqual(len(rows), len(data["partner"]) * 2 + sum(len(g["items"]) for g in data["groups"]))
        self.assertFalse([u for u in asked if "app.ac" in u or "www.11st.co.kr" in u or "linkprice" in u])
        report = C.render_report(rows)
        self.assertIn(f"바꿔야 할 것 0건 · 확인하지 못함 {len(rows)}건", report)
        self.assertIn("11번가", report)


if __name__ == "__main__":
    unittest.main()
