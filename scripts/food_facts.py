#!/usr/bin/env python3
"""영양소별 많은 음식 — data/food-nutrients.json(국가표준식품성분 DB 10.4 에서 고른 흔한 식품)의 순위 계산.

순수 함수만 있으며 tests/test_food_facts.py 가 검증한다. 화면은 build_site.py 의 food_section·render_nutrient_foods.
측정하지 않은 값은 순위에서 빼고(0 으로 보지 않음) 추정하지 않는다. 비율의 기준은 1일 영양성분 기준치다.
"""
from __future__ import annotations

from amount_stats import DAILY_VALUE, fmt, in_mg

# 1일 영양성분 기준치 (값, 화면 단위) — 식품 등의 표시·광고에 관한 법률 시행규칙 [별표 5]. 식품 자료와 기준치가 같은 단위(RAE·α-TE·NE·DFE)라 환산하지 않는다.
FOOD_DV = {i: DAILY_VALUE[i] for i in ("vitamin-c", "vitamin-d", "vitamin-k", "vitamin-b1", "vitamin-b2", "vitamin-b6", "vitamin-b12", "pantothenic-acid", "biotin",
                                       "calcium", "magnesium", "iron", "zinc", "copper", "manganese", "iodine", "selenium", "molybdenum", "potassium")}
FOOD_DV.update({"vitamin-a": (700, "㎍ RAE"), "vitamin-e": (11, "mg α-TE"), "niacin": (15, "mg NE"), "folate": (400, "㎍ DFE"), "omega-3": (330, "mg")})
ORDER = ["vitamin-a", "vitamin-b1", "vitamin-b2", "niacin", "pantothenic-acid", "vitamin-b6", "biotin", "folate", "vitamin-b12", "vitamin-c", "vitamin-d", "vitamin-e", "vitamin-k",
         "calcium", "magnesium", "potassium", "iron", "zinc", "copper", "manganese", "selenium", "iodine", "molybdenum", "omega-3"]
BASE = {"main": 100, "small": 10}   # 표의 기준량(g). 말린 것·씨앗·기름·장류는 한 번에 먹는 양이 적어 10g
LIMITS = {"main": 8, "small": 4}
MIN_PCT = 5

# 많이 먹는 것이 문제가 될 수 있는 영양소의 안내 — 성분 사전의 상한·주의사항에 있는 내용만
NOTES = {
    "vitamin-a": "간에는 비타민A(레티놀)가 매우 많습니다. 임신을 준비하거나 임신 중이라면 간을 자주 먹거나 비타민A 보충제를 겹쳐 먹기 전에 전문가와 상의하세요.",
    "vitamin-d": "말린 표고버섯은 같은 자료 안에서도 0mg부터 100g당 0.077mg까지 차이가 큽니다. 표의 값은 그중 한 항목입니다.",
    "vitamin-k": "와파린을 먹고 있다면 비타민K가 많은 채소의 양을 갑자기 늘리거나 줄이지 말고 의사·약사와 상의하세요.",
    "potassium": "신장 기능이 떨어졌거나 칼륨을 올리는 혈압약을 먹고 있다면 칼륨이 많은 음식의 양을 담당 의사와 정하세요.",
    "iodine": "해조류에는 요오드가 매우 많아, 말린 미역 10g이면 하루 상한(2.4mg)의 절반을 넘습니다. 갑상선 질환이 있으면 담당 의사와 상의하고, 해조류를 자주 먹는다면 요오드 보충제를 겹치지 마세요.",
    "selenium": "브라질너트는 셀레늄이 매우 많아 10g에도 하루 상한(0.4mg)의 절반 가까이 들어 있습니다.",
}


def shown_dv(iid: str) -> tuple[float, str]:
    """화면에 쓰는 기준치 (값, 단위) — mg 로 환산한 값. 비율 계산에는 자료와 같은 단위의 FOOD_DV 를 쓴다."""
    return in_mg(*FOOD_DV[iid])


def amount(v: float, unit: str = "mg") -> str:
    """표시용 숫자 — 자료 단위로 100 이상은 정수, 10 이상은 소수 한 자리, 그 아래는 두 자리로 줄인 뒤 mg 로 환산한다."""
    v += 1e-9   # 13.25 → 13.3 (파이썬 round 의 짝수 반올림을 피한다)
    return fmt(in_mg(round(v) if v >= 100 else round(v, 1) if v >= 10 else round(v, 2), unit)[0])


def ranked(foods: list[dict], iid: str, kind: str, limit: int | None = None) -> list[dict]:
    """→ [{name, amount(문자열), pct}] 많은 순. 기준량당 기준치의 5% 미만은 '많은 음식'이 아니므로 뺀다."""
    dv, base = FOOD_DV[iid][0], BASE[kind]
    rows = sorted((f for f in foods if f["kind"] == kind and iid in f["v"]), key=lambda f: (-f["v"][iid], f["name"]))
    out = [{"name": f["name"], "amount": amount(f["v"][iid] * base / 100, FOOD_DV[iid][1]), "pct": round(100 * f["v"][iid] * base / 100 / dv)} for f in rows]
    return [r for r in out if r["pct"] >= MIN_PCT][:LIMITS[kind] if limit is None else limit]


def measured(foods: list[dict], iid: str, kind: str = "main") -> int:
    return sum(f["kind"] == kind and iid in f["v"] for f in foods)


def rich_foods(foods: list[dict], min_pct: int = 30, min_count: int = 5) -> list[dict]:
    """100g 으로 하루 기준치의 min_pct% 이상을 채우는 영양소가 min_count 가지 이상인 식품 → [{name, ids}] 가짓수 많은 순."""
    out = []
    for f in foods:
        if f["kind"] == "main":
            ids = [i for i in ORDER if i in f["v"] and 100 * f["v"][i] / FOOD_DV[i][0] >= min_pct]
            if len(ids) >= min_count:
                out.append({"name": f["name"], "ids": ids})
    return sorted(out, key=lambda r: (-len(r["ids"]), r["name"]))


def validate(data: dict, by_id: dict) -> None:
    if set(ORDER) != set(FOOD_DV):
        raise SystemExit("food_facts: ORDER 와 FOOD_DV 의 성분이 다릅니다")
    for i in ORDER:
        if i not in by_id:
            raise SystemExit(f"food_facts: 없는 성분 id {i}")
        if len(ranked(data["foods"], i, "main")) < 3:
            raise SystemExit(f"food_facts: {i} 의 음식이 3개보다 적습니다")
