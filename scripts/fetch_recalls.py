#!/usr/bin/env python3
"""
식품안전나라(식약처) 회수·판매중지 정보(I0490)에서 건강기능식품만 골라 data/recalls.json 으로 저장합니다.

사용법:
  FOODSAFETY_API_KEY=발급키 python scripts/fetch_recalls.py
  python scripts/fetch_recalls.py --sample      # 키 없이 기존 파일 유지 (CI 안전)

고르는 기준 (둘 중 하나):
  - 식품 유형(PRDLST_TYPE)·품목 분류(PRDLST_CD_NM)에 '건강기능식품'이 적혀 있음
  - 품목제조신고번호(PRDLST_REPORT_NO)가 우리 제품 데이터(data/products/detail)의 신고번호와 같음
회수는 특정 제조일자·소비기한 분량에만 해당하므로 그 범위(MNFDT·DISTBTMLMT)를 원문 그대로 싣고, 화면은
'이 제품 전체가 회수 대상'이라고 쓰지 않는다. 회수 사유·등급도 원문 그대로(요약·해석하지 않음).
응답이 비거나 실패하면 기존 파일을 유지한다. 내용이 같으면 파일을 다시 쓰지 않는다(매일 빈 커밋이 생기지 않게).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, env, log, now_iso, read_json, write_json  # noqa: E402
import fetch_products as fp  # noqa: E402

SERVICE = "I0490"
HFF_RE = re.compile(r"건강\s*기능\s*식품")
TEXT_MAX = 300                 # 사유·회수 방법 등 긴 문장 상한
SOURCE_URL = "https://www.foodsafetykorea.go.kr/portal/fooddanger/suspension.do"


def fetch_all(key: str, api_get=None) -> list[dict]:
    api_get = api_get or fp.api_get
    probe = api_get(key, SERVICE, 1, 1)
    total = int(probe.get("total_count") or 0)
    rows: list[dict] = []
    start = 1
    while start <= total:
        end = min(start + fp.PAGE - 1, total)
        chunk = api_get(key, SERVICE, start, end).get("row") or []
        if not chunk:
            log.warning("행 %s~%s 응답이 비어 있어 중단", start, end)
            break
        rows.extend(chunk)
        start = end + 1
    return rows


def is_hff(row: dict, product_ids: set[str]) -> bool:
    if HFF_RE.search(row.get("PRDLST_TYPE") or "") or HFF_RE.search(row.get("PRDLST_CD_NM") or ""):
        return True
    no = (row.get("PRDLST_REPORT_NO") or "").strip()
    return bool(no) and no in product_ids


def normalize(row: dict, product_ids: set[str]) -> dict:
    g = lambda k: fp.clip(row.get(k), TEXT_MAX)  # noqa: E731
    no = (row.get("PRDLST_REPORT_NO") or "").strip()
    rec = {
        "seq": (row.get("RTRVLDSUSE_SEQ") or "").strip(),
        "name": g("PRDTNM"),
        "company": g("BSSHNM"),
        "reportNo": no,
        "reason": g("RTRVLPRVNS"),
        "grade": g("RTRVL_GRDCD_NM"),
        "category": g("PRDLST_CD_NM"),
        "made": g("MNFDT"),
        "expiry": g("DISTBTMLMT"),
        "unit": g("FRMLCUNIT"),
        "postedAt": (row.get("CRET_DTM") or "").strip()[:10],
    }
    if no and no in product_ids:
        rec["productId"] = no
    return rec


def build(rows: list[dict], product_ids: set[str]) -> list[dict]:
    out, seen = [], set()
    for row in rows:
        if not is_hff(row, product_ids):
            continue
        rec = normalize(row, product_ids)
        key = rec["seq"] or (rec["reportNo"], rec["name"], rec["made"], rec["expiry"])
        if not rec["name"] or key in seen:
            continue
        seen.add(key)
        out.append(rec)
    out.sort(key=lambda r: (r["postedAt"], r["seq"]), reverse=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args()
    out_path = DATA_DIR / "recalls.json"
    existing = read_json(out_path, {"_meta": {}, "items": []}) or {"_meta": {}, "items": []}
    key = env("FOODSAFETY_API_KEY")
    if args.sample or not key:
        log.warning("FOODSAFETY_API_KEY 가 없어 회수·판매중지 수집을 건너뜁니다. 기존 데이터(%s건)를 유지합니다.", len(existing.get("items", [])))
        return 0
    try:
        rows = fetch_all(key)
    except Exception as e:  # noqa: BLE001
        log.warning("회수·판매중지 수집 실패, 기존 파일 유지: %s", e)
        return 0
    if not rows:
        log.warning("회수·판매중지 응답이 비어 기존 파일을 유지합니다.")
        return 0
    product_ids = set(fp.load_full_records(DATA_DIR))
    items = build(rows, product_ids)
    log.info("회수·판매중지 %s건 중 건강기능식품 %s건 (우리 제품과 연결 %s건)", len(rows), len(items), sum(1 for r in items if r.get("productId")))
    if items == existing.get("items") and existing.get("_meta", {}).get("source") == "mfds":
        # updatedAt 은 '목록이 바뀐 날'이라 두고 확인한 시각만 남긴다 — 없으면 수집이 며칠째 실패한 것과 구분되지 않는다
        log.info("내용이 같아 확인 시각만 고칩니다.")
        write_json(out_path, {"_meta": existing["_meta"] | {"scanned": len(rows), "checkedAt": now_iso()}, "items": items})
        return 0
    now = now_iso()
    write_json(out_path, {
        "_meta": {"source": "mfds", "sourceLabel": "식품의약품안전처 식품안전나라 회수·판매중지 정보", "sourceUrl": SOURCE_URL,
                  "service": SERVICE, "scanned": len(rows), "updatedAt": now, "checkedAt": now},
        "items": items,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
