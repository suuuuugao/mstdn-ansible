"""Run scripts/security_scan.py offline with fake scanners and fake findings."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import security_scan

# Every fake prints what it saw, so any leak shows up as FAKE_ in the output.
FAKE_GITLEAKS = """
import json, os, pathlib, sys
args = sys.argv[1:]
opts = dict(a.split("=", 1) for a in args if a.startswith("--") and "=" in a)
tree = pathlib.Path(args[-1])
if any((tree / name).exists() for name in (".gitleaks.toml", ".gitleaksignore")):
    sys.exit(1)
hits = [line for f in sorted(tree.rglob("*")) if not f.is_symlink() and f.is_file()
        and "gitleaks.toml" not in str(f.relative_to(tree))
        for line in f.read_text().splitlines() if "FAKE_SECRET" in line]
print("FAKE_STDOUT", hits)
print("FAKE_STDERR", hits, file=sys.stderr)
if "GITHUB_STEP_SUMMARY" in os.environ or "GITHUB_TOKEN" in os.environ or args[0] != "dir" or opts["--redact"] != "100" or "FAKE_CRASH" in os.environ:
    sys.exit(1)
pathlib.Path(opts["--report-path"]).write_text(json.dumps([{"Secret": hit} for hit in hits]))
sys.exit(int(opts["--exit-code"]) if hits else 0)
"""

FAKE_PIP = """
import os, pathlib, sys
args = sys.argv[1:]
print("FAKE_STDOUT")
for flag in ("install", "--ignore-installed", "--only-binary=:all:", "--no-compile", "-r"):
    if flag not in args:
        sys.exit(1)
if pathlib.Path(args[args.index("-r") + 1]).read_text().strip() != "fakepkg==1":
    sys.exit(1)
pathlib.Path(args[args.index("--target") + 1]).mkdir()
sys.exit(int(os.environ.get("FAKE_PIP_EXIT", "0")))
"""

FAKE_PIP_AUDIT = """
import json, os, pathlib, sys
args = sys.argv[1:]
mode = os.environ.get("FAKE_AUDIT", "0")
print("FAKE_PACKAGE FAKE_ADVISORY")
print("FAKE_STDERR", file=sys.stderr)
if "GITHUB_TOKEN" in os.environ or "--strict" not in args or mode == "crash":
    sys.exit(1)
if not pathlib.Path(args[args.index("--path") + 1]).is_dir():
    sys.exit(1)
vulns = 0 if mode in ("empty", "skip") else int(mode)
packages = [] if mode == "empty" else [{"name": "FAKE_PACKAGE", "version": "1",
                                        "vulns": [{"id": "FAKE_ADVISORY"}] * vulns}]
if mode == "skip":
    packages[0]["skip_reason"] = "FAKE_SKIPPED"
pathlib.Path(args[args.index("--output") + 1]).write_text(json.dumps({"dependencies": packages, "fixes": []}))
sys.exit(1 if vulns else 0)
"""


class SecurityScan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        self.fakes = Path(tmp.name) / "fakes"
        self.repo.mkdir()
        self.fakes.mkdir()
        for name, body in (("gitleaks", FAKE_GITLEAKS), ("pip", FAKE_PIP), ("pip-audit", FAKE_PIP_AUDIT)):
            (self.fakes / name).write_text(f"#!{sys.executable}\n{body}")
            (self.fakes / name).chmod(0o755)
        (self.repo / "requirements-ci.txt").write_text("fakepkg==1\n")
        (self.repo / "tracked.txt").write_text("nothing here\n")
        # Untracked files are outside the snapshot and must not be counted.
        (self.repo / "untracked.txt").write_text("key = FAKE_SECRET_UNTRACKED\n")
        self.git("init", "-q")
        self.git("add", "requirements-ci.txt", "tracked.txt")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def scan(self, **extra):
        summary = self.fakes / "summary.md"
        summary.unlink(missing_ok=True)
        env = dict(os.environ, GITHUB_TOKEN="placeholder", GITHUB_STEP_SUMMARY=str(summary), **extra)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (mock.patch.dict(os.environ, env, clear=True),
              mock.patch.object(security_scan, "fetch_gitleaks", return_value=self.fakes / "gitleaks"),
              mock.patch.object(security_scan, "install_pip_audit", return_value=self.fakes),
              mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr)):
            code = security_scan.main(self.repo)
        result = subprocess.CompletedProcess([], code, stdout.getvalue(), stderr.getvalue())
        # No value, source line, package or advisory may reach the log.
        self.assertNotIn("FAKE_", result.stdout + result.stderr)
        if summary.exists():
            text = summary.read_text()
            self.assertNotIn("FAKE_", text)
            for line in result.stdout.splitlines():
                name, status = line.split(": ", 1)
                self.assertIn(f"| {name} | {status} |", text)
        return result

    def test_clean_tree_passes_without_tokens(self):
        (self.repo / "requirements-ci.txt").write_text("unstaged==1")
        result = self.scan()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.fakes / "summary.md").is_file())
        self.assertEqual(result.stdout, "gitleaks: pass\npip-audit: pass (packages checked: 1)\n")

    def test_staged_secret_fails_and_stays_hidden(self):
        (self.repo / "tracked.txt").write_text("key = FAKE_SECRET_VALUE\n")
        self.git("add", "tracked.txt")
        # The index is scanned, not the working tree.
        (self.repo / "tracked.txt").write_text("nothing here\n")
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "gitleaks: FAIL (findings: 1)\npip-audit: pass (packages checked: 1)\n")

    def test_repository_config_is_scanned_as_data(self):
        for name in (".gitleaks.toml", ".gitleaksignore"):
            (self.repo / name).write_text("FAKE_SECRET_CONFIG")
            self.git("add", name)
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertIn("gitleaks: FAIL (findings: 2)", result.stdout)
        self.assertIn("pip-audit: pass", result.stdout)

    def test_settings_backups_and_nested_files_are_scanned(self):
        for name in (".gitleaks.toml.bak", "archive/gitleaks.toml.d/settings.txt"):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("FAKE_SECRET_" + name)
            self.git("add", name)
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertIn("gitleaks: FAIL (findings: 2)", result.stdout)

    def test_settings_symlinks_are_not_followed(self):
        (self.repo / ".gitleaks.toml").symlink_to(self.repo / "untracked.txt")
        self.git("add", ".gitleaks.toml")
        result = self.scan()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_advisories_fail_and_stay_hidden(self):
        result = self.scan(FAKE_AUDIT="2")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "gitleaks: pass\npip-audit: FAIL (findings: 2) (packages checked: 1)\n")

    def test_scanner_errors_are_not_a_pass(self):
        cases = (
            ({"FAKE_CRASH": "1"}, "gitleaks: FAIL (not completed: scanner error)\npip-audit: pass (packages checked: 1)\n"),
            ({"FAKE_PIP_EXIT": "1"}, "gitleaks: pass\npip-audit: FAIL (not completed: dependency resolution failed)\n"),
            ({"FAKE_AUDIT": "crash"}, "gitleaks: pass\npip-audit: FAIL (not completed: audit error)\n"),
            ({"FAKE_AUDIT": "skip"}, "gitleaks: pass\npip-audit: FAIL (not completed: incomplete audit report)\n"),
            ({"FAKE_AUDIT": "empty"}, "gitleaks: pass\npip-audit: FAIL (not completed: audit error)\n"),
        )
        for extra, expected in cases:
            with self.subTest(extra):
                result = self.scan(**extra)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, expected)

    def test_missing_snapshot_fails_both_reports(self):
        (self.repo / ".git" / "index").unlink()
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL (snapshot", result.stdout)


class Pins(unittest.TestCase):
    def test_versions_and_checksum_are_pinned(self):
        self.assertRegex(security_scan.GITLEAKS_VERSION, r"^\d+\.\d+\.\d+$")
        self.assertRegex(security_scan.GITLEAKS_SHA256, r"^[a-f0-9]{64}$")
        self.assertRegex(security_scan.PIP_AUDIT, r"^pip-audit==\d+\.\d+\.\d+$")

    def test_unsupported_platform_never_downloads_a_binary(self):
        with (mock.patch.object(security_scan.platform, "machine", return_value="other"),
              mock.patch.object(security_scan.urllib.request, "urlopen") as download,
              tempfile.TemporaryDirectory() as tmp):
            with self.assertRaisesRegex(security_scan.Incomplete, "Linux x86_64"):
                security_scan.fetch_gitleaks(Path(tmp))
            download.assert_not_called()

    def test_download_error_fails_without_printing_the_exception(self):
        with (mock.patch.object(security_scan.platform, "system", return_value="Linux"),
              mock.patch.object(security_scan.platform, "machine", return_value="x86_64"),
              mock.patch.object(security_scan.urllib.request, "urlopen", side_effect=OSError("FAKE_ERROR")),
              tempfile.TemporaryDirectory() as tmp):
            passed, message = security_scan.check(security_scan.scan_secrets, Path(tmp), Path(tmp))
            self.assertFalse(passed)
            self.assertEqual(message, "FAIL (not completed: download failed)")

    def test_wrong_checksum_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(security_scan.platform, "system", return_value="Linux"), \
                mock.patch.object(security_scan.platform, "machine", return_value="x86_64"), \
                mock.patch.object(security_scan.urllib.request, "urlopen", return_value=io.BytesIO(b"tampered")):
            with self.assertRaisesRegex(security_scan.Incomplete, "checksum mismatch"):
                security_scan.fetch_gitleaks(Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
