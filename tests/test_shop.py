"""쇼핑 페이지(shop.html) — 제휴 상품의 표시사항만 싣는다"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402

HTML = (ROOT / "shop.html").read_text(encoding="utf-8")
MAIN = re.search(r'<main id="main">.*?</main>', HTML, re.S)[0]
ITEM = MAIN.split(B.SHOP_ITEM_START)[1]
RANK = json.loads((ROOT / "data/shop-ranking.json").read_text(encoding="utf-8"))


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
            self.assertRegex(a, r'href="https://app\.ac/\w+"')   # 관리자에서 변환한 제휴 링크 — 일반 주소면 고지 문구가 사실과 달라진다

    def test_label_text_only(self):
        """추천·후기·순위·가격과 질병 표현을 넣지 않는다"""
        self.assertNotRegex(ITEM, r"추천|후기|순위|1위|최저가|할인|\d원|완치|개선|효과")
        self.assertIn("질병의 예방 및 치료를 위한 의약품이 아닙니다", MAIN)

    def test_partner_grid(self):
        """제휴 상품 9개(3×3) — 데이터와 같고, 링크·사진 주소가 어긋나면 빌드가 멈춘다"""
        self.assertEqual(ITEM.split(B.SHOP_ITEM_END)[0], B.shop_partner_html(RANK))
        self.assertEqual(len(RANK["partner"]), 9)
        self.assertEqual(len({i["link"] for i in RANK["partner"]}), 9)
        for bad in ({"link": "https://www.wellife.co.kr/"}, {"itemId": "G1"}):
            with self.assertRaises(SystemExit):
                B.shop_partner_html({"partner": [{**RANK["partner"][0], **bad}]})

    def test_ranking_states_its_basis_and_no_claims(self):
        """많이 찾는 상품 — 기준을 밝히고, 추천·후기·가격은 넣지 않는다. 기능성은 항목 머리의 식약처 인정 문구 한 줄에만"""
        body = MAIN.split(B.SHOP_RANK_START)[1].split(B.SHOP_RANK_END)[0]
        self.assertEqual(body, B.shop_ranking_html(RANK))
        self.assertIn("Google 트렌드", body)
        self.assertIn("판매량이나 품질 순위가 아닙니다", body)
        rest = re.sub(r'<div class="shop-rank-head">.*?</div></div>', "", body)
        self.assertNotRegex(rest, r"추천|후기|최저가|할인|\d원|완치|개선|효과|도움")
        core = {i["id"]: i for i in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        for g in RANK["groups"]:
            self.assertEqual(len(g["items"]), 3, g["id"])
            self.assertNotIn("note", g)   # 빠진 이유를 설명하는 문구는 넣지 않는다
            if g["id"] == "multivitamin":
                continue
            official = re.sub(r"\s", "", json.dumps(core[g["ingredient"]]["mfdsFunction"], ensure_ascii=False))
            for word in re.findall(r"중성지질|혈행|유산균증식|유해균억제|배변활동원활|장건강|에너지이용|신경과근육기능유지|칼슘과인|뼈의형성과유지|철의흡수|세포를보호|산소운반과혈액생성|황반색소밀도를유지|눈건강", g["function"].replace(" ", "")):
                self.assertIn(word, official, g["id"])
            self.assertRegex(g["function"], r"(도움을 줄 수 있음|필요)$")

    def test_ranking_leaves_out_medicines(self):
        """의약품은 온라인 판매가 금지돼 있어 이름이 같은 품목을 넣지 않는다"""
        drugs = (ROOT / "data/drugs/names.json").read_text(encoding="utf-8").replace(" ", "")
        for g in RANK["groups"]:
            for i in g["items"]:
                self.assertNotIn('"' + i["name"].replace(" ", ""), drugs)

    def test_ranking_notice_matches_link_settings(self):
        """11번가·G마켓은 제휴, 쿠팡은 일반 검색 — 고지와 실제 링크가 같아야 한다"""
        cfg = (ROOT / "assets/js/config.js").read_text(encoding="utf-8")
        self.assertIn("11번가·G마켓 버튼은 링크프라이스 제휴 링크이며, 구매하시면 사이트가 수수료를 받습니다", MAIN)
        self.assertIn("쿠팡 버튼은 일반 검색 링크라 수수료가 없습니다", MAIN)
        self.assertEqual(len(re.findall(r"enabled: false", cfg)), 2)
        for x in [i for g in RANK["groups"] for i in g["items"]]:
            self.assertEqual(set(x["links"]), {"11st", "gmarket"}, x)

    def test_ranking_links_and_photos(self):
        """사진은 연결된 상품의 것이고, 제휴 링크는 변환된 주소로 서로 겹치지 않으며 sponsored 표시가 있다"""
        shots = re.findall(r'<a class="shop-shot"[^>]*>', MAIN)
        items = [i for g in RANK["groups"] for i in g["items"]]
        self.assertEqual(len(shots), len(items))
        for a in shots:
            self.assertIn('rel="sponsored nofollow noopener"', a)
        urls = [u for x in items for u in x["links"].values()]
        self.assertEqual(len(urls), len(set(urls)))
        with self.assertRaises(SystemExit):
            B.shop_links({"query": "q", "links": {"11st": "https://www.11st.co.kr/products/1"}}, "x")
        with self.assertRaises(SystemExit):
            B.shop_shot({**items[0], "st11Id": 1234567})

    def test_not_indexed_and_hidden_in_app(self):
        self.assertIn("noindex", HTML)
        self.assertNotIn("shop.html", B.STATIC_PAGES)
        self.assertNotIn("shop.html", [h for h, _ in B.footer_nav_links()])
        self.assertIn('<div class="app-hide">\n' + B.SHOP_ITEM_START, MAIN)
        js = (ROOT / "assets/js/layout.js").read_text(encoding="utf-8")
        self.assertIn("n.ad && window.AppBridge && window.AppBridge.hideShopping()", js)

    def test_notices_agree(self):
        for f in ("assets/js/config.js", "about.html", "compatibility.html"):
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertIn("'쇼핑' 메뉴의 링크(쿠팡 제외)로 구매하시면 사이트가 수수료를 받습니다", text, f)
            self.assertNotIn("이 버튼으로 구매하셔도 사이트가 받는 수수료는 없습니다", text, f)


if __name__ == "__main__":
    unittest.main()
