import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_data_health import inspect_dataset


def dataset(count):
    return {"_meta": {"total": count, "updatedAt": "2026-11-12T09:00:00+09:00"}, "items": list(range(count))}


class DataHealthTests(unittest.TestCase):
    def test_empty_collection_is_rejected_even_with_valid_meta(self):
        with self.assertRaisesRegex(ValueError, "비어"):
            inspect_dataset("products", dataset(0))

    def test_partial_write_or_wrong_total_is_rejected(self):
        broken = dataset(10)
        broken["items"].pop()
        with self.assertRaisesRegex(ValueError, "실제 건수"):
            inspect_dataset("products", broken)

    def test_missing_timestamp_is_rejected(self):
        broken = dataset(10)
        del broken["_meta"]["updatedAt"]
        with self.assertRaisesRegex(ValueError, "수집 시각"):
            inspect_dataset("products", broken)

    def test_truncated_api_response_stops_publish(self):
        with self.assertRaisesRegex(ValueError, "20%"):
            inspect_dataset("products", dataset(79), dataset(100))

    def test_unchanged_fallback_and_normal_change_are_allowed(self):
        old = dataset(100)
        self.assertEqual(inspect_dataset("products", copy.deepcopy(old), old), 100)
        self.assertEqual(inspect_dataset("products", dataset(99), old), 99)

    def test_drug_compact_index_uses_p_not_items(self):
        compact = {"_meta": {"total": 1, "updatedAt": "2026-11-12"}, "p": [["id", "name"]]}
        self.assertEqual(inspect_dataset("drugs", compact), 1)


if __name__ == "__main__":
    unittest.main()
