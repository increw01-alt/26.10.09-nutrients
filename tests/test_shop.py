"""쇼핑 페이지(shop.html) — 제휴 상품의 표시사항만 싣는다"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402

HTML = (ROOT / "shop.html").read_text(encoding="utf-8")
MAIN = re.search(r'<main id="main">.*?</main>', HTML, re.S)[0]


class ShopTests(unittest.TestCase):
    def test_disclosure_comes_before_the_title(self):
        self.assertLess(MAIN.index("[광고] 링크로 구매하시면 수수료를 받아"), MAIN.index("<h1"))

    def test_product_links_are_sponsored(self):
        links = re.findall(r'<a class="shop-go"[^>]*>', MAIN)
        self.assertTrue(links)
        for a in links:
            self.assertIn('rel="sponsored nofollow noopener"', a)
            self.assertIn('data-shop="', a)   # 클릭 집계(affiliate.js)
            self.assertIn("assets/js/affiliate.js", HTML)
            self.assertRegex(a, r'href="https://[^"]*linkprice\.com/')   # 관리자에서 변환한 제휴 링크 — 일반 주소면 고지 문구가 사실과 달라진다

    def test_label_text_only(self):
        """추천·후기·순위·가격과 질병 표현을 넣지 않는다"""
        self.assertNotRegex(MAIN, r"추천|후기|순위|1위|최저가|할인|\d원|완치|개선|효과")
        self.assertIn("질병의 예방 및 치료를 위한 의약품이 아닙니다", MAIN)

    def test_not_indexed_and_hidden_in_app(self):
        self.assertIn("noindex", HTML)
        self.assertNotIn("shop.html", B.STATIC_PAGES)
        self.assertNotIn("shop.html", [h for h, _ in B.footer_nav_links()])
        self.assertIn('class="shop-item app-hide"', MAIN)
        js = (ROOT / "assets/js/layout.js").read_text(encoding="utf-8")
        self.assertIn("n.ad && window.AppBridge && window.AppBridge.hideShopping()", js)

    def test_notices_agree(self):
        for f in ("assets/js/config.js", "about.html", "compatibility.html"):
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertIn("'쇼핑' 메뉴의 링크로 구매하시면 사이트가 수수료를 받습니다", text, f)
            self.assertNotIn("이 버튼으로 구매하셔도 사이트가 받는 수수료는 없습니다", text, f)


if __name__ == "__main__":
    unittest.main()
