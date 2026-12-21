"""scripts/fetch_products.py 의 제품-성분 매칭 규칙 — 키워드 검사(kw_in)와 새 원료 규칙이 원하는 제품만 잡는지 (API 호출 없음)."""
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")
import fetch_products as P  # noqa: E402


def row(name, raw="", func=""):
    return {"PRDLST_NM": name, "RAWMTRL_NM": raw, "PRIMARY_FNCLTY": func}


class KeywordTests(unittest.TestCase):
    def test_kw_in_regex_prefix_and_boundaries(self):
        self.assertTrue(P.kw_in("re:글루타민(?!산)", "l-글루타민 분말"))
        self.assertFalse(P.kw_in("re:글루타민(?!산)", "l-글루타민산 유래 gaba 함유 분말"))
        self.assertTrue(P.kw_in("epa", "epa 및 dha 함유 유지"))
        self.assertFalse(P.kw_in("epa", "hepazone"))
        self.assertTrue(P.kw_in("비타민b1", "비타민b1 질산염"))
        self.assertFalse(P.kw_in("비타민b1", "비타민b12"))

    def test_new_herbal_rules_match_expected_products(self):
        matchers = (P.NUTRIENT_RULES, P.HERBAL_RULES)
        ids = lambda r: set(P.match_ingredients(r, matchers))  # noqa: E731
        self.assertIn("glutamine", ids(row("L-글루타민 파우더", "L-글루타민(개별인정형), 결정셀룰로스")))
        self.assertNotIn("glutamine", ids(row("가바 분말", "L-글루타민산 유래 GABA 함유 분말(개별인정형)")))
        self.assertIn("lycopene", ids(row("토마토 리코펜", "토마토추출물(개별인정형), 올리브유")))
        self.assertIn("bilberry", ids(row("눈건강 루테인빌베리", "마리골드꽃추출물(고시형), 빌베리추출물(개별인정형)")))
        self.assertIn("nattokinase", ids(row("혈행케어", "HK나토배양물(개별인정형)")))
        self.assertIn("hovenia", ids(row("간편한간", "헛개나무과병추출분말(개별인정형)")))
        self.assertIn("lactoferrin", ids(row("락토페린 300", "락토페린(우유정제단백질)(개별인정형)")))
        for iid in ("lycopene", "bilberry", "glutamine", "nattokinase", "hovenia", "lactoferrin"):
            self.assertIn(iid, P.HERBAL_RULES)


class AmountTests(unittest.TestCase):
    ROW = {"PRDLST_NM": "영양칼슘비타민", "PRDLST_REPORT_NO": "200400150011", "NTK_MTHD": "1일 3회, 1회2캡슐(250mg/1캡슐) 식전 또는 식후에 물과 함께 섭취",
           "STDR_STND": "1. 성상 : 녹색의 경질캅셀\n4. 칼슘 : 표시량(285.9mg/1500mg)의 80~150%\n2. 대장균군 : 음성",
           "RAWMTRL_NM": "가" * 2000, "IFTKN_ATNT_MATR_CN": "나" * 2000}

    def test_normalize_keeps_parsed_amounts_not_raw_standard(self):
        rec = P.normalize(self.ROW, ["calcium"], {"칼슘": "calcium"})
        self.assertEqual(rec["amounts"], [{"label": "칼슘", "amount": 285.9, "unit": "mg", "per": 1500.0, "perUnit": "mg", "daily": True, "id": "calcium"}])
        self.assertNotIn("standard", rec)
        self.assertEqual((len(rec["rawMaterials"]), len(rec["caution"])), (P.RAW_CHARS, P.CAUTION_CHARS))
        self.assertNotIn("amounts", P.normalize({"PRDLST_NM": "x", "STDR_STND": "1. 대장균군 : 음성"}, []))

    def test_rebuild_round_trip_carries_amounts(self):
        rec = P.normalize(self.ROW, ["calcium"], {"칼슘": "calcium"})
        again = P.normalize(P.item_to_row(rec), ["calcium"], {})
        self.assertEqual(again["amounts"], rec["amounts"])


class ClaimedOnlyTests(unittest.TestCase):
    def test_individual_materials_need_name_or_function_text(self):
        matchers = ({}, {k: P.HERBAL_RULES[k] for k in P.CLAIMED_ONLY})
        ids = lambda r: set(P.match_ingredients(r, matchers))  # noqa: E731
        self.assertNotIn("green-coffee-bean", ids(row("에너지 비타민", "비타민C, 그린커피빈추출물, 결정셀룰로스", "항산화 작용")))            # 부원료
        self.assertIn("green-coffee-bean", ids(row("그린컷", "그린커피빈추출물", "그린커피빈추출물 : 체지방 감소에 도움을 줄 수 있음")))
        self.assertIn("ashwagandha", ids(row("스트레스 오프 아쉬아간다")))
        self.assertIn("cranberry", ids(row("요로엔", "", "요로의 유해균 흡착 억제로 요로건강에 도움을 줄 수 있음")))
        self.assertNotIn("cranberry", ids(row("석류 크랜베리 젤리", "크랜베리농축액")))
        self.assertNotIn("guar-gum", ids(row("간 건강 정제", "밀크씨슬추출물, 구아검가수분해물(고시형)", "간 건강에 도움을 줄 수 있음")))   # 부원료
        self.assertIn("guar-gum", ids(row("식이섬유 스틱", "", "구아검/구아검가수분해물 : 배변활동 원활에 도움을 줄 수 있음")))
        self.assertNotIn("apple-polyphenol", ids(row("풋사과 농축분말 뷰티", "", "풋사과 농축분말 : 피부 보습에 도움을 줄 수 있음")))   # 다른 원료(APPLOZIN)


class RebuildIngredientTests(unittest.TestCase):
    """--rebuild 는 잘려 저장된 문구로 다시 매칭하므로, 잘린 레코드의 기존 성분 연결을 잃지 않아야 한다."""
    MATCHERS = (P.NUTRIENT_RULES, P.HERBAL_RULES)

    def rebuild(self, rec, matchers=None):
        return P.match_row(P.item_to_row(rec), matchers or self.MATCHERS)

    def saved(self, r):
        return P.normalize(r, P.match_row(r, self.MATCHERS))

    def test_truncated_function_keeps_links_in_same_order(self):
        rec = self.saved(row("올인원", "", "비타민D : " + "뼈의 형성과 유지에 필요 " * 50 + "아연 : 정상적인 면역기능에 필요, 비오틴 : 체내 에너지 생성에 필요"))
        self.assertTrue(rec["function"].endswith("…"))
        self.assertLessEqual({"zinc", "biotin"}, set(rec["ingredients"]))
        self.assertNotIn("biotin", P.match_ingredients(P.item_to_row(rec), self.MATCHERS))   # 잘린 문구만으로는 찾지 못함
        self.assertEqual(self.rebuild(rec), rec["ingredients"])

    def test_truncated_raw_materials_keep_links(self):
        rec = self.saved(row("항산화 포뮬러", "정제수, " * 400 + "비타민C(고시형)", "유해산소로부터 세포를 보호하는데 필요"))
        self.assertTrue(rec["rawMaterials"].endswith("…"))
        self.assertIn("vitamin-c", rec["ingredients"])
        self.assertEqual(self.rebuild(rec), rec["ingredients"])

    def test_untruncated_record_follows_new_rules(self):
        rec = P.normalize(row("아연 정", "산화아연", "아연 : 정상적인 면역기능에 필요"), ["zinc", "biotin"])
        self.assertEqual(self.rebuild(rec), ["zinc"])

    def test_truncated_record_gains_new_rules_and_drops_removed_ingredients(self):
        rec = P.normalize(row("아연 정", "산화아연", "아연 : 정상적인 면역기능에 필요 " * 50), ["biotin", "removed-id"])
        self.assertEqual(set(self.rebuild(rec)), {"zinc", "biotin"})

    def test_multivitamin_is_recounted_after_merge(self):
        rec = P.normalize(row("아연 정", "산화아연", "아연 : 정상적인 면역기능에 필요 " * 50), ["vitamin-a", "vitamin-d", "vitamin-e", "biotin"])
        self.assertEqual(self.rebuild(rec)[-1], "multivitamin")


if __name__ == "__main__":
    unittest.main()
