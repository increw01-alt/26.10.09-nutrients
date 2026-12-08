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


if __name__ == "__main__":
    unittest.main()
