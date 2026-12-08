#!/usr/bin/env python3
"""공식 자료 변경 감시 — 식약처 고시·행정예고·보도자료, 한국영양학회 섭취기준 자료실의 새 글과
PubMed 의 새 메타분석·체계적 고찰을 찾아 '검토 후보' 마크다운 보고서로 만든다.

이 스크립트는 사이트 데이터를 고치지 않는다. 성분 설명·섭취 기준·궁합·약 상호작용은 자동 반영하지 않고,
사람이 보고서의 원문 링크를 확인한 뒤에만 데이터 파일을 고친다(문서의 요약·AI 답변만으로 고치지 않음).

상태 파일 없이 동작한다: 게시판은 글의 날짜가 최근 --days 일 안인 것만, PubMed 는 등록일(edat)이 최근 --days 일 안인 것만 본다.
그래서 주 1회 실행하면 지난 실행 이후의 새 글이 잡히고, 저장소에 아무것도 커밋하지 않는다.

  python scripts/watch_sources.py [--days 8] [--out review/watch-report.md] [--skip-pubmed] [--skip-boards]

설정: data/watch-sources.json (감시할 게시판·키워드, PubMed 검색어 덮어쓰기·제외 성분)
외부 요청에는 운영자 이름·이메일을 넣지 않는다(User-Agent 와 NCBI tool 값은 일반 이름).
테스트: tests/test_watch_sources.py (네트워크 없이 파싱·필터·보고서)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, KST, ROOT, log, read_json  # noqa: E402

CONFIG = DATA_DIR / "watch-sources.json"
USER_AGENT = "Mozilla/5.0 (compatible; supplement-site-watch)"   # 개인 정보 없는 일반 이름
NCBI_TOOL = "supplement-site-watch"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
DATE_RE = re.compile(r"(20\d\d)[-.](\d\d)[-.](\d\d)")
ROW_WINDOW = 1500        # 글 링크 뒤 이 글자 수 안에서 그 글의 날짜를 찾는다 (다음 글 링크 전까지만)
PUBMED_PAUSE = 0.4       # 초 — API 키 없이 초당 3회 제한


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()


def parse_board(page: str, link_re: str) -> list[dict]:
    """게시판 목록 HTML → [{id, title, date}]. link_re 는 글 링크에서 (글 번호)(제목 HTML) 두 묶음을 잡는 정규식.
    날짜는 링크 뒤 ROW_WINDOW 글자 안(다음 글 링크 전)에서 처음 나오는 YYYY-MM-DD. 날짜를 못 찾은 글은 date 가 빈 문자열."""
    rows, ms = [], list(re.finditer(link_re, page, re.S))
    for n, m in enumerate(ms):
        end = min(ms[n + 1].start() if n + 1 < len(ms) else len(page), m.end() + ROW_WINDOW)
        d = DATE_RE.search(page, m.end(), end)
        rows.append({"id": m.group(1), "title": clean(m.group(2)), "date": "-".join(d.groups()) if d else ""})
    seen, out = set(), []
    for r in rows:   # 공지로 고정된 글이 목록에 두 번 나오는 경우 한 번만
        if r["id"] not in seen and r["title"]:
            seen.add(r["id"])
            out.append(r)
    return out


def filter_recent(rows: list[dict], today: date, days: int, keywords: list[str] | None) -> list[dict]:
    """최근 days 일 안의 글 가운데 제목에 키워드가 든 것(키워드가 없으면 전부). 날짜를 못 읽은 글은 놓치지 않도록 남긴다."""
    since = (today - timedelta(days=days)).isoformat()
    out = []
    for r in rows:
        if r["date"] and r["date"] < since:
            continue
        if keywords and not any(k in r["title"] for k in keywords):
            continue
        out.append(r)
    return out


def pubmed_term(ingredient: dict, overrides: dict | None = None) -> str:
    """성분의 PubMed 검색어 — 설정의 덮어쓰기가 있으면 그것, 없으면 영문명에서 괄호 설명과 끝의 'extract' 를 뺀 이름을 제목에서 찾는다."""
    o = (overrides or {}).get(ingredient["id"])
    if o:
        return o
    name = re.sub(r"\s*\(.*?\)", "", ingredient.get("en") or "").strip()
    name = re.sub(r"\s+(complex\s+)?extract$", "", name, flags=re.I)   # 'Bilberry Extract' → 'Bilberry' (제목에 extract 가 없는 논문도 잡히도록)
    return f'"{name}"[Title]' if name else ""


def pubmed_query(term: str, types: list[str], extra: str = "") -> str:
    """extra: 설정의 pubmed.filter — 사람 대상 섭취 연구로 좁히는 조건(식물 생리·재료공학 논문이 섞이지 않도록)."""
    return f"({term}) AND ({' OR '.join(t + '[pt]' for t in types)})" + (f" AND ({extra})" if extra else "")


def render_report(today: date, days: int, boards: list[dict], pubmed: list[dict], errors: list[str]) -> str:
    """boards: [{label, url, rows: [{id, title, date, link}]}], pubmed: [{id, name, items: [{pmid, title, journal, pubdate}]}]"""
    n_posts = sum(len(b["rows"]) for b in boards)
    n_papers = sum(len(p["items"]) for p in pubmed)
    out = [f"# 공식 자료 변경 감시 보고서 ({today.isoformat()}, 최근 {days}일)", "",
           f"새 공지 {n_posts}건 · 새 메타분석·체계적 고찰 {n_papers}건" + (f" · 확인 실패 {len(errors)}건" if errors else ""), "",
           "> 이 보고서는 검토 후보 목록입니다. 사이트 데이터는 자동으로 바뀌지 않으며, 원문을 확인한 뒤에만 고칩니다.", ""]
    out += ["## 공지·고시", ""]
    for b in boards:
        out.append(f"### {b['label']} ({len(b['rows'])}건)")
        out.append("")
        if not b["rows"]:
            out.append(f"새 글 없음 — [목록]({b['url']})")
        for r in b["rows"]:
            out.append(f"- {r['date'] or '날짜 미확인'} · [{r['title']}]({r['link']})")
        out.append("")
    out += ["## PubMed 새 메타분석·체계적 고찰", ""]
    if not pubmed:
        out += ["새 논문 없음", ""]
    for p in pubmed:
        out.append(f"### {p['name']} (`{p['id']}`) — {len(p['items'])}건")
        out.append("")
        for it in p["items"]:
            out.append(f"- [{it['title']}](https://pubmed.ncbi.nlm.nih.gov/{it['pmid']}/) — {it.get('journal', '')} {it.get('pubdate', '')}".rstrip())
        out.append("")
    if errors:
        out += ["## 확인하지 못한 것", ""] + [f"- {e}" for e in errors] + ["", "확인 실패는 '변경 없음'이 아닙니다. 다음 실행에서 다시 확인합니다.", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- 네트워크
def fetch_text(session, url: str, encoding: str | None = None, params: dict | None = None) -> str:
    r = session.get(url, params=params, timeout=30, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    return r.content.decode(encoding or r.encoding or "utf-8", errors="replace")


def watch_boards(session, cfg: dict, today: date, days: int, errors: list[str]) -> list[dict]:
    out = []
    for b in cfg.get("boards", []):
        try:
            rows = parse_board(fetch_text(session, b["url"], b.get("encoding")), b["link"])
            if not rows:
                raise ValueError("목록에서 글을 하나도 읽지 못함 (페이지 구조가 바뀌었을 수 있음)")
            keep = filter_recent(rows, today, days, b.get("keywords") or cfg.get("keywords"))
            for r in keep:
                r["link"] = b["view"].format(id=quote(r["id"])) if b.get("view") else urljoin(b["url"], r["id"])
            out.append({"label": b["label"], "url": b["url"], "rows": keep})
        except Exception as e:  # noqa: BLE001 — 한 게시판 실패가 나머지를 막지 않는다
            errors.append(f"{b.get('label', b.get('url'))}: {str(e)[:120]}")
            out.append({"label": b["label"], "url": b["url"], "rows": []})
    return out


def watch_pubmed(session, cfg: dict, ingredients: list[dict], days: int, errors: list[str]) -> list[dict]:
    pc = cfg.get("pubmed") or {}
    types, skip, per = pc.get("types") or ["meta-analysis", "systematic review"], set(pc.get("skip") or []), int(pc.get("max") or 5)
    out, failed = [], 0
    for ing in ingredients:
        term = pubmed_term(ing, pc.get("terms"))
        if ing["id"] in skip or not term:
            continue
        try:
            time.sleep(PUBMED_PAUSE)
            res = json.loads(fetch_text(session, f"{EUTILS}/esearch.fcgi", params={"db": "pubmed", "retmode": "json", "retmax": per, "reldate": days, "datetype": "edat", "sort": "date", "tool": NCBI_TOOL, "term": pubmed_query(term, types, pc.get("filter") or "")}))
            ids = res.get("esearchresult", {}).get("idlist", [])
            if not ids:
                continue
            time.sleep(PUBMED_PAUSE)
            summ = json.loads(fetch_text(session, f"{EUTILS}/esummary.fcgi", params={"db": "pubmed", "retmode": "json", "tool": NCBI_TOOL, "id": ",".join(ids)})).get("result", {})
            items = [{"pmid": i, "title": clean(summ.get(i, {}).get("title", "")) or f"PMID {i}", "journal": summ.get(i, {}).get("source", ""), "pubdate": summ.get(i, {}).get("pubdate", "")} for i in ids]
            out.append({"id": ing["id"], "name": ing["name"], "items": items})
        except Exception as e:  # noqa: BLE001
            failed += 1
            if failed <= 5:
                errors.append(f"PubMed {ing['id']}: {str(e)[:100]}")
            if failed >= int(pc.get("maxFailures") or 10):   # 연속 장애면 남은 성분을 두드리지 않는다
                errors.append("PubMed 실패가 많아 남은 성분은 건너뜀")
                break
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "review" / "watch-report.md"))
    ap.add_argument("--skip-pubmed", action="store_true")
    ap.add_argument("--skip-boards", action="store_true")
    args = ap.parse_args()
    import requests
    cfg = read_json(CONFIG, {}) or {}
    today = datetime.now(KST).date()
    errors: list[str] = []
    session = requests.Session()
    boards = [] if args.skip_boards else watch_boards(session, cfg, today, args.days, errors)
    ingredients = (read_json(DATA_DIR / "ingredients.json", {}) or {}).get("items", [])
    pubmed = [] if args.skip_pubmed else watch_pubmed(session, cfg, ingredients, args.days, errors)
    report = render_report(today, args.days, boards, pubmed, errors)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report + "\n", encoding="utf-8")
    log.info("감시 보고서: 공지 %d건 · 논문 %d건 · 실패 %d건 → %s", sum(len(b["rows"]) for b in boards), sum(len(p["items"]) for p in pubmed), len(errors), out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
