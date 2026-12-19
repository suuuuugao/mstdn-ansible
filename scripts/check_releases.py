"""Compare official stable release headings to the checked-in catalog."""
import json
import re
import sys
import tempfile
from pathlib import Path

from release_catalog import BRANCHES, ROOT, fetch


def missing_releases(cache):
    known = json.loads((ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"]
    versions = set()
    for branch in ["main", *("stable-" + series for series in BRANCHES)]:
        notes = fetch(cache, branch + "/CHANGELOG.md")
        tags = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", notes, re.M)
        if not tags:
            raise ValueError(f"No releases found on {branch}")
        for tag in tags:
            number = tuple(map(int, tag.split(".")))
            if number >= (4, 3, 0) and "v" + tag not in known:
                versions.add(number)
    return ["v" + ".".join(map(str, version)) for version in sorted(versions)]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as cache:
        missing = missing_releases(Path(cache))
    for tag in missing:
        print(f"::warning::Review https://github.com/mastodon/mastodon/releases/tag/{tag}")
    if missing:
        sys.exit("Refresh the release catalog as described in docs/upgrade.md")
    print("No uncatalogued stable releases found.")
