#!/usr/bin/env python3
"""쇼핑 페이지 상품 점검 — data/shop-ranking.json 의 제휴 상품이 아직 팔리는지, 사진이 살아 있는지 보고서로 만든다.

사이트 데이터는 고치지 않는다. 확인하는 것은 둘뿐이다.
  - 제휴 상품(partner): 웰라이프 상품 페이지가 열리고 이름이 맞고 '구매하기' 버튼이 있는지
  - 모든 상품 사진 주소가 이미지로 열리는지
확인하지 않는 것(보고서에도 적는다):
  - 11번가 상품 페이지 — robots.txt 가 일반 자동 접속을 막아 두었다. 사람이 브라우저로 본다(우회하지 않음)
  - 제휴 링크(app.ac) — 자동으로 누르면 부정 클릭으로 보일 수 있어 요청하지 않는다

  python scripts/check_shop.py [--out review/shop-report.md]
테스트: tests/test_check_shop.py (네트워크 없음)
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, ROOT, log, read_json  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; supplement-site-watch)"
ITEM_URL = "https://www.wellife.co.kr/products/view/{}"
PAUSE = 0.5
GONE = (404, 410)


def squash(text: str) -> str:
    return re.sub(r"\s+", "", html.unescape(text))


def judge_page(name: str, status: int, page: str) -> str:
    """'' 이면 정상, 아니면 사유. '?' 로 시작하면 판단하지 못한 것."""
    if status in GONE:
        return "상품 페이지가 없습니다"
    if status != 200:
        return f"?응답 {status}"
    title = re.search(r'og:title"\s+content="([^"]*)', page)
    if not title:
        return "?상품명을 읽지 못했습니다"
    if squash(name) not in squash(title[1]):
        return f"상품명이 다릅니다: {html.unescape(title[1])[:60]}"
    body = re.sub(r"<script.*?</script>|<!--.*?-->", "", page, flags=re.S)
    if not re.search(r"<(?:button|a)\b[^>]*>\s*구매하기", body):
        return "'구매하기' 버튼이 없습니다(품절·판매 종료일 수 있음)"
    return ""


def judge_photo(status: int, ctype: str) -> str:
    if status in GONE or (status == 200 and not ctype.startswith("image/")):
        return "사진이 없습니다"
    return "" if status == 200 else f"?응답 {status}"


def fetch(session, url: str):
    try:
        r = session.get(url, timeout=20)
        r.encoding = "utf-8"
        return r.status_code, r.headers.get("content-type", ""), r
    except Exception as e:  # noqa: BLE001 — 한 건 실패가 나머지 점검을 막지 않게
        return 0, type(e).__name__, None


def run(session, data: dict, pause: float = PAUSE) -> list[tuple[str, str, str]]:
    out = []
    for p in data["partner"]:
        st, _, r = fetch(session, ITEM_URL.format(p["itemId"]))
        out.append((p["name"], "상품 페이지", judge_page(p["name"], st, r.text if r is not None else "")))
        time.sleep(pause)
    for x in [i for g in data["groups"] for i in g["items"]] + data["partner"]:
        st, ctype, _ = fetch(session, x["photo"])
        out.append((x["name"], "사진", judge_photo(st, ctype)))
        time.sleep(pause)
    return out


def render_report(rows: list[tuple[str, str, str]]) -> str:
    bad = [r for r in rows if r[2] and not r[2].startswith("?")]
    unknown = [r for r in rows if r[2].startswith("?")]
    L = ["# 쇼핑 페이지 상품 점검", "", f"확인 {len(rows)}건 · 바꿔야 할 것 {len(bad)}건 · 확인하지 못함 {len(unknown)}건", ""]
    for title, part in (("## 바꿔야 할 것", bad), ("## 확인하지 못함", unknown)):
        if part:
            L += [title, ""] + [f"- **{n}** ({k}): {why.lstrip('?')}" for n, k, why in part] + [""]
    return "\n".join(L + ["11번가 상품 페이지(자동 접속 차단)와 제휴 링크는 이 점검에 들어 있지 않습니다. 브라우저로 따로 확인하세요."])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "review" / "shop-report.md"))
    args = ap.parse_args()
    import requests
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    rows = run(session, read_json(DATA_DIR / "shop-ranking.json"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_report(rows) + "\n", encoding="utf-8")
    bad = [r for r in rows if r[2] and not r[2].startswith("?")]
    for n, k, why in bad:
        print(f"::warning title=쇼핑 상품 점검::{n} ({k}): {why}")
    log.info("쇼핑 상품 점검: %d건 중 바꿔야 할 것 %d건 → %s", len(rows), len(bad), out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
