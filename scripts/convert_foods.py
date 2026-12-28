#!/usr/bin/env python3
"""국가표준식품성분 DB 10.4 엑셀 → data/food-nutrients.json (흔히 먹는 식품만).

  python scripts/convert_foods.py <엑셀 경로>

엑셀은 농촌진흥청 '농식품올바로'에서 받는다(공공누리 제1유형, 출처 표시 조건). 저장소에는 원본을 두지 않고 고른 식품의 값만 싣는다.
openpyxl 은 이 스크립트만 쓴다. 값은 원문 숫자 그대로 옮긴다 — '-'(측정 안 함)는 넣지 않고, 'Tr'(미량)은 0, 괄호 값(인용·환산값)은 숫자만 옮긴다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET = "국가표준식품성분 Database 10.4"

# 성분 사전 id → (엑셀 열 제목, 엑셀 단위)
COLUMNS = {
    "calcium": ("칼슘", "mg"), "iron": ("철", "mg"), "magnesium": ("마그네슘", "mg"), "potassium": ("칼륨", "mg"), "zinc": ("아연", "mg"), "copper": ("구리", "mg"),
    "manganese": ("망간", "mg"), "selenium": ("셀레늄", "μg"), "molybdenum": ("몰리브덴", "μg"), "iodine": ("요오드", "μg"), "vitamin-a": ("비타민 A", "μg"),
    "vitamin-b1": ("티아민", "mg"), "vitamin-b2": ("리보플라빈", "mg"), "niacin": ("니아신당량(NE)", "mg"), "pantothenic-acid": ("판토텐산", "mg"), "vitamin-b6": ("비타민 B6", "mg"),
    "biotin": ("비오틴", "μg"), "folate": ("엽산_ 엽산당량", "μg"), "vitamin-b12": ("비타민 B12", "μg"), "vitamin-c": ("비타민 C", "mg"), "vitamin-d": ("비타민 D", "μg"),
    "vitamin-e": ("비타민 E", "mg"), "vitamin-k": ("비타민 K", "μg"),
}

OMEGA3 = ("에이코사 펜타에노산 (20:5(n-3))", "도코사 헥사에노산 (22:6(n-3))")   # EPA + DHA, 둘 다 측정한 식품만 더한다
# 같은 자료 안의 같은 식품(말린 고추·생선 통조림)은 0 인데 이 줄만 크게 나와 순위에 쓰지 않는 값
EXCLUDE = {(3022, "biotin"), (2166, "biotin")}

# 'DB10.4 색인' 번호 → 화면 이름. 먹는 상태(밥·데친 것·구운 것)를 우선 고르고, 그 상태의 자료가 없으면 생것이라고 적는다.
MAIN = {
    62: "백미밥", 126: "현미밥", 5: "귀리밥", 3281: "식빵", 353: "찰옥수수(삶은 것)", 427: "감자(찐 것)", 452: "고구마(찐 것)",
    565: "두부", 569: "유부", 558: "노란콩(삶은 것)", 550: "서리태(삶은 것)", 541: "강낭콩(삶은 것)", 605: "팥(삶은 것)", 3291: "렌틸콩(삶은 것)", 3292: "병아리콩(삶은 것)", 3554: "두유(무가당)", 3026: "낫토",
    795: "배추김치", 1065: "시금치(데친 것)", 988: "브로콜리(데친 것)", 1100: "양배추(생것)", 1207: "케일(생것)", 1017: "상추(생것)", 853: "깻잎(생것)", 985: "부추(생것)", 820: "당근(생것)",
    1272: "단호박(찐 것)", 1274: "애호박(데친 것)", 763: "풋고추(생것)", 1246: "빨간 파프리카(생것)", 1255: "초록 피망(생것)", 1224: "토마토(생것)", 1215: "콩나물(삶은 것)", 894: "무(생것)",
    912: "미나리(데친 것)", 1079: "쑥갓(데친 것)", 789: "근대(데친 것)", 1089: "아욱(데친 것)", 1106: "양파(생것)", 1198: "참취나물(데친 것)", 751: "고사리(데친 것)", 814: "냉이(데친 것)", 708: "비름나물(데친 것)",
    770: "고춧잎(데친 것)", 1131: "열무(데친 것)", 958: "시래기(삶은 것)", 1139: "오이(생것)", 1085: "아스파라거스(데친 것)",
    1508: "사과", 1461: "바나나", 1398: "귤", 1543: "오렌지", 1417: "딸기", 1580: "골드키위", 1581: "그린키위", 1529: "수박", 1378: "단감", 1464: "배", 1486: "복숭아", 1501: "블루베리", 1536: "아보카도",
    1435: "망고", 1584: "파인애플", 1570: "참외", 1592: "포도(거봉)", 1563: "자두", 1565: "자몽", 1573: "체리",
    1359: "표고버섯(데친 것)", 1362: "말린 표고버섯(삶은 것)", 1295: "느타리버섯(데친 것)", 1335: "양송이버섯(데친 것)", 1346: "새송이버섯(데친 것)", 1351: "팽이버섯(데친 것)", 1311: "목이버섯(데친 것)",
    1786: "소고기 등심(구운 것)", 1788: "소고기 양지(삶은 것)", 1700: "돼지고기 등심(구운 것)", 1712: "삼겹살(구운 것)", 3319: "돼지고기 수육(앞다리)", 1649: "닭가슴살(삶은 것)", 1658: "닭다리살(구운 것)", 3326: "오리고기(구운 것)",
    1982: "소 간(삶은 것)", 1729: "돼지 간(삶은 것)", 1676: "닭 간(삶은 것)", 1769: "순대",
    2060: "달걀(삶은 것)", 2073: "메추리알(삶은 것)", 2846: "우유", 2845: "플레인 요구르트", 2856: "모차렐라 치즈", 2861: "체다 치즈",
    2119: "고등어(구운 것)", 2412: "연어(구운 것)", 2345: "삼치(구운 것)", 2134: "꽁치(구운 것)", 2447: "뱀장어(구운 것)", 2255: "명태(구운 것)", 2179: "대구(구운 것)", 2106: "갈치(생것)", 2483: "조기(생것)", 2144: "광어(생것)",
    2168: "참다랑어 붉은살(생것)", 2166: "참치 통조림(기름 포함)", 2556: "굴(삶은 것)", 2575: "홍합(구운 것)", 2584: "바지락(생것)", 2565: "꼬막(생것)", 2525: "가리비(삶은 것)", 2736: "오징어(구운 것)", 2683: "문어(삶은 것)",
    2674: "낙지(생것)", 3526: "흰다리새우(삶은 것)", 2645: "꽃게(찐 것)", 2603: "골뱅이 통조림", 2788: "미역(생것)", 2795: "미역줄기(삶은 것)", 2782: "매생이(생것)", 2810: "파래(생것)",
}
# 말린 것·씨앗·기름·장류 — 100g 을 한 번에 먹지 않으므로 표를 따로 둔다
SMALL = {
    2767: "김(말린 것)", 2790: "미역(말린 것)", 2246: "중멸치(말린 것)", 2247: "잔멸치(말린 것)", 2259: "북어(말린 것)", 1360: "표고버섯(말린 것)", 630: "땅콩(볶은 것)", 664: "아몬드(볶은 것)", 695: "호두",
    682: "캐슈너트(볶은 것)", 671: "잣(볶은 것)", 694: "해바라기씨(볶은 것)", 678: "참깨(볶은 것)", 623: "들깨(볶은 것)", 698: "호박씨(볶은 것)", 657: "브라질너트", 688: "피스타치오(볶은 것)",
    2874: "들기름", 2894: "참기름", 2896: "콩기름", 2899: "해바라기유", 2891: "올리브유", 3031: "된장(재래)", 3020: "고추장", 3022: "고춧가루", 863: "마늘(구운 것)", 2950: "코코아 가루",
}


def parse_value(raw) -> float | None:
    """엑셀 칸 → 숫자. 측정하지 않은 칸은 None(0 으로 바꾸지 않는다)."""
    s = str(raw if raw is not None else "-").strip().strip("()").replace(",", "").strip()
    if s.lower() == "tr":
        return 0.0
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else None


def convert(rows: list[list]) -> list[dict]:
    head = [re.sub(r"\s+", " ", str(c or "")).strip() for c in rows[1]]
    units = [str(c or "").strip() for c in rows[2]]
    col = {}
    for iid, (name, unit) in COLUMNS.items():
        k = head.index(name)
        if units[k].replace("µ", "μ") != unit:
            raise SystemExit(f"{name} 단위가 다릅니다: {units[k]}")
        col[iid] = k
    epa, dha = (head.index(n) for n in OMEGA3)
    if units[epa] != "mg" or units[dha] != "mg":
        raise SystemExit("EPA·DHA 단위가 다릅니다")
    by_code = {int(r[0]): r for r in rows[3:] if r[0] is not None}
    out = []
    for kind, table in (("main", MAIN), ("small", SMALL)):
        for code, name in table.items():
            r = by_code[code]
            v = {i: parse_value(r[k]) for i, k in col.items() if (code, i) not in EXCLUDE}
            e, d = parse_value(r[epa]), parse_value(r[dha])
            v["omega-3"] = round(e + d, 2) if e is not None and d is not None else None
            out.append({"code": code, "name": name, "kind": kind, "original": re.sub(r"\s+", " ", str(r[3])).strip(), "src": str(r[4]).strip(), "v": {i: x for i, x in v.items() if x is not None}})
    return out


def main() -> None:
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(Path(sys.argv[1]).read_bytes()), read_only=True, data_only=True)
    rows = [list(r) for r in wb[SHEET].iter_rows(values_only=True)]
    foods = convert(rows)
    data = {"_meta": {"source": "농촌진흥청, 2026. 국가표준식품성분 DB 10.4", "url": "https://koreanfood.rda.go.kr", "license": "공공누리 제1유형(출처표시)", "updatedAt": "2026-12-28", "total": len(rows) - 3,
                      "note": "가식부 100g 기준. v 에 없는 성분은 측정하지 않은 것(0 이 아님). scripts/convert_foods.py 가 만든 파일이라 직접 고치지 않는다."}, "foods": foods}
    text = '{"_meta":' + json.dumps(data["_meta"], ensure_ascii=False) + ',"foods":[\n' + ",\n".join(json.dumps(f, ensure_ascii=False) for f in foods) + "\n]}\n"
    (ROOT / "data" / "food-nutrients.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"식품 {len(foods)}개 저장")


if __name__ == "__main__":
    main()
