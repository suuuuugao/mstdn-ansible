"""Refresh the offline Mastodon release catalog and Japanese operator notes."""
import argparse
import json
import re
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "https://github.com/mastodon/mastodon/releases/tag/"
RAW = "https://raw.githubusercontent.com/mastodon/mastodon/"


def release_series(tags):
    versions = set()
    for tag in tags:
        if not re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", tag):
            raise ValueError("Expected a stable Mastodon tag")
        versions.add(tuple(map(int, tag[1:].split(".")[:2])))
    return tuple(f"{major}.{minor}" for major, minor in sorted(versions))


BRANCHES = release_series(json.loads((ROOT / "playbooks/vars/releases.json").read_text())["mastodon_releases"])


def fetch(cache, path):
    local = cache / path
    if not local.exists():
        tag, name = path.split("/")
        url = RELEASE + tag if name == "release.html" else RAW + path
        with urlopen(url, timeout=30) as response:
            data = response.read()
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
    return local.read_text(encoding="utf-8")


def catalog(cache, additional=()):
    for series in release_series([*("v" + s + ".0" for s in BRANCHES), *additional]):
        changelog = fetch(cache, f"stable-{series}/CHANGELOG.md")
        sections = re.split(r"^## ", changelog, flags=re.M)
        entries = {}
        for section in sections:
            match = re.match(r"\[(" + re.escape(series) + r"\.(\d+))\] - (\d{4}-\d\d-\d\d)", section)
            if match:
                version, patch, date = match.groups()
                if int(patch) in entries:
                    raise ValueError(f"Duplicate release in {series}")
                entries[int(patch)] = ("v" + version, date, section)
        if not entries or sorted(entries) != list(range(len(entries))):
            raise ValueError(f"Missing releases in {series}")
        for _, (tag, date, section) in sorted(entries.items()):
            package = json.loads(fetch(cache, tag + "/package.json"))
            ruby = fetch(cache, tag + "/.ruby-version").strip()
            html = fetch(cache, tag + "/release.html")
            if 'data-test-selector="body-content"' not in html:
                raise ValueError(f"Missing release body for {tag}")
            body = html.split('data-test-selector="body-content"', 1)[1]
            plain = re.sub(r"<[^>]*>", "", body)
            minimum = {}
            for name in ("Ruby", "Node", "PostgreSQL", "Redis", "libvips", "FFmpeg"):
                match = re.search(rf"^{name}: ([0-9.]+)", plain, re.M | re.I)
                if match:
                    minimum[name.lower()] = match[1]
                elif name not in ("libvips", "FFmpeg"):
                    raise ValueError(f"Missing {name} requirement for {tag}")
            commands = {
                "bundle": "bundle install",
                "yarn": "yarn install",
                "assets": "assets:precompile",
                "db": "db:migrate",
                "two_phase": "SKIP_POST_DEPLOYMENT_MIGRATIONS",
            }
            yield tag, {
                "date": date,
                "ruby": ruby,
                "minimum": minimum,
                "yarn": package["packageManager"].split("@")[1],
                "security": bool(re.search(r"^### Security", section, re.M | re.I)),
                "mentions": [key for key, pattern in commands.items() if pattern in body],
            }


def render(rows):
    lines = [
        "# Mastodon 安定版ごとの更新メモ", "",
        "各版のリンクから公式リリースノートを開けます。日付と Security 見出しの有無は各 stable ブランチの CHANGELOG、"
        "Ruby 指定版は各タグの .ruby-version、Yarn は package.json、依存要件は公式ノートから取得します。",
        "要件は Node.js / PostgreSQL / Redis の順で下限を示します。4.3 系では PostgreSQL 14.0〜14.3 を除外します。"
        "libvips と FFmpeg については必須と明記された版でのみ下限を表示します。",
        "右端は公式ノートに現れるコマンドの手掛かりです。bundle と yarn は依存更新、assets は再コンパイル、"
        "db はマイグレーション、two_phase は前後に分ける移行を示します。"
        "記載がなくても作業が不要とは限りません。更新元の版、手順の順序、再起動や追加の要件はリンク先で確認してください。",
        "掲載範囲は動作保証やサポート期間を表しません。", "",
    ]
    previous = None
    for tag, row in reversed(list(rows.items())):
        series = tag.rsplit(".", 1)[0]
        if series != previous:
            lines.extend([f"## {series}", "",
                          "| 公式ノート | 公開日 | Ruby 指定版 | Node / PG / Redis | libvips / FFmpeg | Yarn | Security 見出し | 手順の記載 |",
                          "|---|---|---|---|---|---|---|---|"])
            previous = series
        security = "あり" if row["security"] else "—"
        steps = ", ".join(row["mentions"]) or "—"
        deps = row["minimum"]
        services = " / ".join(deps[key] for key in ("node", "postgresql", "redis"))
        media = " / ".join(deps.get(key, "—") for key in ("libvips", "ffmpeg"))
        lines.append(f"| [{tag}]({RELEASE}{tag}) | {row['date']} | {row['ruby']} | "
                     f"{services} | {media} | {row['yarn']} | {security} | {steps} |")
        if tag.endswith(".0"):
            lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="Use a fresh directory when refreshing upstream data")
    rows = dict(catalog(parser.parse_args().cache))
    (ROOT / "playbooks/vars/releases.json").write_text(
        json.dumps({"mastodon_releases": rows}, indent=2) + "\n", encoding="utf-8")
    (ROOT / "docs/releases.md").write_text(render(rows), encoding="utf-8")
