"""변경 후보 큐(scripts/review_candidates.py)·수집 이력(scripts/collect_history.py) 테스트."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_history as H  # noqa: E402
import review_candidates as R  # noqa: E402

OLD = [{"id": "a", "name": "원료A", "type": "고시형", "function": "기능 1", "intake": "100 mg", "caution": "", "ingredients": ["zinc"]},
       {"id": "b", "name": "원료B", "type": "개별인정형", "function": "기능 2", "intake": "", "caution": "", "ingredients": []},
       {"id": "c", "name": "원료C", "type": "개별인정형", "function": "기능 3", "intake": "", "caution": "", "ingredients": []}]
NEW = [{"id": "a", "name": "원료A", "type": "고시형", "function": "기능  1", "intake": "200 mg", "caution": "", "ingredients": ["zinc"]},   # 공백 차이는 무시, 섭취량만 변경
       {"id": "b", "name": "원료B", "type": "개별인정형", "function": "기능 2", "intake": "", "caution": "", "ingredients": []},
       {"id": "d", "name": "원료D", "type": "개별인정형", "recognitionNo": "2026-99", "function": "새 기능", "intake": "1 g", "caution": "", "ingredients": []}]
BY_ID = {"zinc": {"id": "zinc", "name": "아연", "mfdsFunction": "정상적인 면역기능에 필요", "dosage": {"daily": "8~10mg"}}}


class ReviewCandidateTests(unittest.TestCase):
    def test_diff_splits_added_removed_changed(self):
        d = R.diff_materials(OLD, NEW)
        self.assertEqual([m["id"] for m in d["added"]], ["d"])
        self.assertEqual([m["id"] for m in d["removed"]], ["c"])
        self.assertEqual([(c["material"]["id"], [f[0] for f in c["fields"]]) for c in d["changed"]], [("a", ["intake"])])
        self.assertEqual(R.diff_materials(OLD, OLD), {"added": [], "removed": [], "changed": []})

    def test_report_puts_dictionary_text_beside_change(self):
        md = R.render(R.diff_materials(OLD, NEW), BY_ID, "HEAD")
        self.assertIn("새 원료 1건 · 문구 변경 1건 · 목록에서 빠짐 1건", md)
        self.assertIn("1일 섭취량 이전: 100 mg", md)
        self.assertIn("1일 섭취량 현재: 200 mg", md)
        self.assertIn("성분 사전 `zinc` 아연 — 현재 기능성: 정상적인 면역기능에 필요 / 현재 하루 섭취량: 8~10mg", md)
        self.assertIn("인정번호 2026-99", md)
        self.assertIn("인정 취소로 단정하지 않습니다", md)
        self.assertIn("자동으로 바뀌지 않으며", md)
        self.assertIn("변경 없음", R.render(R.diff_materials(OLD, OLD), BY_ID, "HEAD"))

    def test_unreadable_baseline_is_not_reported_as_no_change(self):
        md = R.render(None, BY_ID, "HEAD", "git show 실패")
        self.assertIn("비교하지 않았습니다: git show 실패", md)
        self.assertIn("'변경 없음'이 아닙니다", md)
        self.assertNotIn("새 원료", md)

    def test_baseline_reads_from_git(self):
        items = R.baseline_items("HEAD")
        self.assertTrue(items and all("id" in m for m in items))


class CollectHistoryTests(unittest.TestCase):
    def test_snapshot_reads_meta_of_existing_sources(self):
        snap = H.snapshot()
        self.assertIn("products", snap)
        self.assertGreater(snap["products"]["total"], 0)
        self.assertEqual(set(snap["products"]), {"source", "updatedAt", "total"})

    def test_drops_flag_only_large_decreases_with_a_baseline(self):
        prev = {"products": {"total": 1000}, "news": {"total": 60}, "recalls": {"total": 0}}
        cur = {"products": {"total": 650}, "news": {"total": 50}, "recalls": {"total": 0}, "drugs": {"total": 5}}
        self.assertEqual(H.drops(prev, cur, 0.3), [{"key": "products", "before": 1000, "after": 650}])
        self.assertEqual(H.drops(None, cur, 0.3), [])

    def test_append_keeps_recent_runs_and_skips_identical(self):
        h = {}
        for n in range(5):
            h = H.append(h, f"t{n}", {"products": {"total": n}}, keep=3)
        self.assertEqual([r["at"] for r in h["runs"]], ["t2", "t3", "t4"])
        same = H.append(h, "t5", {"products": {"total": 4}}, keep=3)
        self.assertEqual([r["at"] for r in same["runs"]], ["t2", "t3", "t4"])

    def test_report_warns_without_claiming_deletion(self):
        cur = {"products": {"source": "mfds", "updatedAt": "2026-12-08", "total": 650}}
        md = H.render(cur, {"products": {"total": 1000}}, [{"key": "products", "before": 1000, "after": 650}])
        self.assertIn("| 신고 제품 | 650 | 1000 |", md)
        self.assertIn("신고 제품: 1,000 → 650", md)
        self.assertIn("실제 삭제로 단정하지 말고", md)


if __name__ == "__main__":
    unittest.main()
