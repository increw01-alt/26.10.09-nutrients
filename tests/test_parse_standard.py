"""scripts/parse_standard.py — 제품 기준규격에서 표시 함량을 읽는 파서. 표본은 식품안전나라 C003 공개 샘플 응답(2026-12-08)의 실제 문장."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import parse_standard as S  # noqa: E402

CALCIUM = ("1. 성상 : 녹색의 경질캅셀로 이미, 이취가 없어야 한다\n2. 대장균군 : 음성\n"
           "3. 붕해시험 : 건강기능식품공전 III.2 붕해도 시험의 캅셀제품 시험법에 따라 20분내에 붕해\n"
           "4. 칼슘 : 표시량(285.9mg/1500mg)의 80~150%\n5. 비타민B1 : 표시량(1.875mg/1500mg)의 80~180%\n"
           "6. 비타민C : 표시량(49.5mg/1500mg)의 80~150%\n7. 판토텐산 칼슘 : 표시량(4.5mg/1500mg)의 80~180%\n8. 나이아신 : 표시량(13.5mg/1500mg)의 80~150%")
GINSENG = ("1. 성상 : 미황색의 홍삼분말이 충전된 캡슐로 이미, 이취가 없어야 함\n2. 진세노사이드 Rg1, Rb1 및 Rg3 의 합 : 표시량(9.0mg/2.25g)의 80% 이상\n3. 대장균군 : 음성")
PROBIOTIC = "1)성상 : 고유의 색택과 향미를 가지며 이미, 이취가 없어야 함\n2)프로바이오틱스수 : 100,000,000 cfu/g 이상\n3)대장균 : 음성"
IDS = {S.norm_label(k): v for k, v in {"칼슘": "calcium", "비타민C": "vitamin-c", "비타민 B1": "vitamin-b1", "나이아신": "niacin"}.items()}


class ParseStandardTests(unittest.TestCase):
    def test_reads_labelled_amount_lines_only(self):
        rows = S.parse_standard(CALCIUM)
        self.assertEqual([r["label"] for r in rows], ["칼슘", "비타민B1", "비타민C", "판토텐산 칼슘", "나이아신"])
        self.assertEqual(rows[0], {"label": "칼슘", "amount": 285.9, "unit": "mg", "per": 1500.0, "perUnit": "mg"})

    def test_gram_denominator_and_long_label(self):
        rows = S.parse_standard(GINSENG)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["amount"], rows[0]["unit"], rows[0]["per"], rows[0]["perUnit"]), (9.0, "mg", 2.25, "g"))

    def test_skips_what_it_cannot_sum(self):
        self.assertEqual(S.parse_standard(PROBIOTIC), [])                                         # CFU 는 읽지 않는다
        self.assertEqual(S.parse_standard("3. 비타민E : 표시량(11mg α-TE/600mg)의 80~150%"), [])    # 수식어가 붙은 단위
        self.assertEqual(S.parse_standard("3. 칼슘 : 표시량(900mg/600mg)의 80~150%"), [])           # 함량이 기준량보다 큼
        self.assertEqual(S.parse_standard(""), []); self.assertEqual(S.parse_standard(None), [])

    def test_units_and_thousands(self):
        rows = S.parse_standard("1) 비타민D : 표시량(25μg/1,000mg)의 80~180%\n2) 비타민A : 표시량(700 mcg / 1000 ㎎) 의 80~150%")
        self.assertEqual([(r["amount"], r["unit"], r["per"], r["perUnit"]) for r in rows], [(25.0, "㎍", 1000.0, "mg"), (700.0, "㎍", 1000.0, "mg")])

    def test_duplicate_label_keeps_first(self):
        rows = S.parse_standard("1. 아연 : 표시량(8.5mg/500mg)의 80~150%\n2. 아연 : 표시량(10mg/500mg)의 80~150%")
        self.assertEqual([r["amount"] for r in rows], [8.5])


class DailyMassTests(unittest.TestCase):
    def test_times_count_unit_mass(self):
        self.assertEqual(S.daily_mass_mg("1일 3회, 1회2캡슐(250mg/1캡슐) 식전 또는 식후에 물과 함께 섭취"), 1500)
        self.assertEqual(S.daily_mass_mg("1일 1회, 1회 2정(1g/정)을 물과 함께 섭취"), 2000)

    def test_unknown_when_anything_is_missing_or_ranged(self):
        self.assertIsNone(S.daily_mass_mg("1일 3회, 1회 3캡슐을 물과 함께 섭취"))            # 1개 중량 없음
        self.assertIsNone(S.daily_mass_mg("1일 1~2회, 1회 2정(500mg/1정)"))                 # 범위
        self.assertIsNone(S.daily_mass_mg("1일 1회, 1회 1포를 식후에 물이나 음용수와 함께 섭취"))
        self.assertIsNone(S.daily_mass_mg("1일 2회, 1회 1정(500mg/1캡슐)"))                 # 단위가 서로 다름
        self.assertIsNone(S.daily_mass_mg(None))


class ProductAmountTests(unittest.TestCase):
    def test_daily_only_when_denominator_equals_daily_mass(self):
        rows = S.product_amounts(CALCIUM, "1일 3회, 1회 2캡슐(250mg/1캡슐) 식전 또는 식후에 물과 함께 섭취", IDS)
        self.assertTrue(all(r["daily"] for r in rows))
        self.assertEqual({r["label"]: r.get("id") for r in rows}, {"칼슘": "calcium", "비타민B1": "vitamin-b1", "비타민C": "vitamin-c", "판토텐산 칼슘": None, "나이아신": "niacin"})

    def test_not_daily_when_intake_unreadable_or_different(self):
        self.assertFalse(S.product_amounts(GINSENG, "1일 3회, 1회 3캡슐을 물과 함께 섭취", IDS)[0]["daily"])
        self.assertFalse(S.product_amounts(CALCIUM, "1일 1회, 1회 2캡슐(250mg/1캡슐)", IDS)[0]["daily"])   # 500mg ≠ 1500mg — 환산하지 않는다

    def test_label_table_drops_ambiguous_names(self):
        t = S.build_label_ids([{"id": "a", "name": "가르시니아 (HCA)", "aliases": ["HCA"]}, {"id": "b", "name": "다른 것", "aliases": ["HCA"]}])
        self.assertEqual(t.get(S.norm_label("가르시니아")), "a")
        self.assertNotIn(S.norm_label("HCA"), t)


if __name__ == "__main__":
    unittest.main()
