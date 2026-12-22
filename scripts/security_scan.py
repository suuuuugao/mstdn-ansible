#!/usr/bin/env python3
"""Scan tracked files for secrets and the CI dependencies for known advisories.

Print only the tool name, status and aggregate counts. Raw scanner
output and reports stay in a private temporary directory that is removed.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
GITLEAKS_VERSION = "8.30.1"
GITLEAKS_URL = ("https://github.com/gitleaks/gitleaks/releases/download/"
                f"v{GITLEAKS_VERSION}/gitleaks_{GITLEAKS_VERSION}_linux_x64.tar.gz")
GITLEAKS_SHA256 = "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
# Gitleaks also exits 1 on its own errors, so findings get a distinct code.
GITLEAKS_FOUND = 42
PIP_AUDIT = "pip-audit==2.10.1"


class Incomplete(Exception):
    """A scan did not finish. The message must be safe for a public log."""


def run(cmd, cwd=None):
    """Run silently without GitHub tokens and return the exit code."""
    env = {key: value for key, value in os.environ.items() if not key.startswith(("GITHUB_", "GH_", "GITLEAKS_"))}
    return subprocess.run([str(part) for part in cmd], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode


def must(cmd, what, cwd=None):
    if run(cmd, cwd):
        raise Incomplete(what)


def load(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def fetch_gitleaks(tmp):
    """Download the pinned binary and refuse it unless the checksum matches."""
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise Incomplete("the pinned binary needs Linux x86_64")
    try:
        with urllib.request.urlopen(GITLEAKS_URL, timeout=120) as response:
            archive = response.read()
    except OSError:
        raise Incomplete("download failed") from None
    if hashlib.sha256(archive).hexdigest() != GITLEAKS_SHA256:
        raise Incomplete("checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        binary = tar.extractfile("gitleaks").read()
    path = tmp / "gitleaks"
    path.write_bytes(binary)
    path.chmod(0o700)
    return path


def install_pip_audit(tmp):
    """Keep the scanner in its own venv, apart from the audited packages."""
    venv = tmp / "venv"
    must([sys.executable, "-m", "venv", venv], "venv creation failed")
    must([venv / "bin" / "pip", "install", "--disable-pip-version-check", "--no-input", "--only-binary=:all:", PIP_AUDIT],
         "scanner installation failed", cwd=tmp)
    return venv / "bin"


def scan_secrets(tree, tmp):
    gitleaks = fetch_gitleaks(tmp)
    # The built-in allowlist skips paths containing gitleaks.toml. Give these
    # files a second name outside the tracked subtree, in the private snapshot.
    tracked = tree / "tracked"
    for index, path in enumerate(tracked.rglob("*")):
        if "gitleaks.toml" not in str(path.relative_to(tracked)):
            continue
        if not path.is_symlink() and path.is_file():
            (tree / f"scan-settings-{index}.toml").hardlink_to(path)
    report = tmp / "gitleaks.json"
    code = run([gitleaks, "dir", "--no-banner", "--no-color", "--redact=100", "--ignore-gitleaks-allow",
                f"--exit-code={GITLEAKS_FOUND}", "--report-format=json", f"--report-path={report}", tree], cwd=tmp)
    findings = load(report)
    if code not in (0, GITLEAKS_FOUND) or not isinstance(findings, list) or (code and not findings):
        raise Incomplete("scanner error")
    return len(findings), None


def scan_deps(tree, tmp):
    manifest = tree / "requirements-ci.txt"
    if not manifest.is_file() or manifest.is_symlink():
        raise Incomplete("missing or invalid CI manifest")
    tools = install_pip_audit(tmp)
    deps = tmp / "deps"
    must([tools / "pip", "install", "--disable-pip-version-check", "--no-input", "--ignore-installed",
          "--target", deps, "--only-binary=:all:", "--no-compile", "-r", manifest],
         "dependency resolution failed", cwd=tmp)
    report = tmp / "pip-audit.json"
    code = run([tools / "pip-audit", "--strict", "--path", deps, "--progress-spinner", "off",
                "--format", "json", "--output", report], cwd=tmp)
    data = load(report)
    packages = data.get("dependencies") if isinstance(data, dict) else None
    if not isinstance(packages, list) or not packages:
        raise Incomplete("audit error")
    if any(not isinstance(pkg, dict) or "skip_reason" in pkg or not isinstance(pkg.get("vulns"), list)
           for pkg in packages):
        raise Incomplete("incomplete audit report")
    findings = sum(len(pkg["vulns"]) for pkg in packages)
    if code and not (code == 1 and findings):
        raise Incomplete("audit error")
    return findings, len(packages)


def check(scan, tree, tmp):
    try:
        count, audited = scan(tree, tmp)
        status = f"FAIL (findings: {count})" if count else "pass"
        if audited is not None:
            status += f" (packages checked: {audited})"
        return count == 0, status
    except Incomplete as error:
        return False, f"FAIL (not completed: {error})"
    except Exception as error:
        # Exception messages can quote source lines or credentials.
        return False, f"FAIL (not completed: {type(error).__name__})"


def main(root=ROOT):
    results = {}
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        # Gitleaks reads config and ignores from its scan root. Keep that root
        # private and scan tracked configuration files as ordinary inputs.
        snapshot = Path(tmp) / "snapshot"
        tree = snapshot / "tracked"
        # Use the same index for both scans, even with unstaged local changes.
        if run(["git", "checkout-index", "--all", f"--prefix={tree}/"], cwd=root) or not tree.is_dir():
            print("FAIL (snapshot missing or export failed)")
            return 1
        for name, scan, source in (("gitleaks", scan_secrets, snapshot), ("pip-audit", scan_deps, tree)):
            passed, results[name] = check(scan, source, Path(tmp))
            failed |= not passed
            print(f"{name}: {results[name]}", flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
            print("## Security scan\n\n| Scanner | Result |\n|---|---|", file=report)
            for name, result in results.items():
                print(f"| {name} | {result} |", file=report)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
