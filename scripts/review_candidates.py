#!/usr/bin/env python3
"""변경 후보 큐 — 자동 수집한 공식 자료가 기준 시점과 달라진 것을 찾아 '검토 후보' 마크다운 보고서를 만든다.
  ① 원료 정보(data/materials.json): 새 원료·문구 변경·빠짐을 성분 사전의 현재 문구와 나란히
  ② 의약품(data/drugs/detail/*.json): 상호작용·주의 문구가 바뀐 품목, 허가 상태가 '정상'이 아니게 된 품목, 새로 생기거나 빠진 품목 수
  ③ 회수·판매중지(data/recalls.json): 새로 올라온 회수 건 (우리 제품 목록과 신고번호가 맞는 것 먼저)

사이트의 성분 설명·섭취량·주의 문구는 이 스크립트로 바뀌지 않는다. 후보를 사람이 원문과 대조한 뒤에만 데이터 파일을 고친다.

  python scripts/review_candidates.py [--baseline-ref HEAD] [--out review/candidates.md]

기준 시점은 git 의 --baseline-ref 에 있는 같은 파일들이다. 의약품은 기준과 달라진 조각 파일만 읽는다. 매일 수집 워크플로에서 수집 뒤·커밋 전에 실행하면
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


def snip_pair(before: str, after: str, lead: int = 30) -> tuple[str, str]:
    """긴 문구 두 개에서 처음 달라지는 곳 주변을 발췌한다(앞부분이 같으면 앞에서 자른 발췌는 둘이 똑같이 보인다)."""
    before, after = norm(before), norm(after)
    i = next((n for n, (a, b) in enumerate(zip(before, after)) if a != b), min(len(before), len(after)))
    start = max(0, i - lead)
    def cut(t: str) -> str:
        part = t[start:start + SNIP]
        return ("…" if start else "") + part + ("…" if len(t) > start + SNIP else "") if part else "(빈 값)" if not t else "…(여기서 끝남)"
    return cut(before), cut(after)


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
                sb, sa = snip_pair(before, after)
                out += [f"  - {label} 이전: {sb}", f"  - {label} 현재: {sa}"]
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


DRUG_FIELDS = (("interaction", "상호작용"), ("warn", "경고"), ("caution", "주의사항"))
DRUG_LIST_MAX = 40     # 보고서에 싣는 의약품 변경 건수 상한 (나머지는 건수만)
RECALL_LIST_MAX = 40


def diff_drugs(old_items: list[dict], new_items: list[dict]) -> dict:
    """의약품 품목(id 기준): 상호작용·경고·주의 문구가 바뀐 것, 허가 상태(cancel)가 새로 붙은 것, 새로 생긴·빠진 품목 id."""
    old = {d["id"]: d for d in old_items if d.get("id")}
    new = {d["id"]: d for d in new_items if d.get("id")}
    changed, cancelled = [], []
    for did, d in new.items():
        o = old.get(did)
        if not o:
            continue
        fields = [(k, label, norm(o.get(k)), norm(d.get(k))) for k, label in DRUG_FIELDS if norm(o.get(k)) != norm(d.get(k))]
        if fields:
            changed.append({"drug": d, "fields": fields})
        if d.get("cancel") and not o.get("cancel"):
            cancelled.append(d)
    return {"changed": changed, "cancelled": cancelled, "added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new))}


def diff_recalls(old_items: list[dict], new_items: list[dict]) -> list[dict]:
    """기준에 없던 회수 건. 식별은 수집기와 같은 키(회수 일련번호, 없으면 신고번호·제품명·제조일·소비기한)."""
    def key(r: dict):
        return r.get("seq") or (r.get("reportNo"), r.get("name"), r.get("made"), r.get("expiry"))
    have = {key(r) for r in old_items}
    return [r for r in new_items if key(r) not in have]


def render_drugs(diff: dict | None, note: str = "") -> str:
    out = ["# 의약품 정보 변경 후보", ""]
    if diff is None:
        return "\n".join(out + [f"비교하지 못했습니다: {note}", "", "비교하지 못한 것이며 '변경 없음'이 아닙니다.", ""])
    out += [f"문구 변경 {len(diff['changed'])}건 · 허가 상태 변경 {len(diff['cancelled'])}건 · 새 품목 {len(diff['added'])}건 · 빠진 품목 {len(diff['removed'])}건", "",
            "> 의약품 상세는 공공데이터를 그대로 보여 주므로 화면은 이미 새 문구입니다. 확인할 것은 `data/drug-pairings.json` 규칙과 약별 가이드 본문이 새 문구와 어긋나지 않는지입니다.", ""]
    if not (diff["changed"] or diff["cancelled"]):
        return "\n".join(out + ["문구·허가 상태 변경 없음", ""])
    if diff["cancelled"]:
        out += ["## 허가 상태가 바뀐 품목", ""] + [f"- **{d.get('name', '')}** ({d.get('company', '')}, 품목기준코드 {d['id']}) — {d.get('cancel')}" for d in diff["cancelled"][:DRUG_LIST_MAX]] + [""]
    if diff["changed"]:
        rows = sorted(diff["changed"], key=lambda c: (not c["drug"].get("ingredients"), c["drug"].get("name", "")))   # 영양 성분과 연결된 품목 먼저
        out += ["## 상호작용·주의 문구가 바뀐 품목", ""]
        for c in rows[:DRUG_LIST_MAX]:
            d = c["drug"]
            out.append(f"- **{d.get('name', '')}** ({d.get('company', '')}, 품목기준코드 {d['id']}{', 연결 성분 ' + ', '.join(d['ingredients']) if d.get('ingredients') else ''})")
            for _k, label, before, after in c["fields"]:
                sb, sa = snip_pair(before, after)
                out += [f"  - {label} 이전: {sb}", f"  - {label} 현재: {sa}"]
        if len(rows) > DRUG_LIST_MAX:
            out.append(f"- 그 밖 {len(rows) - DRUG_LIST_MAX}건")
        out.append("")
    return "\n".join(out)


def render_recalls(new_recalls: list[dict] | None, note: str = "") -> str:
    out = ["# 새 회수·판매중지", ""]
    if new_recalls is None:
        return "\n".join(out + [f"비교하지 못했습니다: {note}", "", "비교하지 못한 것이며 '새 회수 없음'이 아닙니다.", ""])
    if not new_recalls:
        return "\n".join(out + ["새로 올라온 회수 건 없음", ""])
    rows = sorted(new_recalls, key=lambda r: (not r.get("productId"), r.get("postedAt") or ""), reverse=False)
    out += [f"{len(rows)}건 (우리 제품 목록과 신고번호가 맞는 것 {sum(1 for r in rows if r.get('productId'))}건)", ""]
    for r in rows[:RECALL_LIST_MAX]:
        out.append(f"- {'**[제품 목록에 있음]** ' if r.get('productId') else ''}{r.get('name', '')} ({r.get('company', '')}) — {snip(r.get('reason'))} · 게시 {r.get('postedAt') or '–'}" + (f" · 소비기한 {r['expiry']}" if r.get("expiry") else ""))
    if len(rows) > RECALL_LIST_MAX:
        out.append(f"- 그 밖 {len(rows) - RECALL_LIST_MAX}건")
    out += ["", "제품 페이지와 '내 영양제'에는 수집 즉시 표시됩니다. 확인할 것은 대조가 맞게 붙었는지(다른 제조일자·동명 제품)입니다.", ""]
    return "\n".join(out)


def git_json(ref: str, rel: str):
    raw = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
    return json.loads(raw.decode("utf-8"))


def baseline_items(ref: str, rel: str = "data/materials.json") -> list[dict]:
    return git_json(ref, rel).get("items", [])


def changed_files(ref: str, rel_dir: str) -> list[str]:
    """기준 ref 와 작업 폴더 사이에 달라진 파일(추적 안 된 새 파일 포함)."""
    def run(*args):
        return [x for x in subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8").splitlines() if x]
    return sorted(set(run("diff", "--name-only", ref, "--", rel_dir)) | set(run("ls-files", "--others", "--exclude-standard", "--", rel_dir)))


def drugs_diff_from_git(ref: str, rel_dir: str = "data/drugs/detail") -> dict:
    old_items, new_items = [], []
    for rel in changed_files(ref, rel_dir):
        cur = read_json(ROOT / rel, None)
        if cur:
            new_items += cur.get("items", [])
        try:
            old_items += git_json(ref, rel).get("items", [])
        except subprocess.CalledProcessError:
            pass   # 기준에 없던 새 조각
    return diff_drugs(old_items, new_items)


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
    try:
        ddiff, dnote = drugs_diff_from_git(args.baseline_ref), ""
    except Exception as e:  # noqa: BLE001 — 한 묶음 실패가 다른 묶음을 막지 않는다
        ddiff, dnote = None, str(e)[:160]
    try:
        cur_recalls = read_json(DATA_DIR / "recalls.json", {}) or {}
        if (cur_recalls.get("_meta") or {}).get("source") in ("", "none", None):
            rnew, rnote = None, "회수 정보가 아직 수집되지 않음"
        else:
            rnew, rnote = diff_recalls(baseline_items(args.baseline_ref, "data/recalls.json"), cur_recalls.get("items", [])), ""
    except Exception as e:  # noqa: BLE001
        rnew, rnote = None, str(e)[:160]
    report = "\n".join([report, render_drugs(ddiff, dnote), render_recalls(rnew, rnote)])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report + "\n", encoding="utf-8")
    if diff is None:
        log.warning("원료 변경 후보: 비교하지 못함 — %s", note)
    else:
        log.info("원료 변경 후보: 새 원료 %d · 문구 변경 %d · 빠짐 %d → %s", len(diff["added"]), len(diff["changed"]), len(diff["removed"]), out)
    if ddiff is not None:
        log.info("의약품 변경 후보: 문구 변경 %d · 허가 상태 %d · 새 품목 %d · 빠짐 %d", len(ddiff["changed"]), len(ddiff["cancelled"]), len(ddiff["added"]), len(ddiff["removed"]))
    if rnew is not None:
        log.info("새 회수 %d건", len(rnew))
    return 0


if __name__ == "__main__":
    sys.exit(main())
