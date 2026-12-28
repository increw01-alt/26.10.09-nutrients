#!/usr/bin/env python3
"""
식품안전나라 '해외직구식품 국내 반입차단 대상 원료·성분' 목록을 data/blocked.json 으로 저장합니다(인증키 없음).

사용법:
  python scripts/fetch_blocked.py

해외 제품 라벨 조회(overseas)에서 라벨의 영문 성분 이름과 대조하는 데 쓴다. 이름은 원문 그대로 싣고, 대조용 영문 이름(names)만 여기서 뽑는다.
'해제'된 줄은 싣지 않는다. 응답이 비거나 일부만 오면 기존 파일을 유지한다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, log, now_iso, read_json, write_json  # noqa: E402

API_URL = "https://www.foodsafetykorea.go.kr/ajax/fooddanger/selectFoodDirectImportBlockRawIrdntList.do"
SOURCE_URL = "https://www.foodsafetykorea.go.kr/portal/fooddanger/foodDirectImportBlockRawIrdnt.do"
PAGE = 100
HANGUL_RE = re.compile(r"[가-힣]")
NON_LATIN_RE = re.compile(r"[^\x20-\x7e]+")
SPLIT_RE = re.compile(r"[,，]\s+|[,，]$|[\n;]|(?<=[A-Za-z)])[,，](?=[A-Za-z])")   # '2,4-DNP' 의 쉼표는 나누지 않는다


AUTHOR_RE = re.compile(r"\s+(L|Linn|DC|Roth|Breitenbach|Karsch|Ruprecht|Schneider|Bailon)\.?$")   # 학명 뒤 명명자 — 라벨에는 보통 없다


def _clean(s: str) -> str:
    s = re.sub(r"\s+", " ", NON_LATIN_RE.sub(" ", s)).strip(" .,-*/")
    s = AUTHOR_RE.sub("", s)
    return s if re.search(r"[A-Za-z]", s) and len(re.sub(r"[^A-Za-z0-9]", "", s)) >= 2 else ""


def latin_names(eng: str, etc: str) -> list[str]:
    """영문명·기타명칭에서 라벨 대조에 쓸 영문 이름만 뽑는다. 영문명의 괄호는 부위·설명('resin')이라 버리고, 기타명칭의 괄호는 다른 이름이라 따로 싣는다."""
    out: list[str] = []

    def add(s: str) -> None:
        s = _clean(re.sub(r"\s+spp\.?$", "", s.strip()))
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s)

    for part in SPLIT_RE.split(re.sub(r"\([^()]*\)", " ", eng or "")):
        for p in (part or "").split("/"):
            add(p)
    inner: list[str] = []
    rest = re.sub(r"\(([^()]*)\)", lambda m: inner.append(m.group(1)) or " ", etc or "")
    for part in SPLIT_RE.split(rest):
        if part and not HANGUL_RE.search(part):
            add(part)
        elif part:   # 'N,N-Dimethyl … 등' 처럼 한글이 섞이면 영문 조각만 (한 글자 접두어는 버림)
            for frag in HANGUL_RE.split(part):
                if len(re.sub(r"[^A-Za-z]", "", frag)) >= 4:
                    add(frag)
    for part in inner:
        for p in SPLIT_RE.split(part):
            if p and not HANGUL_RE.search(p):
                add(p)
    return out


def fetch_all(post=None) -> list[dict]:
    post = post or (lambda data: requests.post(API_URL, data=data, timeout=60, headers={"User-Agent": "Mozilla/5.0"}).json())
    rows: list[dict] = []
    total, page = None, 1
    while total is None or len(rows) < total:   # start_idx 는 줄 번호가 아니라 쪽 번호
        d = post({"start_idx": page, "show_cnt": PAGE})
        chunk = d.get("infoList") or []
        total = int(d.get("total_cnt") or 0)
        if not chunk:
            break
        rows.extend(chunk)
        page += 1
    seqs = {r.get("block_raw_irdnt_seq") for r in rows}
    if not total or len(seqs) != total:
        raise ValueError(f"전체 {total}건 중 {len(seqs)}건만 받음")
    return rows


def build(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if r.get("appn_rels_dvs") != "Y" or r.get("del_yn") == "Y":
            continue
        g = lambda k: re.sub(r"\s+", " ", (r.get(k) or "")).strip()  # noqa: E731
        out.append({"seq": g("block_raw_irdnt_seq"), "ko": g("raw_irdnt_nm"), "en": g("raw_irdnt_eng_nm"), "etc": g("raw_irdnt_etc_nm"),
                    "date": g("appn_dt")[:10], "names": latin_names(r.get("raw_irdnt_eng_nm") or "", r.get("raw_irdnt_etc_nm") or "")})
    out.sort(key=lambda x: (x["date"], x["seq"]), reverse=True)
    return out


def main() -> int:
    path = DATA_DIR / "blocked.json"
    old = read_json(path, {"items": []}) or {"items": []}
    try:
        items = build(fetch_all())
    except Exception as e:  # noqa: BLE001
        log.warning("반입차단 원료·성분 수집 실패, 기존 파일(%d건) 유지: %s", len(old.get("items", [])), e)
        return 0
    if not items:
        log.warning("반입차단 원료·성분이 0건이라 기존 파일을 유지합니다.")
        return 0
    write_json(path, {"_meta": {"source": "mfds", "sourceLabel": "식품의약품안전처 식품안전나라 해외직구식품 반입차단 원료·성분", "sourceUrl": SOURCE_URL,
                                "total": len(items), "updatedAt": now_iso()}, "items": items}, compact=True)
    log.info("반입차단 원료·성분 %d건", len(items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
