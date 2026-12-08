#!/usr/bin/env python3
"""건강기능식품 신고 정보의 '기준규격'(C003 STDR_STND)에서 성분별 표시 함량을 뽑는다.

기준규격은 제조사가 신고한 자유 서식 문장이라 형식이 제각각이다. 여기서는 다음 한 가지 꼴만 읽는다.

    4. 칼슘 : 표시량(285.9mg/1500mg)의 80~150%
    2. 진세노사이드 Rg1, Rb1 및 Rg3 의 합 : 표시량(9.0mg/2.25g)의 80% 이상

괄호 안은 '함량/기준량'이고, 기준량이 섭취 방법(NTK_MTHD)에서 계산한 1일 섭취량과 같을 때만 '하루 기준(daily)'으로 표시한다.
섭취 방법을 읽지 못했거나 기준량이 다르면 함량은 그대로 두되 daily 를 False 로 둔다 — 추정해서 환산하지 않는다.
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


def reclean_amounts(amounts: list[dict], label_ids: dict[str, str] | None = None) -> list[dict]:
    """저장돼 있던 표시 함량(--rebuild 는 기준규격 원문이 없다)에 지금의 이름 정리 규칙을 다시 적용한다. 숫자는 건드리지 않는다."""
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


_TIMES = re.compile(r"1\s*일\s*(\d{1,2})\s*회")
_PER_TIME = re.compile(r"1\s*회\s*(\d{1,2})\s*(캡슐|정|포|알|환|스틱|병|앰플|개|구미|젤리)")
_UNIT_MASS = re.compile(r"\(\s*" + _NUM + r"\s*(mg|g|㎎)\s*/\s*1?\s*(캡슐|정|포|알|환|스틱|병|앰플|개|구미|젤리)\s*\)")


def daily_mass_mg(intake: str) -> float | None:
    """섭취 방법 문장에서 1일 섭취량(mg)을 계산 — '1일 3회, 1회 2캡슐(250mg/1캡슐)' → 1500.
    횟수·개수·1개 중량 셋이 모두 한 번씩 분명히 적혀 있을 때만. 범위('1~2정')·조건문이 있으면 None."""
    s = intake or ""
    if re.search(r"\d\s*[~∼\-]\s*\d\s*(회|캡슐|정|포|알|환)", s):
        return None
    t, n, w = _TIMES.findall(s), _PER_TIME.findall(s), _UNIT_MASS.findall(s)
    if len(t) != 1 or len(n) != 1 or len(w) != 1 or n[0][1] != w[0][2]:
        return None
    return int(t[0]) * int(n[0][0]) * _num(w[0][0]) * _TO_MG[_unit(w[0][1])]


def product_amounts(standard: str, intake: str, label_ids: dict[str, str] | None = None) -> list[dict]:
    """제품 한 건의 표시 함량 — parse_standard 결과에 daily(기준량이 1일 섭취량과 같음이 확인됨)와 성분 id 를 붙인다.
    label_ids: norm_label(성분 이름·별칭) → 성분 사전 id. 이름이 정확히 같을 때만 연결한다('판토텐산 칼슘'을 칼슘에 붙이지 않도록)."""
    rows = parse_standard(standard)
    if not rows:
        return []
    daily = daily_mass_mg(intake)
    out = []
    for r in rows:
        e = {"label": r["label"], "amount": r["amount"], "unit": r["unit"], "per": r["per"], "perUnit": r["perUnit"],
             "daily": bool(daily and abs(r["per"] * _TO_MG[r["perUnit"]] - daily) <= daily * 0.01)}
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
