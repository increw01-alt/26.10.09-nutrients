#!/usr/bin/env python3
"""신고 제품의 '하루 표시 함량' 통계 — 제품 상세 조각의 amounts(parse_standard.py)에서 하루 기준이 확인된 줄(daily)만 모은다.

순수 함수만 있으며 tests/test_amount_stats.py 가 검증한다. 화면은 build_site.py 의 render_amount_stats.
환산이 필요한 단위(RAE·α-TE·NE·DFE)를 쓰는 비타민A·E·나이아신·엽산은 단위 표기가 섞여 있어 세지 않는다.
"""
from __future__ import annotations

from collections import Counter

# 1일 영양성분 기준치 — 건강기능식품의 기준 및 규격 [별표 2] (고시 전문 대조 2026-12-22). (값, 단위)
DAILY_VALUE = {
    "vitamin-c": (100, "mg"), "vitamin-d": (10, "㎍"), "vitamin-k": (70, "㎍"), "vitamin-b1": (1.2, "mg"), "vitamin-b2": (1.4, "mg"), "vitamin-b6": (1.5, "mg"),
    "vitamin-b12": (2.4, "㎍"), "pantothenic-acid": (5, "mg"), "biotin": (30, "㎍"), "calcium": (700, "mg"), "magnesium": (315, "mg"), "iron": (12, "mg"),
    "zinc": (8.5, "mg"), "copper": (0.8, "mg"), "manganese": (3, "mg"), "iodine": (150, "㎍"), "selenium": (55, "㎍"), "molybdenum": (25, "㎍"), "chromium": (30, "㎍"), "potassium": (3500, "mg"),
}
CONVERTED = {"vitamin-a", "vitamin-e", "niacin", "folate"}
MIN_PRODUCTS = 100
_TO_MG = {"mg": 1.0, "g": 1000.0, "㎍": 0.001}


def in_mg(v: float, unit: str) -> tuple[float, str]:
    """화면에는 mg 만 쓴다(12-29 사용자 결정): (25, "㎍") → (0.025, "mg"), (700, "㎍ RAE") → (0.7, "mg RAE"). 반올림하지 않고 환산한다."""
    return (round(v / 1000, 9), "mg" + unit[1:]) if unit.startswith("㎍") else (v, unit)


def fmt(v: float) -> str:
    """8.5 → '8.5', 1000.0 → '1,000', 94.5 → '94.5'. 1 미만은 마이크로그램에서 환산한 값이라 줄이지 않는다: 0.0024 → '0.0024'"""
    s = f"{v:,.{7 if abs(v) < 1 else 4 if abs(v) < 10 else 2}f}".rstrip("0").rstrip(".")
    return s or "0"


def pct(part: int, whole: int) -> int:
    """정수 백분율. 반올림 때문에 예외가 있는데 100%, 있는데 0% 로 보이지 않게 한다."""
    r = round(100 * part / whole)
    if part in (0, whole):
        return r
    return max(1, min(99, r))


def percentile(sorted_values: list[float], q: float) -> float:
    """가장 가까운 순위의 실제 값(보간하지 않는다 — 실제로 있는 함량만 보여 준다)."""
    return sorted_values[round(q * (len(sorted_values) - 1))]


def amount_stats(products: list[dict], by_id: dict[str, dict], min_products: int = MIN_PRODUCTS) -> dict:
    """→ {items: {성분 id: {...}}, products: 하루 기준이 확인된 제품 수, total: 표시 함량을 읽은 제품 수, exported: 뺀 수출용 수}"""
    values: dict[str, list[tuple[float, str]]] = {}
    labels: dict[str, Counter] = {}
    used = total = exported = 0
    for p in products:
        rows = p.get("amounts") or []
        if not rows:
            continue
        if "수출" in str(p.get("name") or ""):
            exported += 1
            continue
        total += 1
        daily = [a for a in rows if a.get("daily")]
        used += bool(daily)
        for a in daily:
            iid = a.get("id")
            if iid in by_id and iid not in CONVERTED and a["unit"] in _TO_MG:
                values.setdefault(iid, []).append((a["amount"] * _TO_MG[a["unit"]], a["unit"]))
                labels.setdefault(iid, Counter())["".join(a["label"].split())] += 1
    items = {}
    for iid, vs in values.items():
        if len(vs) < min_products:
            continue
        unit = DAILY_VALUE[iid][1] if iid in DAILY_VALUE else Counter(u for _, u in vs).most_common(1)[0][0]
        nums = sorted(round(v / _TO_MG[unit], 4) for v, _ in vs)
        mode, mode_n = min(Counter(nums).items(), key=lambda t: (-t[1], t[0]))
        e = {"id": iid, "label": min(labels[iid].items(), key=lambda t: (-t[1], t[0]))[0], "unit": unit, "n": len(nums), "mode": mode, "mode_pct": pct(mode_n, len(nums)),
             "median": percentile(nums, .5), "low": percentile(nums, .1), "high": percentile(nums, .9)}
        if iid in DAILY_VALUE:
            dv = DAILY_VALUE[iid][0]
            below, over = sum(v < dv * .995 for v in nums), sum(v > dv * 1.005 for v in nums)
            e.update(dv=dv, below=pct(below, len(nums)), above=pct(over, len(nums)), same=pct(len(nums) - below - over, len(nums)),
                     minimum=pct(sum(abs(v - dv * .3) <= dv * .003 for v in nums), len(nums)))
        limit = ((by_id[iid].get("dosage") or {}).get("limit") or {}).get("mg")
        if limit:
            e["limit"] = limit / _TO_MG[unit]
            e["over_limit"] = sum(v > e["limit"] * 1.0001 for v in nums)
        for k in ("mode", "median", "low", "high", "dv", "limit"):
            if k in e:
                e[k] = in_mg(e[k], unit)[0]
        e["unit"] = in_mg(0, unit)[1]
        items[iid] = e
    return {"items": items, "products": used, "total": total, "exported": exported}
