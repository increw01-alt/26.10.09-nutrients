#!/usr/bin/env python3
"""수집 이력 — 수집 실행마다 소스별 건수·기준 시각을 data/collect-history.json 에 한 줄씩 쌓고,
직전 기록보다 건수가 크게 줄어든 소스를 알린다(수집 실패·API 장애를 '데이터가 줄었다'로 착각하지 않도록).

  python scripts/collect_history.py [--out review/collect-report.md] [--drop 0.3] [--fail-on-drop] [--stale-out review/stale.md]

수집기들이 쓰는 각 데이터 파일의 _meta(source·updatedAt·total)만 읽으므로 수집기 코드를 건드리지 않는다.
이력은 최근 KEEP 건만 남긴다. 건수가 --drop 비율(기본 30%) 넘게 줄면 보고서에 경고를 적고, --fail-on-drop 이면 실패로 끝낸다(기본은 경고만).
수집기는 실패해도 기존 파일을 두고 정상 종료하므로, 마지막 갱신이 STALE_DAYS 일을 넘긴 소스를 --stale-out 파일에 적는다(없으면 파일을 만들지 않음).
update-data.yml 이 그 파일을 보고 커밋까지 끝난 뒤 실행을 실패로 표시한다.
테스트: tests/test_collect_history.py
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, ROOT, log, now_iso, read_json, write_json  # noqa: E402

HISTORY = DATA_DIR / "collect-history.json"
KEEP = 90
STALE_DAYS = 3   # 매일 수집하므로 하루 이틀 실패는 넘기고 사흘째부터 알린다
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
        out[key] = {"source": meta.get("source", ""), "updatedAt": meta.get("checkedAt") or meta.get("updatedAt") or "", "total": int(total or 0)}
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


def stale(cur: dict, now: str, days: float = STALE_DAYS) -> list[dict]:
    """마지막 갱신이 days 일을 넘긴 소스. 파일이 없거나 시각이 없으면(한 번도 수집되지 않음) 함께 알린다."""
    out = []
    for key, _label, _rel in SOURCES:
        at = (cur.get(key) or {}).get("updatedAt") or ""
        try:
            age = (datetime.fromisoformat(now) - datetime.fromisoformat(at)).total_seconds() / 86400
        except (ValueError, TypeError):
            out.append({"key": key, "at": "", "days": None})
            continue
        if age >= days:
            out.append({"key": key, "at": at, "days": int(age)})
    return out


def render_stale(rows: list[dict]) -> str:
    labels = {k: lbl for k, lbl, _ in SOURCES}
    lines = [f"- {labels[r['key']]}: " + (f"{r['days']}일째 갱신되지 않음 (마지막 {r['at'][:10]})" if r["at"] else "수집된 적이 없음") for r in rows]
    return "\n".join(["## 갱신이 멈춘 소스", "", *lines, "", "사이트에는 마지막으로 받은 자료가 그대로 보입니다. 해당 수집 단계의 기록에서 실패 이유를 확인하세요.", ""])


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
    ap.add_argument("--stale-out", help="갱신이 멈춘 소스가 있을 때만 쓰는 파일")
    args = ap.parse_args()
    history = read_json(HISTORY, {}) or {}
    runs = history.get("runs") or []
    prev = runs[-1]["sources"] if runs else None
    cur = snapshot()
    dropped = drops(prev, cur, args.drop)
    now = now_iso()
    write_json(HISTORY, append(history, now, cur), compact=False, quiet=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(cur, prev, dropped) + "\n", encoding="utf-8")
    old = stale(cur, now)
    if old:
        log.warning("갱신이 멈춘 소스: %s", ", ".join(r["key"] for r in old))
        if args.stale_out:
            Path(args.stale_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.stale_out).write_text(render_stale(old), encoding="utf-8")
    for d in dropped:
        log.warning("수집 건수 급감: %s %d → %d", d["key"], d["before"], d["after"])
    log.info("수집 이력 기록: %s", ", ".join(f"{k} {v['total']}" for k, v in cur.items()))
    return 1 if (dropped and args.fail_on_drop) else 0


if __name__ == "__main__":
    sys.exit(main())
