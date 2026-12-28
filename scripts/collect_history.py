#!/usr/bin/env python3
"""수집 이력 — 수집 실행마다 소스별 건수·기준 시각을 data/collect-history.json 에 한 줄씩 쌓고,
직전 기록보다 건수가 크게 줄어든 소스를 알린다(수집 실패·API 장애를 '데이터가 줄었다'로 착각하지 않도록).

  python scripts/collect_history.py [--out review/collect-report.md] [--drop 0.3] [--fail-on-drop]

수집기들이 쓰는 각 데이터 파일의 _meta(source·updatedAt·total)만 읽으므로 수집기 코드를 건드리지 않는다.
이력은 최근 KEEP 건만 남긴다. 건수가 --drop 비율(기본 30%) 넘게 줄면 보고서에 경고를 적고, --fail-on-drop 이면 실패로 끝낸다(기본은 경고만).
테스트: tests/test_collect_history.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, ROOT, log, now_iso, read_json, write_json  # noqa: E402

HISTORY = DATA_DIR / "collect-history.json"
KEEP = 90
SOURCES = (   # (키, 표시 이름, data/ 아래 파일)
    ("products", "신고 제품", "products.json"),
    ("materials", "기능성 원료", "materials.json"),
    ("recalls", "회수·판매중지", "recalls.json"),
    ("blocked", "해외직구 반입차단", "blocked.json"),
    ("drugs", "의약품", "drugs/names.json"),
    ("news", "뉴스", "news.json"),
)


def snapshot(data_dir: Path = DATA_DIR) -> dict:
    """소스별 {source, updatedAt, total}. 파일이 없으면 그 소스는 뺀다."""
    out = {}
    for key, _label, rel in SOURCES:
        d = read_json(data_dir / rel, None)
        if not d:
            continue
        meta = d.get("_meta") or {}
        total = meta.get("total")
        if total is None:
            total = len(d.get("items") or [])
        out[key] = {"source": meta.get("source", ""), "updatedAt": meta.get("updatedAt") or "", "total": int(total or 0)}
    return out


def drops(prev: dict | None, cur: dict, ratio: float) -> list[dict]:
    """직전 기록보다 건수가 ratio 넘게 줄어든 소스. 직전 건수가 0 이거나 기록이 없으면 판단하지 않는다."""
    out = []
    for key, c in cur.items():
        p = (prev or {}).get(key)
        if not p or not p.get("total"):
            continue
        if c["total"] < p["total"] * (1 - ratio):
            out.append({"key": key, "before": p["total"], "after": c["total"]})
    return out


def append(history: dict, at: str, cur: dict, keep: int = KEEP) -> dict:
    runs = list(history.get("runs") or [])
    if runs and runs[-1].get("sources") == cur:   # 수집 없이 다시 돌린 경우 같은 줄을 또 쌓지 않는다
        return {"_meta": history.get("_meta") or {}, "runs": runs}
    runs.append({"at": at, "sources": cur})
    return {"_meta": {"description": "수집 실행 이력 — scripts/collect_history.py 가 기록, 직접 수정하지 않음", "keep": keep}, "runs": runs[-keep:]}


def render(cur: dict, prev: dict | None, dropped: list[dict]) -> str:
    labels = {k: lbl for k, lbl, _ in SOURCES}
    out = ["# 수집 결과", "", "| 소스 | 건수 | 직전 | 기준 시각 | 출처 |", "|---|---:|---:|---|---|"]
    for key, c in cur.items():
        p = (prev or {}).get(key) or {}
        out.append(f"| {labels.get(key, key)} | {c['total']:,} | {p.get('total', '–') if p else '–'} | {c['updatedAt'] or '–'} | {c['source'] or '–'} |")
    out.append("")
    if dropped:
        out += ["## 건수가 크게 줄어든 소스", ""] + [f"- {labels.get(d['key'], d['key'])}: {d['before']:,} → {d['after']:,}" for d in dropped] + ["", "수집 실패나 API 장애일 수 있습니다. 실제 삭제로 단정하지 말고 수집 로그를 확인하세요.", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "review" / "collect-report.md"))
    ap.add_argument("--drop", type=float, default=0.3)
    ap.add_argument("--fail-on-drop", action="store_true")
    args = ap.parse_args()
    history = read_json(HISTORY, {}) or {}
    runs = history.get("runs") or []
    prev = runs[-1]["sources"] if runs else None
    cur = snapshot()
    dropped = drops(prev, cur, args.drop)
    write_json(HISTORY, append(history, now_iso(), cur), compact=False, quiet=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(cur, prev, dropped) + "\n", encoding="utf-8")
    for d in dropped:
        log.warning("수집 건수 급감: %s %d → %d", d["key"], d["before"], d["after"])
    log.info("수집 이력 기록: %s", ", ".join(f"{k} {v['total']}" for k, v in cur.items()))
    return 1 if (dropped and args.fail_on_drop) else 0


if __name__ == "__main__":
    sys.exit(main())
