"""가이드 상단의 넘겨 보는 카드(data/guide-cards.json). 실행: python -m unittest tests.test_guide_cards -v"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_site as B  # noqa: E402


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
        html = B.render_guide(self.guide("sleep"), self.guides, self.core, self.cfg)
        self.assertNotIn('id="cards"', html)
        self.assertIn("핵심 성분</h2>", html)
        g = next(x for x in self.guides["items"] if x["slug"] == "sleep")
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
        ids = {"철": ("iron", "mg"), "B12": ("vitamin-b12", "㎍"), "엽산": ("folate", "㎍")}
        labels = [x for c in self.cards["mouth-ulcer"] for x in c.get("labels", []) if "\n" in x["text"]]
        self.assertEqual(len(labels), 5)
        for x in labels:
            food, nutrient = x["text"].split("\n")
            key, unit = ids[nutrient]
            value = next(v[key] for name, v in foods.items() if name.startswith(food + "("))
            self.assertEqual(x["value"], f"{value:.1f}{unit}" if value < 10 else f"{value:.0f}{unit}", food)
        rows = dict(next(c["rows"] for c in self.cards["mouth-ulcer"] if c.get("rows")))
        self.assertIn("2.4㎍", rows["비타민B12"])
        self.assertIn("2.4㎍", self.core["by_id"]["vitamin-b12"]["dosage"]["daily"])
        for part in ("남", "8mg", "여", "12mg"):
            self.assertIn(part, rows["철"])
            self.assertIn(part, self.core["by_id"]["iron"]["dosage"]["daily"])

    def test_loader_rejects_bad_data(self):
        good = dict(self.cards["eye-twitch"][0])
        for slug, card in (("no-such-guide", good), ("eye-twitch", dict(good, image="none.webp")), ("eye-twitch", dict(good, alt="")), ("eye-twitch", dict(good, title="떨림 치료"))):
            with mock.patch.object(B, "read_json", return_value={"items": {slug: [card]}}):
                with self.assertRaises(ValueError):
                    B.load_guide_cards({"eye-twitch"})


if __name__ == "__main__":
    unittest.main()
