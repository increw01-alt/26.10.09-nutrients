"""시행일이 정해진 기준 변경(data/scheduled-changes.json)의 규칙과 적용 스크립트"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import apply_scheduled as A  # noqa: E402


class ScheduledChangesTests(unittest.TestCase):
    def setUp(self):
        self.rules = json.loads((ROOT / "data/scheduled-changes.json").read_text(encoding="utf-8"))["items"]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.files = sorted({c["file"] for r in self.rules for c in r["changes"]})
        for f in self.files + ["data/scheduled-changes.json"]:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / f, self.root / f)

    def read(self):
        return {f: (self.root / f).read_bytes() for f in self.files}

    def test_every_rule_still_matches_the_data(self):
        """데이터 문구를 고치면서 규칙을 그대로 두면 시행일에 조용히 빠지므로 여기서 잡는다"""
        for r in self.rules:
            self.assertRegex(r["effective"], r"^\d{4}-\d\d-\d\d$")
            for c in r["changes"]:
                self.assertNotEqual(A.state((ROOT / c["file"]).read_text(encoding="utf-8"), c), "missing", c["before"][:60])

    def test_html_links_survive_the_build(self):
        """빌드(clean_internal_links)가 .html 을 떼므로, 링크를 .html 로 적으면 이튿날부터 '문구를 찾지 못함'으로 매일 실패한다"""
        for r in self.rules:
            for c in r["changes"]:
                if c["file"].endswith(".html"):
                    self.assertNotRegex(c["after"], r'href="[^":]*\.html', c["file"])

    def test_nothing_changes_before_effective_date(self):
        before = self.read()
        self.assertEqual(A.run(self.root, "2026-12-31")["applied"], 0)
        self.assertEqual(self.read(), before)

    def test_applies_on_effective_date_once(self):
        res = A.run(self.root, "2027-01-01")
        self.assertEqual(res["missing"], [])
        after = self.read()
        for f in self.files:
            text = after[f].decode("utf-8")
            self.assertNotRegex(text, r"\(2027년 1월부터", f)   # 가이드 표(scripts/guide_facts.py)의 예고 문구도 함께 바뀌어야 함
            if f.endswith(".json"):
                json.loads(text)
                self.assertNotRegex(text, r"2027년 1월 1일부터|2027년 1월 1일 시행", f)   # 규칙에서 빠진 예고 문구가 없어야 함
                self.assertGreaterEqual(re.search(r'"updatedAt": "(\d{4}-\d\d-\d\d)', text)[1], "2027-01-01")
        self.assertEqual(A.run(self.root, "2027-01-02"), {"applied": 0, "missing": []})
        self.assertEqual(self.read(), after)

    def test_values_match_the_notice(self):
        A.run(self.root, "2027-01-01")
        by = {i["id"]: i for i in json.loads((self.root / "data/ingredients.json").read_text(encoding="utf-8"))["items"]}
        for iid, val in (("soy-isoflavone", "37~45mg"), ("astaxanthin", "6~12mg"), ("chondroitin", "2,000mg")):
            self.assertIn(val, by[iid]["dosage"]["daily"][:40], iid)   # 가이드 카드는 앞 40자만 보여 준다

    def test_strict_reports_missing_but_applies_the_rest(self):
        import contextlib
        import io
        from unittest import mock
        # 실제 데이터는 시행일이 지나면 이미 바뀌어 있으므로 따로 만든 규칙·문구로 확인한다
        f = self.root / "data/ingredients.json"
        f.write_text('{"items": [{"x": "고친 문구"}, {"y": "옛값"}]}', encoding="utf-8")
        changes = [{"file": "data/ingredients.json", "before": b, "after": a} for b, a in (("없는 문구", "새 문구"), ("옛값", "새값"))]
        (self.root / "data/scheduled-changes.json").write_text(
            json.dumps({"items": [{"effective": "2027-01-01", "changes": changes}]}, ensure_ascii=False), encoding="utf-8")
        with mock.patch("sys.argv", ["x", "--date", "2027-01-01", "--root", str(self.root), "--strict"]), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(A.main(), 1)
        self.assertIn("예정된 문구를 찾지 못함", out.getvalue())
        self.assertIn("새값", f.read_text(encoding="utf-8"))

    def test_workflow_notifies_when_change_fails(self):
        wf = (ROOT / ".github/workflows/update-data.yml").read_text(encoding="utf-8")
        self.assertIn("apply_scheduled.py --strict", wf)
        self.assertGreater(wf.index("steps.scheduled.outcome == 'failure'"), wf.index("git push"))   # 수집 결과를 올린 뒤에 알린다

    def test_item_scope_and_missing(self):
        text = '{\n  "items": [\n    {\n      "id": "a",\n      "x": "옛값"\n    },\n    {\n      "id": "b",\n      "x": "옛값"\n    }\n  ]\n}'
        c = {"item": "b", "before": "옛값", "after": "새값"}
        out = A.apply_text(text, c)
        self.assertEqual([i["x"] for i in json.loads(out)["items"]], ["옛값", "새값"])
        self.assertEqual(A.state(out, c), "done")
        self.assertEqual(A.state(text, {**c, "before": "없는 말"}), "missing")


if __name__ == "__main__":
    unittest.main()
