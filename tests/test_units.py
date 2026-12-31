"""함량 단위는 mg 하나로 보인다(12-29 사용자 결정) — 데이터·생성 페이지·수집기."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import amount_stats as A  # noqa: E402
import build_site as B  # noqa: E402
import fetch_materials as M  # noqa: E402
import fetch_news as N  # noqa: E402

MICRO = re.compile(r"[㎍㎎㎏]|[μµ]g|\d\s*(?:mcg|ug\b|마이크로그램)", re.I)


class UnitTests(unittest.TestCase):
    def test_written_data_uses_mg(self):
        B.validate_units()

    def test_convert_without_rounding(self):
        self.assertEqual([A.in_mg(25, "㎍"), A.in_mg(2.4, "㎍ RAE"), A.in_mg(10, "mg")], [(0.025, "mg"), (0.0024, "mg RAE"), (10, "mg")])
        self.assertEqual([A.fmt(v) for v in (0.0024, 0.025, 1.279, 8.5, 94.5, 1000)], ["0.0024", "0.025", "1.279", "8.5", "94.5", "1,000"])
        self.assertEqual([M.tidy_intake(s) for s in ("250~400 μg", "2.4(㎍)", "1,000 mcg", "300 mg")], ["0.25~0.4 mg", "0.0024 mg", "1 mg", "300 mg"])

    def test_news_units(self):
        """기사 제목에 섞여 오는 단위 특수기호도 mg 로 저장한다."""
        self.assertEqual([N.plain_units(s) for s in ("비타민B6 50㎎ 매일", "비타민D 10㎍", "엽산 400마이크로그램", "체중 60㎏", "비타민C")],
                         ["비타민B6 50mg 매일", "비타민D 0.01 mg", "엽산 0.4 mg", "체중 60kg", "비타민C"])

    def test_pages_show_mg_only(self):
        """신고·허가된 제품 이름과 회수 사유 원문만 예외"""
        names = set()
        for p in (*(ROOT / "data/products/detail").glob("*.json"), *(ROOT / "data/drugs/detail").glob("*.json")):
            names.update(x["name"] for x in json.loads(p.read_text(encoding="utf-8"))["items"].values() if MICRO.search(x["name"])) if isinstance(json.loads(p.read_text(encoding="utf-8"))["items"], dict) else \
                names.update(x["name"] for x in json.loads(p.read_text(encoding="utf-8"))["items"] if MICRO.search(x["name"]))
        for page in (*ROOT.glob("*.html"), *(q for d in ("i", "guide", "function", "compare", "drug-guide", "term") for q in (ROOT / d).glob("*.html"))):
            if page.name == "recalls.html":
                continue
            text = page.read_text(encoding="utf-8").replace("1,000마이크로그램 = 1mg", "").replace("1,000mcg = 1mg", "")
            for n in names:
                text = text.replace(n, "")
            m = MICRO.search(text)
            self.assertIsNone(m, f"{page.relative_to(ROOT)}: {text[max(0, m.start() - 60):m.end() + 20] if m else ''}")


if __name__ == "__main__":
    unittest.main()
