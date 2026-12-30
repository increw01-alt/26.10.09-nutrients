"""scripts/fetch_recalls.py — 회수·판매중지(I0490)에서 건강기능식품만 고르는 규칙 (가짜 클라이언트, API 호출 없음)."""
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")
import fetch_recalls as R  # noqa: E402
import build_site as B  # noqa: E402


def row(seq, name, kind="가공식품", cat="과.채가공품", no="", created="2026-12-04 16:04:42.616924", **kw):
    base = {"RTRVLDSUSE_SEQ": seq, "PRDTNM": name, "PRDLST_TYPE": kind, "PRDLST_CD_NM": cat, "PRDLST_REPORT_NO": no, "CRET_DTM": created,
            "BSSHNM": "회사", "RTRVLPRVNS": "기준 규격 부적합", "RTRVL_GRDCD_NM": "3등급", "MNFDT": "2026-03-12", "DISTBTMLMT": "2028-03-11", "FRMLCUNIT": "60g"}
    base.update(kw)
    return base


class RecallTests(unittest.TestCase):
    def test_keeps_health_functional_foods_and_known_report_numbers_only(self):
        rows = [row("1", "냉동 브로콜리"), row("2", "프로바이오틱스 골드", kind="건강기능식품"), row("3", "루테인", cat="건강기능식품 > 루테인"),
                row("4", "우리 제품", no="2004001500123"), row("5", "남의 가공식품", no="1981037501946")]
        items = R.build(rows, {"2004001500123"})
        self.assertEqual({r["seq"] for r in items}, {"2", "3", "4"})
        self.assertEqual([r.get("productId") for r in items if r["seq"] == "4"], ["2004001500123"])
        self.assertNotIn("productId", [r for r in items if r["seq"] == "2"][0])

    def test_record_keeps_source_text_and_date(self):
        rec = R.build([row("9", "오메가3", kind="건강기능식품", created="2026-11-30 09:00:00.1", MNFDT="(제조일자)2026-03-12~2026-09-22")], set())[0]
        self.assertEqual((rec["postedAt"], rec["reason"], rec["grade"], rec["made"]), ("2026-11-30", "기준 규격 부적합", "3등급", "(제조일자)2026-03-12~2026-09-22"))

    def test_dedupes_and_sorts_newest_first(self):
        rows = [row("1", "가", kind="건강기능식품", created="2026-10-01 00:00:00"), row("2", "나", kind="건강기능식품", created="2026-12-01 00:00:00"),
                row("1", "가", kind="건강기능식품", created="2026-10-01 00:00:00"), row("3", "", kind="건강기능식품")]
        self.assertEqual([r["seq"] for r in R.build(rows, set())], ["2", "1"])

    def test_fetch_all_pages_until_total(self):
        calls = []

        def fake(key, service, start, end):
            calls.append((service, start, end))
            if (start, end) == (1, 1):
                return {"total_count": "1500", "row": [{}]}
            return {"total_count": "1500", "row": [{"n": i} for i in range(start, end + 1)]}
        rows = R.fetch_all("k", fake)
        self.assertEqual(len(rows), 1500)
        self.assertEqual(calls, [("I0490", 1, 1), ("I0490", 1, 1000), ("I0490", 1001, 1500)])
        self.assertEqual(R.fetch_all("k", lambda *a: {"total_count": "0"}), [])


    def test_unchanged_list_only_moves_checked_time(self):
        import tempfile
        from unittest import mock
        rows = [row("2", "프로바이오틱스", kind="건강기능식품")]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(R, "DATA_DIR", Path(d)), mock.patch.object(R, "env", return_value="k"), \
                mock.patch.object(R.fp, "load_full_records", return_value={}), mock.patch.object(sys, "argv", ["x"]):
            def run(at, result):
                with mock.patch.object(R, "now_iso", return_value=at), mock.patch.object(R, "fetch_all", **result):
                    R.main()
                return R.read_json(Path(d) / "recalls.json")["_meta"]
            self.assertEqual([run("t1", {"return_value": rows})[k] for k in ("updatedAt", "checkedAt")], ["t1", "t1"])
            self.assertEqual([run("t2", {"return_value": rows})[k] for k in ("updatedAt", "checkedAt")], ["t1", "t2"])
            self.assertEqual(run("t3", {"side_effect": RuntimeError("끊김")})["checkedAt"], "t2")   # 실패하면 확인 시각도 그대로


class RecallsPageTests(unittest.TestCase):
    def page(self, items):
        return B.render_recalls({"_meta": {"updatedAt": "2026-12-28T16:30:02+09:00"}, "items": items}, B.site_config())

    def test_fields_and_search_text(self):
        self.assertEqual(B.recall_field("(소비기한) 2029.5.28"), "2029.5.28")
        self.assertEqual(B.recall_field("(제조일자)2026-03-12"), "2026-03-12")
        self.assertEqual((B.recall_field("데이터없음"), B.recall_field("-"), B.recall_field(None)), ("", "", ""))
        self.assertEqual(B.recall_norm("EPA&DHA 오메가-3 (주)"), "epadha오메가3주")

    def test_page_lists_all_and_links_only_known_products(self):
        rec = {"seq": "1", "name": "가<b>", "company": "나", "reportNo": "", "reason": "함량 부족", "grade": "", "category": "건강기능식품", "made": "데이터없음", "expiry": "", "unit": "", "postedAt": "2026-12-16"}
        html = self.page([rec, {**rec, "name": "다", "grade": "3등급", "reportNo": "123", "productId": "123"}])
        self.assertEqual(html.count("data-recall "), 2)
        self.assertIn("가&lt;b&gt;", html)
        self.assertEqual(html.count("product.html?id="), 1)
        self.assertEqual(html.count("회수 3등급"), 1)
        self.assertNotIn("데이터없음", html)
        self.assertIn("공개 자료에 없음", html)

    def test_page_wording(self):
        html = self.page([])
        self.assertIn("옮겨 온 목록이 없습니다", html)
        self.assertIn("회수된 적이 없다는 뜻은 아니니", html)
        self.assertNotIn("data-query", html)   # 쇼핑 버튼 없음
        self.assertIn("recalls.html", B.STATIC_PAGES)

    def test_search_rule_matches_script(self):
        js = (Path(__file__).resolve().parents[1] / "assets/js/pages/recalls.js").read_text(encoding="utf-8")
        self.assertIn(r"[\s·\-()（）.,/&]+", js)


if __name__ == "__main__":
    unittest.main()
