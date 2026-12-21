"""수집 데이터 점검 — 고장 난 묶음만 되돌리고 나머지 갱신은 살린다."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_data_health as H  # noqa: E402


def data(name, n, ing=("a", "b")):
    row = ["id", "이름", list(ing)] if name == "drugs" else {"id": "x", "ingredients": list(ing)}
    return {"_meta": {"total": n, "updatedAt": "2026-12-21"}, H.GROUPS[name]["key"]: [row] * n}


class ProblemTests(unittest.TestCase):
    def why(self, name, cur, old=None, **kw):
        return H.problem(H.GROUPS[name], cur, old, **kw)

    def test_broken_or_empty_files(self):
        self.assertIn("읽을 수 없음", self.why("products", None))
        self.assertIn("비어", self.why("products", data("products", 0)))
        cut = data("products", 10)
        cut["items"] = cut["items"][:-1]
        self.assertIn("다름", self.why("products", cut))
        no_time = data("products", 10)
        no_time["_meta"]["updatedAt"] = ""
        self.assertIn("시각", self.why("products", no_time))

    def test_drop_limit(self):
        for name in ("products", "materials", "drugs"):
            old = data(name, 100)
            self.assertIsNone(self.why(name, data(name, 80), old), name)
            self.assertIn("건수 100 → 79", self.why(name, data(name, 79), old), name)
            self.assertIsNone(self.why(name, data(name, 79), old, allow_drop=True), name)

    def test_lost_ingredient_links_with_same_count(self):
        for name in ("products", "materials", "drugs"):
            self.assertIn("성분 연결", self.why(name, data(name, 100, ()), data(name, 100)), name)

    def test_recalls_may_be_empty_only_if_they_were(self):
        empty = {"_meta": {"updatedAt": ""}, "items": []}
        full = {"_meta": {"updatedAt": "x"}, "items": [{}] * 5}
        self.assertIsNone(self.why("recalls", empty, empty))
        self.assertIsNone(self.why("recalls", full, empty))
        self.assertIn("비어", self.why("recalls", empty, full))

    def test_allow_drop_still_blocks_empty(self):
        self.assertIn("비어", self.why("products", data("products", 0), data("products", 9), allow_drop=True))


class RestoreTests(unittest.TestCase):
    """임시 git 저장소에서 실제 고장을 만들어 본다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in H.GROUPS:
            self.write(name, data(name, 100))
        (self.root / "data/products/top").mkdir()
        (self.root / "data/products/top/iron.json").write_text("old", encoding="utf-8")
        for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "base"]):
            subprocess.run(["git", *cmd], cwd=self.root, check=True, capture_output=True)

    def write(self, name, value):
        p = self.root / H.GROUPS[name]["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def total(self, name):
        return json.loads((self.root / H.GROUPS[name]["file"]).read_text(encoding="utf-8"))["_meta"]["total"]

    def run_main(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            return H.main(["--baseline-ref", "HEAD", *args], root=self.root)

    def test_only_broken_group_is_restored(self):
        self.write("products", data("products", 10))
        (self.root / "data/products/top/iron.json").write_text("new", encoding="utf-8")
        self.write("news", "{잘린 파일")
        self.write("drugs", data("drugs", 103))
        self.assertEqual(self.run_main(), 1)   # 점검만 할 때는 파일을 건드리지 않는다
        self.assertEqual(self.total("products"), 10)
        self.assertEqual(self.run_main("--restore", "--out", "review/restored.md"), 0)
        self.assertEqual((self.total("products"), self.total("news"), self.total("drugs")), (100, 100, 103))
        self.assertEqual((self.root / "data/products/top/iron.json").read_text(encoding="utf-8"), "old")
        report = (self.root / "review/restored.md").read_text(encoding="utf-8")
        self.assertIn("신고 제품", report)
        self.assertNotIn("의약품", report)

    def test_normal_update_leaves_no_report(self):
        self.write("products", data("products", 101))
        self.assertEqual(self.run_main("--restore", "--out", "review/restored.md"), 0)
        self.assertFalse((self.root / "review/restored.md").exists())

    def test_unreadable_baseline_is_an_error(self):
        with self.assertRaises(subprocess.CalledProcessError):
            H.check(self.root, "no-such-ref")


class WorkflowTests(unittest.TestCase):
    def test_checks_run_before_commit(self):
        wf = (ROOT / ".github/workflows/update-data.yml").read_text(encoding="utf-8")
        order = [wf.index(x) for x in ("python scripts/fetch_drugs.py", "check_data_health.py --baseline-ref HEAD --restore",
                                       "python scripts/build_site.py", "python scripts/check_site.py", "git push", "name: Report restored data")]
        self.assertEqual(order, sorted(order))

    def test_current_data_is_healthy(self):
        self.assertEqual(H.check(ROOT), {})


if __name__ == "__main__":
    unittest.main()
