#!/usr/bin/env python3
"""형태 비교 4쪽과 궁합·통계 페이지의 신고 제품 집계 — 형태별 신고 연도 비율, 한 제품에 함께 든 성분, 함께 적힌 함량.

순수 함수만 있으며 tests/test_combo_facts.py 가 검증한다. 화면은 build_site.py. 형태 집계는 그 페이지의 비교표와 같은 제품을 세고,
나머지는 amount_stats.py 와 같이 이름에 '수출'이 든 제품을 뺀다. 함께 들었다는 사실만 세며 궁합의 근거로 쓰지 않는다.
"""
from __future__ import annotations

import re
from collections import Counter
from itertools import combinations

from amount_stats import fmt, in_mg, pct

FORM_FACT_SLUGS = ("vitamin-c-forms", "magnesium-forms", "collagen-forms", "probiotics-forms")
SKEW = .4   # 한 회사 비중이 이 이상이면 화면에 밝힌다
MIN_YEAR, MIN_FORM = 100, 30   # 한 해 신고가 이보다 적으면 그 해를, 형태의 제품이 이보다 적으면 덧붙이는 문장을 쓰지 않는다
B_GROUP = {"vitamin-b1", "vitamin-b2", "niacin", "pantothenic-acid", "vitamin-b6", "biotin", "folate", "vitamin-b12", "vitamin-b-complex"}
# '같이 먹으면 안되는 영양제' 가이드가 다루는 조합 — 이유는 interactions.json 의 제목을 그대로 쓴다
AVOID_PAIRS = (("calcium", "iron"), ("iron", "zinc"), ("green-tea-extract", "iron"), ("calcium", "magnesium"), ("ginkgo", "omega-3"),
               ("garcinia", "green-tea-extract"), ("copper", "zinc"), ("vitamin-e", "vitamin-k"))


def domestic(products: list[dict]) -> list[dict]:
    return [p for p in products if "수출" not in str(p.get("name") or "")]


def pick_years(products: list[dict]) -> list[str]:
    """가장 최근 해부터 2년 간격으로 세 해 (신고가 MIN_YEAR 건 이상인 해만) — 오래된 해부터."""
    n = Counter(str(p.get("registeredAt") or "")[:4] for p in products)
    ok = sorted(y for y, c in n.items() if y.isdigit() and c >= MIN_YEAR)
    return [y for y in ok if int(ok[-1]) - int(y) in (0, 2, 4)]


def _daily(p: dict, iid: str) -> tuple | None:
    return next(((a["amount"], a["unit"]) for a in p.get("amounts") or [] if a.get("daily") and a.get("id") == iid), None)


def _months(text: str | None) -> int | None:
    """신고 자료의 소비기한 문구에서 개월 수 ('제조일로부터 18개월까지', '2년')."""
    m = re.search(r"(\d+)\s*(개월|년)", str(text or ""))
    return int(m[1]) * (12 if m[2] == "년" else 1) if m and int(m[1]) <= 60 else None


def _form_note(slug: str, iid: str, own: list[dict]) -> str:
    if len(own) < MIN_FORM:
        return ""
    if slug in ("vitamin-c-forms", "magnesium-forms"):
        v = [x for x in (_daily(p, iid) for p in own) if x]
        if len(v) < MIN_FORM:
            return ""
        (a, u), n = min(Counter(v).items(), key=lambda t: (-t[1], t[0]))
        return f"하루 함량이 확인된 {len(v):,}건에서 가장 많은 함량은 {fmt(a)}{u}({pct(n, len(v))}%)"
    if slug == "collagen-forms":
        n = sum(bool(re.search(r"피부\s*보습|자외선", p.get("function") or "")) for p in own)
        return f"피부 보습·자외선 기능성이 적힌 제품은 {n:,}건({pct(n, len(own))}%)"
    n = sum("fos" in (p.get("ingredients") or []) for p in own)
    life = Counter(m for m in (_months(p.get("shelfLife")) for p in own) if m)
    top = min(life.items(), key=lambda t: (-t[1], t[0])) if life else None
    return f"프락토올리고당이 함께 든 제품은 {pct(n, len(own))}%" + (f", 가장 많은 소비기한은 제조일부터 {top[0]}개월({pct(top[1], sum(life.values()))}%)" if top else "")


def form_facts(slug: str, iid: str, base: list[dict], forms: list[tuple[str, set[str]]]) -> dict | None:
    """forms: [(형태 이름, 제품 id 집합)] → {years, rows: [{label, n, shares, note}], unknown: 어느 형태에도 안 든 제품 수, skew: 한 회사 쏠림}"""
    years = pick_years(base)
    if slug not in FORM_FACT_SLUGS or len(years) < 2:
        return None
    per = {y: [p for p in base if str(p.get("registeredAt") or "").startswith(y)] for y in years}
    rows, skew = [], None
    for label, ids in forms:
        last = Counter(p.get("company") for p in per[years[-1]] if p["id"] in ids)
        if last and last.most_common(1)[0][1] >= max(MIN_FORM, SKEW * sum(last.values())):   # 한 회사가 대량 신고하면 비율이 시장 흐름처럼 읽힌다
            skew = {"label": label, "year": years[-1], "n": sum(last.values()), "top": last.most_common(1)[0][1]}
        own = [p for p in base if p["id"] in ids]
        rows.append({"label": label, "n": len(own), "shares": [pct(sum(p["id"] in ids for p in per[y]), len(per[y])) for y in years], "note": _form_note(slug, iid, own)})
    known = set().union(*(ids for _, ids in forms))
    return {"years": years, "rows": rows, "unknown": sum(p["id"] not in known for p in base), "total": len(base), "skew": skew}


def together(products: list[dict], by_id: dict[str, dict], top: int = 12) -> dict:
    """종합비타민류를 뺀 제품에서 한 제품에 함께 든 두 성분. B군은 하나로 묶는다."""
    own = [p for p in domestic(products) if "multivitamin" not in (p.get("ingredients") or [])]
    c: Counter = Counter()
    for p in own:
        ids = {("vitamin-b-complex" if i in B_GROUP else i) for i in p.get("ingredients") or [] if i in by_id}
        c.update(combinations(sorted(ids), 2))
    return {"total": len(own), "rows": [{"pair": k, "n": n} for k, n in sorted(c.items(), key=lambda t: (-t[1], t[0]))[:top]]}


def sizes(products: list[dict], by_id: dict[str, dict]) -> dict:
    """한 제품에 든 성분 수(성분 사전 기준). 묶음 이름(종합비타민·B군)은 성분으로 세지 않는다."""
    n = Counter()
    for p in domestic(products):
        k = len({i for i in p.get("ingredients") or [] if i in by_id} - {"multivitamin", "vitamin-b-complex"})
        if k:
            n["1종" if k == 1 else "2~4종" if k < 5 else "5~9종" if k < 10 else "10종 이상"] += 1
    total = sum(n.values())
    return {"total": total, "rows": [{"label": x, "n": n[x], "pct": pct(n[x], total)} for x in ("1종", "2~4종", "5~9종", "10종 이상") if n[x]]}


def amount_pairs(products: list[dict], by_id: dict[str, dict], top: int = 10) -> list[dict]:
    """하루 함량이 함께 적힌 두 성분과 가장 흔한 함량 짝. B군끼리의 짝은 뺀다."""
    c: dict[tuple, Counter] = {}
    for p in domestic(products):
        am = {a["id"]: in_mg(a["amount"], a["unit"]) for a in p.get("amounts") or [] if a.get("daily") and a.get("id") in by_id}
        for a, b in combinations(sorted(am), 2):
            if not (a in B_GROUP and b in B_GROUP):
                c.setdefault((a, b), Counter())[(am[a], am[b])] += 1
    rows = []
    for k, v in sorted(c.items(), key=lambda t: (-sum(t[1].values()), t[0]))[:top]:
        n = sum(v.values())
        mode, m = min(v.items(), key=lambda t: (-t[1], t[0]))
        rows.append({"pair": k, "n": n, "mode": mode, "mode_pct": pct(m, n)})
    return rows


def avoid_rows(products: list[dict], pairs: list[dict], by_id: dict[str, dict]) -> dict:
    """가이드가 다루는 주의 조합이 한 제품에 함께 든 건수와 그중 종합비타민류 건수."""
    title = {frozenset(p["pair"]): p for p in pairs}
    own, rows = domestic(products), []
    for a, b in AVOID_PAIRS:
        p = title.get(frozenset((a, b)))
        if a in by_id and b in by_id and p and p["type"] in ("caution", "avoid"):
            hit = [x for x in own if {a, b} <= set(x.get("ingredients") or [])]
            rows.append({"pair": (a, b), "n": len(hit), "multi": sum("multivitamin" in x["ingredients"] for x in hit), "why": p["title"]})
    return {"total": len(own), "rows": sorted(rows, key=lambda r: (-r["n"], r["pair"]))}
