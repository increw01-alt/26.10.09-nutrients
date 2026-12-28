#!/usr/bin/env python3
"""수집 데이터 점검 — 방금 수집한 데이터를 수집 전(--baseline-ref)과 비교해 비정상인 묶음을 찾는다.

  python scripts/check_data_health.py --baseline-ref HEAD             # 점검만. 비정상이 있으면 종료 코드 1
  python scripts/check_data_health.py --baseline-ref HEAD --restore   # 비정상인 묶음만 기준 시점 파일로 되돌리고 종료 코드 0

update-data.yml 이 수집 뒤·빌드 앞에서 --restore 로 돌린다. 한 API 가 고장 나도 나머지 데이터의 갱신은 계속된다.
'비정상' = 파일이 깨짐 · 목록이 빔 · _meta.total 과 실제 건수가 다름 · 수집 시각이 없음 · 건수나 성분 연결 수가 기준보다 크게 줆.
--restore 는 그 묶음의 경로를 기준 시점으로 덮어쓴다(커밋하지 않은 변경도 사라짐). 로컬에서는 점검만 쓴다.
되돌린 내용은 --out 파일에 적는다. 실제로 데이터가 크게 정리된 경우에는 워크플로를 allow_drop 으로 한 번 수동 실행한다.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _links(col):
    """성분 연결 수. 건수는 그대로인데 API 필드가 바뀌어 연결만 사라지는 고장을 잡는다."""
    return lambda rows: sum(len(r[col] or []) for r in rows)


# 묶음: 점검할 파일·목록 키 / 되돌릴 경로 / 허용 감소 비율 / 성분 연결 수 / 빈 목록 허용(기준도 비어 있을 때만)
GROUPS = {
    "products": {"label": "신고 제품", "file": "data/products/all.json", "key": "items",
                 "paths": ["data/products.json", "data/products"], "drop": 0.2, "links": _links("ingredients")},
    "materials": {"label": "기능성 원료", "file": "data/materials.json", "key": "items",
                  "paths": ["data/materials.json", "data/materials"], "drop": 0.2, "links": _links("ingredients")},
    "drugs": {"label": "의약품", "file": "data/drugs/names.json", "key": "p",
              "paths": ["data/drugs"], "drop": 0.2, "links": _links(2)},
    "recalls": {"label": "회수·판매중지", "file": "data/recalls.json", "key": "items",
                "paths": ["data/recalls.json"], "drop": 0.5, "may_be_empty": True},
    "blocked": {"label": "해외직구 반입차단 원료·성분", "file": "data/blocked.json", "key": "items",
                "paths": ["data/blocked.json"], "drop": 0.2},
    "news": {"label": "뉴스", "file": "data/news.json", "key": "items",
             "paths": ["data/news.json"], "drop": 0.5},
}


def problem(spec: dict, data, baseline=None, allow_drop: bool = False) -> str | None:
    """비정상이면 이유, 정상이면 None."""
    if not isinstance(data, dict) or not isinstance(data.get(spec["key"]), list):
        return "목록을 읽을 수 없음"
    rows, meta = data[spec["key"]], data.get("_meta") or {}
    old = (baseline or {}).get(spec["key"]) or []
    if not rows:
        return None if spec.get("may_be_empty") and not old else "목록이 비어 있음"
    if meta.get("total", len(rows)) != len(rows):
        return f"_meta.total {meta['total']}건과 실제 {len(rows)}건이 다름"
    if not meta.get("updatedAt"):
        return "수집 시각이 없음"
    if allow_drop or not old:
        return None
    counts = [("건수", len(old), len(rows))]
    if spec.get("links"):
        try:
            counts.append(("성분 연결", spec["links"](old), spec["links"](rows)))
        except (KeyError, IndexError, TypeError):
            return "항목 형식이 달라짐"
    for name, before, after in counts:
        if after < before * (1 - spec["drop"]):
            return f"{name} {before:,} → {after:,} ({spec['drop']:.0%} 초과 감소)"
    return None


def in_ref(root: Path, ref: str, rel: str) -> bool:
    return bool(subprocess.run(["git", "ls-tree", "--name-only", ref, "--", rel], cwd=root, check=True, capture_output=True, timeout=60).stdout.strip())


def baseline_json(root: Path, ref: str, rel: str):
    """기준 커밋의 파일. 그때 없던 파일이면 None, 커밋 자체를 못 읽으면 예외(점검을 건너뛴 채 통과시키지 않는다)."""
    if not in_ref(root, ref, rel):
        return None
    return json.loads(subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=root, check=True, capture_output=True, timeout=60).stdout)


def check(root: Path = ROOT, ref: str | None = None, allow_drop: bool = False) -> dict[str, str]:
    """{묶음: 이유}. 비어 있으면 모두 정상."""
    bad = {}
    for name, spec in GROUPS.items():
        try:
            data = json.loads((root / spec["file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        why = problem(spec, data, baseline_json(root, ref, spec["file"]) if ref else None, allow_drop)
        if why:
            bad[name] = why
    return bad


def restore(root: Path, ref: str, name: str) -> None:
    for rel in GROUPS[name]["paths"]:
        if in_ref(root, ref, rel):   # 기준 시점에 없던 경로는 되돌릴 것이 없다
            subprocess.run(["git", "restore", f"--source={ref}", "--worktree", "--", rel], cwd=root, check=True, timeout=120)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description="수집 데이터 점검")
    ap.add_argument("--baseline-ref", help="비교 기준 커밋 (예: HEAD)")
    ap.add_argument("--restore", action="store_true", help="비정상인 묶음을 기준 시점으로 되돌림")
    ap.add_argument("--allow-drop", action="store_true", help="건수·연결 감소는 허용 (빈 목록·깨진 파일은 여전히 막음)")
    ap.add_argument("--out", help="되돌린 내용을 적을 파일")
    args = ap.parse_args(argv)
    if args.restore and not args.baseline_ref:
        ap.error("--restore 에는 --baseline-ref 가 필요합니다")
    bad = check(root, args.baseline_ref, args.allow_drop)
    lines = [f"{GROUPS[n]['label']}: {why}" for n, why in bad.items()]
    for line in lines:
        print(f"::warning title=수집 데이터 비정상::{line}")
    if not bad:
        print("수집 데이터 점검: 모두 정상")
        return 0
    if not args.restore:
        return 1
    for name in bad:
        restore(root, args.baseline_ref, name)
    left = check(root, args.baseline_ref, args.allow_drop)
    if left:
        print(f"::error title=복원 실패::{left}")
        return 1
    print("비정상 데이터를 수집 전 상태로 되돌렸습니다: " + ", ".join(bad))
    if args.out:
        out = root / args.out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("### 수집 전 데이터로 되돌린 항목\n\n" + "".join(f"- {x}\n" for x in lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
