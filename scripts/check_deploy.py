"""배포 후 점검 — 실제 사이트가 내려주는 파일이 저장소의 빌드 결과와 같은지 대조한다.

JS·CSS·사진 주소의 ?v= 는 파일 내용 해시(build_site.asset_digest)라서, 받은 내용의 해시가 주소와 다르면
배포 전환 중에 옛 파일이 새 주소로 캐시된 것이다(1년 캐시라 저절로 풀리지 않는다).

점검이 스스로 옛 파일을 캐시에 넣지 않도록 순서를 지킨다:
  1) 대표 페이지와, 주소에 임의 값(?probe=)을 붙여 캐시를 거치지 않은 파일이 연달아 두 번 모두 새것일 때까지 기다린다
     (Cloudflare 가 배포 성공으로 표시한 직후에도 몇 초 동안 옛것과 새것이 섞여 나온다)
  2) 그다음에만 방문자가 쓰는 ?v= 주소를 연다

캐시는 지역마다 따로라 GitHub 서버(대개 미국)에서 통과해도 한국 쪽 캐시는 다를 수 있다. 한국에서 볼 때는 PC 에서 직접 실행한다.

  python scripts/check_deploy.py            # 전체
  python scripts/check_deploy.py --wait 0   # 새 파일을 기다리지 않고 바로 대조
종료 코드: 0 정상 · 1 옛 파일 발견 · 2 접속 문제 등으로 확인하지 못함
"""
from __future__ import annotations

import argparse
import hashlib
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://xn--og5b1hx9c.kr"
# 내용 해시(16진 8자)만 — 아이콘의 ?v=2 처럼 손으로 매긴 번호는 대조할 수 없어 뺀다
ASSET_RE = re.compile(r"(assets/[A-Za-z0-9_./-]+)\?v=([0-9a-f]{8})(?![0-9A-Za-z])")
# 화면이 새 파일을 가리키는지 볼 대표 페이지 (주소, 저장소 파일)
PAGES = [("/", "index.html"), ("/today", "today.html"), ("/my", "my.html"), ("/guides", "guides.html"),
         ("/compatibility", "compatibility.html"), ("/i/magnesium", "i/magnesium.html")]
SKIP_DIRS = {"node_modules", "reports", "app", "docs", "review"}


def digest(body: bytes) -> str:
    """build_site.asset_digest 와 같은 규칙(테스트가 대조)."""
    return hashlib.sha1(body.replace(b"\r\n", b"\n")).hexdigest()[:8]


def refs(html: str) -> set[tuple[str, str]]:
    return set(ASSET_RE.findall(html))


def site_refs(root: Path = ROOT) -> list[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for p in root.rglob("*.html"):
        parts = p.relative_to(root).parts
        if any(x in SKIP_DIRS or x.startswith(".") for x in parts[:-1]):
            continue
        found |= refs(p.read_text(encoding="utf-8"))
    return sorted(found)


def fetch(url: str) -> bytes:
    """본문. 일시 오류는 두 번 더 시도하고, 끝내 안 되면 예외."""
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; deploy-check)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except (urllib.error.URLError, OSError):
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    raise AssertionError


def compare(items, url_of, get, pool) -> tuple[list, list]:
    """(내용이 다른 항목, 받지 못한 항목과 사유)."""
    def one(item):
        try:
            return digest(get(url_of(item))) == item[1], ""
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
    stale, errors = [], []
    for item, (ok, err) in zip(items, pool.map(one, items)):
        if err:
            errors.append((item, err))
        elif not ok:
            stale.append(item)
    return stale, errors


def check_pages(get=fetch, site=SITE, root: Path = ROOT, pages=PAGES) -> tuple[list, list]:
    """대표 페이지가 가리키는 파일 주소가 저장소와 다른 페이지, 받지 못한 페이지."""
    old, errors = [], []
    for path, file in pages:
        try:
            live = refs(get(site + path).decode("utf-8", "replace"))
        except Exception as e:
            errors.append(((path, ""), f"{type(e).__name__}: {e}"))
            continue
        if live != refs((root / file).read_text(encoding="utf-8")):
            old.append(path)
    return old, errors


def check(items, get=fetch, site=SITE, wait=300, interval=15, workers=16,
          sleep=time.sleep, clock=time.monotonic, pages_fn=None, confirm=2) -> dict:
    """{old_pages, not_deployed, stale, errors}. 모두 새것임을 confirm 번 연달아 본 뒤에만 ?v= 주소를 연다.
    기다려도 안 되면 새 파일이 확인된 항목만 연다."""
    pages_fn = pages_fn or (lambda: check_pages(get, site))
    with ThreadPoolExecutor(workers) as pool:
        end, good = clock() + wait, 0
        while True:
            old_pages, page_errors = pages_fn()
            old, errors = compare(items, lambda i: f"{site}/{i[0]}?probe={secrets.token_hex(6)}", get, pool)
            left = len(old_pages) + len(page_errors) + len(old) + len(errors)
            good = 0 if left else good + 1
            if good >= confirm or clock() >= end:
                break
            print(f"새 파일을 기다리는 중 — {left}개 남음" if left else "모두 새 파일 — 한 번 더 확인", flush=True)
            sleep(interval)
        skip = set(old) | {i for i, _ in errors}
        ready = [i for i in items if i not in skip]
        stale, errs = compare(ready, lambda i: f"{site}/{i[0]}?v={i[1]}", get, pool)
    return {"old_pages": old_pages, "not_deployed": old, "stale": stale, "errors": page_errors + errors + errs}


def report(result: dict, total: int) -> int:
    def lines(title, rows):
        print(f"\n[{title}] {len(rows)}건")
        for r in rows[:30]:
            print("  -", r)
        if len(rows) > 30:
            print(f"  … 외 {len(rows) - 30}건")
    if result["stale"]:
        lines("옛 파일이 새 주소로 캐시됨", [f"{p}?v={v}" for p, v in result["stale"]])
        print("  → 해당 파일의 내용을 조금 바꿔(CSS·JS 는 주석, 그림은 다시 저장) 빌드·푸시하면 주소가 바뀌어 풀립니다."
              "\n    또는 Cloudflare 대시보드 Caching → Purge 에서 그 주소를 지웁니다.")
    if result["not_deployed"]:
        lines("새 파일이 아직 배포되지 않음", [p for p, _ in result["not_deployed"]])
    if result["old_pages"]:
        lines("페이지가 저장소와 다른 파일을 가리킴", result["old_pages"])
    if result["errors"]:
        lines("받지 못해 확인하지 못함", [f"{i[0]} — {e}" for i, e in result["errors"]])
    if result["stale"] or result["not_deployed"] or result["old_pages"]:
        return 1
    if result["errors"]:
        return 2
    print(f"배포 점검 통과 — 파일 {total}개와 대표 페이지 {len(PAGES)}개가 저장소와 같습니다.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wait", type=int, default=300, help="새 파일이 나올 때까지 기다릴 최대 초")
    args = ap.parse_args()
    items = site_refs()
    if not items:
        print("대조할 파일 주소를 찾지 못했습니다.")
        return 2
    print(f"파일 {len(items)}개 대조 시작", flush=True)
    result = check(items, wait=args.wait)
    return report(result, len(items))


if __name__ == "__main__":
    sys.exit(main())
