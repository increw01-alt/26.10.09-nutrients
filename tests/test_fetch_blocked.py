"""scripts/fetch_blocked.py — 해외직구 반입차단 목록 수집 규칙과 나라별 상한섭취량 표 (가짜 응답, 네트워크 없음)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as B  # noqa: E402
import fetch_blocked as F  # noqa: E402


class NameTests(unittest.TestCase):
    def test_latin_names(self):
        self.assertEqual(F.latin_names("Guggul(resin)", "Guggulsterones, Commiphora mukul"), ["Guggul", "Guggulsterones", "Commiphora mukul"])
        self.assertEqual(F.latin_names("Demethyltadalafil", "노르타다라필(Nortadalafil)"), ["Demethyltadalafil", "Nortadalafil"])
        self.assertEqual(F.latin_names("Dinitrophenol", "DNP, 2,4-DNP"), ["Dinitrophenol", "DNP", "2,4-DNP"])
        self.assertEqual(F.latin_names("Echinacea spp.", ""), ["Echinacea"])
        self.assertEqual(F.latin_names("Konjac/Glucomannan", ""), ["Konjac", "Glucomannan"])
        self.assertEqual(F.latin_names("-", "콜라겐, 젤라틴 등"), [])


class FetchTests(unittest.TestCase):
    ROWS = [{"block_raw_irdnt_seq": str(i), "appn_rels_dvs": "N" if i == 2 else "Y", "raw_irdnt_nm": f"성분{i}", "raw_irdnt_eng_nm": f"Name{i}", "appn_dt": "2026-01-0%d" % (i % 9 + 1)} for i in range(150)]

    def test_pages_until_total_and_drops_released(self):
        rows = F.fetch_all(lambda d: {"total_cnt": 150, "infoList": self.ROWS[(d["start_idx"] - 1) * 100:d["start_idx"] * 100]})
        items = F.build(rows)
        self.assertEqual((len(rows), len(items)), (150, 149))
        self.assertNotIn("성분2", [i["ko"] for i in items])

    def test_partial_response_is_an_error(self):
        with self.assertRaises(ValueError):
            F.fetch_all(lambda d: {"total_cnt": 150, "infoList": self.ROWS[:100] if d["start_idx"] == 1 else []})


class SiteTests(unittest.TestCase):
    def test_collected_file(self):
        d = json.loads((ROOT / "data/blocked.json").read_text(encoding="utf-8"))
        self.assertEqual(d["_meta"]["total"], len(d["items"]))
        self.assertIn("L-citrulline", next(i for i in d["items"] if i["ko"] == "시트룰린")["names"])

    def test_upper_limits_page(self):
        self.assertIn("upper-limits.html", B.STATIC_PAGES)
        html = (ROOT / "upper-limits.html").read_text(encoding="utf-8")
        for r in json.loads((ROOT / "data/upper-limits.json").read_text(encoding="utf-8"))["items"]:
            self.assertIn(f'href="i/{r["id"]}"', html)
        self.assertIn("국내에서는 한국 기준을 먼저", html)
        self.assertIn("../upper-limits", (ROOT / "i/zinc.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
