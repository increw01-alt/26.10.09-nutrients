#!/usr/bin/env python3
"""핵심 가이드의 '신고 제품' 집계 — 기능성별로 실제 신고 제품에 든 인정 원료, 종합비타민의 함량, 의약품 상호작용 문구에 적힌 영양 성분을 센다.

순수 함수만 있으며 tests/test_guide_facts.py 가 검증한다. 화면은 build_site.py 의 guide_facts_html.
원료가 '든' 제품을 세는 것이라 그 원료의 기능성으로 신고했다는 뜻은 아니다(화면에도 적는다). 이름에 '수출'이 든 제품은 뺀다.
"""
from __future__ import annotations

import re
from collections import Counter

from amount_stats import DAILY_VALUE, in_mg, pct
from combo_facts import avoid_rows

MIN_ROW, MAX_ROWS = 3, 10
# match/exclude 는 공백을 뺀 기능성 문구에 대한 정규식. extra = 성분 사전에 없는 개별인정 원료 (이름, 제품에서 찾는 표기, 인정번호, 하루 섭취량)
# — 인정번호·섭취량은 data/materials.json 원문을 옮긴 것이고 테스트가 번호와 기능성을 대조한다.
FUNCTION_GUIDES = {
    "sleep": {"label": "수면", "match": "수면", "extra": [("미강주정추출물", "미강주정추출|쌀겨주정추출", "2018-3", "1g"), ("라임과피추출물", "라임과피추출", "2025-26", "300mg"), ("상추추출물", "상추추출", "2025-21", "1,000mg")]},
    "immunity": {"label": "면역", "match": "면역|신체방어", "exclude": "면역과민", "extra": [("베타글루칸분말", "베타글루칸분말", "2020-10", "412mg"), ("에키네시아추출물", "에키네시아추출", "2023-1", "200mg")]},
    "fatigue": {"label": "피로 개선", "match": "피로", "exclude": "눈의?피로", "extra": [("돈태반발효추출물", "돈태반발효추출", "2019-31", "320mg")]},
    "eye-health": {"label": "눈 건강", "match": "눈건강|황반|눈의?피로|건조한눈|시각적응", "extra": [("병풀추출분말", "병풀추출", "2021-24", "300mg"), ("차즈기추출물", "차즈기추출", "2019-17", "500mg"), ("감잎주정추출분말", "감잎주정추출", "2022-18", "600mg")]},
    "gut-health": {"label": "장 건강·배변", "match": "장건강|배변|유익균|유산균증식", "exclude": "요로[^.]*", "extra": [("자일로올리고당", "자일로올리고당", "2009-81", "0.7~7.5g"), ("이소말토올리고당", "이소말토올리고당", "2006-2", "8~12g")]},
    "liver-health": {"label": "간 건강", "match": "간건강|간세포|알콜성|알코올성|간기능|간손상", "extra": [("HK표고버섯균사체", "HK표고버섯균사체", "2010-35", "350mg"), ("레몬밤민들레추출복합물", "레몬밤민들레", "2022-22", "500mg"), ("청호추출분말", "청호추출|개똥쑥열수추출", "2021-20", "686mg")]},
    "joint-health": {"label": "관절·연골", "match": "관절|연골", "extra": [("참당귀추출분말", "참당귀추출분말", "2014-44", "800mg"), ("난각막분말", "난각막분말", "2023-35", "600mg"), ("난각막가수분해물", "난각막가수분해", "2024-9", "500mg"), ("오미자추출물", "오미자추출", "2018-9", "1,582mg"), ("천심련추출물", "천심련추출", "2022-3", "300mg"), ("가자추출물", "가자추출", "2022-12", "500mg")]},
    "skin-health": {"label": "피부 보습·자외선·피부 건강", "match": "피부보습|자외선|피부건강|피부상태", "extra": [("가다랑어엘라스틴펩타이드", "가다랑어엘라스틴", "2022-38", "100mg"), ("로즈마리추출물등복합물", "로즈마리추출물등복합물", "2021-18", "225mg"), ("풋사과농축분말", "풋사과농축분말", "2024-4", "1g"), ("수국잎열수추출물", "수국잎열수추출", "2020-8", "300~600mg")]},
}
# 성분 사전에 있는 원료의 하루 섭취량을 그 가이드의 기능성에 맞는 값만 짧게 — 성분 사전 dosage.daily 와 materials.json 원문에서 옮김
INTAKE = {
    "sleep": {"lactium": "유단백가수분해물 300mg", "ecklonia": "500mg", "ashwagandha": "Shoden 원료 120mg"},
    "immunity": {"red-ginseng": "진세노사이드 3~80mg", "ginseng": "진세노사이드 3~80mg", "aloe-gel": "총 다당체 110~420mg", "pga": "폴리감마글루탐산칼륨 1,000mg", "lactoferrin": "300mg", "chlorella": "총 엽록소 125~150mg", "zinc": "1일 기준치 8.5mg"},
    "fatigue": {"red-ginseng": "진세노사이드 3~80mg", "ginseng": "진세노사이드 3~80mg", "rhodiola": "200~600mg", "l-carnitine": "1.36~2g", "arginine": "6g"},
    "eye-health": {"omega-3": "건조한 눈 600~2,240mg", "lutein": "10~20mg", "astaxanthin": "6~12mg (2026년까지 만든 제품은 4~12mg)", "bilberry": "160~240mg"},
    "gut-health": {"probiotics": "1억~100억 CFU", "fos": "3~8g", "indigestible-dextrin": "식이섬유 4.2g 이상(배변)", "psyllium": "식이섬유 5g 이상(배변)", "aloe-gel": "총 다당체 110~420mg", "guar-gum": "식이섬유 5~11g"},
    "liver-health": {"milk-thistle": "실리마린 130mg", "hovenia": "2,460mg"},
    "joint-health": {"msm": "1,500~2,000mg", "boswellia": "원료별 400~1,000mg", "glucosamine": "1,500mg", "green-lipped-mussel": "200mg", "chondroitin": "2,000mg (2026년까지 만든 제품은 1,200~1,500mg)", "curcumin": "원료별 250mg 또는 1g"},
    "skin-health": {"collagen": "원료별 1~4g", "hyaluronic-acid": "120~240mg", "phosphatidylserine": "300mg", "pomegranate": "석류농축분말 1g", "gla": "160~300mg", "aloe-gel": "총 다당체 110~420mg"},
}
QUOTE_IDS = ("calcium", "iron", "magnesium", "vitamin-d", "vitamin-c", "vitamin-e")   # 칼륨은 혈중 농도·약 이름 문장이 대부분이라 뺀다
QUOTE_MAX = 130
MULTIVITAMIN_GUIDE, DRUG_GUIDE, AVOID_GUIDE = "multivitamin-guide", "with-medication", "do-not-take-together"
FACT_GUIDES = (*FUNCTION_GUIDES, MULTIVITAMIN_GUIDE, DRUG_GUIDE, AVOID_GUIDE)


def _squeeze(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def claims(spec: dict, text: str | None) -> bool:
    t = _squeeze(text)
    if spec.get("exclude"):
        t = re.sub(spec["exclude"], "", t)
    return bool(re.search(spec["match"], t))


def function_rows(slug: str, products: list[dict], by_id: dict[str, dict], guide_ids: list[str]) -> dict:
    """→ {label, total, rows: [{id|None, name, no, intake, n}], others: 가이드에 있지만 이 기능성 인정 문구가 없는 성분 id}"""
    spec = FUNCTION_GUIDES[slug]
    own = [p for p in products if claims(spec, p.get("function"))]
    known = {i for i, x in by_id.items() if claims(spec, x.get("mfdsFunction"))}
    c = Counter(i for p in own for i in set(p.get("ingredients") or []) if i in known)
    rows = [{"id": i, "name": by_id[i]["name"], "no": "", "intake": INTAKE[slug].get(i, ""), "n": n} for i, n in c.items()]
    texts = [_squeeze(f"{p.get('function')} {p.get('rawMaterials')}") for p in own]
    for name, rx, no, intake in spec["extra"]:
        rows.append({"id": None, "name": name, "no": no, "intake": intake, "n": sum(bool(re.search(rx, t)) for t in texts)})
    rows = sorted((r for r in rows if r["n"] >= MIN_ROW), key=lambda r: (-r["n"], r["name"]))[:MAX_ROWS]
    return {"label": spec["label"], "total": len(own), "rows": rows, "others": [i for i in guide_ids if i in by_id and i not in known]}


def multivitamin_rows(products: list[dict], by_id: dict[str, dict], top: int = 12) -> dict:
    """종합비타민으로 묶인 제품 가운데 하루 함량이 확인된 제품에서, 성분별로 함량이 적힌 비율과 가장 많은 함량."""
    own = [p for p in products if "multivitamin" in (p.get("ingredients") or []) and any(a.get("daily") for a in p.get("amounts") or [])]
    vals: dict[str, list] = {}
    for p in own:
        for i, a in {a["id"]: a for a in p["amounts"] if a.get("daily") and a.get("id") in DAILY_VALUE}.items():
            vals.setdefault(i, []).append(in_mg(a["amount"], a["unit"]))
    rows = []
    for i, v in vals.items():
        if i in by_id:
            (amount, unit), n = min(Counter(v).items(), key=lambda t: (-t[1], t[0]))
            rows.append({"id": i, "n": len(v), "pct": pct(len(v), len(own)), "mode": amount, "unit": unit, "mode_pct": pct(n, len(v)), "dv": in_mg(*DAILY_VALUE[i])})
    return {"total": len(own), "rows": sorted(rows, key=lambda r: (-r["n"], r["id"]))[:top]}


def mention_rules(js: str) -> list[tuple[str, re.Pattern]]:
    """assets/js/drugmentions.js 의 RULES 를 그대로 읽는다 — 의약품 상세 화면과 같은 규칙으로 세기 위해 규칙을 두 벌로 두지 않는다."""
    return [(i, re.compile(rx)) for i, rx in re.findall(r'^\s*\["([a-z0-9-]+)", /(.+)/\],?\s*$', js, re.M)]


def drug_rows(drugs: list[dict], by_id: dict[str, dict], rules: list[tuple[str, re.Pattern]]) -> dict:
    """약 설명서(e약은요) 상호작용 항목에서 영양 성분이 적힌 문장을 원문 그대로 고른다. '섞지 마십시오'(조제 주의)는 뺀다.
    → {total: 상호작용 문구가 있는 품목 수, rows: [{id, n: 그 성분이 적힌 품목 수, quote: 가장 많은 품목에 적힌 문장, cls: 그 문장이 가장 많은 약 분류}]}"""
    own = [d for d in drugs if (d.get("interaction") or "").strip()]
    rows = []
    for i, rx in rules:
        if i not in QUOTE_IDS or i not in by_id:
            continue
        n, quotes, kinds = 0, Counter(), {}
        for d in own:
            hit = {q for q in (t.strip() for t in re.split(r"\n+|(?<=[다오요음]\.)\s*", d["interaction"].replace("\r", ""))) if rx.search(q) and "섞지" not in q}
            n += bool(hit)
            for q in hit:
                if len(q) <= QUOTE_MAX:
                    quotes[q] += 1
                    kinds.setdefault(q, Counter())[str(d.get("cls") or "").replace(".", "·")] += 1
        if n >= MIN_ROW and quotes:
            quote = min(quotes.items(), key=lambda t: (-t[1], t[0]))[0]
            rows.append({"id": i, "n": n, "quote": quote, "cls": min(kinds[quote].items(), key=lambda t: (-t[1], t[0]))[0]})
    return {"total": len(own), "rows": sorted(rows, key=lambda r: (-r["n"], r["id"]))}


def guide_facts(products: list[dict], drugs: list[dict], by_id: dict[str, dict], guides: list[dict], js: str, pairs: list[dict] = ()) -> dict[str, dict]:
    products = [p for p in products if "수출" not in str(p.get("name") or "")]
    out = {}
    for g in guides:
        s = g["slug"]
        if s in FUNCTION_GUIDES:
            out[s] = {"kind": "function", **function_rows(s, products, by_id, [x["id"] for x in g["ingredients"]])}
        elif s == MULTIVITAMIN_GUIDE:
            out[s] = {"kind": "multivitamin", **multivitamin_rows(products, by_id)}
        elif s == DRUG_GUIDE:
            out[s] = {"kind": "drug", **drug_rows(drugs, by_id, mention_rules(js))}
        elif s == AVOID_GUIDE:
            out[s] = {"kind": "avoid", **avoid_rows(products, list(pairs), by_id)}
    return {s: e for s, e in out.items() if e["rows"]}
