"""배포 전 데이터 검사: 빈 목록·메타 불일치·수집 전 대비 급감을 차단한다."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# products.json은 첫 화면용 600건이므로 전체 목록을 검사한다.
DATASETS = {
    "products": ("data/products/all.json", "items"),
    "drugs": ("data/drugs/names.json", "p"),
    "materials": ("data/materials.json", "items"),
    "news": ("data/news.json", "items"),
}


def inspect_dataset(name: str, data: dict, previous: dict | None = None) -> int:
    key = DATASETS[name][1]
    rows = data.get(key)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{name}: 데이터가 비어 있거나 목록 형식이 아닙니다")
    meta = data.get("_meta", {})
    if meta.get("total") != len(rows):
        raise ValueError(f"{name}: _meta.total과 실제 건수가 다릅니다")
    if not meta.get("updatedAt"):
        raise ValueError(f"{name}: 마지막 수집 시각이 없습니다")
    if previous is not None:
        old = previous.get(key)
        if not isinstance(old, list) or not old:
            raise ValueError(f"{name}: 비교 기준 데이터가 유효하지 않습니다")
        # 실제 대량 회수·정리일 수도 있으므로 자동 게시를 멈추고 검토한다.
        if len(rows) < len(old) * 0.8:
            raise ValueError(f"{name}: 수집 전 {len(old)}건 → {len(rows)}건, 20% 초과 감소")
    return len(rows)


def check(root: Path = ROOT, baseline_ref: str | None = None) -> dict[str, int]:
    counts = {}
    for name, (filename, _) in DATASETS.items():
        current = json.loads((root / filename).read_text(encoding="utf-8"))
        previous = None
        if baseline_ref:
            raw = subprocess.run(
                ["git", "show", f"{baseline_ref}:{filename}"], cwd=root,
                check=True, capture_output=True, timeout=30,
            ).stdout
            previous = json.loads(raw)
        counts[name] = inspect_dataset(name, current, previous)
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline-ref", help="자동 수집 전 커밋(예: HEAD)")
    args = ap.parse_args()
    print(json.dumps(check(baseline_ref=args.baseline_ref), ensure_ascii=False))
