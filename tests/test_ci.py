"""Run the workflow's final gate with controlled job results."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())["jobs"]


class Validation(unittest.TestCase):
    def test_every_stage_is_required(self):
        stages = set(JOBS) - {"verify"}
        self.assertEqual(stages, {"lint", "tests", "release", "pg14", "pg15", "pg16"})
        self.assertEqual(set(JOBS["verify"]["needs"]), stages)
        for stage in stages:
            self.assertEqual(JOBS[stage]["with"]["stage"], stage)
            self.assertNotIn("needs", JOBS[stage])

    def test_upstream_check_survives_a_failed_release_fixture(self):
        job = yaml.safe_load((ROOT / ".github/workflows/stage.yml").read_text())["jobs"]["check"]
        step = next(s for s in job["steps"] if "scripts/check_releases.py" in s.get("run", ""))
        for expected in ("!cancelled()", "schedule", "workflow_dispatch", "inputs.stage == 'release'"):
            self.assertIn(expected, step["if"])

    def test_summary_and_failure_propagation(self):
        script = JOBS["verify"]["steps"][0]["run"]
        with tempfile.TemporaryDirectory() as tmp:
            for outcome in ("success", "failure", "skipped", "cancelled"):
                summary = Path(tmp) / outcome
                data = {name: {"result": "success"} for name in JOBS["verify"]["needs"]}
                data["pg15"]["result"] = outcome
                result = subprocess.run(["bash", "-e", "-c", script], capture_output=True,
                                        env=dict(os.environ, RESULTS=json.dumps(data), GITHUB_STEP_SUMMARY=str(summary)))
                self.assertEqual(result.returncode == 0, outcome == "success")
                for name, item in data.items():
                    self.assertIn(f'| {name} | {item["result"]} | `scripts/ci {name}` |', summary.read_text())
