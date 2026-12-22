"""Run the workflow's final gate with controlled job results."""
import json
import os
from itertools import product
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
JOBS = WORKFLOW["jobs"]


class Validation(unittest.TestCase):
    def test_every_stage_is_required(self):
        stages = set(JOBS) - {"verify"}
        self.assertEqual(stages, {"lint", "tests", "release", "pg14", "pg15", "pg16", "security"})
        self.assertEqual(set(JOBS["verify"]["needs"]), stages)
        for stage in stages:
            self.assertEqual(JOBS[stage]["with"]["stage"], stage)
            self.assertEqual(JOBS[stage]["uses"], "./.github/workflows/stage.yml")
            self.assertNotIn("needs", JOBS[stage])

    def test_local_run_covers_every_stage(self):
        script = (ROOT / "scripts/ci").read_text()
        loop = next(line for line in script.splitlines() if line.strip().startswith("for stage in"))
        names = loop.split(" in ", 1)[1].removesuffix("; do").split()
        self.assertEqual(set(names), set(JOBS) - {"verify"})
        self.assertIn("security) python3 -I -B scripts/security_scan.py ;;", script)

    def test_gate_runs_after_failures_with_read_only_access(self):
        self.assertEqual(JOBS["verify"]["if"], "always() && github.event.repository.private == false")
        self.assertEqual(WORKFLOW["permissions"], {"contents": "read"})
        self.assertNotIn("permissions", JOBS["verify"])

    def test_security_skips_ansible_setup_and_tokens(self):
        text = (ROOT / ".github/workflows/stage.yml").read_text()
        steps = yaml.safe_load(text)["jobs"]["check"]["steps"]
        checkout, = [step for step in steps if step.get("uses", "").startswith("actions/checkout@")]
        self.assertIs(checkout["with"]["persist-credentials"], False)
        installs = [step for step in steps if step.get("name", "").startswith("Install")]
        self.assertEqual(len(installs), 2)
        for step in installs:
            self.assertEqual(step["if"], "inputs.stage != 'security'")
        run = next(step for step in steps if step.get("run") == 'bash scripts/ci "$STAGE"')
        self.assertNotIn("if", run)
        self.assertEqual(yaml.safe_load(text)["permissions"], {"contents": "read"})
        for forbidden in ("secrets.", "github.token", "GITHUB_TOKEN", "GH_TOKEN"):
            self.assertNotIn(forbidden, text)

    def test_upstream_check_survives_a_failed_release_fixture(self):
        job = yaml.safe_load((ROOT / ".github/workflows/stage.yml").read_text())["jobs"]["check"]
        step = next(s for s in job["steps"] if "scripts/check_releases.py" in s.get("run", ""))
        for expected in ("!cancelled()", "schedule", "workflow_dispatch", "inputs.stage == 'release'"):
            self.assertIn(expected, step["if"])

    def test_summary_and_failure_propagation(self):
        script = JOBS["verify"]["steps"][0]["run"]
        with tempfile.TemporaryDirectory() as tmp:
            for stage, outcome in product(("pg15", "security"), ("success", "failure", "skipped", "cancelled")):
                summary = Path(tmp) / f"{stage}-{outcome}"
                data = {name: {"result": "success"} for name in JOBS["verify"]["needs"]}
                data[stage]["result"] = outcome
                result = subprocess.run(["bash", "-e", "-c", script], capture_output=True,
                                        env=dict(os.environ, RESULTS=json.dumps(data), GITHUB_STEP_SUMMARY=str(summary)))
                self.assertEqual(result.returncode == 0, outcome == "success")
                for name, item in data.items():
                    self.assertIn(f'| {name} | {item["result"]} | `scripts/ci {name}` |', summary.read_text())
