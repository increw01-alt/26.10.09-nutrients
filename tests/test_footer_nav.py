"""푸터 링크가 HTML 에 들어 있는지 (스크립트를 실행하지 않는 검색 로봇용)"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402


class FooterNavTests(unittest.TestCase):
    def test_links_exist_and_cover_hubs(self):
        links = [h for h, _ in B.footer_nav_links()]
        self.assertEqual(len(links), len(set(links)))
        for h in links:
            self.assertTrue((ROOT / h).exists(), h)
        for h in ("ingredients.html", "guides.html", "news.html", "help.html", "about.html", "recalls.html", "privacy.html"):
            self.assertIn(h, links)
        self.assertNotIn("my.html", links)   # 색인하지 않는 페이지

    def test_pages_carry_the_links_with_right_root(self):
        for page, root in (("index.html", "./"), ("news.html", "./"), ("i/zinc.html", "../"), ("guide/sleep.html", "../")):
            text = (ROOT / page).read_text(encoding="utf-8")
            block = re.search(r"<!-- footer-nav:start -->(.*?)<!-- footer-nav:end -->", text, re.S)[1]
            self.assertIn(f'href="{root}help"', block, page)
            self.assertEqual(block.count("<a "), len(B.footer_nav_links()), page)
            self.assertEqual(text.count("footer-nav:start"), 1, page)
            self.assertIn(B.footer_business(), block, page)

    def test_business_info_matches_documents_without_private_items(self):
        """사업자등록증·영업신고증의 공개 항목만 — 생년월일은 넣지 않는다"""
        line = B.footer_business()
        for v in ("해피웨이브", "278-04-03457", "제2026-0311330호", "시청로 60, 803호"):
            self.assertIn(v, line)
        self.assertNotRegex(line, r"생년월일|19\d\d년")
        self.assertIn("S.business", (ROOT / "assets/js/layout.js").read_text(encoding="utf-8"))


class RefLinksTests(unittest.TestCase):
    """data/ref-pages.json 의 guides·terms 로 가이드·용어 페이지에 '관련 통계·자료' 를 넣는다"""

    def test_section_only_where_listed(self):
        self.assertIn('href="../recalls.html"', B.ref_links_section("guides", "recall-check"))
        self.assertIn('href="../adverse-events.html"', B.ref_links_section("terms", "adverse-event"))
        self.assertEqual(B.ref_links_section("guides", "sleep"), "")

    def test_unknown_slug_stops_the_build(self):
        with self.assertRaises(ValueError):
            B.validate_ref_links(set(), set())


if __name__ == "__main__":
    unittest.main()
