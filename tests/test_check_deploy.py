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
        return cd.check([ITEM], get=get, sleep=sleep, clock=lambda: now[0], **{"wait": 60, **kw})


class CheckDeployTests(unittest.TestCase):
    def test_digest_matches_build(self):
        p = ROOT / "assets/css/style.css"
        self.assertEqual(cd.digest(p.read_bytes()), build_site.asset_digest(p))

    def test_refs_only_content_hashes(self):
        html = '<a href="../assets/js/a.js?v=0a1b2c3d"><img src="assets/x.svg?v=2">'
        self.assertEqual(cd.refs(html), {("assets/js/a.js", "0a1b2c3d")})

    def test_all_fresh(self):
        self.assertEqual(run(lambda u: NEW), {"not_deployed": [], "stale": [], "errors": []})

    def test_stale_cache_detected(self):
        r = run(lambda u: NEW if "?probe=" in u else OLD)
        self.assertEqual(r["stale"], [ITEM])

    def test_versioned_url_not_opened_before_new_file_is_served(self):
        seen = []
        def get(u):
            seen.append(u)
            return NEW if len(seen) > 2 else OLD
        self.assertEqual(run(get)["stale"], [])
        self.assertEqual(["?v=" in u for u in seen], [False, False, False, True])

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
            self.assertEqual(cd.report(r, [], 1), 2)
            self.assertEqual(cd.report({"stale": [ITEM], "not_deployed": [], "errors": []}, [], 1), 1)
            self.assertEqual(cd.report({"stale": [], "not_deployed": [], "errors": []}, [], 1), 0)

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
