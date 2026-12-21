"""시행일이 정해진 기준 변경을 그날부터 데이터에 반영한다 (data/scheduled-changes.json).

매일 자동 수집 워크플로가 빌드 직전에 실행한다. 시행일(KST)이 되기 전에는 아무것도 바꾸지 않고, 이미 반영한 규칙은 건너뛴다.
규칙은 원문 문구 치환이다: file 안의 before 를 after 로 바꾼다. item 이 있으면 그 id 의 항목 안에서만 바꾼다.
before 도 after 도 없으면 누군가 문구를 고친 것이므로 경고만 내고 나머지를 계속 적용한다.

  python scripts/apply_scheduled.py                     # 오늘 날짜로 적용
  python scripts/apply_scheduled.py --date 2027-01-01   # 그날이라고 가정하고 적용 (미리 볼 때는 저장소 복사본에서)
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KST, read_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _span(text: str, item: str | None) -> tuple[int, int]:
    """item 이 가리키는 최상위 항목(들여쓰기 6칸의 "id")의 구간. item 이 없으면 전체."""
    if not item:
        return 0, len(text)
    m = re.search(r'^ {6}"id": "%s"' % re.escape(item), text, re.M)
    if not m:
        return 0, 0
    nxt = re.compile(r'^ {6}"id": "', re.M).search(text, m.end())
    return m.start(), nxt.start() if nxt else len(text)


def state(text: str, change: dict) -> str:
    """"pending"(before 가 있음) · "done"(after 만 있음) · "missing"(둘 다 없음)"""
    a, b = _span(text, change.get("item"))
    part = text[a:b]
    if change["before"] in part.replace(change["after"], ""):
        return "pending"
    return "done" if change["after"] in part else "missing"


def apply_text(text: str, change: dict) -> str:
    a, b = _span(text, change.get("item"))
    return text[:a] + text[a:b].replace(change["before"], change["after"]) + text[b:]


def run(root: Path, today: str) -> dict:
    """적용 결과 {"applied": n, "missing": [설명]}. today 는 YYYY-MM-DD."""
    applied, missing, texts, crlf = 0, [], {}, {}
    for rule in read_json(root / "data" / "scheduled-changes.json", {"items": []})["items"]:
        if today < rule["effective"]:
            continue
        for ch in rule["changes"]:
            f = ch["file"]
            if f not in texts:
                raw = (root / f).read_bytes().decode("utf-8")
                crlf[f] = "\r\n" in raw
                texts[f] = [raw.replace("\r\n", "\n"), False]
            st = state(texts[f][0], ch)
            if st == "pending":
                texts[f] = [apply_text(texts[f][0], ch), True]
                applied += 1
            elif st == "missing":
                missing.append(f"{f}{' ' + ch['item'] if ch.get('item') else ''}: {ch['before'][:60]}")
    for f, (text, changed) in texts.items():
        if not changed:
            continue
        if f.endswith(".json"):   # 원본 데이터 기준일 — 페이지의 '최종 수정'과 sitemap lastmod 가 이 값을 쓴다
            text = re.sub(r'("updatedAt": ")(\d{4}-\d\d-\d\d)', lambda m: m[1] + max(m[2], today), text, count=1)
        (root / f).write_bytes((text.replace("\n", "\r\n") if crlf[f] else text).encode("utf-8"))
    return {"applied": applied, "missing": missing}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", default=datetime.now(KST).strftime("%Y-%m-%d"))
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--strict", action="store_true", help="못 찾은 문구가 있으면 나머지를 적용한 뒤 종료 코드 1")
    args = ap.parse_args()
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", args.date):
        ap.error("--date 는 YYYY-MM-DD 형식입니다")
    res = run(args.root, args.date)
    print(f"시행일이 된 기준 변경 {res['applied']}건 반영 ({args.date})")
    for m in res["missing"]:
        print(f"::warning::예정된 문구를 찾지 못함 — {m}")
    return 1 if args.strict and res["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
