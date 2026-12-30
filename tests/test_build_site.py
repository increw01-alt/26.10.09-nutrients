"""scripts/build_site.py 의 PWA 관련 순수 함수 테스트. 실행: python -m unittest tests.test_build_site -v"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_site as B  # noqa: E402

HEAD = '<head>\n  <meta charset="UTF-8">\n  <link rel="icon" href="../assets/images/favicon.svg" type="image/svg+xml">\n  <link rel="stylesheet" href="../assets/css/style.css">\n</head>'


class PwaTagTests(unittest.TestCase):
    def test_ensure_pwa_tags_uses_root_prefix(self):
        out = B.ensure_pwa_tags(HEAD, "../")
        self.assertIn('<link rel="manifest" href="../manifest.webmanifest">', out)
        self.assertIn('href="../assets/images/app/apple-touch-icon.png?v=%s"' % B.ICON_V, out)   # /assets/images/* 는 7일 캐시라 버전으로 캐시를 피함
        self.assertLess(out.index('rel="icon"'), out.index(B.PWA_START))
        self.assertLess(out.index(B.PWA_END), out.index('rel="stylesheet"'))

    def test_pwa_tags_include_both_web_app_metas(self):
        out = B.pwa_tags("./")
        self.assertIn('<meta name="mobile-web-app-capable" content="yes">', out)
        self.assertIn('<meta name="apple-mobile-web-app-capable" content="yes">', out)   # iOS 16.4 미만

    def test_ensure_pwa_tags_is_idempotent_and_updates(self):
        once = B.ensure_pwa_tags(HEAD, "../")
        self.assertEqual(B.ensure_pwa_tags(once, "../"), once)
        self.assertEqual(once.count(B.PWA_START), 1)
        stale = once.replace("#246d4b", "#000000")
        self.assertIn("#246d4b", B.ensure_pwa_tags(stale, "../"))

    def test_ensure_pwa_tags_without_icon_link_is_unchanged(self):
        self.assertEqual(B.ensure_pwa_tags("<head></head>", "./"), "<head></head>")


class CleanLinkTests(unittest.TestCase):
    """내부 링크는 정식 주소(확장자 없음)·필터는 해시 — 308 이동과 중복 주소 색인을 막는다 (2026-12-23)."""

    def clean(self, s):
        return B.LINK_RE.sub(B.clean_link, s)

    def test_rules(self):
        for before, after in (
                ('href="../i/zinc.html"', 'href="../i/zinc"'), ('href="index.html"', 'href="./"'), ('href="../index.html#top"', 'href="../#top"'),
                ('href="/index.html"', 'href="/"'), ('action="finder.html"', 'action="finder"'), ('href="product.html?id=1"', 'href="product?id=1"'),
                ('href="../products.html?ingredient=gla"', 'href="../products#ingredient=gla"'), ('href="ingredients.html?tag=눈"', 'href="ingredients#tag=눈"'),
                ('href="../compatibility.html?items=a,b"', 'href="../compatibility#items=a,b"'), ('href="ingredients.html?q=a"', 'href="ingredients?q=a"')):
            self.assertEqual(self.clean(before), after)
            self.assertEqual(self.clean(after), after)   # 두 번 돌려도 같다

    def test_external_and_file_paths_untouched(self):
        for s in ('href="https://example.com/a.html"', 'href="//example.com/a.html"', 'data-path="i/zinc.html"', 'src="a.html"'):
            self.assertEqual(self.clean(s), s)

    def test_built_pages_have_no_redirecting_or_filter_query_links(self):
        for path in B.site_html_files():
            s = path.read_text(encoding="utf-8")
            self.assertIsNone(B.LINK_RE.search(s), path.name)
            self.assertNotRegex(s, r'href="[^":]*(?:compatibility|products|materials|ingredients)\?(?:items|ingredient|category|tag)=', path.name)


class ServiceWorkerBuildTests(unittest.TestCase):
    def test_help_page_is_a_static_page(self):
        # 사용 설명(help.html)은 색인되는 정적 페이지라 sitemap(STATIC_PAGES)에 들어간다
        self.assertIn("help.html", B.STATIC_PAGES)

    def test_today_home_is_precached(self):
        # 앱 첫 화면(today.html)은 my.html 처럼 오프라인에서도 열려야 한다
        self.assertIn("/today.html", B.precache_urls())

    def test_precache_urls_are_absolute_and_hashed(self):
        urls = B.precache_urls()
        self.assertIn("/offline.html", urls)
        self.assertNotIn("/manifest.webmanifest", urls)   # 매니페스트 요청은 서비스워커가 건드리지 않으므로 미리 받지 않는다
        self.assertTrue(any(u.startswith("/assets/js/data.js?v=") and len(u.split("?v=")[1]) == 8 for u in urls))
        self.assertTrue(all(u.startswith("/") for u in urls))
        self.assertEqual(urls, sorted(urls))
        self.assertFalse(any("vendor/capacitor" in u for u in urls))   # 앱 전용 런타임은 웹 방문자에게 미리 받게 하지 않는다

    def test_build_sw_writes_to_given_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "sw.js"
            ver = B.build_sw(out)
            src = out.read_text(encoding="utf-8")
        self.assertRegex(ver, r"^[0-9a-f]{8}$")
        self.assertIn(f'var VERSION = "{ver}";', src)
        self.assertNotIn("__VERSION__", src); self.assertNotIn("/*__PRECACHE__*/[]", src)
        for must in ("/my.html", "/offline.html", "/assets/images/favicon.svg"):   # 앱 첫 화면·오프라인 안내·파비콘은 해시 없이 precache
            self.assertIn(f'"{must}"', src)
        self.assertIn('"static-" + version', src)

    def test_sw_version_changes_when_precache_changes(self):
        t = "var x;"
        self.assertNotEqual(B.sw_version(t, ["/a?v=1"]), B.sw_version(t, ["/a?v=2"]))
        self.assertEqual(len(B.sw_version(t, ["/a"])), 8)

    def test_sw_version_changes_when_unhashed_precache_content_changes(self):
        # offline.html·아이콘처럼 URL 에 해시가 없는 파일은 내용 해시를 따로 섞어야 바뀐 내용이 배포된다
        t = "var x;"
        self.assertNotEqual(B.sw_version(t, ["/offline.html"], ["aaaaaaaa"]), B.sw_version(t, ["/offline.html"], ["bbbbbbbb"]))

    def test_precache_extra_digests_cover_every_unhashed_url(self):
        urls = B.precache_urls()
        unhashed = [u for u in urls if "?v=" not in u]
        self.assertEqual(len(B.precache_extra_digests()), len(unhashed))
        self.assertTrue(all(len(d) == 8 for d in B.precache_extra_digests()))

    def test_asset_digest_follows_rewritten_file(self):
        # 같은 경로의 파일이 빌드 중 다시 쓰이면(my.html 의 ?v= 스탬프 등) 캐시된 옛 해시가 아니라 새 내용의 해시를 돌려야 한다
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.css"
            p.write_bytes(b"a{}\n"); d1 = B.asset_digest(p)
            p.write_bytes(b"a{color:red}\n"); d2 = B.asset_digest(p)
        self.assertNotEqual(d1, d2)

    def test_sw_version_is_computed_from_stamped_html(self):
        """sw 버전은 ?v= 스탬프를 마친 뒤의 my.html·offline.html 내용으로 계산해야 한다. 스탬프 전 내용으로 계산하면 자산이 바뀐 커밋마다
        로컬(스탬프 전 파일로 빌드)과 CI(스탬프된 커밋을 받아 빌드)의 VERSION 이 갈려 CI 가 sw.js 커밋을 올리고 pull --rebase 가 충돌한다(10-22)."""
        import tempfile
        my = B.ROOT / "my.html"
        orig = my.read_bytes()
        try:
            dirty = re.sub(rb"\?v=[0-9a-f]{8}", b"?v=00000000", orig, count=1)   # 자산이 바뀐 뒤 아직 스탬프하지 않은 상태
            self.assertNotEqual(dirty, orig)
            my.write_bytes(dirty)
            B._DIGEST_CACHE.clear()
            with tempfile.TemporaryDirectory() as d:
                v1 = B.stamp_and_build_sw(Path(d) / "sw.js")
                v2 = B.stamp_and_build_sw(Path(d) / "sw.js")
            self.assertEqual(v1, v2, "같은 입력으로 다시 빌드하면 같은 버전이어야 한다")
            self.assertNotIn(b"?v=00000000", my.read_bytes())   # 스탬프가 돌아 bogus 해시가 바로잡혔다
            expect = B.sw_version(B.SW_TEMPLATE.read_text(encoding="utf-8"), B.precache_urls(), [B.asset_digest(B.ROOT / p) for p in B.PRECACHE_EXTRA if (B.ROOT / p).exists()])
            self.assertEqual(v1, expect, "버전은 디스크에 남는(스탬프된) 파일 내용과 맞아야 한다")
        finally:
            my.write_bytes(orig)
            B._DIGEST_CACHE.clear()

    def test_build_sw_fills_placeholders(self):
        B.build_sw()
        sw = (B.ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("__VERSION__", sw)
        self.assertNotIn("/*__PRECACHE__*/", sw)
        self.assertIn('"/offline.html"', sw)


class IngredientSourceTests(unittest.TestCase):
    META = {"sources": {"a": {"title": "기준 A", "url": "https://example.org/a"}, "b": {"title": "기준 B", "url": "https://example.org/b"}}, "defaultSources": ["a", "b"]}

    def test_review_block_shows_date_scope_and_checked_source_first(self):
        html = B.render_sources({"id": "x", "review": {"at": "2026-12-08", "scope": "섭취기준 수치", "sources": ["b"]}}, self.META)
        self.assertIn("원문 대조 2026-12-08", html); self.assertIn("섭취기준 수치", html)
        self.assertLess(html.index("기준 B"), html.index("기준 A"))   # 대조한 출처가 먼저, 나머지는 '그 밖에 참고한 기준'
        self.assertEqual(html.count("기준 B"), 1)

    def test_no_review_means_no_date(self):
        html = B.render_sources({"id": "x"}, self.META)
        self.assertNotIn("원문 대조", html); self.assertIn("기준 A", html)
        self.assertEqual(B.render_sources({"id": "x"}, {}), "")

    def test_validate_sources_rejects_unknown_id_and_bad_date(self):
        ok = {"_meta": self.META, "items": [{"id": "x", "review": {"at": "2026-12-08", "scope": "s", "sources": ["a"]}}]}
        B.validate_sources(ok)
        for bad in ({"at": "2026-12", "scope": "s", "sources": ["a"]}, {"at": "2026-12-08", "scope": "", "sources": ["a"]}, {"at": "2026-12-08", "scope": "s", "sources": ["zz"]}):
            with self.assertRaises(ValueError):
                B.validate_sources({"_meta": self.META, "items": [{"id": "x", "review": bad}]})

    def test_numeric_limit_only_on_kdri_reviewed_items(self):
        meta = {"sources": {"kdri-2025": {"title": "섭취기준", "url": "https://example.org/k"}}}
        rv = {"at": "2026-12-08", "scope": "s", "sources": ["kdri-2025"]}
        B.validate_sources({"_meta": meta, "items": [{"id": "x", "review": rv, "dosage": {"limit": {"mg": 35, "label": "성인 상한섭취량 35mg"}}}]})
        for item in ({"id": "x", "dosage": {"limit": {"mg": 35, "label": "l"}}}, {"id": "x", "review": rv, "dosage": {"limit": {"mg": 0, "label": "l"}}}, {"id": "x", "review": rv, "dosage": {"limit": {"mg": 35}}}):
            with self.assertRaises(ValueError):
                B.validate_sources({"_meta": meta, "items": [item]})


class DuplicateKeyTests(unittest.TestCase):
    def test_data_files_have_no_duplicate_keys(self):
        """같은 키가 두 번 있으면 json 이 앞의 값을 조용히 버린다 (12-22 은행잎·녹차 review 유실)."""
        for path in sorted((Path(__file__).resolve().parent.parent / "data").glob("*.json")):
            def check(pairs, name=path.name):
                keys = [k for k, _ in pairs]
                dup = {k for k in keys if keys.count(k) > 1} if len(set(keys)) != len(keys) else set()
                self.assertFalse(dup, f"{name}: 중복 키 {dup}")
                return dict(pairs)
            json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=check)


class KdriWordingTests(unittest.TestCase):
    """2025 한국인 영양소 섭취기준으로 바뀐 숫자의 옛 값과 잘못된 출처 표기가 글에 다시 들어오지 않게 한다."""
    STALE = {
        r"식약처 (성인 )?상한섭취량": "상한섭취량은 한국인 영양소 섭취기준(보건복지부·한국영양학회)",
        r"상한섭취량은[^.]*니코틴(산)?아미드 1,000mg": "니코틴아미드 상한은 850mg NE",
        r"상한(섭취량은)?[^.(]{0,12} 2,500mg(?!\))[^.]{0,6}(을 넘|입니다)": "칼슘 상한은 30세 이상 여성 2,000mg 도 함께",
    }

    def test_no_stale_reference_values(self):
        for name in ("ingredients", "guides", "compares", "form-compares", "drug-guides", "drug-pairings", "interactions", "glossary", "longterm", "tips"):
            text = (B.ROOT / "data" / f"{name}.json").read_text(encoding="utf-8")
            for pat, why in self.STALE.items():
                m = re.search(pat, text)
                self.assertIsNone(m, f"{name}: {m and m.group(0)} — {why}")


class PairBasisTests(unittest.TestCase):
    def test_basis_must_be_known_value(self):
        B.validate_pair_basis({"pairs": [{"pair": ["a", "b"]}, {"pair": ["a", "c"], "basis": "rule"}]})
        with self.assertRaises(ValueError):
            B.validate_pair_basis({"pairs": [{"pair": ["a", "b"], "basis": "guess"}]})
        meta = {"sources": {"s": {"title": "t", "url": "https://example.org"}}}
        B.validate_pair_basis({"_meta": meta, "pairs": [{"pair": ["a", "b"], "basis": "reviewed", "sources": ["s"]}]})
        for bad in ({"basis": "reviewed"}, {"basis": "reviewed", "sources": ["zz"]}):
            with self.assertRaises(ValueError):
                B.validate_pair_basis({"_meta": meta, "pairs": [dict(pair=["a", "b"], **bad)]})


class DsldMapTests(unittest.TestCase):
    """해외 제품 라벨 조회: 별칭 검증과 정적 페이지 등록."""

    def test_validate_dsld_map_rejects_unknown_ids(self):
        B.validate_dsld_map({"aliases": {"Fish Oil": "omega-3"}, "skip": ["multivitamin"]}, {"omega-3", "multivitamin"})
        with self.assertRaises(ValueError):
            B.validate_dsld_map({"aliases": {"Fish Oil": "no-such"}}, {"omega-3"})
        with self.assertRaises(ValueError):
            B.validate_dsld_map({"skip": ["no-such"]}, {"omega-3"})

    def test_overseas_page_is_static_page_without_claims_or_shop_links(self):
        self.assertIn("overseas.html", B.STATIC_PAGES)
        page = (B.ROOT / "overseas.html").read_text(encoding="utf-8")
        self.assertIn('rel="canonical" href="https://xn--og5b1hx9c.kr/overseas"', page)
        self.assertIn("assets/js/dsld.js", page)
        for word in ("치료", "예방", "완치"):
            self.assertNotIn(word, page)
        self.assertNotIn("data-query", page)   # 해외 제품에는 쇼핑 버튼을 넣지 않는다

class SafetyNoticeTests(unittest.TestCase):
    """약 병용 주의 4건(2026-12-21 근거 확인)·이상사례 신고 번호·해외직구 반입차단 안내."""

    @classmethod
    def setUpClass(cls):
        cls.items = {i["id"]: i for i in B.read_json(B.DATA_DIR / "ingredients.json")["items"]}
        cls.rules = {r["id"]: r for r in B.read_json(B.DATA_DIR / "drug-pairings.json")["rules"]}

    def test_drug_cautions_name_the_drug_and_have_sources(self):
        for iid, word, source in (("green-tea-extract", "나돌롤", "pubmed-24419562"), ("l-carnitine", "INR", "fda-levocarnitine"),
                                  ("cranberry", "INR", "pubmed-18516070"), ("ginkgo", "오메프라졸", "pubmed-15608563")):
            self.assertTrue(any(word in s for s in self.items[iid]["drugCautions"]), iid)
            self.assertIn(source, self.items[iid]["review"]["sources"])

    def test_drug_rules_cover_new_cautions(self):
        self.assertTrue({"cranberry", "l-carnitine"} <= {c["id"] for c in self.rules["warfarin"]["caution"]})
        self.assertTrue({"cranberry", "ginkgo"} <= {c["id"] for c in self.rules["acid-suppressant"]["caution"]})

    # 약 규칙 id → 성분 사전 문장에서 그 약을 가리키는 표현, 규칙에 넣지 않는 성분과 까닭
    DRUG_WORDS = {
        "warfarin": (r"항응고|와파린|쿠마딘|항혈전", {}),
        "nsaid": (r"아스피린|항혈소판|소염|NSAID|항염증제", {}),
        "antihypertensive": (r"혈압약|혈압조절제|혈압강하|고혈압", {}),
        "antidiabetic": (r"당뇨약|혈당약|혈당강하|인슐린", {"vitamin-b12": "메트포르민 규칙", "guar-gum": "메트포르민 규칙"}),
        "metformin": (r"메트포르민", {}),
        "antidepressant": (r"항우울|SSRI|세로토닌|MAO", {"vitamin-b2": "약이 요구량을 높임"}),
        "thyroid": (r"레보티록신|갑상선약|갑상선호르몬제", {}),
        "statin": (r"스타틴|고지혈|콜레스테롤약", {}),
        "acid-suppressant": (r"위산억제|위산분비 억제|PPI|H2차단제|오메프라졸", {}),
        "antacid": (r"제산제", {}),
        "sleep-aid": (r"수면제|진정제|졸음", {}),
        "contraceptive": (r"피임약", {"vitamin-b6": "약이 요구량을 높임", "vitamin-b2": "약이 지표를 낮춤"}),
        "antibiotic-chelate": (r"퀴놀론|테트라사이클린", {}),
        "bisphosphonate": (r"비스포스포네이트", {}),
        "diuretic": (r"이뇨제", {"aloe-gel": "전잎 제품만 해당"}),
        "hair-loss": (r"탈모약|전립선약", {}),
        "gout": (r"통풍약|알로푸리놀", {}),
        "methotrexate": (r"메토트렉세이트", {}),
        "anticonvulsant": (r"항경련제", {"vitamin-b-complex": "약이 요구량을 높임"}),
    }

    def test_every_dictionary_drug_caution_reaches_its_drug_rule(self):
        """성분 사전에 약 주의를 적으면 약별 규칙에도 있어야 한다 — 빠지면 가이드·의약품 상세·궁합 체크에 주의가 안 나온다.
        실패하면 data/drug-pairings.json 의 그 규칙에 성분을 넣거나, 넣지 않을 까닭을 위 표에 적는다."""
        missing = []
        for rid, (words, skip) in self.DRUG_WORDS.items():
            known = {x["id"] for x in self.rules[rid]["caution"] + self.rules[rid].get("good", [])}
            for iid, it in self.items.items():
                hit = [t for t in it["cautions"] + it["drugCautions"] if re.search(words, t)]
                if hit and iid not in known and iid not in skip:
                    missing.append(f"{rid} ← {iid}: {hit[0]}")
        self.assertEqual(missing, [])

    def test_long_caution_lists_show_every_name_and_fold_reasons(self):
        html = (B.ROOT / "drug-guide/warfarin.html").read_text(encoding="utf-8")
        summary = html[html.index('id="summary"'):html.index('id="caution"')]
        for c in self.rules["warfarin"]["caution"]:
            self.assertIn(f'"../i/{c["id"]}"', summary, c["id"])   # 이름은 접지 않는다
            self.assertEqual(html.count(f'href="../i/{c["id"]}"'), 2, c["id"])
        self.assertIn("<details", html[html.index('id="caution"'):])

    def test_adverse_event_line_on_ingredient_product_and_help(self):
        for path in ("i/ginkgo.html", "assets/js/pages/product.js", "help.html"):
            self.assertIn("1577-2488", (B.ROOT / path).read_text(encoding="utf-8"), path)

    def test_overseas_pages_link_official_import_block_list(self):
        for path in ("overseas.html", "en/overseas.html"):
            self.assertIn("https://allbaro.mfds.go.kr/blocked-ingredients", (B.ROOT / path).read_text(encoding="utf-8"), path)


class MobileLayoutTests(unittest.TestCase):
    """모바일 메뉴·하단 탭 바·떠 있는 버튼은 같은 경계(1024px)와 실제 탭 높이를 써야 서로 겹치지 않는다."""

    def test_breakpoints_and_tabbar_offset(self):
        css = (B.ROOT / "assets/css/style.css").read_text(encoding="utf-8")
        js = (B.ROOT / "assets/js/layout.js").read_text(encoding="utf-8")
        for rule in (".tabbar { display: none; }", ".go-results { bottom: 24px; }", ".pwa-banner { left: auto;"):
            self.assertIn("@media (min-width: 1024px) { " + rule, css)
        self.assertRegex(css, r"\.go-results \{[^}]*bottom: calc\(var\(--tabbar-h\) \+ 12px\)")
        self.assertRegex(css, r"\.mobile-menu \{[^}]*overflow-y: auto")
        for needle in ("md:gap-2 lg:ml-0", "mobile-menu lg:hidden", "icon-button lg:hidden", "lg:bottom-5", "innerWidth >= 1024"):
            self.assertIn(needle, js)


class ColorContrastTests(unittest.TestCase):
    """가장 연한 글자색(ink-400)도 사이트에서 쓰는 밝은 배경 위에서 읽을 수 있어야 한다 (WCAG AA 4.5:1)."""

    @staticmethod
    def ratio(a, b):
        def lum(h):
            v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, bl = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
            return .2126 * r + .7152 * g + .0722 * bl
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + .05) / (lo + .05)

    def test_lightest_text_colors_are_readable(self):
        cfg = (B.ROOT / "tailwind.config.cjs").read_text(encoding="utf-8")
        ink = re.search(r"ink: \{([^}]*)\}", cfg).group(1)
        for shade in ("400", "500"):
            color = re.search(shade + r': "(#[0-9a-f]{6})"', ink).group(1)
            for bg in ("#ffffff", "#f8faf5", "#f6f7f3", "#eff5ec"):
                self.assertGreaterEqual(self.ratio(color, bg), 4.5, (shade, bg))

    def test_shop_buttons_are_readable(self):
        colors = re.findall(r'key: "(\w+)".*?color: "(#[0-9a-f]{6})"', (B.ROOT / "assets/js/config.js").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(colors), 6)
        for key, color in colors:
            self.assertGreaterEqual(self.ratio("#ffffff", color), 4.5, key)

    def test_scroll_tables_contain_hidden_text(self):
        # position: relative 가 없으면 표 안의 .sr-only 가 휴대폰에서 페이지 폭을 늘린다
        css = (B.ROOT / "assets/css/style.css").read_text(encoding="utf-8")
        for name in ("chart-matrix-wrap", "timing-table-wrap"):
            self.assertIn("." + name + " { position: relative; overflow-x: auto", css)


class DescriptionTests(unittest.TestCase):
    """성분·용어 페이지의 설명문이 낱말이나 문장 중간에서 끊긴 채 끝나지 않는다."""

    def test_descriptions_end_cleanly(self):
        for d in ("i", "term"):
            for path in (B.ROOT / d).glob("*.html"):
                desc = re.search(r'<meta name="description" content="([^"]*)"', path.read_text(encoding="utf-8"))[1]
                self.assertRegex(desc, r"[.!?)…]$", path.name)


class AccessibilityTests(unittest.TestCase):
    """걸러 보기 결과가 화면낭독기에 전달되고, 키보드 초점이 보인다."""

    def test_result_counts_are_announced(self):
        for page, iid in (("ingredients", "result-count"), ("products", "product-count"), ("news", "news-count"), ("materials", "material-count"),
                          ("search", "search-summary"), ("compatibility", "compat-status")):
            self.assertRegex((B.ROOT / f"{page}.html").read_text(encoding="utf-8"), rf'id="{iid}"[^>]*role="status"', page)
        self.assertIn('<span role="status">표시 <span id="term-count">', (B.ROOT / "glossary.html").read_text(encoding="utf-8"))

    def test_filter_buttons_expose_state(self):
        for page in ("ingredients", "news", "materials"):
            self.assertIn('setAttribute("aria-pressed"', (B.ROOT / f"assets/js/pages/{page}.js").read_text(encoding="utf-8"), page)

    def test_inputs_show_focus(self):
        css = (B.ROOT / "assets/css/style.css").read_text(encoding="utf-8")
        self.assertIn(".search-panel input:focus-visible { outline: 2px", css)
        self.assertRegex(css, r"main:not\(\.home\) textarea:focus-visible \{ outline: 2px")


class IngredientFaqTests(unittest.TestCase):
    def test_every_ingredient_has_enough_questions(self):
        by = {i["id"]: i for i in json.loads((B.ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        for i in by.values():
            self.assertGreaterEqual(len(i["faq"]), 3, i["id"])
            self.assertEqual(len({f["q"] for f in i["faq"]}), len(i["faq"]), i["id"])

    def test_advice_does_not_contradict_official_cautions(self):
        """가르시니아 + 체지방 감소 원료, 아쉬아간다 + 졸음 유발 약, 비타민E 상한 (식약처 주의사항·섭취기준과 같은 안내)"""
        by = {i["id"]: i for i in json.loads((B.ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        self.assertIn("체지방 감소", by["l-carnitine"]["mfdsFunction"])   # 개별인정 제2010-50호·제2012-19호
        self.assertNotIn("지구력", by["l-carnitine"]["mfdsFunction"])
        self.assertNotIn("간 건강", by["curcumin"]["mfdsFunction"])   # 강황추출물 인정은 근력·관절·인지기능 (간은 발효울금 3등급뿐)
        for word in ("근력", "관절", "인지기능"):
            self.assertIn(word, by["curcumin"]["mfdsFunction"])
        self.assertNotIn("300~500mg", by["boswellia"]["dosage"]["daily"])
        self.assertIn("1~4g", by["collagen"]["dosage"]["daily"])
        self.assertTrue(any("항혈전제" in c for c in by["pomegranate"]["drugCautions"]))
        for iid in ("cla", "cissus", "garcinia"):
            self.assertTrue([f for f in by[iid]["faq"] if "가르시니아" in f["a"] and "함께 먹지 말고 하나만" in f["a"]], iid)
        rules = {r["id"]: r for r in json.loads((B.ROOT / "data/drug-pairings.json").read_text(encoding="utf-8"))["rules"]}
        for rid in ("sleep-aid", "cold"):
            self.assertIn("ashwagandha", {c["id"] for c in rules[rid]["caution"]}, rid)
        self.assertNotIn("400mg α-TE", (B.ROOT / "data/interactions.json").read_text(encoding="utf-8"))

    def test_theanine_advice_matches_official_caution(self):
        """식약처 주의사항(카페인 음료와 함께 먹는 것에 주의)과 어긋나게 권하지 않는다"""
        pairs = json.loads((B.ROOT / "data/interactions.json").read_text(encoding="utf-8"))["pairs"]
        self.assertEqual([p["type"] for p in pairs if set(p["pair"]) == {"theanine", "green-tea-extract"}], ["caution"])
        for f in ("guides", "compares", "ingredients"):
            self.assertNotRegex((B.ROOT / f"data/{f}.json").read_text(encoding="utf-8"), "테아닌과는 궁합이 좋|카페인의 각성 부작용", f)


class TitleLengthTests(unittest.TestCase):
    """검색 결과에서 잘리지 않도록 색인 페이지의 <title> 은 사이트 이름까지 45자 이내."""

    def test_indexed_titles_fit(self):
        import html
        for path in [p for d in ("", "guide", "i", "compare", "drug-guide", "function", "term", "en") for p in (B.ROOT / d).glob("*.html")]:
            head = path.read_text(encoding="utf-8").split("</head>")[0]
            m = re.search(r"<title>(.*?)</title>", head, re.S)
            if m and not re.search(r'name="robots"\s+content="[^"]*noindex', head):
                self.assertLessEqual(len(html.unescape(m[1])), B.TITLE_MAX, f"{path.name}: {m[1]}")

    def test_long_names_use_shorter_frame(self):
        self.assertEqual(B.fit_title("가" * 45, "짧게"), "가" * 45)
        self.assertEqual(B.fit_title("가" * 46, "짧게"), "짧게")


class StaticListTests(unittest.TestCase):
    """목록 페이지는 스크립트를 실행하지 않는 검색 로봇에도 내용이 보여야 한다."""

    def test_list_pages_have_content_without_script(self):
        ids = {i["id"] for i in json.loads((B.ROOT / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        for page, item in (("ingredients.html", '<a href="i/'), ("products.html", '<a class="hover:text-brand-700" href="product?id='),
                           ("news.html", 'target="_blank" rel="noopener" class="card-hover'), ("materials.html", "<article ")):
            s = (B.ROOT / page).read_text(encoding="utf-8")
            body = s.split(B.LIST_START, 1)[1].split(B.LIST_END, 1)[0]
            self.assertGreaterEqual(body.count(item), len(ids) if page == "ingredients.html" else 20, page)
            self.assertNotIn("skeleton", body)
            if page == "ingredients.html":
                self.assertEqual(set(re.findall(r'href="i/([\w-]+)"', body)), ids)

    def test_collected_text_is_escaped_and_links_are_https(self):
        core = {"by_id": {}, "categories": {}}
        news = {"items": [{"title": "<script>x</script>", "link": "https://e.com/?a=\"b", "publishedAt": "2026-12-21"}, {"title": "나쁜 링크", "link": "javascript:alert(1)"}]}
        products = {"items": [{"id": "1", "name": "<img onerror=x>", "ingredients": ["없는-성분"]}]}
        out = B.static_lists(core, products, news, {})
        self.assertNotIn("<script>", out["news.html"][0])
        self.assertNotIn("javascript:", out["news.html"][0])
        self.assertNotIn('?a="b', out["news.html"][0])
        self.assertNotIn("<img", out["products.html"][0])

    def test_line_breaks_are_flattened(self):
        # 원문의 CRLF 가 남으면 Windows 로컬과 CI 의 결과가 달라 푸시마다 자동 커밋이 생긴다
        out = B.static_lists({"by_id": {}, "categories": {}}, {"items": [{"id": "1", "name": "가\r\n나", "f": "(1) 뼈\r\n\r\n(2) 근육"}]}, {}, {})["products.html"][0]
        self.assertIn("(1) 뼈 (2) 근육", out)
        self.assertNotRegex(out, r"[\r\n]")


class CodexDosageTests(unittest.TestCase):
    """고시형 원료의 일일섭취량은 「건강기능식품의 기준 및 규격」(고시 제2026-43호) 제3 개별 기준과 같아야 한다."""

    def test_daily_and_upper_match_official_text(self):
        root = Path(__file__).resolve().parent.parent
        data = json.loads((root / "data/ingredients.json").read_text(encoding="utf-8"))
        items = {i["id"]: i for i in data["items"]}
        switched = data["_meta"]["updatedAt"] >= "2027-01-01"   # data/scheduled-changes.json 이 시행일에 바꾸는 값
        expected = {
            "garcinia": ("750~1,500mg", "1,500mg"), "glucosamine": ("황산염으로서 1,500mg", "1,500mg"),
            "propolis": ("20~40mg", "40mg"), "octacosanol": ("10~40mg", "40mg"), "cla": ("1.4~4.2g", "4.2g"),
            "chondroitin": ("2,000mg", "2,000mg") if switched else ("1,200~1,500mg", "1,500mg"), "saw-palmetto": ("70~115mg", "115mg"),
            "aloe-gel": ("110~420mg", "420mg"), "theanine": ("200~250mg", "250mg"),
        }
        for iid, (daily, upper) in expected.items():
            self.assertIn(daily, items[iid]["dosage"]["daily"], iid)
            self.assertIn(upper, items[iid]["dosage"]["upper"], iid)

    def test_old_values_not_reused_in_articles(self):
        root = Path(__file__).resolve().parent.parent
        for name in ("guides", "compares", "form-compares", "glossary"):
            text = (root / f"data/{name}.json").read_text(encoding="utf-8")
            for old in ("2,800mg", "글루코사민 1,500~2,000mg", "'글루코사민으로서'", "1.4~4.0g", "7~40mg"):
                self.assertNotIn(old, text, name)


class BannedIngredientsPageTests(unittest.TestCase):
    """사용할 수 없는 원료 안내 — 일부만 실은 목록임을 밝히고 공식 고시로 연결한다."""

    def test_page_is_indexed_partial_list_with_official_links(self):
        self.assertIn("banned-ingredients.html", B.STATIC_PAGES)
        page = (B.ROOT / "banned-ingredients.html").read_text(encoding="utf-8")
        for text in ('rel="canonical" href="https://xn--og5b1hx9c.kr/banned-ingredients"', "전체가 아니라 일부", "admRulSeq=2100000280574", "제2026-43호", "allbaro.mfds.go.kr/blocked-ingredients"):
            self.assertIn(text, page)
        self.assertNotIn("data-query", page)
        for path in ("overseas.html", "materials.html", "assets/js/layout.js"):
            self.assertIn("banned-ingredients", (B.ROOT / path).read_text(encoding="utf-8"), path)

    def test_overlap_script_is_loaded_where_used(self):
        for path in ("my.html", "compatibility.html"):
            self.assertIn("assets/js/overlap.js", (B.ROOT / path).read_text(encoding="utf-8"), path)


class EnglishPagesTests(unittest.TestCase):
    """영문 페이지(en/): 건강 정보 번역 없이 소개·라벨 조회만. 한국어 짝과 hreflang 으로 서로 가리킨다."""

    PAIRS = (("about", "en/about.html"), ("overseas", "en/overseas.html"))

    def test_english_pages_and_korean_pairs_point_at_each_other(self):
        for path, en in self.PAIRS:
            self.assertIn(en, B.STATIC_PAGES)
            en_src = (B.ROOT / en).read_text(encoding="utf-8")
            ko_src = (B.ROOT / f"{path}.html").read_text(encoding="utf-8")
            self.assertIn('<html lang="en" data-root="../">', en_src)
            self.assertIn(f'rel="canonical" href="https://xn--og5b1hx9c.kr/en/{path}"', en_src)
            for src in (en_src, ko_src):
                self.assertIn(f'hreflang="ko" href="https://xn--og5b1hx9c.kr/{path}"', src)
                self.assertIn(f'hreflang="en" href="https://xn--og5b1hx9c.kr/en/{path}"', src)

    def test_english_pages_carry_no_shop_links_analytics_or_claims(self):
        for _path, en in self.PAIRS:
            src = (B.ROOT / en).read_text(encoding="utf-8")
            for needle in ("affiliate.js", "layout.js", "data-query", "coupang.com"):
                self.assertNotIn(needle, src)
            for word in ("prevent", "cure ", "treats "):
                self.assertNotIn(word, src.lower())

    def test_only_listed_english_pages_exist(self):
        self.assertEqual(sorted(p.name for p in (B.ROOT / "en").glob("*.html")), ["about.html", "overseas.html"])

class GuideTipsTitleTests(unittest.TestCase):
    def test_tips_heading_and_chip_use_the_same_title(self):
        for slug, title in (("ad-check", "이렇게 확인하세요"), ("recall-check", "이렇게 확인하세요"), ("fatigue", "이렇게 드세요")):
            page = (Path(__file__).resolve().parents[1] / "guide" / f"{slug}.html").read_text(encoding="utf-8")
            self.assertEqual(page.count(title), 2, slug)      # 목차 칩 + 제목
            self.assertNotIn("{tips_title}", page)


if __name__ == "__main__":
    unittest.main()


class ChartModelTests(unittest.TestCase):
    """영양제 궁합표·복용 시간표(compatibility-chart.html · timing-chart.html) 자료 함수."""

    CORE = {
        "by_id": {
            "a": {"id": "a", "name": "A 성분", "category": "vitamin", "timing": {"label": "식후", "slot": "morning_after", "altSlots": ["evening_after"]}, "fatSoluble": True},
            "b": {"id": "b", "name": "B 성분", "category": "mineral", "timing": {"label": "취침 전", "slot": "bedtime", "altSlots": ["bedtime", "evening_after"]}},
            "c": {"id": "c", "name": "C 성분 (별칭)", "category": "mineral", "timing": {}},
        },
        "pairs": [
            {"pair": ["a", "b"], "type": "synergy", "level": 3, "title": "a+b", "detail": "", "tip": ""},
            {"pair": ["c", "b"], "type": "caution", "level": 1, "separateHours": 2, "title": "c+b", "detail": "", "tip": ""},
            {"pair": ["x", "a"], "type": "synergy", "level": 1, "title": "없는 성분", "detail": "", "tip": ""},
        ],
        "categories": {"vitamin": {"label": "비타민"}, "mineral": {"label": "미네랄"}},
        "types": {},
    }

    def test_slot_meta_matches_schedule_js(self):
        js = (Path(__file__).resolve().parents[1] / "assets/js/schedule.js").read_text(encoding="utf-8")
        order = re.search(r"SLOT_ORDER = \[(.*?)\]", js).group(1)
        self.assertEqual(re.findall(r'"([a-z_]+)"', order), B.SLOT_ORDER)
        for key, meta in B.SLOT_META.items():
            m = re.search(key + r':\s*\{\s*label:\s*"([^"]+)",\s*sub:\s*"([^"]+)",\s*icon:\s*"([^"]+)"', js)
            self.assertIsNotNone(m, key)
            self.assertEqual((m.group(1), m.group(2), m.group(3)), (meta["label"], meta["sub"], meta["icon"]), key)

    def test_chart_model_is_symmetric_and_skips_unknown(self):
        m = B.chart_model(self.CORE, popular=["a", "b", "c", "zzz"])
        p = m["partners"]
        self.assertEqual([x["id"] for x in p["a"]["synergy"]], ["b"])
        self.assertEqual([x["id"] for x in p["b"]["synergy"]], ["a"])
        self.assertEqual(p["b"]["caution"][0]["hours"], 2)
        self.assertEqual(m["total"], 2)                      # 사전에 없는 성분(x)의 쌍은 제외
        self.assertEqual(m["counts"], {"synergy": 1, "caution": 1, "avoid": 0, "neutral": 0})
        self.assertEqual(m["matrix"]["ids"], ["a", "b", "c"])   # 모르는 id 는 행렬에서 제외
        cells = m["matrix"]["cells"]
        self.assertEqual(cells["a"]["a"], "self")
        self.assertEqual(cells["a"]["b"], "synergy")
        self.assertEqual(cells["b"]["c"], "caution")
        self.assertIsNone(cells["a"]["c"])                   # 데이터에 없는 쌍은 None (무난으로 보이면 안 됨)

    def test_chart_model_sorts_strong_pairs_first(self):
        core = dict(self.CORE, pairs=[
            {"pair": ["a", "c"], "type": "synergy", "level": 1, "title": "", "detail": "", "tip": ""},
            {"pair": ["a", "b"], "type": "synergy", "level": 3, "title": "", "detail": "", "tip": ""},
        ])
        self.assertEqual([x["id"] for x in B.chart_model(core)["partners"]["a"]["synergy"]], ["b", "c"])

    def test_timing_model_rows_and_slots(self):
        tm = B.timing_model(list(self.CORE["by_id"].values()), self.CORE["categories"])
        self.assertEqual([r["id"] for r in tm["rows"]], ["a", "b", "c"])       # 분류 순서 → 이름순
        self.assertTrue(all(r["slot"] in B.SLOT_META for r in tm["rows"]))
        c = next(r for r in tm["rows"] if r["id"] == "c")
        self.assertEqual((c["slot"], c["label"]), ("morning_after", "아침 식후"))   # timing 이 비면 기본값
        b = next(r for r in tm["rows"] if r["id"] == "b")
        self.assertEqual(b["alts"], ["evening_after"])                          # 기본 시간대와 같은 대체는 제외
        self.assertEqual([s["key"] for s in tm["slots"]], B.SLOT_ORDER)
        self.assertEqual([r["id"] for r in next(s for s in tm["slots"] if s["key"] == "bedtime")["items"]], ["b"])
        self.assertEqual([r["id"] for r in tm["fat"]], ["a"])

    def test_render_uses_real_data_once_per_ingredient(self):
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        cfg = {"name": "테스트", "url": "https://example.test"}
        chart = B.render_compat_chart(core, cfg)
        timing = B.render_timing_chart(core, cfg)
        for it in ingredients["items"]:
            self.assertEqual(chart.count(f'<article id="{it["id"]}"'), 1, it["id"])
            self.assertEqual(timing.count(f'<tr id="{it["id"]}"'), 1, it["id"])
        self.assertIn('rel="canonical" href="https://example.test/compatibility-chart"', chart)
        self.assertIn('rel="canonical" href="https://example.test/timing-chart"', timing)
        self.assertNotIn("inferred", chart)   # 규칙 판정은 파이썬에 복제하지 않는다


class FinderBuildTests(unittest.TestCase):
    """셀프체크(finder.html) — data/finder.json 검증과 정적 폼 생성."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "finder.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": [], "types": {}}
        cls.slugs = {g["slug"] for g in guides["items"]}
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_validate_real_data(self):
        B.validate_finder(self.data, set(self.core["by_id"]), self.slugs)   # 예외 없이 통과

    def test_validate_rejects_unknown_guide_option_and_ingredient(self):
        import copy
        bad = copy.deepcopy(self.data); bad["rules"].append({"if": {"age": ["20s"]}, "guides": ["no-such-guide"]})
        with self.assertRaises(SystemExit):
            B.validate_finder(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["rules"].append({"if": {"age": ["no-such-option"]}, "guides": ["20s"]})
        with self.assertRaises(SystemExit):
            B.validate_finder(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); [q for q in bad["questions"] if q["id"] == "have"][0]["popular"].append("no-such-ingredient")
        with self.assertRaises(SystemExit):
            B.validate_finder(bad, set(self.core["by_id"]), self.slugs)

    def test_validate_rejects_unknown_avoid_and_anticoagulant_covers_warfarin_cautions(self):
        import copy
        bad = copy.deepcopy(self.data); bad["rules"].append({"if": {"meds": ["surgery"]}, "guides": ["surgery"], "avoid": ["no-such-ingredient"]})
        with self.assertRaises(SystemExit):
            B.validate_finder(bad, set(self.core["by_id"]), self.slugs)
        rule = next(r for r in self.data["rules"] if (r.get("if") or {}).get("meds") == ["anticoagulant"])
        warfarin = next(r for r in B.read_json(B.DATA_DIR / "drug-pairings.json")["rules"] if r["id"] == "warfarin")
        self.assertTrue({c["id"] for c in warfarin["caution"]} <= set(rule["avoid"]))   # 와파린 규칙의 주의 성분은 모두 추천에서 뺀다
        self.assertIn("bleeding", rule["flags"])
        surgery = next(r for r in self.data["rules"] if (r.get("if") or {}).get("meds") == ["surgery"])
        self.assertTrue({"omega-3", "ginkgo", "garlic", "vitamin-e", "red-ginseng", "curcumin"} <= set(surgery["avoid"]))
        by = {tuple(r["if"].get("meds") or []): r for r in self.data["rules"]}   # 식약처 인정 시 주의사항(약 병용)이 셀프체크 제외에 반영되는지
        self.assertIn("gynostemma", by[("anticoagulant",)]["avoid"])
        self.assertIn("cranberry", by[("ppi",)]["avoid"])   # 위산분비 억제제와 함께 섭취하지 않기(파크랜 인정 시 주의사항)
        for med in ("antidepressant", "antihistamine"):   # 졸음을 유발할 수 있는 약
            self.assertIn("ashwagandha", by[(med,)]["avoid"])
        self.assertTrue({"memory", "bone", "blood-pressure"} <= {o["id"] for q in self.data["questions"] if q["id"] == "concern" for o in q["options"]})
        by_meds = {tuple((r.get("if") or {}).get("meds") or ()): r for r in self.data["rules"] if "meds" in (r.get("if") or {})}
        self.assertIn("potassium", by_meds[("hypertension",)]["avoid"])   # 혈압약(ACE 억제제·ARB·칼륨보존 이뇨제) — 칼륨 보충제 제외
        self.assertTrue({"potassium", "magnesium", "vitamin-a"} <= set(by_meds[("kidney",)]["avoid"]))

    def test_render_has_every_question_and_option_statically(self):
        html = B.render_finder(self.data, self.core, self.cfg)
        self.assertIn('id="finder-form"', html)
        self.assertIn('rel="canonical" href="https://example.test/finder"', html)
        for q in self.data["questions"]:
            self.assertIn(f'data-q="{q["id"]}"', html)
            for o in q.get("options", []):
                self.assertIn(f'name="{q["id"]}" value="{o["id"]}"', html)
            for pid in q.get("popular", []):
                self.assertIn(f'name="have" value="{pid}"', html)
        self.assertEqual(html.count('data-exclusive="1"'), sum(1 for q in self.data["questions"] for o in q.get("options", []) if o.get("exclusive")))
        self.assertIn("finder.html", B.STATIC_PAGES)


class FunctionHubTests(unittest.TestCase):
    """기능성별 허브(functions.html · function/<id>.html) — 정규화 표 검증·매칭·모델·렌더."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "functions.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides = guides
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        cls.materials = (B.read_json(B.DATA_DIR / "materials.json", {}) or {}).get("items", [])
        cls.products = B.load_products_detail()
        cls.model = B.function_model(cls.data, cls.core, cls.materials, cls.products, guides["items"])
        cls.core["functions"] = cls.model
        cls.core["functions_meta"] = cls.data["_meta"]
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_validate_real_data_and_rejects_bad(self):
        slugs = {g["slug"] for g in self.guides["items"]}
        B.validate_functions(self.data, slugs)
        import copy
        bad = copy.deepcopy(self.data); bad["items"][0]["guides"] = ["no-such-guide"]
        with self.assertRaises(SystemExit):
            B.validate_functions(bad, slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["match"] = ["("]
        with self.assertRaises(SystemExit):
            B.validate_functions(bad, slugs)
        bad = copy.deepcopy(self.data); bad["items"].append(dict(bad["items"][0]))
        with self.assertRaises(SystemExit):
            B.validate_functions(bad, slugs)

    def test_matcher_avoids_known_false_positives(self):
        by = {it["id"]: it for it in self.data["items"]}
        self.assertFalse(B.function_matcher(by["immunity"])("면역과민반응에 의한 피부상태 개선에 도움을 줄 수 있음"))
        self.assertTrue(B.function_matcher(by["immunity"])("면역력 증진에 도움을 줄 수 있음"))
        self.assertTrue(B.function_matcher(by["allergy"])("면역과민반응에 의한 피부상태 개선에 도움을 줄 수 있음"))
        self.assertFalse(B.function_matcher(by["fatigue"])("눈의 피로도 개선에 도움을 줄 수 있음"))
        self.assertTrue(B.function_matcher(by["eye"])("눈의 피로도 개선에 도움을 줄 수 있음"))
        self.assertFalse(B.function_matcher(by["growth"])("상피세포의 성장과 발달에 필요"))
        self.assertFalse(B.function_matcher(by["bone"])("관절 및 연골 건강에 도움을 줄 수 있음"))
        self.assertTrue(B.function_matcher(by["bone"])("뼈의 형성과 유지에 필요"))

    def test_model_every_function_has_content_and_expected_members(self):
        got = {e["fn"]["id"]: e for e in self.model["items"]}
        for fid, e in got.items():
            self.assertTrue(e["ingredients"] or e["materials"] or e["products"]["total"], fid)
            self.assertLessEqual(len(e["products"]["top"]), B.FUNCTION_TOP_PRODUCTS)
        ids = lambda fid: {i["id"] for i in got[fid]["ingredients"]}
        self.assertIn("garcinia", ids("body-fat"))
        self.assertIn("probiotics", ids("gut"))
        self.assertIn("vitamin-d", ids("bone"))
        self.assertIn("red-ginseng", ids("immunity")); self.assertIn("red-ginseng", ids("fatigue"))
        self.assertIn("milk-thistle", ids("liver"))
        self.assertNotIn("glucosamine", ids("bone"))
        self.assertIn("body-fat", self.model["by_ingredient"]["garcinia"])
        self.assertTrue(all(g["slug"] for g in got["body-fat"]["guides"]) and got["body-fat"]["guides"][0]["slug"] == "diet")

    def test_render_function_and_hub(self):
        entry = next(e for e in self.model["items"] if e["fn"]["id"] == "body-fat")
        html = B.render_function(entry, self.model, self.core, self.cfg, self.guides["_meta"]["types"])
        self.assertIn('rel="canonical" href="https://example.test/function/body-fat"', html)
        self.assertIn("체지방 감소에 도움을 줄 수 있음", html)
        for sec in ("ingredients", "materials", "products", "faq"):
            self.assertIn(f'id="{sec}"', html)
        self.assertIn('href="../i/garcinia.html"', html)
        hub = B.render_functions_hub(self.model, self.data, self.core, self.cfg)
        for e in self.model["items"]:
            self.assertIn(f'href="function/{e["fn"]["id"]}.html"', hub)
        self.assertIn("functions.html", B.STATIC_PAGES)

    def test_function_page_links_related_compares(self):
        cmp_model = B.compare_model(B.read_json(B.DATA_DIR / "compares.json"), self.core, self.guides["items"])
        entry = next(e for e in self.model["items"] if e["fn"]["id"] == "eye")
        fn_ids = {i["id"] if isinstance(i, dict) else i for i in entry["ingredients"]}
        expect = next(e["cmp"]["slug"] for e in cmp_model["items"] if all(i in fn_ids for i in e["cmp"]["ids"]))   # 성분이 모두 이 기능성에 있는 비교 (루테인 vs 아스타잔틴 등)
        html = B.render_function(entry, self.model, dict(self.core, compares=cmp_model), self.cfg, self.guides["_meta"]["types"])
        self.assertIn('id="compares"', html)
        self.assertIn(f'href="../compare/{expect}.html"', html)
        self.assertIn('href="#compares" class="chip">비교 글</a>', html)
        plain = B.render_function(entry, self.model, self.core, self.cfg, self.guides["_meta"]["types"])
        self.assertNotIn('id="compares"', plain)


class CompareTests(unittest.TestCase):
    """성분 비교(compare.html · compare/<slug>.html) — 데이터 검증·모델·렌더."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "compares.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides = guides
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        cls.slugs = {g["slug"] for g in guides["items"]}
        cls.model = B.compare_model(cls.data, cls.core, guides["items"])
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_validate_real_data_and_rejects_bad(self):
        B.validate_compares(self.data, set(self.core["by_id"]), self.slugs)
        import copy
        bad = copy.deepcopy(self.data); bad["items"][0]["ids"].append("no-such-ingredient")
        with self.assertRaises(SystemExit):
            B.validate_compares(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["related"] = ["no-such-guide"]
        with self.assertRaises(SystemExit):
            B.validate_compares(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["rows"] = [{"label": "x", "cells": {"zzz": "y"}}]
        with self.assertRaises(SystemExit):
            B.validate_compares(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"].append(dict(bad["items"][0]))
        with self.assertRaises(SystemExit):
            B.validate_compares(bad, set(self.core["by_id"]), self.slugs)

    def test_model_rows_cover_every_ingredient(self):
        for e in self.model["items"]:
            ids = [i["id"] for i in e["ingredients"]]
            labels = [r["label"] for r in e["rows"]]
            self.assertEqual(labels[0], "식약처 인정 기능성")
            for lab in ("하루 권장 섭취량", "먹는 시간", "신고 제품 수 (수집 범위)", "기능성별 페이지"):
                self.assertIn(lab, labels, e["cmp"]["slug"])
            for r in e["rows"]:
                for i in ids:
                    self.assertIn(i, r["cells"], f'{e["cmp"]["slug"]} {r["label"]}')
            self.assertEqual(len(e["pairs"]), len(ids) * (len(ids) - 1) // 2)
        self.assertIn("red-ginseng-vs-ginseng", self.model["by_ingredient"]["red-ginseng"])
        three = next(e for e in self.model["items"] if e["cmp"]["slug"] == "glucosamine-vs-chondroitin-vs-msm")
        self.assertEqual(len(three["ingredients"]), 3)
        self.assertEqual(len(three["pairs"]), 3)

    def test_render_compare_and_hub(self):
        entry = next(e for e in self.model["items"] if e["cmp"]["slug"] == "red-ginseng-vs-ginseng")
        html = B.render_compare(entry, self.core, self.cfg, self.guides["_meta"]["types"], "2026-10-22")
        self.assertIn('rel="canonical" href="https://example.test/compare/red-ginseng-vs-ginseng"', html)
        for sec in ("table", "verdict", "picks", "together", "timing", "shop", "faq"):
            self.assertIn(f'id="{sec}"', html)
        self.assertEqual(html.count("data-query="), 2)
        self.assertEqual(html.count('data-my-add="'), 2)
        self.assertIn('href="../i/red-ginseng.html"', html)
        self.assertIn("홍삼", html)
        hub = B.render_compare_hub(self.model, self.data, self.core, self.cfg)
        for e in self.model["items"]:
            self.assertIn(f'href="compare/{e["cmp"]["slug"]}.html"', hub)
        self.assertIn("compare.html", B.STATIC_PAGES)



    def test_related_compares_pick_and_rank(self):
        core = {"compares": {"items": [
            {"cmp": {"slug": "a-vs-b", "ids": ["a", "b"], "h1": "A vs B", "description": "", "related": ["g1"]}, "ingredients": [{"name": "A"}, {"name": "B"}]},
            {"cmp": {"slug": "a-vs-c", "ids": ["a", "c"], "h1": "A vs C", "description": "", "related": []}, "ingredients": [{"name": "A"}, {"name": "C"}]},
            {"cmp": {"slug": "b-vs-d", "ids": ["b", "d"], "h1": "B vs D", "description": "", "related": ["g2"]}, "ingredients": [{"name": "B"}, {"name": "D"}]}],
            "forms": [{"fc": {"slug": "a-forms", "id": "a", "h1": "A 형태", "description": "", "related": []}, "ingredient": {"name": "A"}, "forms": [1, 2]},
                      {"fc": {"slug": "e-forms", "id": "e", "h1": "E 형태", "description": "", "related": ["g1"]}, "ingredient": {"name": "E"}, "forms": [1, 2, 3]}]}}
        got = B.related_compares(core, ["a", "b"], "g1")
        self.assertEqual([x["slug"] for x in got], ["a-vs-b", "e-forms", "a-forms"])   # related 명시 → 성분 겹침 수 → 제목; c·d 가 없는 비교는 제외
        self.assertEqual([x["slug"] for x in B.related_compares(core, ["a", "b"], "g1", limit=2)], ["a-vs-b", "e-forms"])
        self.assertEqual(B.related_compares(core, ["a", "b"]), [x for x in B.related_compares(core, ["a", "b"]) if x["slug"] in ("a-vs-b", "a-forms")])   # slug 없으면 성분 포함 조건만
        self.assertEqual(B.related_compares({}, ["a", "b"], "g1"), [])
        html = B.compare_cards_html(got, "../")
        self.assertIn('href="../compare/a-vs-b.html"', html)
        self.assertIn("A <em>vs</em> B", html)
        self.assertIn("E <em>·</em> 형태 3가지", html)
        self.assertEqual(B.related_compares_section("", "x"), "")

    def test_guide_page_links_related_compares(self):
        guides = {"_meta": self.guides["_meta"], "items": self.guides["items"], "by_id": {g["id"]: g for g in self.guides["items"]}}
        gd = next(g for g in self.guides["items"] if g["slug"] == "eye-health")
        model = dict(self.model, forms=[{"fc": {"slug": "omega-3-forms", "id": "omega-3", "h1": "오메가3 형태", "description": "d", "related": []}, "ingredient": self.core["by_id"]["omega-3"], "forms": [1, 2, 3, 4]}])
        html = B.render_guide(gd, guides, dict(self.core, compares=model), self.cfg)
        self.assertIn('id="compares"', html)
        self.assertIn('href="../compare/lutein-vs-astaxanthin.html"', html)   # ids 가 모두 가이드 성분에 있음
        self.assertIn('href="../compare/omega-3-forms.html"', html)           # 기준 성분이 가이드 성분에 있음
        self.assertNotIn('href="../compare/omega-3-vs-gla.html"', html)       # 감마리놀렌산은 눈 가이드 성분이 아님
        self.assertIn('href="#compares" class="chip">비교 글</a>', html)
        plain = B.render_guide(gd, guides, self.core, self.cfg)               # 비교 모델 없이도 그려짐
        self.assertNotIn('id="compares"', plain)
        self.assertLessEqual(html.count('class="cmp-card"'), B.RELATED_COMPARES_MAX)


class FormCompareTests(unittest.TestCase):
    """제형·형태 비교(compare/<slug>.html, 성분 비교 허브의 두 번째 묶음) — 데이터 검증·모델(정규식 집계·rest·대표 제품)·렌더·허브·색인."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "form-compares.json")
        cls.cmp_data = B.read_json(B.DATA_DIR / "compares.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        glossary = B.read_json(B.DATA_DIR / "glossary.json")
        cls.guides = guides
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        cls.core["glossary"] = B.glossary_model(glossary, cls.core, guides["items"])
        cls.core["term_linker"] = B.TermLinker(glossary["items"])
        cls.slugs = {g["slug"] for g in guides["items"]}
        cls.term_slugs = {t["slug"] for t in glossary["items"]}
        cls.taken = {it["slug"] for it in cls.cmp_data["items"]}
        # 가짜 제품 조각: 이름·원재료명 표기로 형태를 가르고, 같은 이름(p5·p6)은 대표 제품에 한 번만, 가중치가 높은 회사(D)가 먼저
        cls.products = [
            {"id": "p1", "name": "알티지 오메가3", "company": "A", "registeredAt": "2026-01-01", "rawMaterials": "정제어유", "ingredients": ["omega-3"]},
            {"id": "p2", "name": "오메가3 1000", "company": "B", "registeredAt": "2025-01-01", "rawMaterials": "EPA 및 DHA 함유 유지(rTG)", "ingredients": ["omega-3"]},
            {"id": "p3", "name": "식물성 오메가3", "company": "C", "registeredAt": "2024-01-01", "rawMaterials": "미세조류유", "ingredients": ["omega-3", "vitamin-e"]},
            {"id": "p4", "name": "크릴오일 1000", "company": "D", "registeredAt": "2023-01-01", "rawMaterials": "크릴오일", "ingredients": ["omega-3"]},
            {"id": "p5", "name": "순수 오메가3", "company": "E", "registeredAt": "2022-01-01", "rawMaterials": "정제어유", "ingredients": ["omega-3"]},
            {"id": "p6", "name": "순수 오메가3", "company": "E", "registeredAt": "2021-01-01", "rawMaterials": "정제어유", "ingredients": ["omega-3"]},
            {"id": "p7", "name": "비타민C 1000", "company": "F", "registeredAt": "2022-01-01", "rawMaterials": "비타민C", "ingredients": ["vitamin-c"]},
        ]
        cls.model = B.form_compare_model(cls.data, cls.core, cls.products, guides["items"], cls.core["glossary"], weight=lambda n, c: 3 if (c or "") == "D" else 0)
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_validate_real_data_and_rejects_bad(self):
        B.validate_form_compares(self.data, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        import copy
        bad = copy.deepcopy(self.data); bad["items"][0]["forms"][0]["match"] = "("
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        bad = copy.deepcopy(self.data); bad["items"][0]["terms"] = ["no-such-term"]
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        bad = copy.deepcopy(self.data); bad["items"][0]["slug"] = next(iter(self.taken))   # 성분 비교 slug 와 겹침
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        bad = copy.deepcopy(self.data); bad["items"][0]["rows"][0]["cells"].pop(bad["items"][0]["forms"][0]["key"])
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        bad = copy.deepcopy(self.data); bad["items"][0]["forms"][1]["rest"] = True   # rest 둘
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)
        bad = copy.deepcopy(self.data); bad["items"][0]["id"] = "no-such-ingredient"
        with self.assertRaises(SystemExit):
            B.validate_form_compares(bad, set(self.core["by_id"]), self.slugs, self.term_slugs, self.taken)

    def test_model_splits_products_by_form_and_rest_is_disjoint(self):
        e = next(x for x in self.model if x["fc"]["slug"] == "omega-3-forms")
        self.assertEqual(e["ingredient"]["id"], "omega-3")
        self.assertEqual(e["base_total"], 6)   # 비타민C 제품은 기준 성분이 아님
        by_key = {fm["f"]["key"]: fm for fm in e["forms"]}
        self.assertEqual(set(by_key), {"rtg", "algae", "krill", "rest"})
        self.assertEqual(by_key["rtg"]["ids"], {"p1", "p2"})       # 이름 '알티지' + 원재료명 'rTG'
        self.assertEqual(by_key["algae"]["ids"], {"p3"})
        self.assertEqual(by_key["krill"]["ids"], {"p4"})
        self.assertEqual(by_key["rest"]["ids"], {"p5", "p6"})      # 다른 형태에 걸린 제품은 rest 에 없음
        matched = by_key["rtg"]["ids"] | by_key["algae"]["ids"] | by_key["krill"]["ids"]
        self.assertFalse(matched & by_key["rest"]["ids"])
        self.assertEqual(by_key["rest"]["total"], 2)
        self.assertEqual([p["name"] for p in by_key["rest"]["top"]], ["순수 오메가3"])   # 같은 이름은 한 번
        self.assertEqual(by_key["rtg"]["top"][0]["id"], "p1")      # 가중치 같으면 신고일 최신 순
        self.assertEqual(len(e["terms"]), len(e["fc"]["terms"]))
        self.assertTrue(all(g["slug"] in e["fc"]["related"] for g in e["guides"]))
        for x in self.model:   # 모든 편: rest 는 최대 하나, 전체 형태 합집합 ⊆ 기준 제품
            rests = [fm for fm in x["forms"] if fm["f"].get("rest")]
            self.assertLessEqual(len(rests), 1, x["fc"]["slug"])

    def test_shape_token_matching(self):
        self.assertEqual(B.form_match_text({"name": "n", "rawMaterials": "r", "shape": " 정 "}), "n | r | 제형:정")
        data = {"items": [{"slug": "x-forms", "id": "omega-3", "title": "t", "h1": "h", "description": "d", "intro": "i", "verdict": "v", "label": "l", "faq": [{"q": "q", "a": "a"}],
                           "forms": [{"key": "liquid", "label": "액상", "short": "s", "shopQuery": "q", "line": "l", "match": "제형:(액상|겔)"},
                                     {"key": "rest", "label": "나머지", "short": "s", "shopQuery": "q", "line": "l", "rest": True}],
                           "rows": [{"label": "r", "cells": {"liquid": "1", "rest": "2"}}]}]}
        products = [dict(p, shape=s) for p, s in zip(self.products[:4], ["액상", "정", "겔", ""])]
        by_key = {fm["f"]["key"]: fm for fm in B.form_compare_model(data, self.core, products, self.guides["items"], self.core["glossary"])[0]["forms"]}
        self.assertEqual(by_key["liquid"]["ids"], {"p1", "p3"})   # 신고 제형 토큰으로 가름
        self.assertEqual(by_key["rest"]["ids"], {"p2", "p4"})
        self.assertTrue({"vitamin-k-forms", "red-ginseng-forms", "probiotics-forms"} <= {it["slug"] for it in self.data["items"]})

    def test_top_products_prefer_brand_weight(self):
        products = [dict(p, ingredients=["omega-3"], rawMaterials="크릴오일", name=f"크릴 {i}", company=("D" if i == 3 else "Z"), registeredAt=f"2025-0{i}-01") for i, p in enumerate(self.products[:5], start=1)]
        model = B.form_compare_model(self.data, self.core, products, self.guides["items"], self.core["glossary"], weight=lambda n, c: 3 if c == "D" else 0)
        krill = next(fm for fm in next(x for x in model if x["fc"]["slug"] == "omega-3-forms")["forms"] if fm["f"]["key"] == "krill")
        self.assertEqual(krill["total"], 5)
        self.assertEqual(krill["top"][0]["name"], "크릴 3")   # 가중치 3 인 회사가 먼저
        self.assertEqual(krill["top"][1]["name"], "크릴 5")   # 그다음은 신고일 최신 순

    def test_render_form_compare_and_hub_and_index(self):
        e = next(x for x in self.model if x["fc"]["slug"] == "omega-3-forms")
        html = B.render_form_compare(e, self.core, self.cfg, self.guides["_meta"]["types"], "2026-10-23")
        self.assertIn('rel="canonical" href="https://example.test/compare/omega-3-forms"', html)
        for sec in ("table", "verdict", "picks", "label", "products", "terms", "guides", "faq"):
            self.assertIn(f'id="{sec}"', html)
        self.assertEqual(html.count("data-query="), 4)                  # 형태마다 쇼핑 버튼 자리 하나
        self.assertEqual(html.count('<th scope="col">'), 5)               # 항목 + 형태 4
        self.assertIn("수집 제품 수 (표기 기준)", html)
        self.assertIn('href="../product.html?id=p1"', html)
        self.assertIn('href="../term/rtg.html"', html)
        self.assertIn('href="../i/omega-3.html"', html)
        self.assertIn('"@type": "FAQPage"', html)
        import json as _json
        self.assertIsNone(re.search(r"흡수율\s*\d|\d+\s*배 (더|높|좋)|가격대", _json.dumps(self.data["items"], ensure_ascii=False)))   # (_meta 제외) 흡수율 수치·배수·가격대 표현 금지의 간단한 방어선
        # 허브: 성분 대 성분 묶음 + 제형·형태 묶음, 요약 색인·성분 페이지 칩은 write_compares/render_page 가 forms 를 읽음
        cmp_model = B.compare_model(self.cmp_data, self.core, self.guides["items"])
        cmp_model["forms"] = self.model
        hub = B.render_compare_hub(cmp_model, self.cmp_data, self.core, self.cfg)
        self.assertIn('href="compare/omega-3-forms.html"', hub)
        self.assertIn(f"제형·형태 비교 {len(self.model)}편", hub)
        self.assertIn(f"({len(cmp_model['items']) + len(self.model)}편)", hub)
        self.assertEqual(hub.count('class="cmp-card"'), len(cmp_model["items"]) + len(self.model))
        # 성분 페이지 칩: by_ingredient 에 형태 비교 slug 가 더해지면 '비교 글' 칩에 나온다
        cmp_model.setdefault("by_ingredient", {}).setdefault("omega-3", []).append("omega-3-forms")
        core = dict(self.core, compares=cmp_model)
        page = B.render_page(self.core["by_id"]["omega-3"], core, self.cfg)
        self.assertIn('href="../compare/omega-3-forms.html"', page)


class StampTests(unittest.TestCase):
    """생성 색인의 updatedAt 은 빌드 시각이 아니라 원본 데이터의 updatedAt(최신값) — 같은 데이터로 두 번 빌드해도 파일이 같아야 CI 자동 커밋이 반복되지 않는다."""

    def test_data_stamp_uses_source_updated_at(self):
        self.assertEqual(B.data_stamp({"_meta": {"updatedAt": "2026-10-22"}}, {"_meta": {"updatedAt": "2026-10-23"}}, default="2020-01-01"), "2026-10-23")
        self.assertEqual(B.data_stamp({"_meta": {}}, None, default="2020-01-01"), "2020-01-01")
        self.assertEqual(B.data_stamp({"_meta": {"updatedAt": "2026-10-22"}}, None), "2026-10-22")


class DrugGuideTests(unittest.TestCase):
    """약별 영양제 가이드(drug-guides.html · drug-guide/<id>.html) — 데이터 검증·의약품 판정·모델·렌더."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "drug-guides.json")
        cls.rules = B.read_json(B.DATA_DIR / "drug-pairings.json")["rules"]
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides = guides
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        cls.slugs = {g["slug"] for g in guides["items"]}
        cls.drugs = B.load_drugs_detail()
        cls.model = B.drug_guide_model(cls.data, cls.rules, cls.core, cls.drugs, guides["items"])
        cls.by_rule = {r["id"]: r for r in cls.rules}
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_new_prescription_rules_grounded_in_dictionary(self):
        """혈압약·항우울제·항경련제 규칙(10-22): 성분 사전 drugCautions 근거 성분이 들어 있고 가이드 본문은 처방약(rx)."""
        by = {r["id"]: r for r in self.rules}
        self.assertTrue({"antihypertensive", "antidepressant", "anticonvulsant"} <= set(by))
        self.assertTrue({"potassium", "coq10", "garlic", "omega-3", "arginine", "theanine", "rhodiola", "red-ginseng"} <= {c["id"] for c in by["antihypertensive"]["caution"]})
        self.assertTrue({"rhodiola", "garcinia", "theanine", "ginkgo"} <= {c["id"] for c in by["antidepressant"]["caution"]})
        self.assertTrue({"glutamine", "vitamin-b6", "ginkgo"} <= {c["id"] for c in by["anticonvulsant"]["caution"]})
        self.assertTrue({"vitamin-d", "folate", "biotin"} <= {g["id"] for g in by["anticonvulsant"]["good"]})
        guides = {g["id"]: g for g in B.read_json(B.DATA_DIR / "drug-guides.json")["items"]}
        for rid in ("antihypertensive", "antidepressant", "anticonvulsant"):
            self.assertTrue(guides[rid].get("rx") and len(guides[rid]["drugs"]) >= 3 and len(guides[rid]["faq"]) >= 3, rid)
        hit = B.drug_rule_hits(by["antihypertensive"], {"name": "로제핀정", "ingrEn": ["Amlodipine Besylate", "Rosuvastatin Calcium", "Ezetimibe"]})
        self.assertTrue(hit)   # 암로디핀 복합제(허가 목록)도 혈압약 규칙에 걸린다
        self.assertFalse(B.drug_rule_hits(by["anticonvulsant"], {"name": "타이레놀정", "ingrEn": ["Acetaminophen"]}))
        self.assertTrue(B.drug_rule_hits(by["anticonvulsant"], {"name": "오르필서방정", "ingrEn": ["Sodium Valproate"]}))
        # 2차(10-22): 당뇨약·수면제·탈모약·통풍약
        self.assertTrue({"antidiabetic", "sleep-aid", "hair-loss", "gout"} <= set(by))
        self.assertTrue({"banaba", "bitter-melon", "chromium", "garcinia", "red-ginseng", "niacin"} <= {c["id"] for c in by["antidiabetic"]["caution"]})
        self.assertTrue({"theanine", "lactium", "ecklonia"} <= {c["id"] for c in by["sleep-aid"]["caution"]} and by["sleep-aid"].get("oralOnly"))
        self.assertIn("saw-palmetto", {c["id"] for c in by["hair-loss"]["caution"]})
        self.assertTrue({"niacin", "molybdenum"} <= {c["id"] for c in by["gout"]["caution"]})
        self.assertTrue(B.drug_rule_hits(by["sleep-aid"], {"name": "드림굿연질캡슐", "ingrEn": ["Diphenhydramine HCl"], "usage": "취침 전 복용"}))
        self.assertFalse(B.drug_rule_hits(by["sleep-aid"], {"name": "레스타민코와파우더크림", "ingrEn": ["Diphenhydramine HCl"], "usage": "환부에 바릅니다"}))   # 외용은 제외
        self.assertFalse(B.drug_rule_hits(by["hair-loss"], {"name": "동성미녹시딜액3%", "ingrEn": ["Minoxidil"]}))   # 외용 미녹시딜은 탈모약 규칙 밖
        self.assertTrue(B.drug_rule_hits(by["antidiabetic"], {"name": "자누메트정", "ingrEn": ["Sitagliptin", "Metformin HCl"]}) and B.drug_rule_hits(by["metformin"], {"name": "자누메트정", "ingrEn": ["Sitagliptin", "Metformin HCl"]}))
        # 3차(10-22): 일반의약품 빈틈 — 칼슘제·철분제·정장제 + 비타민제 분류명·주의 성분
        self.assertTrue({"calcium-drug", "iron-drug", "probiotic-drug"} <= set(by))
        self.assertTrue({"calcium", "iron", "zinc", "magnesium", "psyllium"} <= {c["id"] for c in by["calcium-drug"]["caution"]} and {"vitamin-d", "vitamin-k"} <= {g["id"] for g in by["calcium-drug"]["good"]})
        self.assertTrue({"iron", "calcium", "zinc", "green-tea-extract", "psyllium", "chitosan", "multivitamin"} <= {c["id"] for c in by["iron-drug"]["caution"]} and {"vitamin-c", "folate", "vitamin-b12"} <= {g["id"] for g in by["iron-drug"]["good"]})
        self.assertTrue({"probiotics"} == {c["id"] for c in by["probiotic-drug"]["caution"]} and {"fos", "psyllium"} <= {g["id"] for g in by["probiotic-drug"]["good"]})
        self.assertTrue({"multivitamin", "vitamin-b-complex", "vitamin-b6", "vitamin-a", "vitamin-d", "vitamin-e"} <= {c["id"] for c in by["vitamin-drug"]["caution"]})
        self.assertTrue(B.drug_rule_hits(by["calcium-drug"], {"name": "디카맥스디플러스정", "cls": "칼슘제", "ingrEn": ["Calcium Carbonate Granules 95%", "Cholecalciferol Concentrate Granules"]}))
        self.assertTrue(B.drug_rule_hits(by["calcium-drug"], {"name": "시트큐정", "cls": "기타의 비타민제", "ingrEn": ["Calcium Citrate Hydrate", "Cholecalciferol Concentrate Powder", "Folic Acid"]}))
        self.assertFalse(B.drug_rule_hits(by["calcium-drug"], {"name": "개비스콘더블액션현탁액", "cls": "소화성궤양용제", "ingrEn": ["Calcium Carbonate", "Sodium Alginate", "Sodium Bicarbonate"]}))   # 제산 용도 탄산칼슘은 칼슘제 규칙 밖
        self.assertFalse(B.drug_rule_hits(by["calcium-drug"], {"name": "임팩타민파워에이플러스정", "cls": "기타의 비타민제", "ingrEn": ["Anhydrous Dibasic Calcium Phosphate", "Benfotiamine"]}))   # 부형제성 인산칼슘도 제외
        self.assertTrue(B.drug_rule_hits(by["iron-drug"], {"name": "훼로바-유서방정(건조황산제일철)", "cls": "무기질제제", "ingrEn": ["Dried Ferrous Sulfate"]}))
        self.assertTrue(B.drug_rule_hits(by["iron-drug"], {"name": "훼럼포유연질캡슐", "cls": "무기질제제", "ingrEn": ["Ferric Hydroxide Polymaltose Complex", "Folic Acid"]}))
        self.assertFalse(B.drug_rule_hits(by["iron-drug"], {"name": "알닥톤필름코팅정", "cls": "이뇨제", "ingrEn": ["Spironolactone"]}))   # 'iron' 부분 문자열 오탐 방지
        self.assertTrue(B.drug_rule_hits(by["probiotic-drug"], {"name": "메디락에스장용캡슐", "cls": "정장제", "ingrEn": ["Bacillus Subtilis", "Enterococcus Faecium Culture"]}))
        self.assertTrue(B.drug_rule_hits(by["probiotic-drug"], {"name": "비오플250캡슐", "cls": "정장제", "ingrEn": ["Saccharomyces Boulardii"]}))
        self.assertFalse(B.drug_rule_hits(by["probiotic-drug"], {"name": "지엘로페라미드염산염캡슐", "cls": "정장제", "ingrEn": ["Loperamide Hydrochloride"]}))   # 비생균 정장제는 제외
        for cls in ("비타민 B제(비타민 B1을 제외)", "비타민 A 및 D제", "비타민 E 및 K제", "비타민 B1제", "비타민 C 및 P제", "저함량 비타민 및 미네랄 제제", "혼합비타민제(비타민AD 혼합제제를 제외)"):
            self.assertTrue(B.drug_rule_hits(by["vitamin-drug"], {"name": "임팩타민정", "cls": cls, "ingrEn": ["Calcium Pantothenate"]}), cls)
        guides = {g["id"]: g for g in B.read_json(B.DATA_DIR / "drug-guides.json")["items"]}
        for rid in ("calcium-drug", "iron-drug", "probiotic-drug"):
            self.assertTrue(not guides[rid].get("rx") and len(guides[rid]["drugs"]) >= 3 and len(guides[rid]["faq"]) >= 3, rid)

    def test_validate_real_data_and_rejects_bad(self):
        import copy
        B.validate_drug_guides(self.data, self.rules, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["id"] = "no-such-rule"
        with self.assertRaises(SystemExit):
            B.validate_drug_guides(bad, self.rules, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"].pop()   # 규칙에 본문이 없으면 실패
        with self.assertRaises(SystemExit):
            B.validate_drug_guides(bad, self.rules, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["related"] = ["no-such-guide"]
        with self.assertRaises(SystemExit):
            B.validate_drug_guides(bad, self.rules, set(self.core["by_id"]), self.slugs)

    def test_brand_keywords_ignore_parenthetical_ingredients(self):
        """브랜드 키워드는 괄호 안 성분 표기(아토르바스타틴칼슘…)에 걸리지 않고, 리피토 같은 브랜드명은 잡힌다."""
        bp = B.load_brand_priority()
        self.assertEqual(bp.keyword_weight("휴니즈아토르바스타틴칼슘정5밀리그램(아토르바스타틴칼슘삼수화물)"), 0)
        self.assertEqual(bp.keyword_weight("제피토정10/5밀리그램(에제티미브,아토르바스타틴)"), 0)
        self.assertGreaterEqual(bp.keyword_weight("리피토정10밀리그램(아토르바스타틴칼슘삼수화물)"), 2)
        self.assertGreaterEqual(bp.weight("크레스토정10밀리그램(로수바스타틴칼슘)", "한국아스트라제네카(주)"), 2)

    def test_rx_guide_lists_permit_only_drugs(self):
        """fetch_drugs.py 가 더하는 허가정보 전용 레코드(source mfds-permit, 본문 없음)가 처방약 가이드의 '이 분류의 약' 목록에 실린다."""
        fake = [{"id": "rx1", "name": "리피토정10밀리그램", "company": "비아트리스코리아", "otc": "전문의약품", "cls": "동맥경화용제", "ingr": ["아토르바스타틴칼슘삼수화물"], "ingrEn": ["Atorvastatin Calcium Trihydrate"], "ingredients": [], "usage": "", "source": "mfds-permit"},
                {"id": "rx2", "name": "아토르바정20밀리그램", "company": "유한양행", "otc": "전문의약품", "cls": "동맥경화용제", "ingr": ["아토르바스타틴칼슘삼수화물"], "ingrEn": ["Atorvastatin Calcium Trihydrate"], "ingredients": [], "usage": "", "source": "mfds-permit"}]
        base = [d for d in self.drugs if d.get("source") != "mfds-permit"]   # 실제 수집된 처방약은 빼고 가짜 두 건만으로 본다
        model = B.drug_guide_model(self.data, self.rules, self.core, base + fake, self.guides["items"], weight=lambda n, c: 3 if "리피토" in n else 0)
        e = next(x for x in model["items"] if x["dg"]["id"] == "statin")
        self.assertEqual(e["drugs"]["total"], 2)
        self.assertEqual(e["drugs"]["top"][0]["id"], "rx1")
        self.assertIn("rx2", [d["id"] for d in e["drugs"]["top"]])
        html = B.render_drug_guide(e, self.core, self.cfg, self.guides["_meta"]["types"], "2026-10-23")
        self.assertIn('href="../drug.html?id=rx1"', html)
        self.assertIn("대표 제품", html)
        self.assertIn("전문의약품</span>", html)
        self.assertNotIn("아직 수집되지 않았습니다", html)
        hub = B.render_drug_guides_hub(model, self.data, self.core, self.cfg)
        self.assertIn("허가정보", hub)

    def test_external_regex_matches_data_js(self):
        js = (B.ROOT / "assets/js/data.js").read_text(encoding="utf-8")
        m = re.search(r"var external = /(.+?)/\.test\(name\)", js)
        self.assertIsNotNone(m, "data.js drugPairingFor 의 external 정규식을 찾지 못함")
        self.assertEqual(m.group(1), B.DRUG_EXTERNAL_RE.pattern)
        self.assertIn("바릅니다", js)
        self.assertTrue(B.drug_is_external("두피나액", ""))
        self.assertTrue(B.drug_is_external("무슨정", "1일 2회 환부에 바릅니다"))
        self.assertFalse(B.drug_is_external("타이레놀정", "1일 3회 복용"))

    def test_rule_hits_like_data_js(self):
        nsaid, steroid, antacid = self.by_rule["nsaid"], self.by_rule["steroid-oral"], self.by_rule["antacid"]
        self.assertTrue(B.drug_rule_hits(nsaid, {"name": "스피딕400연질캡슐(이부프로펜)", "ingrEn": ["Ibuprofen"], "cls": "해열.진통.소염제"}))
        self.assertFalse(B.drug_rule_hits(nsaid, {"name": "케토톱플라스타", "ingrEn": ["Ketoprofen"], "cls": ""}))   # oralOnly: 외용제 제외
        self.assertFalse(B.drug_rule_hits(steroid, {"name": "두피나액", "ingrEn": ["Prednisolone Valeroacetate"], "usage": "환부에 바릅니다"}))
        self.assertTrue(B.drug_rule_hits(antacid, {"name": "아무개정", "ingrEn": [], "cls": "제산제"}))   # 분류 일치
        self.assertFalse(B.drug_rule_hits(antacid, {"name": "아무개정", "ingrEn": ["Acetaminophen"], "cls": "해열.진통.소염제"}))

    def test_model_covers_every_rule(self):
        self.assertEqual({e["dg"]["id"] for e in self.model["items"]}, {r["id"] for r in self.rules})
        for e in self.model["items"]:
            for x in e["good"] + e["caution"]:
                self.assertTrue(x["name"] and x["why"], e["dg"]["id"])
            self.assertLessEqual(len(e["drugs"]["top"]), B.DRUG_GUIDE_TOP)
        self.assertIn("thyroid", [d["id"] for d in self.model["by_ingredient"]["calcium"]])
        if self.drugs:   # 의약품 수집분이 있을 때만: 일반의약품 분류는 e약은요에서, 처방약 분류는 허가 목록 수집분(mfds-permit)이 있을 때만 잡힌다
            nsaid = next(e for e in self.model["items"] if e["dg"]["id"] == "nsaid")
            statin = next(e for e in self.model["items"] if e["dg"]["id"] == "statin")
            self.assertGreater(nsaid["drugs"]["total"], 0)
            if any(d.get("source") == "mfds-permit" for d in self.drugs):
                self.assertGreater(statin["drugs"]["total"], 0)
                self.assertTrue(all(d["otc"] == "전문의약품" for d in statin["drugs"]["top"]))
            else:
                self.assertEqual(statin["drugs"]["total"], 0)

    def test_render_page_and_hub(self):
        types = self.guides["_meta"]["types"]
        udca = next(e for e in self.model["items"] if e["dg"]["id"] == "udca")
        html = B.render_drug_guide(udca, self.core, self.cfg, types, "2026-10-22")
        self.assertIn('rel="canonical" href="https://example.test/drug-guide/udca"', html)
        for sec in ("summary", "good", "howto", "drugs", "faq"):
            self.assertIn(f'id="{sec}"', html)
        self.assertEqual(html.count('data-my-add="'), len(udca["good"]))
        if udca["drugs"]["total"]:
            self.assertIn("../drug.html?id=", html)
        statin = next(e for e in self.model["items"] if e["dg"]["id"] == "statin")
        html2 = B.render_drug_guide(statin, self.core, self.cfg, types, "2026-10-22")
        if statin["drugs"]["total"]:   # 처방약 허가 목록이 수집된 뒤에는 대표 제품이 실리고, 전이면 성분명 안내만
            self.assertIn("../drug.html?id=", html2); self.assertIn("대표 제품", html2)
        else:
            self.assertNotIn("../drug.html?id=", html2)
        self.assertIn("처방전·약봉투", html2)
        self.assertIn('href="../i/red-yeast-rice.html"', html2)
        acet = next(e for e in self.model["items"] if e["dg"]["id"] == "acetaminophen")
        html3 = B.render_drug_guide(acet, self.core, self.cfg, types, "2026-10-22")
        self.assertIn("정리된 것은 없습니다", html3)
        hub = B.render_drug_guides_hub(self.model, self.data, self.core, self.cfg)
        for e in self.model["items"]:
            self.assertIn(f'href="drug-guide/{e["dg"]["id"]}.html"', hub)
        self.assertIn('id="gaps"', hub)
        self.assertIn("drug-guides.html", B.STATIC_PAGES)


class AppSafeAreaTests(unittest.TestCase):
    """앱(iOS 웹뷰)은 상태바 아래까지 그리므로 헤더 위에 안전 영역 여백이 필요하고, env() 가 0 이 아니려면 viewport-fit=cover 가 있어야 한다"""

    def test_every_viewport_meta_has_viewport_fit_cover(self):
        src = (B.ROOT / "scripts/build_site.py").read_text(encoding="utf-8")
        metas = [line for line in src.splitlines() if 'name="viewport"' in line]
        self.assertTrue(metas)
        for line in metas:
            self.assertIn("viewport-fit=cover", line)
        for page in sorted(B.ROOT.glob("*.html")):   # 직접 만든 정적 페이지(궁합 체크·약관·오프라인 안내 등)도 모두 — 빠지면 그 페이지에서만 상태바가 헤더를 덮는다
            html = page.read_text(encoding="utf-8")
            if 'name="viewport"' in html:
                self.assertIn("viewport-fit=cover", html, page.name)

    def test_app_mode_pads_header_by_safe_area(self):
        css = (B.ROOT / "assets/css/style.css").read_text(encoding="utf-8")
        self.assertIn("html.is-app #site-header", css)
        self.assertIn("env(safe-area-inset-top", css)
        self.assertIn("html.is-app { --header-h: calc(68px + env(safe-area-inset-top", css)


class GlossaryTests(unittest.TestCase):
    """용어 사전(glossary.html · term/<slug>.html) — 데이터 검증·본문 자동 링크·렌더 (tests/terms.test.mjs 와 같은 링크 사례)."""

    @classmethod
    def setUpClass(cls):
        cls.data = B.read_json(B.DATA_DIR / "glossary.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        interactions = B.read_json(B.DATA_DIR / "interactions.json")
        guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides = guides
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"], "updated_at": "2026-10-22"}
        cls.slugs = {g["slug"] for g in guides["items"]}
        cls.model = B.glossary_model(cls.data, cls.core, guides["items"])
        cls.core["glossary"] = cls.model
        cls.core["term_linker"] = B.TermLinker(cls.data["items"])
        cls.cfg = {"name": "테스트", "url": "https://example.test"}
        cls.items = [
            {"slug": "heme-iron", "aliases": ["헴철"], "short": "동물성 철"},
            {"slug": "non-heme-iron", "aliases": ["비헴철"], "short": "식물성 철"},
            {"slug": "rtg", "aliases": ["rTG", "r-TG"], "short": '재에스테르화 "TG"'},
            {"slug": "ul", "aliases": ["상한섭취량", "UL"], "short": "상한"},
            {"slug": "cfu", "aliases": ["CFU", "보장균수"], "short": "균 수"},
        ]

    def test_validate_real_data_and_rejects_bad(self):
        import copy
        B.validate_glossary(self.data, set(self.core["by_id"]), self.slugs)
        self.assertGreaterEqual(len(self.data["items"]), 60)
        bad = copy.deepcopy(self.data); bad["items"][1]["aliases"].append(bad["items"][0]["aliases"][0])   # 다른 용어와 별칭 중복
        with self.assertRaises(SystemExit):
            B.validate_glossary(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["related"] = ["no-such-term"]
        with self.assertRaises(SystemExit):
            B.validate_glossary(bad, set(self.core["by_id"]), self.slugs)
        bad = copy.deepcopy(self.data); bad["items"][0]["ingredients"] = ["no-such-ingredient"]
        with self.assertRaises(SystemExit):
            B.validate_glossary(bad, set(self.core["by_id"]), self.slugs)

    def test_linker_first_occurrence_and_boundaries(self):
        T = B.TermLinker(self.items)
        out = T.link(B.esc("비헴철은 헴철보다 흡수가 낮고 rTG 오메가3 는 xrTGx 가 아니다. 헴철을 다시."), "../", {})
        self.assertRegex(out, r'<a class="term-link" href="\.\./term/non-heme-iron\.html" title="식물성 철">비헴철</a>은')
        self.assertRegex(out, r'href="\.\./term/heme-iron\.html"[^>]*>헴철</a>보다')
        self.assertRegex(out, r'href="\.\./term/rtg\.html" title="재에스테르화 &quot;TG&quot;">rTG</a> 오메가3')
        self.assertIn("xrTGx 가 아니다", out)
        self.assertEqual(out.count("term/heme-iron.html"), 1)
        T2 = B.TermLinker(self.items + [{"slug": "iu", "aliases": ["IU"], "short": "국제단위"}])
        out2 = T2.link("100억 cfu 와 4000IU, 그리고 IU 단위", "", {})
        self.assertRegex(out2, r'href="term/cfu\.html"[^>]*>cfu</a>')
        self.assertIn("4000IU,", out2)
        self.assertRegex(out2, r'그리고 <a class="term-link" href="term/iu\.html"[^>]*>IU</a> 단위')

    def test_linker_exclude_state_and_max(self):
        T = B.TermLinker(self.items)
        st = {"used": set(), "exclude": {"heme-iron"}}
        a = T.link("헴철과 비헴철", "../", st)
        b = T.link("비헴철 다시, 상한섭취량", "../", st)
        self.assertTrue("term/heme-iron.html" not in a and "term/non-heme-iron.html" in a)
        self.assertTrue("term/non-heme-iron.html" not in b and "term/ul.html" in b)
        many = [{"slug": f"t{i}", "aliases": ["용어" + chr(0xAC00 + i)], "short": ""} for i in range(20)]
        out = B.TermLinker(many).link(" ".join(m["aliases"][0] for m in many), "", {})
        self.assertEqual(out.count("term-link"), B.TERM_LINK_MAX)
        self.assertEqual(B.TermLinker(self.items).link("&lt;b&gt;굵게&lt;/b&gt;", "", {}), "&lt;b&gt;굵게&lt;/b&gt;")
        self.assertEqual(B.TermLinker([]).link("헴철", "", {}), "헴철")
        js = (B.ROOT / "assets/js/terms.js").read_text(encoding="utf-8")
        self.assertIn(f"var MAX = {B.TERM_LINK_MAX};", js)

    def test_term_initial(self):
        self.assertEqual(B.term_initial("생체이용률"), "ㅅ")
        self.assertEqual(B.term_initial("rTG(재에스테르화 중성지방)"), "A")
        self.assertEqual(B.term_initial("25(OH)D"), "A")
        self.assertEqual(B.term_initial("킬레이트"), "ㅋ")

    def test_render_term_hub_and_autolink_in_pages(self):
        types = self.guides["_meta"]["types"]
        e = self.model["by_slug"]["heme-iron"]
        html = B.render_term(e, self.model, self.core, self.cfg, types, "2026-10-22")
        self.assertIn('rel="canonical" href="https://example.test/term/heme-iron"', html)
        self.assertNotIn('href="../term/heme-iron.html"', html)   # 자기 자신은 링크하지 않음
        self.assertIn('href="../term/non-heme-iron.html"', html)
        self.assertIn("DefinedTerm", html)
        hub = B.render_glossary_hub(self.model, self.cfg)
        for x in self.model["items"]:
            self.assertIn(f'href="term/{x["t"]["slug"]}.html"', hub)
        self.assertIn('id="term-filter"', hub)
        self.assertIn("glossary.html", B.STATIC_PAGES)
        guides = {"_meta": self.guides["_meta"], "items": self.guides["items"], "by_id": {g["id"]: g for g in self.guides["items"]}}
        gd = next(g for g in self.guides["items"] if g["slug"] == "omega3-guide")
        ghtml = B.render_guide(gd, guides, self.core, self.cfg)
        self.assertIn('class="term-link"', ghtml)
        self.assertIn('href="../term/rtg.html"', ghtml)
        self.assertLessEqual(ghtml.count('class="term-link"'), B.TERM_LINK_MAX)
        it = self.core["by_id"]["iron"]
        ihtml = B.render_page(it, self.core, self.cfg)
        self.assertNotIn("assets/js/terms.js", ihtml)                       # 성분 페이지 본문은 빌드가 그리므로 용어 링크도 빌드가 넣는다


class GuideFeedTests(unittest.TestCase):
    """가이드 게시일·RSS 피드·핵심 성분 없는 가이드."""

    @classmethod
    def setUpClass(cls):
        cls.cfg = {"name": "테스트", "url": "https://example.test"}
        cls.guides = B.read_json(B.DATA_DIR / "guides.json")
        cls.guides["by_id"] = {g["id"]: g for g in cls.guides["items"]}

    def test_every_guide_has_published_date(self):
        for g in self.guides["items"]:
            self.assertRegex(g.get("publishedAt", ""), r"^20\d\d-\d\d-\d\d$", g["slug"])

    def test_feed_lists_guides_newest_first_without_build_time(self):
        guides = {"_meta": {"updatedAt": "2026-11-01", "types": {"howto": {"label": "복용법"}}}, "items": [
            {"slug": "old", "type": "howto", "title": "옛 글 & 기호", "description": "설명", "publishedAt": "2026-10-12"},
            {"slug": "new", "type": "howto", "title": "새 글", "description": "설명", "publishedAt": "2026-12-08"},
            {"slug": "undated", "type": "howto", "title": "날짜 없음", "description": "설명"}]}
        xml = B.render_feed(guides, self.cfg)
        self.assertEqual(xml, B.render_feed(guides, self.cfg))                       # 같은 데이터 → 같은 파일
        self.assertLess(xml.index("guide/new<"), xml.index("guide/old<"))
        self.assertNotIn("undated", xml)
        self.assertIn("<pubDate>Tue, 08 Dec 2026 00:00:00 +0900</pubDate>", xml)
        self.assertIn("<lastBuildDate>Tue, 08 Dec 2026 00:00:00 +0900</lastBuildDate>", xml)
        self.assertIn("옛 글 &amp; 기호", xml)
        import xml.dom.minidom as minidom
        self.assertEqual(len(minidom.parseString(xml.encode("utf-8")).getElementsByTagName("item")), 2)
        self.assertEqual(B.rfc822("없음"), "")

    def test_guide_without_ingredients_skips_ingredient_section(self):
        gd = next(g for g in self.guides["items"] if not g["ingredients"])
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        inter = B.read_json(B.DATA_DIR / "interactions.json")
        core = {"by_id": {i["id"]: i for i in ingredients["items"]}, "categories": ingredients["_meta"]["categories"], "pairs": inter["pairs"], "types": inter["_meta"]["types"]}
        html = B.render_guide(gd, self.guides, core, self.cfg)
        self.assertNotIn('id="ingredients"', html)
        self.assertNotIn('href="#ingredients"', html)
        self.assertNotIn("data-my-add", html)
        self.assertIn('"datePublished": "' + gd["publishedAt"] + '"', html)
        full = next(g for g in self.guides["items"] if g["ingredients"])
        self.assertIn('id="ingredients"', B.render_guide(full, self.guides, core, self.cfg))

    def test_meta_desc_keeps_short_and_cuts_long_at_sentence_or_word(self):
        self.assertEqual(B.meta_desc("짧은 설명입니다."), "짧은 설명입니다.")
        two = "가" * 100 + "입니다. " + "나" * 100 + "입니다."
        self.assertEqual(B.meta_desc(two), "가" * 100 + "입니다.")                        # 문장 끝에서
        lst = ", ".join(["비타민 성분 이름"] * 30)
        out = B.meta_desc(lst)
        self.assertLessEqual(len(out), B.META_DESC_MAX)
        self.assertTrue(out.endswith("…") and lst.startswith(out[:-1]) and lst[len(out) - 1] in " ,", out[-12:])                                 # 낱말 중간에서 자르지 않음
        head = B.head_html(self.cfg, title="t", desc=two, path="x.html", root="./")
        self.assertIn('<meta name="description" content="' + "가" * 100 + '입니다.">', head)

    def test_guide_cluster_links_point_to_dictionary_forms_and_function_hub(self):
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        core = {"by_id": {i["id"]: i for i in ingredients["items"]},
                "compares": {"forms": [{"fc": {"id": "magnesium", "slug": "magnesium-forms"}}]},
                "functions": {"items": [{"fn": {"id": "antioxidant", "label": "항산화", "guides": ["antioxidant"]}}]}}
        mg = next(g for g in self.guides["items"] if g["slug"] == "magnesium-guide")
        self.assertEqual([h for h, _ in B.guide_cluster_links(mg, core)], ["../i/magnesium.html", "../compare/magnesium-forms.html"])
        ao = next(g for g in self.guides["items"] if g["slug"] == "antioxidant")
        self.assertEqual([h for h, _ in B.guide_cluster_links(ao, core)], ["../function/antioxidant.html"])
        self.assertEqual(B.guide_cluster_links(ao, {"by_id": core["by_id"]}), [])           # 모델이 없으면 빈 목록

    def test_ingredient_page_is_fully_server_rendered(self):
        """성분 페이지는 빌드가 본문 전체를 그린다 — JS 가 지우고 다시 그리던 #ssr·숨김 틀·성분 id 인라인 스크립트가 없어야 한다."""
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        inter = B.read_json(B.DATA_DIR / "interactions.json")
        core = {"by_id": {i["id"]: i for i in ingredients["items"]}, "categories": ingredients["_meta"]["categories"], "pairs": inter["pairs"], "types": inter["_meta"]["types"],
                "guides": self.guides["items"], "guide_types": self.guides["_meta"]["types"]}
        html = B.render_page(core["by_id"]["magnesium"], core, self.cfg)
        self.assertNotIn('id="ssr"', html)
        self.assertNotIn("__INGREDIENT_ID", html)
        self.assertIn('<div id="ingredient-app" data-ssr="1" data-id="magnesium"', html)
        self.assertEqual(html.count("<h1"), 1)
        for sid in ("sec-info", "sec-intake", "sec-compat", "shop", "sec-faq", "ingredient-quick", "ingredient-side", "ingredient-shop-buttons", "ingredient-products"):
            self.assertIn(f'id="{sid}"', html)
        self.assertIn('data-my-add="magnesium"', html)
        self.assertIn('href="../compatibility.html?items=magnesium,', html)          # 궁합 카드
        self.assertIn("이 성분이 등장하는 가이드", html)
        self.assertIn("같은 분류의 성분", html)
        tabs = B.re.findall(r'data-tab="([^"]+)"', html)
        for t in tabs:                                                               # 탭은 실제로 있는 섹션만 가리킨다
            self.assertIn(f'id="{t}"', html)
        js = (B.ROOT / "assets/js/pages/ingredient.js").read_text(encoding="utf-8")
        self.assertNotIn("D.core()", js)                                             # 성분 사전 전체(수백 KB)를 받지 않는다
        self.assertNotIn("main.innerHTML", js)


class ColdStartInlineTests(unittest.TestCase):
    """앱 첫 실행 전환(옛 빌드의 시작 주소 /my)은 스크립트가 내려받히기 전에 페이지가 그려지지 않도록 head 의 짧은 인라인 스크립트가 맡는다
    (defer 스크립트만 쓰는 규칙의 유일한 예외). today.html 은 첫 방문이면 시작 화면이 뜰 때까지 본문을 숨긴다(html.splash-pending)."""

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _head_inline_scripts(html: str):
        head = html.split("</head>", 1)[0]
        return [m.group(1) for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", head, flags=re.S)]

    def test_my_page_redirects_before_first_paint(self):
        html = (self.ROOT / "my.html").read_text(encoding="utf-8")
        head = html.split("</head>", 1)[0]
        scripts = self._head_inline_scripts(html)
        self.assertTrue(scripts, "my.html head 에 인라인 전환 스크립트가 없습니다")
        js = "\n".join(scripts)
        for needle in ("yj.started", "today.html", "import=", "isNativePlatform", "location.replace"):
            self.assertIn(needle, js)
        self.assertLess(head.index("<script"), head.index('<link rel="stylesheet"'), "인라인 스크립트는 스타일시트보다 앞에 있어야 스타일 내려받기를 기다리지 않는다")

    def test_today_page_hides_body_until_splash_on_first_visit(self):
        html = (self.ROOT / "today.html").read_text(encoding="utf-8")
        head = html.split("</head>", 1)[0]
        js = "\n".join(self._head_inline_scripts(html))
        for needle in ("splash-pending", "yj.splashShown", "isNativePlatform"):
            self.assertIn(needle, js)
        self.assertLess(head.index("<script"), head.index('<link rel="stylesheet"'))
        css = (self.ROOT / "assets" / "css" / "style.css").read_text(encoding="utf-8")
        self.assertIn("html.splash-pending", css)
        page_js = (self.ROOT / "assets" / "js" / "pages" / "today.js").read_text(encoding="utf-8")
        self.assertIn('classList.remove("splash-pending")', page_js)


class TipsTests(unittest.TestCase):
    """오늘의 한 줄 일반 팁(data/tips.json) 검증 — 금칙어·길이·개수."""

    def test_validate_tips_rejects_forbidden_words_and_accepts_data_file(self):
        import json
        with self.assertRaises(ValueError):
            B.validate_tips({"items": [{"text": "이 성분은 질병을 치료합니다", "source": "x"}]})
        with self.assertRaises(ValueError):
            B.validate_tips({"items": []})
        with self.assertRaises(ValueError):   # 시작 화면 문구(splash)도 같은 규칙
            B.validate_tips({"items": [{"text": "지용성 비타민은 기름기 있는 식사와 함께", "source": "x"}], "splash": [{"text": "질병을 예방하는 한 마디"}]})
        data = json.loads((B.ROOT / "data" / "tips.json").read_text(encoding="utf-8"))
        B.validate_tips(data)
        self.assertGreaterEqual(len(data["items"]), 10)
        self.assertGreaterEqual(len(data["splash"]), 6)


class LongTermTests(unittest.TestCase):
    """장기 복용 점검 데이터(data/longterm.json) 검증 — id·kind·weeks·note·source."""

    def test_validate_longterm_rejects_bad_rows_and_accepts_data_file(self):
        import json
        meta = {"sources": [{"id": "s1", "title": "t", "url": "u"}]}
        ok = {"id": "zinc", "kind": "upper", "weeks": 12, "note": "상한(하루 35mg)을 넘겨 오래 먹으면 구리 흡수가 줄 수 있어요.", "source": "s1"}
        B.validate_longterm({"_meta": meta, "items": [ok]}, {"zinc"})
        for bad in (dict(ok, id="nope"), dict(ok, kind="stop"), dict(ok, weeks=0), dict(ok, weeks=60), dict(ok, source="zz"),
                    dict(ok, note="짧음"), dict(ok, note="이 성분은 질병을 치료하니 중단하세요 라고 쓰면 안 되는 긴 문장입니다")):
            with self.assertRaises(ValueError, msg=str(bad)):
                B.validate_longterm({"_meta": meta, "items": [bad]}, {"zinc"})
        with self.assertRaises(ValueError):
            B.validate_longterm({"_meta": meta, "items": []}, {"zinc"})
        data = json.loads((B.ROOT / "data" / "longterm.json").read_text(encoding="utf-8"))
        ids = {it["id"] for it in json.loads((B.ROOT / "data" / "ingredients.json").read_text(encoding="utf-8"))["items"]}
        B.validate_longterm(data, ids)
        self.assertGreaterEqual(len(data["items"]), 10)


def _photo_files(p: Path, iid: str, data: bytes = b"x") -> None:
    """사진 3종(640·-m 360·-s 160)을 가짜로 만든다 — prepare_photos 가 셋을 다 요구한다."""
    for suffix, _ in B.PHOTO_SIZES:
        (p / f"{iid}{suffix}.webp").write_bytes(data)


class IngredientPhotoTests(unittest.TestCase):
    """성분 사진 3종 — prepare_photos 가 셋을 요구, SSR 작은 카드 썸네일(ing_thumb_img), 성분 상세 hero 의 data-photo 속성."""

    @classmethod
    def setUpClass(cls):
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        cls.ids = {i["id"] for i in ingredients["items"]}
        cls.data = B.read_json(B.DATA_DIR / "ingredient-photos.json")
        cls.core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": [], "pairs": [], "types": {}}
        cls.cfg = {"name": "테스트", "url": "https://example.test"}

    def test_prepare_photos_requires_all_three_sizes(self):
        import tempfile
        self.assertEqual(B.PHOTO_SIZES, (("", 640), ("-m", 360), ("-s", 160)))   # scripts/convert_photos.py SIZES 와 같다
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); _photo_files(p, "_default"); _photo_files(p, "omega-3")
            (p / "zinc.webp").write_bytes(b"z")   # 640 만 있고 -m·-s 가 없는 옛 변환 → 기본 사진 + 다시 변환하라는 목록
            got = B.prepare_photos(self.data, self.ids, p)
            self.assertEqual(got["files"]["omega-3"], "omega-3.webp")
            self.assertEqual(got["files"]["zinc"], "_default.webp")
            self.assertEqual(got["missing_sizes"], ["zinc"])
            self.assertFalse(got["default_missing"])
            (p / "_default-s.webp").unlink()
            self.assertTrue(B.prepare_photos(self.data, self.ids, p)["default_missing"])

    def test_ing_thumb_img_uses_small_photo_or_category_pill(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); _photo_files(p, "_default"); _photo_files(p, "omega-3")
            photos = B.prepare_photos(self.data, self.ids, p)
            html = B.ing_thumb_img(self.core["by_id"]["omega-3"], photos)
            self.assertIn('src="../assets/images/ingredients/omega-3-s.webp?v=', html)
            self.assertIn('width="160" height="160"', html); self.assertIn('loading="lazy"', html); self.assertIn('class="h-full w-full object-cover"', html)
            self.assertIn('src="../assets/images/ingredients/_default-s.webp?v=', B.ing_thumb_img(self.core["by_id"]["zinc"], photos))
        plain = B.ing_thumb_img(self.core["by_id"]["omega-3"], None)
        self.assertIn("assets/images/home/softgel-amber.webp", plain)   # 사진 표가 없으면 분류별 알약 그림

    def test_render_page_puts_photo_data_on_hero(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); _photo_files(p, "_default"); _photo_files(p, "omega-3")
            core = dict(self.core, photos=B.prepare_photos(self.data, self.ids, p))
            html = B.render_page(self.core["by_id"]["omega-3"], core, self.cfg)
            m = re.search(r'<div id="ingredient-hero" class="page-hero"([^>]*)>', html)
            self.assertIsNotNone(m); attrs = m.group(1)
            self.assertIn(' data-photo="omega-3.webp?v=', attrs)
            self.assertIn(' data-photo-claim="혈행 · 중성지질"', attrs)
            self.assertNotIn("data-photo-scope", attrs)
            self.assertIn(' data-photo-scope="individual"', B.render_page(self.core["by_id"]["arginine"], core, self.cfg))   # 일부 개별인정형만 해당
            self.assertIn(' data-photo="_default.webp?v=', B.render_page(self.core["by_id"]["zinc"], core, self.cfg))
        plain = B.render_page(self.core["by_id"]["omega-3"], self.core, self.cfg)
        self.assertNotIn("data-photo", plain)   # 사진 표가 없는 빌드에선 속성 없음 — pages/ingredient.js 는 사진만 그린다

    def test_style_has_band_hero_and_thumb_classes(self):
        css = (B.ROOT / "assets" / "css" / "style.css").read_text(encoding="utf-8")
        for cls in (".ing-band {", ".ing-band::after", ".ing-band-badge", ".ing-band-title", ".ing-band-name", ".ing-card.ing-card-photo { padding: 0", ".ing-card-body",
                    ".ing-hero-photo {", ".ing-hero-photo::after", ".ing-hero-claim", ".thumb.thumb-photo"):
            self.assertIn(cls, css, cls)   # .ing-card.ing-card-photo: 뒤에 오는 .ing-card 의 padding 을 이기려면 클래스 둘짜리 선택자여야 한다
        self.assertNotIn(".photo-badge", css)   # 상세 상단의 알약 배지는 사진으로 대체돼 스타일도 지운다


class PhotoCardTests(unittest.TestCase):
    """가이드 핵심 성분 실사 카드 — 사진 표 검증·준비·렌더."""

    @classmethod
    def setUpClass(cls):
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        cls.ids = {i["id"] for i in ingredients["items"]}
        cls.data = B.read_json(B.DATA_DIR / "ingredient-photos.json")

    def test_validate_photos_accepts_data_and_rejects_bad(self):
        import copy
        B.validate_photos(self.data, self.ids)
        bad = copy.deepcopy(self.data); bad["items"][0]["id"] = "no-such"
        with self.assertRaises(ValueError):
            B.validate_photos(bad, self.ids)
        bad = copy.deepcopy(self.data); bad["items"].pop()          # 빠진 성분
        with self.assertRaises(ValueError):
            B.validate_photos(bad, self.ids)
        bad = copy.deepcopy(self.data); bad["items"][0]["claim"] = "관절 · 항염"
        with self.assertRaises(ValueError):
            B.validate_photos(bad, self.ids)
        bad = copy.deepcopy(self.data); bad["items"][0]["claim"] = "가나다라마바사아자차카타파하가"   # 15자
        with self.assertRaises(ValueError):
            B.validate_photos(bad, self.ids)
        bad = copy.deepcopy(self.data); bad["items"][0]["scope"] = "everyone"   # scope 는 individual 만
        with self.assertRaises(ValueError):
            B.validate_photos(bad, self.ids)
        self.assertTrue(any(it.get("scope") == "individual" for it in self.data["items"]))   # 일부 개별인정 원료만 해당하는 성분은 표시

    def test_validate_photos_treats_null_values_as_missing(self):
        """null 항목·null 값(id·subject·claim)은 AttributeError 가 아니라 분명한 ValueError 로 실패해야 한다."""
        import copy
        for mutate in (
            lambda d: d["items"].__setitem__(0, None),
            lambda d: d["items"][0].__setitem__("id", None),
            lambda d: d["items"][0].__setitem__("subject", None),
            lambda d: d["items"][0].__setitem__("claim", None),
        ):
            bad = copy.deepcopy(self.data); mutate(bad)
            with self.assertRaises(ValueError):
                B.validate_photos(bad, self.ids)

    def test_prepare_photos_falls_back_to_default(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            empty = B.prepare_photos(self.data, self.ids, p)
            self.assertTrue(empty["default_missing"])
            self.assertEqual(empty["files"]["omega-3"], "_default.webp")
            _photo_files(p, "_default", b"x"); _photo_files(p, "omega-3", b"y")
            got = B.prepare_photos(self.data, self.ids, p)
            self.assertFalse(got["default_missing"])
            self.assertEqual(got["files"]["omega-3"], "omega-3.webp")
            self.assertEqual(got["files"]["zinc"], "_default.webp")
            self.assertEqual(got["claims"]["omega-3"], "혈행 · 중성지질")

    def test_render_guide_uses_photo_or_default_and_numbering(self):
        import tempfile
        guides = B.read_json(B.DATA_DIR / "guides.json"); interactions = B.read_json(B.DATA_DIR / "interactions.json")
        ingredients = B.read_json(B.DATA_DIR / "ingredients.json")
        core = {"categories": ingredients["_meta"]["categories"], "by_id": {i["id"]: i for i in ingredients["items"]}, "guides": guides["items"], "pairs": interactions["pairs"], "types": interactions["_meta"]["types"]}
        gmodel = {"_meta": guides["_meta"], "items": guides["items"], "by_id": {g["id"]: g for g in guides["items"]}}
        gd = dict(next(g for g in guides["items"] if g["slug"] == "50s-plus"))
        gd["ingredients"] = [{"id": "omega-3", "why": "혈행에 도움."}, {"id": "no-such", "why": "x"}, {"id": "zinc", "why": "면역에 필요."}]
        cfg = {"name": "테스트", "url": "https://example.test"}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); _photo_files(p, "_default", b"d1"); _photo_files(p, "omega-3", b"o1")
            core["photos"] = B.prepare_photos(self.data, self.ids, p)
            html = B.render_guide(gd, gmodel, core, cfg)
            self.assertIn('class="pc-card"', html)
            self.assertIn('src="../assets/images/ingredients/omega-3.webp?v=', html)
            self.assertIn('src="../assets/images/ingredients/_default.webp?v=', html)
            self.assertIn('<span class="pc-num">01</span>', html); self.assertIn('<span class="pc-num">02</span>', html)
            self.assertNotIn('<span class="pc-num">03</span>', html)       # 사전에 없는 id 는 건너뛰고 번호가 이어진다
            self.assertIn("혈행 · 중성지질", html)
            self.assertNotIn("pc-scope", html)                                   # 고시형 성분엔 범위 배지 없음
            gd2 = dict(gd); gd2["ingredients"] = [{"id": "arginine", "why": "혈행."}]
            self.assertIn('<span class="pc-scope">개별인정 원료</span>', B.render_guide(gd2, gmodel, core, cfg))   # 일부 개별인정형만 해당
            v1 = html.split("omega-3.webp?v=")[1][:8]
            (p / "omega-3.webp").write_bytes(b"o2-changed")
            html2 = B.render_guide(gd, gmodel, core, cfg)
            self.assertNotEqual(v1, html2.split("omega-3.webp?v=")[1][:8])  # 사진을 바꾸면 ?v= 가 바뀐다
        core.pop("photos")
        plain = B.render_guide(gd, gmodel, core, cfg)
        self.assertNotIn("pc-card", plain)                                   # photos 가 없으면 기존 카드

    def test_cards_have_no_forbidden_words_across_all_guides(self):
        css = (B.ROOT / "assets" / "css" / "style.css").read_text(encoding="utf-8")
        for cls in (".pc-band", ".pc-card", ".pc-photo", ".pc-num", ".pc-claim"):
            self.assertIn(cls, css)
        for it in self.data["items"]:
            for w in B.PHOTO_FORBIDDEN:
                self.assertNotIn(w, it["claim"], f"{it['id']}: {w}")
