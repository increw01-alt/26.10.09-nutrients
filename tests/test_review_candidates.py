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

    def test_drug_diff_flags_text_and_permit_changes(self):
        old = [{"id": "1", "name": "가정", "company": "A", "interaction": "와파린과 함께 주의", "caution": "c", "warn": "", "ingredients": ["vitamin-k"]},
               {"id": "2", "name": "나정", "company": "B", "interaction": "", "caution": "c", "warn": ""},
               {"id": "3", "name": "다정", "company": "C", "interaction": "", "caution": "", "warn": ""}]
        new = [{"id": "1", "name": "가정", "company": "A", "interaction": "와파린, 철분제와 함께 주의", "caution": "c", "warn": "", "ingredients": ["vitamin-k"]},
               {"id": "2", "name": "나정", "company": "B", "interaction": "", "caution": " c ", "warn": "", "cancel": "유효기간만료"},
               {"id": "4", "name": "라정", "company": "D", "interaction": "", "caution": "", "warn": ""}]
        d = R.diff_drugs(old, new)
        self.assertEqual([(c["drug"]["id"], [f[0] for f in c["fields"]]) for c in d["changed"]], [("1", ["interaction"])])   # 공백 차이는 무시
        self.assertEqual([x["id"] for x in d["cancelled"]], ["2"])
        self.assertEqual((d["added"], d["removed"]), (["4"], ["3"]))
        md = R.render_drugs(d)
        self.assertIn("문구 변경 1건 · 허가 상태 변경 1건 · 새 품목 1건 · 빠진 품목 1건", md)
        self.assertIn("상호작용 현재: 와파린, 철분제와 함께 주의", md)
        self.assertIn("연결 성분 vitamin-k", md)
        self.assertIn("유효기간만료", md)
        self.assertIn("'변경 없음'이 아닙니다", R.render_drugs(None, "git 실패"))
        self.assertIn("문구·허가 상태 변경 없음", R.render_drugs(R.diff_drugs(old, old)))

    def test_snip_pair_shows_where_long_texts_start_to_differ(self):
        head = "가" * 400
        b, a = R.snip_pair(head + " 철분제와 함께 주의", head + " 칼슘제와 함께 주의")
        self.assertNotEqual(b, a)
        self.assertIn("철분제", b)
        self.assertIn("칼슘제", a)
        self.assertTrue(b.startswith("…"))
        self.assertEqual(R.snip_pair("", "새 문구"), ("(빈 값)", "새 문구"))
        self.assertEqual(R.snip_pair("같은 앞 뒤가 더 있음", "같은 앞")[1], "같은 앞")

    def test_recall_diff_lists_only_new_and_puts_matched_first(self):
        old = [{"seq": "10", "name": "기존"}]
        new = [{"seq": "10", "name": "기존"}, {"seq": "11", "name": "새 회수", "company": "가", "reason": "기준 부적합", "postedAt": "2026-12-08"},
               {"seq": "", "reportNo": "2020001", "name": "맞는 제품", "made": "", "expiry": "2027-01-01", "company": "나", "reason": "표시 위반", "postedAt": "2026-12-07", "productId": "2020001"}]
        got = R.diff_recalls(old, new)
        self.assertEqual([r["name"] for r in got], ["새 회수", "맞는 제품"])
        md = R.render_recalls(got)
        self.assertIn("2건 (우리 제품 목록과 신고번호가 맞는 것 1건)", md)
        self.assertLess(md.index("맞는 제품"), md.index("새 회수 (가)"))
        self.assertIn("새로 올라온 회수 건 없음", R.render_recalls([]))
        self.assertIn("'새 회수 없음'이 아닙니다", R.render_recalls(None, "미수집"))

    def test_changed_files_and_drug_diff_run_against_git(self):
        self.assertIsInstance(R.changed_files("HEAD", "data/drugs/detail"), list)
        d = R.drugs_diff_from_git("HEAD")
        self.assertEqual(set(d), {"changed", "cancelled", "added", "removed"})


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

    def test_stale_flags_sources_not_refreshed_for_days(self):
        now = "2026-12-28T07:33:00+09:00"
        cur = {k: {"updatedAt": "2026-12-28T07:30:00+09:00", "total": 1} for k, _l, _f in H.SOURCES}
        self.assertEqual(H.stale(cur, now), [])
        cur["news"]["updatedAt"] = "2026-12-26T07:30:00+09:00"      # 이틀은 넘긴다
        cur["drugs"]["updatedAt"] = "2026-12-21T07:30:00+09:00"
        cur["recalls"]["updatedAt"] = ""
        del cur["blocked"]
        self.assertEqual({r["key"]: r["days"] for r in H.stale(cur, now)}, {"drugs": 7, "recalls": None, "blocked": None})
        md = H.render_stale(H.stale(cur, now))
        self.assertIn("의약품: 7일째 갱신되지 않음 (마지막 2026-12-21)", md)
        self.assertIn("회수·판매중지: 수집된 적이 없음", md)

    def test_checked_time_counts_as_fresh_when_content_is_unchanged(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "recalls.json").write_text(json.dumps({"_meta": {"updatedAt": "2026-12-01T00:00:00+09:00", "checkedAt": "2026-12-28T00:00:00+09:00"}, "items": []}), encoding="utf-8")
            self.assertEqual(H.snapshot(Path(d))["recalls"]["updatedAt"], "2026-12-28T00:00:00+09:00")

    def test_workflow_fails_after_commit_when_stale(self):
        yml = (Path(__file__).resolve().parents[1] / ".github/workflows/update-data.yml").read_text(encoding="utf-8")
        self.assertIn("--stale-out review/stale.md", yml)
        self.assertLess(yml.index("name: Commit & push changes"), yml.index("name: Report stale sources"))

    def test_report_warns_without_claiming_deletion(self):
        cur = {"products": {"source": "mfds", "updatedAt": "2026-12-08", "total": 650}}
        md = H.render(cur, {"products": {"total": 1000}}, [{"key": "products", "before": 1000, "after": 650}])
        self.assertIn("| 신고 제품 | 650 | 1000 |", md)
        self.assertIn("신고 제품: 1,000 → 650", md)
        self.assertIn("실제 삭제로 단정하지 말고", md)


if __name__ == "__main__":
    unittest.main()
