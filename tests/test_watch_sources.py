"""공식 자료 변경 감시(scripts/watch_sources.py) — 네트워크 없이 파싱·필터·검색어·보고서."""
import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import watch_sources as W  # noqa: E402

MFDS = '''<ul><li><div class="num">공지</div><a href="./view.do?seq=15209&amp;page=1" class="title"> 건강기능식품 기능성 원료 인정에 관한 규정 일부개정고시 </a>
<div class="winfo"><p>제개정일 | 2026-12-03</p></div></li>
<li><a href="./view.do?seq=15207&amp;page=1" class="title">식품의 기준 및 규격 <b>일부개정</b>고시</a><p>제개정일 | 2026-11-20</p></li>
<li><a href="./view.do?seq=15209&amp;page=1" class="title">건강기능식품 기능성 원료 인정에 관한 규정 일부개정고시</a><p>2026-12-03</p></li>
<li><a href="./view.do?seq=15100&amp;page=1" class="title">건강기능식품 날짜 없는 글</a></li></ul>'''
KNS = '''<tr><td class='subject notice'><a href="javascript:fn_view('171')">2025 KDRIs 기반 식사구성안...</a></td><td>2026-09-11</td></tr>
<tr><td><a href="javascript:fn_view('167')">2025 한국인 영양소 섭취기준 정오표</a></td><td>2025.12.31</td></tr>'''


class WatchSourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = W.read_json(W.CONFIG)

    def test_config_is_valid(self):
        self.assertGreaterEqual(len(self.cfg["boards"]), 4)
        for b in self.cfg["boards"]:
            self.assertTrue(b["url"].startswith("https://"), b["id"])
            self.assertEqual(re.compile(b["link"]).groups, 2, b["id"])      # (글 번호)(제목)
            self.assertIn("{id}", b["view"])
        ids = {i["id"] for i in W.read_json(W.DATA_DIR / "ingredients.json")["items"]}
        self.assertFalse((set(self.cfg["pubmed"]["skip"]) | set(self.cfg["pubmed"]["terms"])) - ids)   # 없는 성분 id 를 가리키지 않음

    def test_parse_board_reads_id_title_date_and_dedupes(self):
        link = next(b["link"] for b in self.cfg["boards"] if b["id"] == "mfds-notice")
        rows = W.parse_board(MFDS, link)
        self.assertEqual([r["id"] for r in rows], ["15209", "15207", "15100"])
        self.assertEqual(rows[0], {"id": "15209", "title": "건강기능식품 기능성 원료 인정에 관한 규정 일부개정고시", "date": "2026-12-03"})
        self.assertEqual(rows[1]["title"], "식품의 기준 및 규격 일부개정고시")
        self.assertEqual(rows[2]["date"], "")
        kns = next(b for b in self.cfg["boards"] if b["id"] == "kns-kdri")
        rows = W.parse_board(KNS, kns["link"])
        self.assertEqual([(r["id"], r["date"]) for r in rows], [("171", "2026-09-11"), ("167", "2025-12-31")])
        self.assertEqual(W.parse_board("<html>구조가 바뀐 페이지</html>", link), [])

    def test_filter_recent_by_date_and_keyword(self):
        link = next(b["link"] for b in self.cfg["boards"] if b["id"] == "mfds-notice")
        rows = W.parse_board(MFDS, link)
        got = W.filter_recent(rows, date(2026, 12, 8), 8, ["건강기능식품"])
        self.assertEqual([r["id"] for r in got], ["15209", "15100"])          # 날짜 없는 글은 놓치지 않게 남긴다
        self.assertEqual([r["id"] for r in W.filter_recent(rows, date(2026, 12, 8), 30, [])], ["15209", "15207", "15100"])
        self.assertEqual(W.filter_recent(rows, date(2027, 3, 1), 8, ["식품의 기준"]), [])

    def test_pubmed_term_and_query(self):
        self.assertEqual(W.pubmed_term({"id": "x", "en": "Bilberry Extract"}), '"Bilberry"[Title]')
        self.assertEqual(W.pubmed_term({"id": "x", "en": "Omega-3 (EPA/DHA)"}), '"Omega-3"[Title]')
        self.assertEqual(W.pubmed_term({"id": "x", "en": "Astragalus complex extract"}), '"Astragalus"[Title]')
        self.assertEqual(W.pubmed_term({"id": "folate", "en": "Folate"}, {"folate": "folate[Title]"}), "folate[Title]")
        self.assertEqual(W.pubmed_term({"id": "x"}), "")
        self.assertEqual(W.pubmed_query('"Zinc"[Title]', ["meta-analysis", "systematic review"]), '("Zinc"[Title]) AND (meta-analysis[pt] OR systematic review[pt])')
        self.assertTrue(W.pubmed_query("zinc[Title]", ["meta-analysis"], self.cfg["pubmed"]["filter"]).endswith(" AND (" + self.cfg["pubmed"]["filter"] + ")"))

    def test_report_lists_candidates_and_failures(self):
        boards = [{"label": "식약처 제·개정 고시", "url": "https://example.test/list", "rows": [{"id": "1", "title": "건강기능식품 고시", "date": "2026-12-03", "link": "https://example.test/view?seq=1"}]},
                  {"label": "빈 게시판", "url": "https://example.test/empty", "rows": []}]
        pubmed = [{"id": "zinc", "name": "아연", "items": [{"pmid": "123", "title": "Zinc review", "journal": "J", "pubdate": "2026 Dec"}]}]
        md = W.render_report(date(2026, 12, 8), 8, boards, pubmed, ["PubMed iron: timeout"])
        self.assertIn("새 공지 1건 · 새 메타분석·체계적 고찰 1건 · 확인 실패 1건", md)
        self.assertIn("- 2026-12-03 · [건강기능식품 고시](https://example.test/view?seq=1)", md)
        self.assertIn("새 글 없음 — [목록](https://example.test/empty)", md)
        self.assertIn("[Zinc review](https://pubmed.ncbi.nlm.nih.gov/123/)", md)
        self.assertIn("'변경 없음'이 아닙니다", md)
        self.assertIn("자동으로 바뀌지 않으며", md)

    def test_requests_carry_no_personal_info(self):
        src = Path(W.__file__).read_text(encoding="utf-8")
        self.assertNotIn("email", src.replace("이메일", "").lower())          # NCBI email 파라미터·연락처를 넣지 않는다
        self.assertNotIn("@", W.USER_AGENT + W.NCBI_TOOL)


if __name__ == "__main__":
    unittest.main()
