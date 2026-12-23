"""핵심 가이드의 신고 자료 집계 검증."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from guide_facts import FACT_GUIDES, FUNCTION_GUIDES, INTAKE, claims, drug_rows, function_rows, mention_rules, multivitamin_rows  # noqa: E402

BY = {i["id"]: i for i in json.loads((ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
RULES = mention_rules((ROOT / "assets/js/drugmentions.js").read_text(encoding="utf-8"))


class GuideFactTests(unittest.TestCase):
    def test_claims_ignore_look_alikes(self):
        self.assertTrue(claims(FUNCTION_GUIDES["immunity"], "면역력 증진에 도움"))
        self.assertFalse(claims(FUNCTION_GUIDES["immunity"], "면역 과민반응에 의한 피부 상태 개선"))
        self.assertFalse(claims(FUNCTION_GUIDES["fatigue"], "눈의 피로도 개선에 도움"))
        self.assertTrue(claims(FUNCTION_GUIDES["fatigue"], "피로 개선에 도움"))

    def test_function_rows(self):
        p = {"function": "수면의 질 개선에 도움을 줄 수 있음", "rawMaterials": "미강주정추출물, 산화마그네슘", "ingredients": ["magnesium"]}
        q = {"function": "수면의 질 개선", "rawMaterials": "", "ingredients": ["lactium", "magnesium"]}
        r = function_rows("sleep", [p] * 3 + [q] * 4 + [{"function": "뼈", "ingredients": ["lactium"]}], BY, ["magnesium", "lactium"])
        self.assertEqual((r["total"], [(x["name"], x["n"]) for x in r["rows"]]), (7, [(BY["lactium"]["name"], 4), ("미강주정추출물", 3)]))
        self.assertEqual(r["others"], ["magnesium"])   # 수면 기능성이 인정된 원료가 아니다

    def test_extra_materials_match_official_source(self):
        mats = json.loads((ROOT / "data/materials.json").read_text(encoding="utf-8"))["items"]
        for slug, spec in FUNCTION_GUIDES.items():
            self.assertLessEqual(set(INTAKE[slug]), set(BY), slug)
            for name, _, no, intake in spec["extra"]:
                hit = [m for m in mats if re.search(rf"(?<!\d){no}(?!\d)", str(m.get("recognitionNo"))) and claims(spec, m["function"])]
                self.assertTrue(hit, f"{slug} {name} {no}")
                num = re.search(r"[\d,.]+", intake)[0]
                src = " ".join(str(m["intake"]) for m in hit)
                self.assertTrue(num in src or f"{num},000" in src, f"{name}: {intake} / {src}")

    def test_multivitamin_rows(self):
        a = lambda i, v, u="mg": {"id": i, "amount": v, "unit": u, "daily": True}
        ps = [{"ingredients": ["multivitamin"], "amounts": [a("zinc", 8.5), a("vitamin-d", 10, "㎍")]}, {"ingredients": ["multivitamin"], "amounts": [a("zinc", 8.5)]}, {"ingredients": ["zinc"], "amounts": [a("zinc", 30)]}]
        r = multivitamin_rows(ps, BY)
        self.assertEqual((r["total"], r["rows"][0]["id"], r["rows"][0]["pct"], r["rows"][0]["mode"]), (2, "zinc", 100, 8.5))

    def test_drug_quotes_are_verbatim(self):
        self.assertEqual(len(RULES), 11)
        ok = "칼슘 함유제제와 함께 복용하지 마십시오."
        r = drug_rows([{"cls": "해열.진통.소염제", "interaction": f"다른 약과 상의하십시오.\n{ok}"}] * 3 + [{"interaction": "탄산마그네슘과 함께 섞지 마십시오."}] * 5 + [{"interaction": ""}], BY, RULES)
        self.assertEqual(r, {"total": 8, "rows": [{"id": "calcium", "n": 3, "quote": ok, "cls": "해열·진통·소염제"}]})

    def test_pages(self):
        for s in FACT_GUIDES:
            html = (ROOT / f"guide/{s}.html").read_text(encoding="utf-8")
            m = re.search(r'<section id="facts".*?</section>', html, re.S)
            self.assertIsNotNone(m, s)
            self.assertNotRegex(m[0], r"None|1위|최고|추천", s)
            self.assertIn('href="#facts"', html, s)
        self.assertNotIn('id="facts"', (ROOT / "guide/stress.html").read_text(encoding="utf-8"))

    def test_vitamin_d_is_not_called_immune_function(self):
        self.assertNotIn("면역", BY["vitamin-d"]["mfdsFunction"])
        self.assertNotIn("비타민D·아연(정상적인 면역기능에 필요)", (ROOT / "data/guides.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
