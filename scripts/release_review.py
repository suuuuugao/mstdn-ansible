"""Operator-run release notifications and draft PRs. No writes without explicit flags."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from check_releases import changelog_draft, missing_releases
from release_catalog import ROOT, catalog, render
from release_target import read_target, validated_target

OWNER = "suuuuugao"
REPO = f"{OWNER}/mstdn-ansible"
ORIGIN = f"github-{OWNER}:{REPO}.git"
IDENT = f"{OWNER} <48022280+{OWNER}@users.noreply.github.com>"
LEDGER = "playbooks/vars/releases.json"


def gh_environment():
    env = dict(os.environ)
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_HOST"):
        env.pop(key, None)
    env.update(GH_CONFIG_DIR=str(Path.home() / ".local/share/mstdn-issues/gh"),
               GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", GH_REPO=REPO)
    return env


def api(path, payload=None, pages=False):
    env = gh_environment()
    login = subprocess.check_output(["gh", "api", "user", "--jq", ".login"], env=env, text=True)
    if login.strip() != OWNER:
        raise RuntimeError("GitHub account mismatch")
    cmd = ["gh", "api", f"repos/{REPO}/{path}"]
    if pages:
        cmd.extend(["--paginate", "--slurp"])
    if payload is not None:
        cmd.extend(["--method", "POST", "--input", "-"])
    result = json.loads(subprocess.check_output(cmd, env=env, text=True,
                                                input=None if payload is None else json.dumps(payload)))
    return [item for page in result for item in page] if pages else result


def git(*args, cwd=ROOT):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def check_ssh():
    for opts in ([], ["--push"]):
        if git("remote", "get-url", *opts, "--all", "origin") != ORIGIN:
            raise RuntimeError("Unexpected Git remote")
    auth = subprocess.run(["ssh", "-o", "BatchMode=yes", "-T", f"github-{OWNER}"],
                          text=True, capture_output=True, timeout=20)
    if auth.returncode != 1 or f"Hi {OWNER}! You've successfully authenticated" not in auth.stderr:
        raise RuntimeError("SSH account mismatch")


def propose(missing, cache):
    old = json.loads((ROOT / LEDGER).read_text())["mastodon_releases"]
    rows = dict(catalog(cache, additional=missing))
    if set(rows) - set(old) != set(missing) or any(rows.get(k) != v for k, v in old.items()):
        raise ValueError("Review missing series or revised upstream metadata manually")
    for tag in missing:
        row = rows[tag]
        if (not all(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", row[k]) for k in ("ruby", "yarn"))
                or not {"ruby", "node", "postgresql", "redis"} <= row["minimum"].keys()
                or not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", v) for v in row["minimum"].values())):
            raise ValueError("Invalid release metadata")
    log = (ROOT / "CHANGELOG.md").read_text()
    marker = "## 未リリース\n"
    if log.count(marker) != 1:
        raise ValueError("Missing Unreleased section")
    additions = changelog_draft(missing).split("\n", 2)[2]
    return {LEDGER: json.dumps({"mastodon_releases": rows}, indent=2) + "\n",
            "docs/releases.md": render(rows),
            "CHANGELOG.md": log.replace(marker, marker + "\n" + additions)}


def prepare(cache):
    """Refresh generated files locally. Never contact a publishing API."""
    pins = read_target()
    target = pins["mastodon_app_version"]
    missing = missing_releases(cache, additional=[target])
    if not missing:
        validated_target(pins, json.loads((ROOT / LEDGER).read_text())["mastodon_releases"])
        print(f"Catalog is current for {target}")
        return
    files = propose(missing, cache)
    validated_target(pins, json.loads(files[LEDGER])["mastodon_releases"])
    if git("status", "--porcelain", "--", *files):
        raise RuntimeError("Commit or set aside changes to the generated files before refreshing")
    for name in files:
        path = ROOT / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError("Unexpected catalog path")
    for name, text in files.items():
        (ROOT / name).write_text(text, encoding="utf-8")
    print(changelog_draft(missing))


def publish(branch, files, base):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "review"
        git("worktree", "add", "--detach", str(path), base)
        try:
            for name, text in files.items():
                target = path / name
                if not target.is_file() or target.resolve() != target:
                    raise ValueError("Unexpected catalog path")
                target.write_text(text)
            git("add", "--", *files, cwd=path)
            git("diff", "--cached", "--check", cwd=path)
            tree = git("write-tree", cwd=path)
            if tree == git("rev-parse", base + "^{tree}"):
                raise ValueError("No change to publish")
            check_ssh()
            remote = git("ls-remote", "--heads", "origin", "refs/heads/" + branch)
            if remote:
                previous = api("commits/" + remote.split()[0])
                if (previous["commit"]["tree"]["sha"] != tree or previous["parents"][0]["sha"] != base
                        or (previous.get("author") or {}).get("login") != OWNER):
                    raise RuntimeError(f"Review branch {branch} differs from current main or the proposal. Inspect it before retrying.")
                return
            for field in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
                if not git("var", field, cwd=path).startswith(IDENT + " "):
                    raise RuntimeError("Git identity mismatch")
            git("commit", "-m", "Refresh the Mastodon release catalog for review", cwd=path)
            check_ssh()
            git("push", "origin", "HEAD:refs/heads/" + branch, cwd=path)
        finally:
            git("worktree", "remove", "--force", str(path))


def review(cache, issues=False, draft=False):
    missing = missing_releases(cache)
    print(changelog_draft(missing))
    if not missing or not (issues or draft):
        return
    if git("rev-parse", "HEAD") != (base := api("commits/main")["sha"]) or git("status", "--porcelain", "-uno"):
        raise RuntimeError("Use an unmodified checkout of current main")
    existing = api("issues?state=all&per_page=100", pages=True)
    notify = []
    for tag, security in missing.items():
        marker = f"<!-- mastodon-release:{tag} -->"
        title = f"[Mastodon] {tag} のリリースノートを確認する"
        if not any("pull_request" not in item and (item["title"] == title or marker in (item["body"] or ""))
                   for item in existing):
            notify.append(dict(title=title, body=marker + "\n" + changelog_draft({tag: security})))
    digest = hashlib.sha256("\n".join(sorted(missing)).encode()).hexdigest()[:16]
    branch = "feature/catalog-" + digest
    marker = f"<!-- mastodon-catalog:{digest} -->"
    need_pr = draft and not any("pull_request" in item and marker in (item["body"] or "") for item in existing)
    pending = [item for item in existing if "pull_request" in item and item["state"] == "open"
               and "<!-- mastodon-catalog:" in (item["body"] or "")]
    if need_pr and pending:
        print(f"Resolve existing catalog PR #{pending[0]['number']} before opening another draft")
        need_pr = False
    changes = propose(missing, cache) if need_pr else None
    if issues:
        for payload in notify:
            print(api("issues", payload)["html_url"])
    if changes:
        publish(branch, changes, base)
        print(api("pulls", dict(head=branch, base="main", draft=True,
                               title="Mastodon のリリース台帳を更新する", body=marker + "\n" +
                               changelog_draft(missing) + "\n公式ノートと移行手順をレビューしてください。"))["html_url"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issues", action="store_true")
    parser.add_argument("--draft-pr", action="store_true")
    parser.add_argument("--prepare", action="store_true", help="Update the local catalog and notes for release.yml")
    args = parser.parse_args()
    if args.prepare and (args.issues or args.draft_pr):
        parser.error("--prepare is local only and cannot publish issues or pull requests")
    lock = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "mstdn-release-review.lock"
    with lock.open("a") as handle, tempfile.TemporaryDirectory() as tmp:
        fcntl.flock(handle, fcntl.LOCK_EX)
        if args.prepare:
            prepare(Path(tmp))
        else:
            review(Path(tmp), args.issues, args.draft_pr)
