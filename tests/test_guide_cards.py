"""가이드 상단의 넘겨 보는 카드(data/guide-cards.json). 실행: python -m unittest tests.test_guide_cards -v"""
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_site as B  # noqa: E402


def to_mg(text: str) -> str:
    """'787마이크로그램' → '0.787mg'. 카드는 mg 로만 적으므로 원자료 표기를 반올림 없이 환산해 견준다."""
    if not text.endswith("마이크로그램"):
        return text
    return format((Decimal(text.removesuffix("마이크로그램").replace(",", "")) / 1000).normalize(), "f") + "mg"


class GuideCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides["by_id"] = {g["id"]: g for g in cls.guides["items"]}
        cls.cards = B.load_guide_cards({g["slug"] for g in cls.guides["items"]})
        cls.guides["cards"] = cls.cards
        ing = B.read_json(B.DATA_DIR / "ingredients.json")
        inter = B.read_json(B.DATA_DIR / "interactions.json")
        cls.core = {"by_id": {i["id"]: i for i in ing["items"]}, "categories": ing["_meta"]["categories"], "pairs": inter["pairs"], "types": inter["_meta"]["types"]}
        cls.cfg = B.site_config()

    def guide(self, slug):
        return next(g for g in self.guides["items"] if g["slug"] == slug)

    def test_cards_come_before_health_sections_and_ingredients(self):
        gd = self.guide("eye-twitch")
        html = B.render_guide(gd, self.guides, self.core, self.cfg)
        order = [html.index(x) for x in ('id="cards"', gd["sections"][0]["h2"] + "</h2>", 'id="ingredients"', 'id="combos"')]
        self.assertEqual(order, sorted(order))
        self.assertEqual(html.count('<li class="gc'), len(self.cards["eye-twitch"]))
        self.assertEqual(html.count(gd["sections"][0]["h2"] + "</h2>"), 1)   # 순서만 바뀌고 두 번 나오지 않는다
        self.assertIn('href="#cards"', html)
        self.assertIn("최종 수정 " + gd["updatedAt"], html)

    def test_guides_without_cards_are_unchanged(self):
        slug = next(x["slug"] for x in self.guides["items"] if x["slug"] not in self.cards and x["ingredients"])
        html = B.render_guide(self.guide(slug), self.guides, self.core, self.cfg)
        self.assertNotIn('id="cards"', html)
        self.assertIn("핵심 성분</h2>", html)
        g = next(x for x in self.guides["items"] if x["slug"] == slug)
        self.assertIn("최종 수정 " + (g.get("updatedAt") or self.guides["_meta"]["updatedAt"]), html)

    def test_magnesium_numbers_match_site_data(self):
        cards = json.dumps(self.cards["eye-twitch"], ensure_ascii=False)
        foods = {f["name"]: f for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        labels = {x["text"]: x["value"] for c in self.cards["eye-twitch"] for x in c.get("labels", []) if x.get("value")}
        self.assertEqual(len(labels), 5)
        for text, value in labels.items():
            hit = [f for name, f in foods.items() if text.split()[-1] in name and "magnesium" in f["v"]]
            per = 0.1 if text == "호박씨" else 1
            self.assertIn(value, {f"{f['v']['magnesium'] * per:.0f}mg" for f in hit}, text)
        self.assertIn("350mg", cards)
        self.assertEqual(self.core["by_id"]["magnesium"]["dosage"]["limit"]["mg"], 350)

    def test_mouth_ulcer_numbers_match_site_data(self):
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        ids = {"철": ("iron", "mg"), "B12": ("vitamin-b12", "마이크로그램"), "엽산": ("folate", "마이크로그램")}
        labels = [x for c in self.cards["mouth-ulcer"] for x in c.get("labels", []) if "\n" in x["text"]]
        self.assertEqual(len(labels), 5)
        for x in labels:
            food, nutrient = x["text"].strip().replace("\n", " ").rsplit(" ", 1)   # 음식 이름 뒤가 영양소
            key, unit = ids[nutrient]
            value = next(v[key] for name, v in foods.items() if name.startswith(food + "("))
            self.assertEqual(x["value"], to_mg(f"{value:.1f}{unit}" if value < 10 else f"{value:.0f}{unit}"), food)
        rows = dict(next(c["rows"] for c in self.cards["mouth-ulcer"] if c.get("rows")))
        self.assertIn("0.0024mg", rows["비타민B12"])
        self.assertIn("0.0024mg", self.core["by_id"]["vitamin-b12"]["dosage"]["daily"])
        for part in ("남", "8mg", "여", "12mg"):
            self.assertIn(part, rows["철"])
            self.assertIn(part, self.core["by_id"]["iron"]["dosage"]["daily"])

    def test_food_and_upper_limit_numbers_match_site_data(self):
        """손발 저림·피로·피부 카드의 음식 함량, B6 상한, 원료 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        ids = {"B1": ("vitamin-b1", "mg", 2), "철": ("iron", "mg", 1)}
        whole = {"numbness": ("vitamin-b12", "마이크로그램"), "skin-health": ("vitamin-c", "mg")}
        for slug in ("numbness", "fatigue", "skin-health"):
            labels = self.cards[slug][4]["labels"]
            self.assertEqual(len(labels), 5)
            for x in labels:
                food, _, nutrient = x["text"].strip().partition("\n")
                key, unit, digits = ids[nutrient] if nutrient else (*whole[slug], None)
                value = next(v[key] for name, v in foods.items() if name.split("(")[0] == food and key in v)
                digits = (1 if value < 10 else 0) if digits is None else digits
                self.assertEqual(x["value"], to_mg(f"{value:.{digits}f}{unit}"), f"{slug} {food}")
        b6 = next(x for x in B.read_json(B.DATA_DIR / "upper-limits.json")["items"] if x["id"] == "vitamin-b6")
        self.assertEqual([x["value"] for x in self.cards["numbness"][2]["labels"]], [b6["kr"], b6["eu"]])
        daily = lambda i: self.core["by_id"][i]["dosage"]["daily"]
        rows = {a: b for slug in ("numbness", "fatigue", "skin-health") for a, b in self.cards[slug][3]["rows"]}
        self.assertIn("0.0024mg", daily("vitamin-b12"))
        self.assertIn("0.0024mg", rows["하루 권장량"])
        for label, part, ing in (("홍삼·인삼", "3~80mg", "red-ginseng"), ("홍삼·인삼", "3~80mg", "ginseng"), ("홍경천추출물", "200~600mg", "rhodiola"), ("히알루론산", "120~240mg", "hyaluronic-acid"), ("비타민C", "100mg", "vitamin-c")):
            self.assertIn(part, rows[label])
            self.assertIn(part, daily(ing))

    def test_sleep_ingredient_amounts_match_site_data(self):
        """수면 카드의 원료별 하루 섭취량이 성분 사전과 같은지 본다."""
        rows = dict(self.cards["sleep"][3]["rows"])
        for label, part, ing in (("락티움", "5.4~8.2mg", "lactium"), ("감태추출물", "500mg", "ecklonia"), ("아쉬아간다", "120mg", "ashwagandha")):
            self.assertIn(part, rows[label])
            self.assertIn(part, self.core["by_id"][ing]["dosage"]["daily"])
        self.assertNotIn("수면", self.core["by_id"]["magnesium"]["mfdsFunction"] + self.core["by_id"]["theanine"]["mfdsFunction"])

    def test_dryness_numbers_match_site_data(self):
        """안구건조 카드의 오메가3 함량·섭취량, 비타민A 상한이 사이트 데이터와 같은지 본다."""
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        for x in self.cards["dryness"][4]["labels"]:
            value = next(v["omega-3"] for name, v in foods.items() if name.split("(")[0] == x["text"])
            self.assertEqual(x["value"], f"{value:,.0f}mg", x["text"])
        rows = dict(self.cards["dryness"][3]["rows"])
        self.assertIn("600~2,240mg", rows["오메가3"])
        self.assertIn("600~2,240mg", self.core["by_id"]["omega-3"]["dosage"]["daily"])
        self.assertIn("3mg", rows["비타민A"])
        self.assertIn("3mg RAE", self.core["by_id"]["vitamin-a"]["dosage"]["upper"])
        self.assertNotIn("유일하게", self.guide("dryness")["intro"])   # 개별인정 원료가 더 있다

    def test_hair_numbers_match_site_data(self):
        """탈모 카드의 음식 함량과 비오틴 충분섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        ids = {"아연": ("zinc", "mg"), "철": ("iron", "mg"), "비오틴": ("biotin", "마이크로그램")}
        for x in self.cards["hair-health"][4]["labels"]:
            food, nutrient = x["text"].strip().replace("\n", " ").rsplit(" ", 1)   # 음식 이름 뒤가 영양소
            key, unit = ids[nutrient]
            value = next(v[key] for name, v in foods.items() if name.split("(")[0] == food and key in v)
            self.assertEqual(x["value"], to_mg(f"{value:.1f}{unit}" if value < 10 else f"{value:.0f}{unit}"), food)
        labels = {x["text"].strip(): x["value"] for x in self.cards["hair-health"][2]["labels"]}
        daily = self.core["by_id"]["biotin"]["dosage"]["daily"]
        self.assertTrue(daily.startswith(labels["충분섭취량"]), daily)
        self.assertIn(labels["모발용 제품"], daily)
        self.assertNotIn("모발", self.core["by_id"]["biotin"]["mfdsFunction"])

    def food_value(self, name, nutrient):
        foods = B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]
        return next(f["v"][nutrient] for f in foods if f["name"].split("(")[0] == name and nutrient in f["v"])

    def test_eye_numbers_match_site_data(self):
        """눈 건강 카드의 비타민A 함량과 루테인 섭취량이 사이트 데이터와 같은지 본다."""
        for x in self.cards["eye-health"][4]["labels"]:
            self.assertEqual(x["value"], to_mg(f"{self.food_value(x['text'].strip(), 'vitamin-a'):.0f}마이크로그램"), x["text"])
        rows = dict(self.cards["eye-health"][3]["rows"])
        self.assertIn(rows["루테인"].split(", ")[1], self.core["by_id"]["lutein"]["dosage"]["daily"])
        self.assertIn("눈의 피로 개선", self.core["by_id"]["bilberry"]["mfdsFunction"])

    def test_joint_numbers_match_site_data(self):
        """관절 카드의 비타민D·칼슘 함량과 글루코사민 섭취량이 사이트 데이터와 같은지 본다."""
        ids = {"비타민D": ("vitamin-d", "마이크로그램"), "칼슘": ("calcium", "mg")}
        for x in self.cards["joint-health"][4]["labels"]:
            food, nutrient = x["text"].strip().replace("\n", " ").rsplit(" ", 1)   # 음식 이름 뒤가 영양소
            key, unit = ids[nutrient]
            self.assertEqual(x["value"], to_mg(f"{self.food_value(food, key):.0f}{unit}"), food)
        rows = dict(self.cards["joint-health"][3]["rows"])
        self.assertIn(rows["하루 섭취량"], self.core["by_id"]["glucosamine"]["dosage"]["daily"])

    def test_liver_numbers_match_site_data(self):
        """간 건강 카드의 비타민B1 함량과 원료 섭취량이 사이트 데이터와 같은지 본다."""
        for x in self.cards["liver-health"][4]["labels"]:
            food = x["text"].strip()
            self.assertAlmostEqual(float(x["value"][:-2]), self.food_value(food, "vitamin-b1"), delta=0.0051, msg=food)
        rows = dict(self.cards["liver-health"][3]["rows"])
        for name, key in (("밀크씨슬", "milk-thistle"), ("헛개나무", "hovenia")):
            self.assertIn(rows[name].split(" ")[-1], self.core["by_id"][key]["dosage"]["daily"])

    def test_immunity_numbers_match_site_data(self):
        """면역력 카드의 아연 함량·상한과 기능성 문구가 사이트 데이터와 같은지 본다."""
        for x in self.cards["immunity"][4]["labels"]:
            food = x["text"].strip()
            self.assertAlmostEqual(float(x["value"][:-2]), self.food_value(food, "zinc"), delta=0.051, msg=food)
        self.assertIn(self.core["by_id"]["zinc"]["dosage"]["upper"], self.cards["immunity"][4]["text"])
        claims = {k: self.core["by_id"][k]["mfdsFunction"] for k in ("zinc", "red-ginseng", "vitamin-c", "vitamin-d")}
        self.assertIn(dict(self.cards["immunity"][3]["rows"])["아연"], claims["zinc"])
        self.assertIn("면역력 증진", claims["red-ginseng"])
        self.assertNotIn("면역", claims["vitamin-c"] + claims["vitamin-d"])

    def test_gut_numbers_match_site_data(self):
        """장 건강 카드의 유산균 섭취량이 사이트 데이터와 같은지 본다."""
        low, high = (x["value"] for x in self.cards["gut-health"][2]["labels"])
        self.assertTrue(self.core["by_id"]["probiotics"]["dosage"]["daily"].startswith(f"{low.split()[0]}~{high}"))

    def test_cholesterol_numbers_match_site_data(self):
        """콜레스테롤 카드의 원료 섭취량이 사이트 데이터와 같은지 본다."""
        rows = dict(self.cards["cholesterol"][3]["rows"])
        for name, key in (("홍국", "red-yeast-rice"), ("식물스테롤", "phytosterol")):
            self.assertIn(rows[name].split(" ")[-1], self.core["by_id"][key]["dosage"]["daily"])

    def test_blood_sugar_numbers_match_site_data(self):
        """혈당 카드의 원료 섭취량이 사이트 데이터와 같은지 본다."""
        rows = dict(self.cards["blood-sugar"][3]["rows"])
        self.assertEqual(rows["바나바잎"], self.core["by_id"]["banaba"]["dosage"]["daily"])
        self.assertIn(rows["여주"].split(" ")[-1], self.core["by_id"]["bitter-melon"]["dosage"]["daily"])

    def test_anemia_numbers_match_site_data(self):
        """빈혈 카드의 철 함량·권장량·상한이 사이트 데이터와 같은지 본다."""
        for x in self.cards["anemia"][4]["labels"]:
            food = x["text"].strip()
            self.assertAlmostEqual(float(x["value"][:-2]), self.food_value(food, "iron"), delta=0.051, msg=food)
        rows, dose = dict(self.cards["anemia"][3]["rows"]), self.core["by_id"]["iron"]["dosage"]
        self.assertIn("남성 " + rows["성인 남성"].split(" ")[-1], dose["daily"])
        self.assertIn("여성 " + rows["성인 여성"].split(" ")[-1], dose["daily"])
        self.assertEqual(rows["상한섭취량"].split(" ")[-1], dose["upper"])

    def test_diet_cautions_match_site_data(self):
        """다이어트 카드의 주의 문구가 성분 사전의 식약처 주의사항에 근거하는지 본다."""
        text = {k: " ".join(self.core["by_id"][k]["cautions"]) for k in ("garcinia", "green-tea-extract")}
        self.assertIn("음주 피하기", text["garcinia"])
        self.assertIn("다른 건강기능식품과 함께 먹지 않기", text["garcinia"])
        self.assertIn("식사 후 섭취", text["green-tea-extract"])

    def test_menopause_numbers_match_site_data(self):
        """갱년기 카드의 칼슘 함량과 원료 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["menopause"][4]["labels"]:
            food = x["text"].strip()
            self.assertEqual(x["value"], f"{foods[food]['calcium']:.0f}mg", food)
        rows = dict(self.cards["menopause"][3]["rows"])
        self.assertIn("갱년기 여성 건강 " + rows["홍삼"].split(" ")[-1], self.core["by_id"]["red-ginseng"]["dosage"]["daily"])
        self.assertIn(rows["회화나무열매"].split(" ")[-1], self.core["by_id"]["sophora"]["dosage"]["daily"])

    def test_blood_circulation_numbers_match_site_data(self):
        """혈행 카드의 오메가3 함량과 원료 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        for x in self.cards["blood-circulation"][4]["labels"]:
            food = x["text"].strip()
            self.assertEqual(x["value"], f"{foods[food + '(구운 것)']['omega-3'] / 1000:.1f}g", food)
        rows = dict(self.cards["blood-circulation"][3]["rows"])
        self.assertIn(rows["오메가3"].split(" ")[-1], self.core["by_id"]["omega-3"]["dosage"]["daily"])
        self.assertIn(rows["은행잎"], self.core["by_id"]["ginkgo"]["dosage"]["daily"])

    def test_stress_numbers_match_site_data(self):
        """스트레스 카드의 기능성·섭취량이 사이트 데이터와 같고, 상담전화 안내가 남아 있는지 본다."""
        rows = dict(self.cards["stress"][3]["rows"])
        for name, iid in (("테아닌", "theanine"), ("홍경천", "rhodiola")):
            claim, dose = rows[name].rsplit(" ", 1)
            self.assertIn(claim, self.core["by_id"][iid]["mfdsFunction"])
            self.assertIn(dose, self.core["by_id"][iid]["dosage"]["daily"])
        self.assertIn("109", self.cards["stress"][5]["strong"])
        self.assertIn("109", json.dumps(self.guide("stress")["sections"], ensure_ascii=False))

    def test_memory_numbers_match_site_data(self):
        """기억력 카드의 비타민B12 함량과 원료 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["memory"][4]["labels"]:
            food = x["text"].strip()
            v = foods[food]["vitamin-b12"]
            self.assertEqual(x["value"], to_mg(f"{v:.1f}마이크로그램" if v < 10 else f"{v:.0f}마이크로그램"), food)
        rows = dict(self.cards["memory"][3]["rows"])
        self.assertIn("기억력 " + rows["기억력 개선"].split(" ")[-1], self.core["by_id"]["omega-3"]["dosage"]["daily"])
        self.assertEqual(rows["인지력 개선"].split(" ")[-1], self.core["by_id"]["phosphatidylserine"]["dosage"]["daily"])

    def test_bone_health_numbers_match_site_data(self):
        """뼈 건강 카드의 비타민D 함량과 칼슘·비타민D 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        names = {"연어": "연어(구운 것)", "말린 표고": "말린 표고버섯(삶은 것)", "꽁치": "꽁치(구운 것)", "고등어": "고등어(구운 것)", "달걀": "달걀(삶은 것)"}
        for x in self.cards["bone-health"][4]["labels"]:
            v = foods[names[x["text"].strip()]]["vitamin-d"]
            self.assertEqual(x["value"], to_mg(f"{v:.1f}마이크로그램" if v < 10 else f"{v:.0f}마이크로그램"), x["text"])
        rows = dict(self.cards["bone-health"][3]["rows"])
        self.assertIn(rows["칼슘"].split(" ")[-1], self.core["by_id"]["calcium"]["dosage"]["daily"])
        self.assertIn(rows["비타민D"], self.core["by_id"]["vitamin-d"]["dosage"]["daily"].replace(" IU", "IU"))

    def test_blood_pressure_numbers_match_site_data(self):
        """혈압 카드의 칼륨 함량과 원료 섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["blood-pressure"][4]["labels"]:
            food = x["text"].strip()
            self.assertEqual(x["value"], f"{foods[food]['potassium']:.0f}mg", food)
        rows = dict(self.cards["blood-pressure"][3]["rows"])
        self.assertIn(rows["코엔자임Q10"], self.core["by_id"]["coq10"]["dosage"]["daily"])
        self.assertIn(rows["마늘 분말"], self.core["by_id"]["garlic"]["dosage"]["daily"])

    def test_antioxidant_numbers_match_site_data(self):
        """항산화 카드의 셀레늄 함량과 상한섭취량이 사이트 데이터와 같은지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["antioxidant"][4]["labels"]:
            food = x["text"].strip()
            self.assertEqual(x["value"], to_mg(f"{foods[food]['selenium']:.0f}마이크로그램"), food)
        ids = {"비타민C": "vitamin-c", "비타민E": "vitamin-e", "셀레늄": "selenium"}
        for label, value in self.cards["antioxidant"][3]["rows"]:
            self.assertTrue(self.core["by_id"][ids[label]]["dosage"]["upper"].startswith(value.replace("까지", "")), label)

    def test_urinary_numbers_match_site_data(self):
        """요로 건강 카드의 크랜베리 섭취량이 성분 사전과 같은지 본다."""
        daily = self.core["by_id"]["cranberry"]["dosage"]["daily"]
        rows = dict(self.cards["urinary-health"][3]["rows"])
        self.assertIn("크랜베리추출물로서 " + rows["추출물"].replace("하루 ", ""), daily)
        self.assertIn("파크랜 크랜베리 분말로서 " + rows["파크랜 분말"].replace("하루 ", ""), daily)

    def test_gastritis_cards_send_bleeding_to_emergency(self):
        """위염 카드가 출혈 신호에 119 를 안내하고, 본문에도 같은 안내가 있는지 본다."""
        self.assertIn("119", self.cards["gastritis"][5]["strong"])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "gastritis")
        self.assertTrue(any("변이 까맣고" in s["body"] and "119" in s["body"] for s in guide["sections"]))

    def test_acne_cards_keep_zinc_claim_and_limit(self):
        """여드름 카드가 아연의 인정 기능과 상한을 적고, 본문에 항생제 간격이 있는지 본다."""
        card = self.cards["acne"][3]
        self.assertIn("35mg", card["title"])
        self.assertIn("면역기능", card["rows"][0][1])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "acne")
        self.assertTrue(any("테트라사이클린" in c and "2시간" in c for c in guide["cautions"]))

    def test_exercise_cards_match_creatine_entry(self):
        """운동 카드의 크레아틴 양이 성분 사전과 같고, 실신·가슴 통증에 119 를 안내하는지 본다."""
        cards = self.cards["exercise"]
        creatine = next(i for i in B.read_json(B.DATA_DIR / "ingredients.json")["items"] if i["id"] == "creatine")
        self.assertIn("3g", creatine["dosage"]["daily"])
        self.assertIn("3g", cards[3]["title"])
        self.assertIn("119", cards[5]["strong"])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "exercise")
        self.assertFalse(any("크레아틴·BCAA는" in t for t in guide["tips"]))

    def test_gout_cards_do_not_promise_urate_lowering(self):
        """통풍 카드가 비타민C 의 한계를 약과 견줘 적고, 본문에 관절 감염 신호가 있는지 본다."""
        card = self.cards["gout"][2]
        self.assertEqual([lb["value"] for lb in card["labels"]], ["2.8% 감소", "23.6% 감소"])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "gout")
        self.assertTrue(any("오한" in s["body"] and "바로 병원" in s["body"] for s in guide["sections"]))

    def test_migraine_cards_show_mixed_evidence_and_emergency(self):
        """편두통 카드가 마그네슘 결과를 엇갈린다고 적고, 비타민B2 연구량이 기준을 넘는다는 점과 119 안내를 싣는지 본다."""
        card = self.cards["migraine"][2]
        self.assertEqual(card["labels"][0]["value"], "결과 엇갈림")
        self.assertIn("400mg", card["text"])
        self.assertIn("40mg", card["text"])
        self.assertIn("119", self.cards["migraine"][5]["strong"])

    def test_dental_cards_put_plaque_first_and_warn_medicines(self):
        """치과 카드가 치태 제거를 먼저 적고, 골다공증 약을 알리라는 안내와 스스로 끊지 말라는 본문이 있는지 본다."""
        cards = self.cards["dental"]
        self.assertIn("치태", cards[1]["lead"])
        self.assertIn("골다공증약", [r[0] for r in cards[3]["rows"]])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "dental")
        self.assertTrue(any("스스로 끊지 말고" in s["body"] for s in guide["sections"]))

    def test_prostate_cards_do_not_oversell_saw_palmetto(self):
        """전립선 카드가 쏘팔메토의 작은 점수 차이와 요폐 응급 안내를 싣고, PSA 를 낮춘다는 문구가 본문에 없는지 본다."""
        cards = self.cards["prostate"]
        self.assertEqual([lb["value"] for lb in cards[2]["labels"]], ["0.9점", "0.07점"])
        self.assertIn("응급실", cards[5]["strong"])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "prostate")
        self.assertFalse(any("PSA 를 조금 낮출" in s["body"] for s in guide["sections"]))

    def test_no_unit_symbols_in_cards(self):
        """㎍ 같은 한 글자 단위 기호는 깨진 글자로 보이므로 카드에는 쓰지 않고, 넣으면 빌드가 멈춘다."""
        for slug, cards in self.cards.items():
            for n, c in enumerate(cards, 1):
                self.assertNotRegex(json.dumps(c, ensure_ascii=False), "[㎍㎎㎏μµ]|mcg|마이크로그램", f"{slug} {n}번")
        card = dict(self.cards["acne"][0], lead="비타민D 10㎍")
        with mock.patch.object(B, "read_json", return_value={"items": {"acne": [card]}}), self.assertRaisesRegex(ValueError, "환산해"):
            B.load_guide_cards({"acne"})
        self.assertIn("<b>0.022mg</b>", B.guide_cards_html(self.cards["numbness"], "손발 저림"))
        self.assertEqual([to_mg(x + "마이크로그램") for x in ("10", "2.4", "1,279", "110", "3,000")], ["0.01mg", "0.0024mg", "1.279mg", "0.11mg", "3mg"])

    def test_thyroid_pms_tinnitus_cards_match_site_data(self):
        """갑상선·생리통·이명 카드의 음식 함량과 섭취량이 사이트 데이터와 같고, 돌발성 난청 안내가 바로잡힌 상태인지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["thyroid"][4]["labels"]:
            self.assertEqual(x["value"], to_mg(f"{foods[x['text'].strip()]['iodine']:,.0f}마이크로그램"), x["text"])
        foods["파프리카"] = foods["빨간 파프리카"]
        for x in self.cards["pms"][4]["labels"]:
            self.assertEqual(x["value"], f"{foods[x['text'].strip()]['vitamin-b6']:.2f}mg", x["text"])
        self.assertIn("월경 전 불편한 상태 210mg", self.core["by_id"]["gla"]["dosage"]["daily"])
        self.assertIn("210~300mg", dict(self.cards["pms"][3]["rows"])["감마리놀렌산"])
        self.assertIn("50mg", dict(self.cards["pms"][3]["rows"])["비타민B6"])
        self.assertNotIn("이명", self.core["by_id"]["ginkgo"]["mfdsFunction"])
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "tinnitus-dizziness")
        self.assertNotIn("72시간", str(guide))
        self.assertIn("응급실", self.cards["tinnitus-dizziness"][5]["strong"])

    def test_nav_buttons_sit_inside_card_wrap(self):
        """넘기기 버튼이 카드 목록과 같은 틀 안에 있어야 PC 에서 카드 양 끝 가운데에 놓인다."""
        html = B.guide_cards_html(self.cards["acne"], "여드름")
        self.assertIn('<div class="gc-wrap"><div class="gc-nav" hidden>', html)
        self.assertLess(html.index('class="gc-nav"'), html.index('class="gc-list"'))
        self.assertIn('</ul></div>', html)

    def test_pcos_pregnancy_sarcopenia_cards_match_site_data(self):
        """다낭성난소증후군·임산부·근감소증 카드의 함량과 인정 문구가 사이트 데이터와 같은지 본다."""
        foods = {f["name"].split("(")[0]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"] if f["kind"] == "main"}
        for x in self.cards["pregnancy"][4]["labels"]:
            self.assertEqual(x["value"], to_mg(f"{foods[x['text'].strip()]['folate']:,.0f}마이크로그램"), x["text"])
        by_id = self.core["by_id"]
        self.assertIn("21mg", by_id["iron"]["dosage"]["daily"])
        self.assertIn("21mg", dict(self.cards["pregnancy"][3]["rows"])["철분"])
        self.assertIn("근력 개선에 도움을 줄 수 있음(강황추출물", by_id["curcumin"]["mfdsFunction"])
        self.assertIn("3g", by_id["creatine"]["dosage"]["daily"])
        self.assertNotIn("inositol", by_id)
        guide = next(g for g in B.read_json(B.DATA_DIR / "guides.json")["items"] if g["slug"] == "pregnancy")
        self.assertNotIn("산모 면역", str(guide))
        self.assertTrue(guide["sections"])

    def test_breastfeeding_kids_teens_cards_match_guides(self):
        """수유부·어린이·청소년 카드의 수치가 가이드 본문·성분 사전과 어긋나지 않는지 본다."""
        guides = {g["slug"]: str(g) for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        self.assertIn("2.5mg", guides["teens"])
        self.assertIn(f"{50 * 2.5:.0f}mg", self.cards["teens"][4]["text"])
        self.assertIn("8~10시간", self.cards["teens"][1]["title"])
        self.assertIn("8~10시간", guides["teens"])
        self.assertNotIn("수면 7시간", guides["teens"])
        self.assertIn("4cm", self.cards["kids"][5]["list"][0])
        self.assertIn("1년에 4cm 미만", guides["kids"])
        for x in self.cards["breastfeeding"][4]["labels"]:
            self.assertIn(x["value"].replace("주 ", "").replace("까지", " 이하"), guides["breastfeeding"], x["text"])
        self.assertIn("수유 0.34mg", self.core["by_id"]["iodine"]["dosage"]["daily"])
        self.assertIn("권장섭취량은 0.34mg", guides["breastfeeding"])

    def test_age_group_cards_match_data(self):
        """20대·30대 남자·40대 여성 카드의 수치가 식품성분 자료·성분 사전·가이드 본문과 같은지 본다."""
        foods = {f["name"]: f for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: str(g) for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        rows = [("20s", 0, "달걀(삶은 것)", "iron", 1), ("20s", 1, "우유", "calcium", 0), ("20s", 2, "바나나", "potassium", 0), ("20s", 3, "두부", "magnesium", 0),
                ("40s-women", 0, "깻잎(생것)", "vitamin-k", 0), ("40s-women", 1, "케일(생것)", "vitamin-k", 0), ("40s-women", 2, "시금치(데친 것)", "vitamin-k", 0),
                ("40s-women", 3, "브로콜리(데친 것)", "vitamin-k", 0), ("40s-women", 4, "양배추(생것)", "vitamin-k", 0)]
        for slug, n, name, key, digits in rows:
            value = self.cards[slug][4]["labels"][n]["value"]
            self.assertEqual(value, to_mg(f"{foods[name]['v'][key]:.{digits}f}" + ("마이크로그램" if key == "vitamin-k" else "mg")), name)
        self.assertEqual(self.cards["20s"][4]["labels"][4]["value"], f"{foods['아몬드(볶은 것)']['v']['magnesium'] / 10:.0f}mg")
        for x in self.cards["30s-men"][4]["labels"]:
            self.assertIn(x["value"], guides["30s-men"], x["text"])
        by_id = self.core["by_id"]
        self.assertEqual(by_id["zinc"]["dosage"]["limit"]["mg"], 35)
        self.assertIn("35mg", self.cards["30s-men"][3]["rows"][1][1])
        self.assertIn("남성 8mg", by_id["iron"]["dosage"]["daily"])
        self.assertIn("8mg", self.cards["30s-men"][3]["rows"][0][1])
        self.assertNotIn("가슴 통증·붓기가 있을 때", guides["40s-women"])

    def test_50s_students_office_cards_match_data(self):
        """50대 이상·수험생·직장인 카드의 수치가 식품성분 자료·성분 사전·가이드 본문과 같은지 본다."""
        from decimal import ROUND_HALF_UP, Decimal
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: g for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        names = ["달걀(삶은 것)", "고등어(구운 것)", "아몬드(볶은 것)", "우유", "표고버섯(데친 것)"]
        for n, name in enumerate(names):
            v = Decimal(str(foods[name]["vitamin-b2"])) / (10 if name.startswith("아몬드") else 1)
            self.assertEqual(self.cards["students"][4]["labels"][n]["value"], f"{v.quantize(Decimal('0.01'), ROUND_HALF_UP)}mg", name)
        for slug, n, pick in (("office-workers", 4, "labels"), ("students", 3, "rows")):
            body = str(guides[slug]["sections"]).replace("성인이 하루", "성인 하루")
            for x in self.cards[slug][n][pick]:
                value = x["value"] if pick == "labels" else x[1].replace("하루 ", "").replace("까지", "")
                self.assertIn(value.replace("mg", ""), body, value)
        rows, by_id = dict(self.cards["office-workers"][3]["rows"]), self.core["by_id"]
        self.assertEqual(by_id["vitamin-b6"]["dosage"]["limit"]["mg"], 50)
        self.assertIn("50mg", rows["비타민B6"])
        self.assertIn("200~600mg", by_id["rhodiola"]["dosage"]["daily"])
        self.assertIn("기억력 개선", by_id["ginkgo"]["mfdsFunction"])
        self.assertNotIn("면역", str([x for x in guides["50s-plus"]["ingredients"] if x["id"] == "vitamin-d"]))
        self.assertNotIn("밀크씨슬", str(guides["office-workers"]["tips"]))

    def test_parents_vegan_smokers_cards_match_data(self):
        """부모님 선물·채식·흡연자 카드의 수치가 식품성분 자료·성분 사전·가이드 본문과 같은지 본다."""
        from decimal import ROUND_HALF_UP, Decimal
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: g for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        body = {k: str(guides[k]["sections"]) for k in ("parents-gift", "vegan", "smokers")}
        names = ["냉이(데친 것)", "유부", "병아리콩(삶은 것)", "참취나물(데친 것)", "렌틸콩(삶은 것)"]
        for n, name in enumerate(names):
            v = Decimal(str(foods[name]["iron"])).quantize(Decimal("0.1"), ROUND_HALF_UP)
            self.assertEqual(self.cards["vegan"][4]["labels"][n]["value"], f"{v}mg", name)
            self.assertIn(f"{v}mg", body["vegan"], name)
        by_id, rows = self.core["by_id"], dict(self.cards["vegan"][3]["rows"])
        for value in (rows["권장섭취량"].replace("하루 ", ""), rows["보충제"].split(" ")[0]):
            self.assertIn(value, by_id["vitamin-b12"]["dosage"]["daily"])
        for slug in ("vegan", "smokers"):
            for x in self.cards[slug][2]["labels"]:
                self.assertIn(x["value"].split(" ")[0], body[slug])
        self.assertIn("1544-9030", self.cards["smokers"][4]["text"])
        self.assertIn("1544-9030", body["smokers"])
        self.assertIn("흡연자는 전문가와 상담", str(by_id["lutein"]["cautions"]))
        self.assertNotIn("루테인 자체는 문제가 없", str(guides["smokers"]["faq"]))
        self.assertNotIn("안전한 선물", str(guides["parents-gift"]["ingredients"]))

    def test_timing_combine_avoid_cards_match_data(self):
        """먹는 시간·조합·같이 먹으면 안 되는 영양제 카드의 수치가 식품성분 자료·성분 사전·본문과 같은지 본다."""
        from decimal import ROUND_HALF_UP, Decimal
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: g for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        slugs = ("when-to-take", "how-to-combine", "do-not-take-together")
        body = {k: str(guides[k]["sections"]) for k in slugs}
        for n, name in enumerate(["그린키위", "오렌지", "풋고추(생것)", "단감", "양배추(생것)"]):
            v = Decimal(str(foods[name]["vitamin-c"])).quantize(Decimal("1"), ROUND_HALF_UP)
            self.assertEqual(self.cards["how-to-combine"][4]["labels"][n]["value"], f"{v}mg", name)
            self.assertIn(f"{v}mg", body["how-to-combine"], name)
        by_id = self.core["by_id"]
        for (_, text), sid in zip(self.cards["how-to-combine"][3]["rows"], ("zinc", "selenium", "vitamin-b6")):
            self.assertEqual(text, f"하루 {by_id[sid]['dosage']['limit']['mg']}mg까지")
        for x in self.cards["how-to-combine"][2]["labels"]:
            self.assertIn(x["value"], body["how-to-combine"])
        self.assertIn("32%", body["when-to-take"])
        self.assertNotIn("위산이 적고", body["when-to-take"])
        for x in self.cards["when-to-take"][4]["labels"] + self.cards["do-not-take-together"][4]["labels"]:
            self.assertIn(x["text"].strip(), body["when-to-take"] + body["do-not-take-together"])
        self.assertIn("5.6%포인트", self.cards["do-not-take-together"][2]["text"])
        self.assertIn("5.6%포인트", body["do-not-take-together"])

    def test_empty_limit_storage_cards_match_data(self):
        """공복·하루 상한·보관 카드의 수치가 식품성분 자료·성분 사전·본문과 같은지 본다."""
        from decimal import ROUND_HALF_UP, Decimal
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: g for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        body = {k: str(guides[k]["sections"]) for k in ("empty-stomach", "daily-limit", "storage-expiry")}

        def shown(name, nid, factor, step):
            return f"{(Decimal(str(foods[name][nid])) * Decimal(factor)).quantize(Decimal(step), ROUND_HALF_UP)}mg"

        rows = [("해바라기씨(볶은 것)", "vitamin-e", "0.1", "0.1"), ("잣(볶은 것)", "vitamin-e", "0.1", "0.1"),
                ("아몬드(볶은 것)", "vitamin-e", "0.1", "0.1"), ("들깨(볶은 것)", "vitamin-e", "0.1", "0.1"),
                ("피스타치오(볶은 것)", "vitamin-e", "0.1", "0.1")]
        rows2 = [("소 간(삶은 것)", "vitamin-a", "0.001", "0.1"), ("굴(삶은 것)", "zinc", "1", "1"),
                 ("브라질너트", "selenium", "0.0001", "0.01"), ("미역(말린 것)", "iodine", "0.0001", "0.1"),
                 ("표고버섯(말린 것)", "vitamin-d", "0.0001", "0.001")]
        for slug, table in (("empty-stomach", rows), ("daily-limit", rows2)):
            for label, row in zip(self.cards[slug][4]["labels"], table):
                self.assertEqual(label["value"], shown(*row), row[0])
                self.assertIn(label["value"][:-2], body[slug], row[0])
        by_id = self.core["by_id"]
        limit = self.cards["daily-limit"]
        self.assertIn(f"{by_id['vitamin-d']['dosage']['limit']['mg']}mg", limit[1]["strong"])
        for sid, text in (("vitamin-c", limit[3]["rows"][1][1]), ("iron", limit[3]["rows"][2][1]), ("zinc", limit[4]["text"]),
                          ("selenium", limit[4]["text"]), ("iodine", limit[4]["text"])):
            self.assertIn(f"{by_id[sid]['dosage']['limit']['mg']:,}mg", text)
        self.assertIn("3mg", by_id["vitamin-a"]["dosage"]["upper"])
        for n in ("1.2%", "3.5%"):
            self.assertIn(n, limit[2]["labels"][0]["value"] + limit[2]["labels"][1]["value"])
            self.assertIn(n, body["daily-limit"])
        self.assertIn("소비기한이 지난 제품은 먹지 마세요", body["storage-expiry"])
        for x in ("20주부터", "40주까지"):
            self.assertIn(x, str(self.cards["storage-expiry"][2]["labels"]))
            self.assertIn(x, body["storage-expiry"])

    def test_medicine_multivitamin_omega3_cards_match_data(self):
        """약·종합비타민·오메가3 카드의 수치가 식품성분 자료·성분 사전·본문과 같은지 본다."""
        from decimal import ROUND_HALF_UP, Decimal
        foods = {f["name"]: f["v"] for f in B.read_json(B.DATA_DIR / "food-nutrients.json")["foods"]}
        guides = {g["slug"]: str(g["sections"]) for g in B.read_json(B.DATA_DIR / "guides.json")["items"]}
        tables = {
            "with-medication": [(n, "vitamin-k", "0.001", "0.01") for n in ("깻잎(생것)", "시금치(데친 것)", "시래기(삶은 것)", "브로콜리(데친 것)", "쑥갓(데친 것)")],
            "multivitamin-guide": [("당근(생것)", "vitamin-a", "0.001", "0.01"), ("빨간 파프리카(생것)", "vitamin-c", "1", "1"), ("돼지고기 등심(구운 것)", "vitamin-b1", "1", "0.1"),
                                   ("잔멸치(말린 것)", "calcium", "0.1", "1"), ("시금치(데친 것)", "folate", "0.001", "0.01")],
            "omega3-guide": [(n, "omega-3", "1", "1") for n in ("꽁치(구운 것)", "고등어(구운 것)", "삼치(구운 것)", "연어(구운 것)")] + [("잔멸치(말린 것)", "omega-3", "0.1", "1")],
        }
        for slug, table in tables.items():
            for label, (name, nid, factor, step) in zip(self.cards[slug][4]["labels"], table):
                v = (Decimal(str(foods[name][nid])) * Decimal(factor)).quantize(Decimal(step), ROUND_HALF_UP)
                self.assertEqual(label["value"], f"{v:,}mg", name)
                self.assertIn(f"{v:,}mg", guides[slug], name)
        by_id = self.core["by_id"]
        self.assertIn(f"{by_id['iron']['dosage']['limit']['mg']}mg", self.cards["multivitamin-guide"][3]["rows"][1][1])
        self.assertIn("3mg", by_id["vitamin-a"]["dosage"]["upper"])
        self.assertIn("500~2,000mg", by_id["omega-3"]["dosage"]["daily"])
        for slug, values in (("with-medication", ("83.7%", "57.9%")), ("omega3-guide", ("124", "73"))):
            for v, label in zip(values, self.cards[slug][2]["labels"]):
                self.assertEqual(label["value"], v)
                self.assertIn(v, guides[slug])

    def test_loader_rejects_bad_data(self):
        good = dict(self.cards["eye-twitch"][0])
        for slug, card in (("no-such-guide", good), ("eye-twitch", dict(good, image="none.webp")), ("eye-twitch", dict(good, alt="")), ("eye-twitch", dict(good, title="떨림 치료"))):
            with mock.patch.object(B, "read_json", return_value={"items": {slug: [card]}}):
                with self.assertRaises(ValueError):
                    B.load_guide_cards({"eye-twitch"})


if __name__ == "__main__":
    unittest.main()
