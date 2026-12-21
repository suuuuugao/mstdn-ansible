"""Compare official stable release headings to the checked-in catalog."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from release_catalog import BRANCHES, ROOT, fetch, release_series


def missing_releases(cache, additional=()):
    known = json.loads((ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"]
    versions = {}
    branches = release_series([*known, *additional])
    for branch in ["main", *("stable-" + series for series in branches)]:
        notes = fetch(cache, branch + "/CHANGELOG.md")
        tags = list(re.finditer(r"^## \[(\d+\.\d+\.\d+)\]", notes, re.M))
        if not tags:
            raise ValueError(f"No releases found on {branch}")
        for match in tags:
            tag = match.group(1)
            number = tuple(map(int, tag.split(".")))
            if number >= (4, 3, 0) and "v" + tag not in known:
                body = notes[match.end():].split("\n## ", 1)[0]
                versions[number] = bool(re.search("^### Security", body, re.M | re.I))
    return {"v" + ".".join(map(str, v)): versions[v] for v in sorted(versions)}


def changelog_draft(missing):
    lines = ["## Mastodon 更新候補", ""]
    for tag, security in missing.items():
        note = "Security 見出しあり" if security else "変更点を確認"
        lines.append(f"- [{tag}](https://github.com/mastodon/mastodon/releases/tag/{tag}) / {note}")
    if not missing:
        lines.append("未収録の安定版はありません。")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as cache:
        missing = missing_releases(Path(cache))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(changelog_draft(missing))
    for tag in missing:
        print(f"::warning::Review https://github.com/mastodon/mastodon/releases/tag/{tag}")
    if missing:
        sys.exit("Refresh the release catalog as described in docs/upgrade.md")
    print("No uncatalogued stable releases found.")
