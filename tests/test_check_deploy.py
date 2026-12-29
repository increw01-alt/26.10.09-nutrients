import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402
import check_deploy as cd  # noqa: E402

NEW, OLD = b"new", b"old"
ITEM = ("assets/css/style.css", cd.digest(NEW))


def run(get, **kw):
    now = [0]
    def sleep(s):
        now[0] += s
    with contextlib.redirect_stdout(io.StringIO()):
        return cd.check([ITEM], get=get, sleep=sleep, clock=lambda: now[0], **{"wait": 60, "pages_fn": lambda: ([], []), **kw})


class CheckDeployTests(unittest.TestCase):
    def test_digest_matches_build(self):
        p = ROOT / "assets/css/style.css"
        self.assertEqual(cd.digest(p.read_bytes()), build_site.asset_digest(p))

    def test_refs_only_content_hashes(self):
        html = '<a href="../assets/js/a.js?v=0a1b2c3d"><img src="assets/x.svg?v=2">'
        self.assertEqual(cd.refs(html), {("assets/js/a.js", "0a1b2c3d")})

    def test_all_fresh(self):
        self.assertEqual(run(lambda u: NEW), {"old_pages": [], "not_deployed": [], "stale": [], "errors": []})

    def test_stale_cache_detected(self):
        r = run(lambda u: NEW if "?probe=" in u else OLD)
        self.assertEqual(r["stale"], [ITEM])

    def test_versioned_url_not_opened_before_new_file_is_served(self):
        seen = []
        def get(u):
            seen.append(u)
            return NEW if len(seen) > 2 else OLD
        self.assertEqual(run(get)["stale"], [])
        self.assertEqual(["?v=" in u for u in seen], [False, False, False, False, True])   # 옛것 둘 → 새것 두 번 확인 → 실제 주소

    def test_waits_while_old_and_new_are_mixed(self):
        """새것이 한 번 보여도 다시 옛것이 섞여 나오면 처음부터 다시 센다."""
        bodies, seen = [NEW, OLD, NEW, NEW, NEW], []
        def get(u):
            seen.append(u)
            return bodies[len(seen) - 1]
        self.assertEqual(run(get)["stale"], [])
        self.assertEqual(["?v=" in u for u in seen], [False] * 4 + [True])

    def test_waits_for_old_page_before_opening_versioned_url(self):
        """2026-12-29 첫 실행: 배포 성공 표시 2초 뒤 /today 만 옛 화면이라 잘못 실패했다."""
        rounds, seen = [(["/today"], []), ([], []), ([], [])], []
        r = run(lambda u: seen.append(u) or NEW, pages_fn=lambda: rounds.pop(0))
        self.assertEqual((r["old_pages"], rounds), ([], []))
        self.assertEqual(["?v=" in u for u in seen], [False, False, False, True])

    def test_page_that_stays_old_is_reported(self):
        self.assertEqual(run(lambda u: NEW, pages_fn=lambda: (["/today"], []))["old_pages"], ["/today"])

    def test_never_deployed_does_not_touch_versioned_url(self):
        seen = []
        r = run(lambda u: seen.append(u) or OLD)
        self.assertEqual(r["not_deployed"], [ITEM])
        self.assertFalse([u for u in seen if "?v=" in u])

    def test_network_error_is_not_reported_as_pass_or_stale(self):
        def get(u):
            raise OSError("x")
        r = run(get)
        self.assertEqual((r["stale"], r["not_deployed"], len(r["errors"])), ([], [], 1))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cd.report(r, 1), 2)
            ok = {"old_pages": [], "stale": [], "not_deployed": [], "errors": []}
            self.assertEqual(cd.report(ok, 1), 0)
            self.assertEqual(cd.report({**ok, "stale": [ITEM]}, 1), 1)
            self.assertEqual(cd.report({**ok, "old_pages": ["/today"]}, 1), 1)

    def test_old_page_detected(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.html").write_text('src="assets/js/a.js?v=0a1b2c3d"', encoding="utf-8")
            pages = [("/a", "a.html")]
            same = cd.check_pages(lambda u: b'src="/assets/js/a.js?v=0a1b2c3d"', root=Path(d), pages=pages)
            diff = cd.check_pages(lambda u: b'src="assets/js/a.js?v=ffffffff"', root=Path(d), pages=pages)
        self.assertEqual((same, diff), (([], []), (["/a"], [])))

    def test_sample_pages_exist(self):
        for _, f in cd.PAGES:
            self.assertTrue(cd.refs((ROOT / f).read_text(encoding="utf-8")), f)


if __name__ == "__main__":
    unittest.main()
