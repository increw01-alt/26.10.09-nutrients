"""수집기 안정성 회귀 테스트 (2026-12-08) — 원료 id 고정·제품 정렬 키·https·의약품 부분 수집 감지·궁합 문구. API 호출 없음."""
import json
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")
import fetch_drugs as D  # noqa: E402
import fetch_materials as M  # noqa: E402
import fetch_products as P  # noqa: E402


class MaterialIdTests(unittest.TestCase):
    def test_suffix_is_same_across_processes(self):
        # 내장 hash() 는 PYTHONHASHSEED 에 따라 달라진다 — 서로 다른 시드의 새 프로세스에서도 같은 값이어야 한다
        code = "import sys; sys.path.insert(0, r'%s'); import types\ntry:\n    import requests\nexcept ImportError:\n    sys.modules['requests'] = types.ModuleType('requests')\nimport fetch_materials as M; print(M.stable_suffix('눈 건강에 도움을 줄 수 있음'))" % str(ROOT / "scripts")
        outs = set()
        for seed in ("1", "2", "777"):
            env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONUTF8="1")
            outs.add(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True).stdout.strip())
        self.assertEqual(len(outs), 1)
        self.assertEqual(outs.pop(), M.stable_suffix("눈 건강에 도움을 줄 수 있음"))

    def test_suffix_differs_by_text_and_handles_empty(self):
        self.assertNotEqual(M.stable_suffix("가"), M.stable_suffix("나"))
        self.assertTrue(M.stable_suffix("").isdigit())


class ProductSortTests(unittest.TestCase):
    def test_empty_registered_date_sorts_without_type_error(self):
        items = [
            {"name": "비타민C 1000", "ingredients": ["vitamin-c"], "registeredAt": ""},
            {"name": "비타민C 500", "ingredients": ["vitamin-c"], "registeredAt": "2026-01-02"},
            {"name": "비타민C 플러스", "ingredients": ["vitamin-c"], "registeredAt": "2025-05-05"},
        ]
        out = sorted(items, key=lambda p: P.focus_sort_key(p, "vitamin-c", ["비타민c"]))
        self.assertEqual([p["registeredAt"] for p in out], ["2026-01-02", "2025-05-05", ""])   # 최신순, 신고일 없는 제품은 맨 뒤

    def test_api_uses_https(self):
        self.assertTrue(P.API_BASE.startswith("https://"))   # 인증키가 주소 경로에 들어간다


class DrugPartialCollectionTests(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.pop("DRUG_ALLOW_SHRINK", None)

    def tearDown(self):
        os.environ.pop("DRUG_ALLOW_SHRINK", None)
        if self._saved is not None:
            os.environ["DRUG_ALLOW_SHRINK"] = self._saved

    def test_detects_cut_off_collection(self):
        self.assertTrue(D.partial_collection(1900, 4700))
        self.assertFalse(D.partial_collection(4650, 4700))

    def test_skips_first_run_row_limit_and_override(self):
        self.assertFalse(D.partial_collection(100, 0))             # 첫 수집
        self.assertFalse(D.partial_collection(100, 4700, 100))     # 행 수 제한 실행
        os.environ["DRUG_ALLOW_SHRINK"] = "1"
        self.assertFalse(D.partial_collection(100, 4700))


class PairWordingTests(unittest.TestCase):
    """개별 자료로 확인하지 않은 조합에 '방해한다는 보고가 없습니다'라고 단정하지 않는다."""
    OLD = "방해한다는 보고가 없습니다"

    def test_rule_inference_wording(self):
        self.assertNotIn(self.OLD, (ROOT / "assets/js/data.js").read_text(encoding="utf-8"))

    def test_batch_pairs_wording(self):
        pairs = json.loads((ROOT / "data/interactions.json").read_text(encoding="utf-8"))["pairs"]
        self.assertFalse([p["pair"] for p in pairs if self.OLD in p.get("detail", "")])


if __name__ == "__main__":
    unittest.main()
