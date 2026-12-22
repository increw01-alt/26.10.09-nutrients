#!/usr/bin/env python3
"""건강기능식품 신고 정보의 '기준규격'(C003 STDR_STND)에서 성분별 표시 함량을 뽑는다.

기준규격은 제조사가 신고한 자유 서식 문장이라 형식이 제각각이다. 여기서는 다음 한 가지 꼴만 읽는다.

    4. 칼슘 : 표시량(285.9mg/1500mg)의 80~150%
    2. 진세노사이드 Rg1, Rb1 및 Rg3 의 합 : 표시량(9.0mg/2.25g)의 80% 이상

괄호 안은 '함량/기준량'이고, 기준량이 1일 섭취량임이 섭취 방법(NTK_MTHD)으로 확인될 때만 '하루 기준(daily)'으로 표시한다(is_daily_base).
확인하지 못했거나 기준량이 다르면 함량은 그대로 두되 daily 를 False 로 둔다 — 숫자를 환산하지 않는다.
읽지 못한 줄은 버린다(틀린 숫자보다 빈칸이 낫다). 순수 함수만 있으며 tests/test_parse_standard.py 가 검증한다.
"""
from __future__ import annotations

import re

# 질량·국제단위만. CFU·% 처럼 합산할 수 없는 단위는 읽지 않는다
_UNIT = r"(mg|g|kg|㎎|㎍|μg|µg|ug|mcg|IU|iu)"
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_LINE = re.compile(r"^\s*(?:\d{1,2}\s*[.)]|\(\s*\d{1,2}\s*\)|[①-⑳])?\s*(?P<label>[^:：]{1,60}?)\s*[:：]\s*표시량\s*\(\s*" + _NUM + r"\s*" + _UNIT +
                   r"(?P<qual>[^/)]{0,20})?\s*/\s*" + _NUM + r"\s*" + _UNIT + r"\s*\)")
_UNIT_NORM = {"㎎": "mg", "μg": "㎍", "µg": "㎍", "ug": "㎍", "mcg": "㎍", "iu": "IU"}
_TO_MG = {"mg": 1.0, "g": 1000.0, "kg": 1_000_000.0, "㎍": 0.001}


def _num(v: str) -> float:
    return float(v.replace(",", ""))


def _unit(u: str) -> str:
    return _UNIT_NORM.get(u, u)


def norm_label(s: str) -> str:
    """성분 이름 대조용 — 공백·괄호·구두점을 없앤 소문자."""
    return re.sub(r"[\s()\[\]·,._\-]", "", (s or "")).lower()


_LEAD = re.compile(r"^(?:[\s\-*.\"'“”‘’•·㉑-㉟]+|\(\s*\d{1,2}\s*[})]?\s+|\(\s*[가-하]\s*\)\s*)+")
_TAIL_UNIT = re.compile(r"\s*\(\s*(?:%|％|mg|㎎|g|㎍|μg|µg|ug|mcg)\s*\)\s*$")
_NOT_INGREDIENT = re.compile(r"최종\s*제품|원료성\s*제품")


def clean_label(label: str) -> str:
    """기준규격 줄의 성분 이름에서 글머리(-, *, ㉑, 따옴표, 깨진 번호)와 끝의 시험 단위 표기 '(%)'·'(mg)'를 뗀다.
    성분 이름이 아닌 줄('최종제품')과 'mg/g'·'mg/kg' 같은 농도 단위(괄호 안 숫자가 g당 농도인지 전체 함량인지 알 수 없음)은 빈 문자열 — 그 줄은 버린다.
    '(-)-Hydroxycitric acid'·'(+)-Catechin' 처럼 이름의 일부인 괄호는 그대로 둔다."""
    s = (label or "").strip()
    if re.search(r"(?:mg|㎎|g|㎍|ug)\s*/\s*(?:kg|g|ml)", s, re.I) or _NOT_INGREDIENT.search(s):
        return ""
    prev = None
    while prev != s:
        prev = s
        s = _TAIL_UNIT.sub("", _LEAD.sub("", s)).strip()
    return s


def _link_id(label: str, label_ids: dict[str, str] | None) -> str | None:
    """성분 사전 id — 이름이 정확히 같을 때만. '셀레늄(또는 셀렌)' 같은 병기는 앞 이름으로 한 번 더 찾는다."""
    t = label_ids or {}
    return t.get(norm_label(label)) or t.get(norm_label(re.sub(r"\(\s*또는[^)]*\)", "", label)))


def reclean_amounts(amounts: list[dict], label_ids: dict[str, str] | None = None, intake: str | None = None) -> list[dict]:
    """저장돼 있던 표시 함량(--rebuild 는 기준규격 원문이 없다)에 지금의 이름 정리 규칙을 다시 적용한다. 숫자는 건드리지 않는다.
    intake(섭취 방법)를 주면 하루 기준 여부도 지금 규칙으로 다시 판정한다."""
    out, seen = [], set()
    for a in amounts or []:
        label = clean_label(a.get("label", ""))
        if not label or norm_label(label) in seen:
            continue
        seen.add(norm_label(label))
        e = dict(a, label=label)
        iid = _link_id(label, label_ids) if label_ids else None
        if iid:
            e["id"] = iid
        out.append(e)
    if intake is not None and out:
        _mark_daily(out, intake)
    return out


def parse_standard(text: str) -> list[dict]:
    """기준규격 문장 → [{label, amount, unit, per, perUnit}]. 같은 이름이 두 번 나오면 첫 줄만."""
    out, seen = [], set()
    for line in re.split(r"[\r\n]+", text or ""):
        m = _LINE.match(line)
        if not m:
            continue
        label = clean_label(m.group("label"))
        if not label:
            continue
        if (m.group("qual") or "").strip():      # 'mg α-TE'·'mg NE' 같은 수식어가 붙은 단위는 환산 규칙이 달라 읽지 않는다
            continue
        g = m.groups()                              # label, amount, unit, qual, per, perUnit
        amount, unit, per, per_unit = _num(g[1]), _unit(g[2]), _num(g[4]), _unit(g[5])
        if amount <= 0 or per <= 0 or per_unit not in _TO_MG or norm_label(label) in seen:
            continue
        if unit in _TO_MG and amount * _TO_MG[unit] > per * _TO_MG[per_unit]:   # 함량이 기준량보다 클 수 없다 — 잘못 읽은 줄
            continue
        seen.add(norm_label(label))
        out.append({"label": label, "amount": amount, "unit": unit, "per": per, "perUnit": per_unit})
    return out


_UNITS = r"캡슐|캅셀|정|포|알|환|스틱|병|앰플|개|구미|젤리|매|팩"
_TIMES = re.compile(r"1\s*일\s*(\d{1,2})\s*회")
_PER_TIME = re.compile(r"1\s*회\s*(\d{1,2})\s*(" + _UNITS + r")")
_MASS = re.compile(_NUM + r"\s*(mg|㎎|g)(?![a-zA-Z])")
_UNIT_MASS = re.compile(_NUM + r"\s*(?:mg|㎎|g)\s*/\s*1?\s*(" + _UNITS + r")|1\s*(?:" + _UNITS + r")\s*(?:당|[:：])\s*" + _NUM)   # '한 개의 무게'임이 분명한 표기
_DAY_COUNT = re.compile(r"1\s*일\s*(\d{1,2})\s*(?:" + _UNITS + r")")
_CONDITIONAL = re.compile(r"\d\s*[~∼～\-]\s*\d|(?:또는|혹은)[^.]*\d|이하|이상|어린이|소아|\d\s*세|주\s*\d\s*회|격일")


def is_daily_base(per_mg: float, intake: str) -> bool:
    """기준량(mg)이 1일 섭취량인지 섭취 방법 문장으로 확인한다.

    ① 무게가 적혀 있으면 '횟수 × (개수 ×) 무게'가 기준량과 같아야 한다 — '1일 2회, 1회 1포(5.5g)' ↔ 11g.
    ② 무게가 없으면 '1일 1회, 1회 n개' 제품만 인정한다. 2026-12-22 신고 자료에서 하루 한 번 제품 중 무게가 한 가지로 적힌 1,161건을 대조했을 때
       기준량이 하루 섭취량과 어긋난 단일 제형 제품은 없었다(어긋난 30건은 액상+정제 묶음처럼 무게가 나뉘어 적힌 것).
       하루 2회 이상은 1회분을 기준으로 적은 예(18건)가 있어 무게 없이는 인정하지 않는다.
    범위('1~2정')·대상별·조건 문장, 횟수가 여러 번 적힌 문장은 인정하지 않는다."""
    s = intake or ""
    times, counts = _TIMES.findall(s), _PER_TIME.findall(s)
    if per_mg <= 0 or len(times) != 1 or len(counts) > 1 or _CONDITIONAL.search(s):
        return False
    t, n = int(times[0]), int(counts[0][0]) if counts else None
    if t < 1 or n == 0 or any(int(c) != t * (n or 1) for c in _DAY_COUNT.findall(s)):
        return False
    masses = [_num(v) * _TO_MG[_unit(u)] for v, u in _MASS.findall(s)]
    if masses:
        if len(set(masses)) != 1:
            return False
        w = masses[0]
        if _UNIT_MASS.search(s):
            options = [t * n * w] if n else []
        else:                                        # '1회 2정(1,200mg)' 의 무게는 1회분일 수도, 한 정일 수도 있다
            options = [t * w] + ([t * n * w] if n else [])
        return any(abs(per_mg - x) <= x * 0.01 for x in options)
    return t == 1 and n is not None


def _mark_daily(rows: list[dict], intake: str) -> None:
    """기준량이 모두 같은 제품만 판정한다 — 줄마다 다르면 묶음 제품의 구성품별 기준량이다."""
    pers = {round(r["per"] * _TO_MG[r["perUnit"]], 6) for r in rows}
    ok = len(pers) == 1 and is_daily_base(next(iter(pers)), intake)
    for r in rows:
        r["daily"] = ok


def product_amounts(standard: str, intake: str, label_ids: dict[str, str] | None = None) -> list[dict]:
    """제품 한 건의 표시 함량 — parse_standard 결과에 daily(기준량이 1일 섭취량과 같음이 확인됨)와 성분 id 를 붙인다.
    label_ids: norm_label(성분 이름·별칭) → 성분 사전 id. 이름이 정확히 같을 때만 연결한다('판토텐산 칼슘'을 칼슘에 붙이지 않도록)."""
    rows = parse_standard(standard)
    if not rows:
        return []
    _mark_daily(rows, intake)
    out = []
    for r in rows:
        e = {"label": r["label"], "amount": r["amount"], "unit": r["unit"], "per": r["per"], "perUnit": r["perUnit"],
             "daily": r["daily"]}
        iid = _link_id(r["label"], label_ids)
        if iid:
            e["id"] = iid
        out.append(e)
    return out


def build_label_ids(ingredients: list[dict]) -> dict[str, str]:
    """성분 사전의 이름·별칭 → id. 이름(괄호 설명을 뗀 것 포함)이 별칭보다 우선한다 — B군 복합제의 별칭 '비타민B1'보다 비타민 B1 항목의 이름.
    같은 등급에서 두 성분이 같은 표기를 쓰면 그 표기는 연결하지 않는다."""
    def tier(pairs):
        table, clash = {}, set()
        for k, iid in pairs:
            if not k:
                continue
            if k in table and table[k] != iid:
                clash.add(k)
            table.setdefault(k, iid)
        return {k: v for k, v in table.items() if k not in clash}, clash
    names, name_clash = tier((norm_label(nm), it["id"]) for it in ingredients
                             for nm in (it.get("name", ""), re.sub(r"\s*\(.*?\)\s*", "", it.get("name", ""))))
    aliases, _ = tier((norm_label(nm), it["id"]) for it in ingredients for nm in (it.get("aliases") or []))
    return {k: v for k, v in aliases.items() if k not in name_clash} | names
