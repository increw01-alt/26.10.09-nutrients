#!/usr/bin/env python3
"""변경 후보 큐 — 자동 수집한 공식 원료 정보(data/materials.json)가 기준 시점과 달라진 것을 찾아,
성분 사전의 현재 문구와 나란히 놓은 '검토 후보' 마크다운 보고서를 만든다.

사이트의 성분 설명·섭취량·주의 문구는 이 스크립트로 바뀌지 않는다. 후보를 사람이 원문과 대조한 뒤에만 데이터 파일을 고친다.

  python scripts/review_candidates.py [--baseline-ref HEAD] [--out review/candidates.md]

기준 시점은 git 의 --baseline-ref 에 있는 data/materials.json 이다. 매일 수집 워크플로에서 수집 뒤·커밋 전에 실행하면
HEAD(어제 데이터)와 방금 받은 데이터의 차이가 그날의 후보가 된다. 상태 파일을 따로 두지 않는다.
기준을 읽지 못하면(첫 실행·얕은 체크아웃 오류) 후보 없이 그 사실만 적는다 — '변경 없음'으로 적지 않는다.
테스트: tests/test_review_candidates.py
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, ROOT, log, read_json  # noqa: E402

FIELDS = (("function", "기능성 내용"), ("intake", "1일 섭취량"), ("caution", "섭취 시 주의사항"))
SNIP = 300   # 보고서에 싣는 문구 길이 상한


def norm(v) -> str:
    return " ".join(str(v or "").split())


def diff_materials(old_items: list[dict], new_items: list[dict]) -> dict:
    """원료 id 기준으로 새로 생긴 것·없어진 것·문구가 바뀐 것을 가른다. 문구 비교는 공백 차이를 무시한다."""
    old = {m["id"]: m for m in old_items if m.get("id")}
    new = {m["id"]: m for m in new_items if m.get("id")}
    changed = []
    for mid, m in new.items():
        if mid in old:
            fields = [(k, label, norm(old[mid].get(k)), norm(m.get(k))) for k, label in FIELDS if norm(old[mid].get(k)) != norm(m.get(k))]
            if fields:
                changed.append({"material": m, "fields": fields})
    return {"added": [m for mid, m in new.items() if mid not in old], "removed": [m for mid, m in old.items() if mid not in new], "changed": changed}


def linked(m: dict) -> list[str]:
    return [i for i in (m.get("ingredients") or []) if isinstance(i, str)]


def snip(text: str) -> str:
    text = norm(text)
    return (text[:SNIP] + "…") if len(text) > SNIP else (text or "(빈 값)")


def render(diff: dict | None, by_id: dict, baseline: str, note: str = "") -> str:
    """diff 가 None 이면 기준을 읽지 못한 것 — 후보 없이 사유만 적는다."""
    out = [f"# 원료 정보 변경 후보 (기준: {baseline})", ""]
    if diff is None:
        return "\n".join(out + [f"기준 시점의 원료 정보를 읽지 못해 비교하지 않았습니다: {note}", "", "비교하지 못한 것이며 '변경 없음'이 아닙니다.", ""])
    total = len(diff["added"]) + len(diff["removed"]) + len(diff["changed"])
    out += [f"새 원료 {len(diff['added'])}건 · 문구 변경 {len(diff['changed'])}건 · 목록에서 빠짐 {len(diff['removed'])}건", "",
            "> 검토 후보입니다. 성분 사전은 자동으로 바뀌지 않으며, 원문(식품안전나라 인정 정보·고시)을 확인한 뒤에만 고칩니다.", ""]
    if not total:
        return "\n".join(out + ["변경 없음", ""])

    def ing_lines(m: dict) -> list[str]:
        lines = []
        for iid in linked(m):
            it = by_id.get(iid)
            if it:
                lines.append(f"  - 성분 사전 `{iid}` {it['name']} — 현재 기능성: {snip(it.get('mfdsFunction'))} / 현재 하루 섭취량: {snip((it.get('dosage') or {}).get('daily'))}")
        return lines or ["  - 연결된 성분 사전 항목 없음"]

    def head(m: dict) -> str:
        return f"**{m.get('name', '')}** ({m.get('type', '')}, 인정번호 {m.get('recognitionNo') or m.get('id')})"

    if diff["changed"]:
        out += ["## 문구가 바뀐 원료", ""]
        for c in sorted(diff["changed"], key=lambda c: (not linked(c["material"]), c["material"].get("name", ""))):   # 성분 사전과 연결된 것 먼저
            out.append(f"- {head(c['material'])}")
            for _k, label, before, after in c["fields"]:
                out += [f"  - {label} 이전: {snip(before)}", f"  - {label} 현재: {snip(after)}"]
            out += ing_lines(c["material"])
        out.append("")
    if diff["added"]:
        out += ["## 새로 생긴 원료", ""]
        for m in sorted(diff["added"], key=lambda m: (not linked(m), m.get("name", ""))):
            out.append(f"- {head(m)} — 기능성: {snip(m.get('function'))} / 1일 섭취량: {snip(m.get('intake'))}")
            out += ing_lines(m)
        out.append("")
    if diff["removed"]:
        out += ["## 목록에서 빠진 원료", "", "수집 실패나 일시 누락일 수 있으므로 인정 취소로 단정하지 않습니다.", ""]
        for m in sorted(diff["removed"], key=lambda m: (not linked(m), m.get("name", ""))):
            out.append(f"- {head(m)}")
            out += ing_lines(m)
        out.append("")
    return "\n".join(out)


def baseline_items(ref: str, rel: str = "data/materials.json") -> list[dict]:
    raw = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
    return json.loads(raw.decode("utf-8")).get("items", [])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--baseline-ref", default="HEAD")
    ap.add_argument("--out", default=str(ROOT / "review" / "candidates.md"))
    args = ap.parse_args()
    new_items = (read_json(DATA_DIR / "materials.json", {}) or {}).get("items", [])
    by_id = {i["id"]: i for i in (read_json(DATA_DIR / "ingredients.json", {}) or {}).get("items", [])}
    diff, note = None, ""
    try:
        old_items = baseline_items(args.baseline_ref)
        if not new_items:
            note = "현재 data/materials.json 이 비어 있음 (수집 실패로 보고 비교하지 않음)"
        else:
            diff = diff_materials(old_items, new_items)
    except Exception as e:  # noqa: BLE001
        note = str(e)[:160]
    report = render(diff, by_id, args.baseline_ref, note)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report + "\n", encoding="utf-8")
    if diff is None:
        log.warning("원료 변경 후보: 비교하지 못함 — %s", note)
    else:
        log.info("원료 변경 후보: 새 원료 %d · 문구 변경 %d · 빠짐 %d → %s", len(diff["added"]), len(diff["changed"]), len(diff["removed"]), out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
