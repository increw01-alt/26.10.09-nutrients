import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import validate_site as V


class ValidationTests(unittest.TestCase):
    def test_failed_test_stops_build_and_later_steps(self):
        commands = [["health"], ["tests"], ["build"], ["links"]]
        with patch.object(sys, "argv", ["validate_site.py"]), \
             patch.object(V, "validation_commands", return_value=commands), \
             patch.object(V.subprocess, "run", side_effect=[None, subprocess.CalledProcessError(1, "tests")]) as run, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(V.main(), 1)
            self.assertEqual([call.args[0] for call in run.call_args_list], commands[:2])

    def test_timeout_fails_closed(self):
        with patch.object(sys, "argv", ["validate_site.py"]), \
             patch.object(V, "validation_commands", return_value=[["tests"], ["build"]]), \
             patch.object(V.subprocess, "run", side_effect=subprocess.TimeoutExpired("tests", 180)) as run, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(V.main(), 1)
            self.assertEqual(run.call_count, 1)

    def test_workflows_parse_and_publish_only_after_validation(self):
        for filename in ("update-data.yml", "build-assets.yml", "validate-site.yml", "deploy-pages.yml"):
            with self.subTest(workflow=filename):
                # BaseLoader는 YAML 1.1의 on→True 변환을 피한다.
                doc = yaml.load((V.ROOT / ".github/workflows" / filename).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
                self.assertIn("on", doc)
                self.assertEqual(doc["concurrency"]["cancel-in-progress"], "true")
                for job in doc["jobs"].values():
                    self.assertIn("timeout-minutes", job)
                    steps = job["steps"]
                    validate = next(i for i, s in enumerate(steps) if "scripts/validate_site.py" in s.get("run", "") and not s.get("if"))
                    for i, step in enumerate(steps):
                        if "upload-pages-artifact" in step.get("uses", ""):
                            self.assertGreater(i, validate)
                        if "git push" in step.get("run", ""):
                            self.assertGreater(i, validate)
                            self.assertNotIn("always()", step.get("if", ""))
                            self.assertNotIn("continue-on-error", steps[validate])
                            self.assertIn("FETCH_HEAD", step["run"])


if __name__ == "__main__":
    unittest.main()
