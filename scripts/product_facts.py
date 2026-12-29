#!/usr/bin/env python3
"""핵심 성분 페이지의 '신고 제품으로 본 ○○' 칸 — 제품 상세 조각을 세어 함량 분포·제형·함께 적힌 성분을 만든다.

순수 함수만 있으며 tests/test_product_facts.py 가 검증한다. 화면은 build_site.py 의 product_facts_html.
세는 규칙은 amount_stats.py 와 같다: 이름에 '수출'이 든 제품은 빼고, 하루 기준이 확인된 줄(daily)만 함량으로 센다. 환산·추정하지 않는다.
"""
from __future__ import annotations

import re
from collections import Counter

from amount_stats import fmt, in_mg, pct

_TO_MG = {"mg": 1.0, "g": 1000.0, "㎍": 0.001}

# points: 함량 구간을 나누는 값. eq = 그 값만 따로 한 칸, le = 그 값까지 아래 칸, ge = 그 값부터 위 칸
# from: '○ 이상은 n%' 문장의 기준, tol: 같은 값으로 볼 오차, label: 성분 id 가 붙지 않는 합계 표시를 라벨 이름으로 찾는 정규식(공백 제거 뒤 전체 일치)
AMOUNT_SPECS = {
    "vitamin-c": {"unit": "mg", "points": [(100, "eq"), (1000, "eq"), (2000, "le")], "from": 1000},
    "vitamin-d": {"unit": "㎍", "points": [(10, "eq"), (25, "eq"), (50, "eq"), (100, "le")], "from": 25, "note": "비타민 D 0.01mg은 400IU, 0.025mg은 1,000IU입니다."},
    "magnesium": {"unit": "mg", "points": [(94.5, "eq"), (315, "eq"), (350, "le")], "from": 315},
    "zinc": {"unit": "mg", "points": [(2.55, "eq"), (8.5, "eq"), (35, "le")]},
    "calcium": {"unit": "mg", "points": [(210, "eq"), (300, "eq"), (700, "le")]},
    "iron": {"unit": "mg", "points": [(6, "eq"), (12, "eq"), (45, "le")]},
    "lutein": {"unit": "mg", "points": [(10, "eq"), (20, "eq")], "tol": .02},
    "omega-3": {"unit": "mg", "points": [(600, "eq"), (1000, "eq")], "from": 1000, "what": "EPA와 DHA의 합", "label": r"EPA(와|및|\+)DHA의?합(계(로서)?)?",
                "note": "캡슐 전체 무게나 어유 무게가 아니라 라벨에 적힌 ‘EPA와 DHA의 합’만 셌습니다."},
    "red-ginseng": {"unit": "mg", "points": [(3, "eq"), (10, "le"), (25, "ge")], "from": 25, "what": "진세노사이드 Rg1·Rb1·Rg3의 합", "label": r"진세노사이드\(?(?=.*Rg1)(?=.*Rb1)(?=.*Rg3).*합.*",
                    "note": "홍삼 농축액의 무게가 아니라 라벨에 적힌 진세노사이드 합만 셌습니다."},
}
# 원료가 든 제품 가운데 해당 기능성이 적힌 제품의 비율
FUNCTION_SPECS = {
    "collagen": {"match": r"피부\s*보습|자외선", "short": "피부 보습·자외선 기능성 표시", "claim": "피부 보습이나 자외선에 의한 피부 손상 관련 기능성", "also": "hyaluronic-acid",
                 "check": "라벨에서 ‘건강기능식품’ 표시, 기능성 내용의 피부 보습·자외선 문구, 콜라겐펩타이드의 하루 섭취량을 차례로 확인하세요."},
    "probiotics": {"match": r"유산균\s*증식", "short": "유산균 증식 기능성 표시", "claim": "‘유산균 증식’ 기능성",
                   "check": "유산균 수(CFU)는 신고 자료에서 읽을 수 없어 집계하지 않았습니다. 제품 라벨의 ‘프로바이오틱스 수’를 확인하세요."},
}
GROUP_SPECS = {"vitamin-b-complex": ["vitamin-b1", "vitamin-b2", "pantothenic-acid", "vitamin-b6", "biotin", "vitamin-b12"]}
FACT_IDS = (*AMOUNT_SPECS, *FUNCTION_SPECS, *GROUP_SPECS)
_TIMES = re.compile(r"(?:1\s*일|하루|일일)\s*(?:에\s*)?([1-9])(?:\s*[~∼-]\s*[1-9])?\s*회")


def times_per_day(intake: str) -> int | None:
    """섭취 방법의 하루 횟수. '1일 2~3회'처럼 범위이거나 읽지 못하면 None."""
    m = _TIMES.search(intake or "")
    return int(m[1]) if m and not re.search(r"[~∼-]", m[0]) else None


def make_bins(values: list[float], points: list[tuple[float, str]], unit: str, tol: float = .005) -> list[dict]:
    """값을 겹치지 않는 구간으로 센다. 빈 구간은 뺀다. → [{label, n, pct, exact}] (이름의 숫자는 mg)"""
    raw_unit, unit = unit, in_mg(0, unit)[1]
    show = lambda p: fmt(in_mg(p, raw_unit)[0])
    edges = []   # (상한, 상한 포함 여부, 이름, 정확히 한 값인지)
    about = "약 " if tol > .005 else ""
    low = ""
    for p, kind in points:
        head = f"{low}~" if low else ""
        if kind == "eq":
            edges += [(p * (1 - tol), False, f"{head}{show(p)}{unit} 미만", False), (p * (1 + tol), True, f"{about}{show(p)}{unit}", True)]
            low = f"{show(p)} 초과"
        elif kind == "le":
            edges.append((p * (1 + 1e-6), True, f"{head}{show(p)}{unit}" + ("" if low else " 이하"), False))
            low = f"{show(p)} 초과"
        else:
            edges.append((p * (1 - 1e-6), False, f"{head}{show(p)}{unit} 미만", False))
            low = f"{show(p)} 이상"
    last = low.split(" ")
    edges.append((float("inf"), True, f"{last[0]}{unit} {last[1]}", False))
    counts = Counter(next(i for i, (hi, inc, _, _) in enumerate(edges) if v < hi or (inc and v <= hi)) for v in values)
    return [{"label": e[2], "n": counts[i], "pct": pct(counts[i], len(values)), "exact": e[3]} for i, e in enumerate(edges) if counts[i]]


def _shapes(products: list[dict]) -> list[tuple[str, int]]:
    c = Counter(p.get("shape") for p in products if p.get("shape") and not p["shape"].startswith("기타"))
    return [(s, pct(n, len(products))) for s, n in sorted(c.items(), key=lambda t: (-t[1], t[0]))[:3]]


def _amount(iid: str, spec: dict, products: list[dict], limit_mg: float | None) -> dict | None:
    rx = re.compile(spec["label"], re.I) if spec.get("label") else None
    rows = []   # (값, 제품) — 한 제품에서 한 번만
    for p in products:
        for a in p.get("amounts") or []:
            hit = rx.fullmatch("".join(a["label"].split())) if rx else a.get("id") == iid
            if hit and a.get("daily") and a["unit"] in _TO_MG:
                rows.append((round(a["amount"] * _TO_MG[a["unit"]] / _TO_MG[spec["unit"]], 4), p))
                break
    if not rows:
        return None
    vals = [v for v, _ in rows]
    mode, mode_n = min(Counter(vals).items(), key=lambda t: (-t[1], t[0]))
    tol = spec.get("tol")
    if tol:   # 20.13mg 처럼 조금씩 다르게 적은 성분은 막대의 '약 20mg'과 같은 범위로 센다
        mode_n = sum(abs(v - mode) <= mode * tol for v in vals)
    out = {"about": bool(tol), "n": len(rows), "unit": spec["unit"], "what": spec.get("what", ""), "note": spec.get("note", ""), "mode": mode, "mode_pct": pct(mode_n, len(rows)),
           "bins": make_bins(vals, spec["points"], spec["unit"], spec.get("tol", .005))}
    if spec.get("from"):
        high = [p for v, p in rows if v >= spec["from"] * .995]
        if high:
            out["high"] = {"from": spec["from"], "n": len(high), "pct": pct(len(high), len(rows)), "shape": _shapes(high)[0] if _shapes(high) else None}
    if limit_mg:
        lim = limit_mg / _TO_MG[spec["unit"]]
        out["limit"] = {"value": lim, "over": sum(v > lim * 1.0001 for v in vals)}
    co = Counter(i for _, p in rows for i in {a.get("id") for a in p["amounts"]} if i and i != iid)
    if out["unit"] != in_mg(0, out["unit"])[1]:
        out["mode"] = in_mg(out["mode"], out["unit"])[0]
        for box, key in (("high", "from"), ("limit", "value")):
            if out.get(box):
                out[box][key] = in_mg(out[box][key], out["unit"])[0]
        out["unit"] = in_mg(0, out["unit"])[1]
    out["co"] = [(i, n, pct(n, len(rows))) for i, n in sorted(co.items(), key=lambda t: (-t[1], t[0]))[:3]]
    return out


def product_facts(products: list[dict], by_id: dict[str, dict]) -> dict[str, dict]:
    """→ {성분 id: {total, shapes, times, amount | function | group}}"""
    products = [p for p in products if "수출" not in str(p.get("name") or "")]
    out = {}
    for iid in FACT_IDS:
        own = [p for p in products if iid in (p.get("ingredients") or [])]
        if iid not in by_id or not own:
            continue
        times = [t for t in (times_per_day(p.get("intake")) for p in own) if t]
        e = {"total": len(own), "shapes": _shapes(own), "once": pct(times.count(1), len(times)) if times else None}
        if iid in AMOUNT_SPECS:
            # 성분 id 가 붙은 줄은 함량 통계 페이지와 같은 모집단(전체 제품)에서, 합계 라벨은 그 성분이 든 제품에서만 찾는다(인삼 제품의 진세노사이드 제외)
            e["amount"] = _amount(iid, AMOUNT_SPECS[iid], own if AMOUNT_SPECS[iid].get("label") else products, ((by_id[iid].get("dosage") or {}).get("limit") or {}).get("mg"))
        elif iid in FUNCTION_SPECS:
            spec = FUNCTION_SPECS[iid]
            hit = [p for p in own if re.search(spec["match"], p.get("function") or "")]
            e["function"] = {**{k: spec[k] for k in ("short", "claim", "check")}, "n": len(hit), "pct": pct(len(hit), len(own))}
            if spec.get("also"):
                e["function"]["also"] = (spec["also"], sum(spec["also"] in p["ingredients"] for p in hit))
        else:
            e["group"] = GROUP_SPECS[iid]
        out[iid] = e
    return out
