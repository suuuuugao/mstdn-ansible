"""Compare the running release, database, API data and media behind nginx."""
import base64
import hashlib
import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

VERSIONS = ("4.7.2", "4.7.10", "5.0.4")
initial = os.environ.get('LAB_INITIAL_VERSION', '4.7.2')
if initial not in ('4.7.2', '5.0.4'):
    raise ValueError('Unknown initial release')
VERSIONS = VERSIONS[VERSIONS.index(initial):]
target = sys.argv[1]
index = VERSIONS.index(target)
home = Path.home()


def out(*args):
    return subprocess.check_output(args, text=True).strip()


def get(path):
    with urlopen("http://127.0.0.1:8080" + path, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError(path)
        return response.read()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.checked = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            path = attrs.get("src", "")
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            path = attrs.get("href", "")
        else:
            return
        if not path.startswith("/packs/"):
            return
        content = get(path)
        digest = base64.b64encode(hashlib.sha384(content).digest()).decode()
        require(content and content == (home / "live/public" / path.lstrip("/")).read_bytes(), path)
        if "integrity" in attrs:
            require(attrs["integrity"] == "sha384-" + digest, path)
        self.checked.add(path)


subprocess.run(["/usr/local/bin/lab-verify-guest"], check=True)
require(home == Path("/home/mastodon"), "Not the lab")
instance = json.loads(get("/api/v2/instance"))
require(instance["version"] == target and instance["domain"] == "mastodon.test", "Wrong instance")
for path in ("/health", "/api/v1/streaming/health"):
    require(get(path).strip() == b"OK", path)
for unit in ("mastodon-web", "mastodon-sidekiq01", "mastodon-streaming@4000"):
    require(out("systemctl", "is-active", unit) == "active", unit)
assets = Assets()
if target == "5.0.4":
    assets.feed(get("/").decode())
    for suffix in (".js", ".css"):
        require(any(path.endswith(suffix) for path in assets.checked), "Missing " + suffix)
history = home / "log" / (target + ".json")
seed = os.environ.get("LAB_SEED") == "yes" and not history.exists()
if not seed:
    os.environ["LAB_SEED"] = "no"
data = out("lab-run", "live", "bundle", "exec", "rails", "runner", "/usr/local/share/mastodon-probe.rb")
result = json.loads(next(line[11:] for line in data.splitlines() if line.startswith("LAB_RESULT=")))
require(result["version"] == target, "Wrong runtime")
labels = ["Mastodon upgrade probe " + v for v in VERSIONS[:index+1]]
require(set(result["posts"]) == set(labels), "Unexpected posts")
for label in labels:
    status = json.loads(get("/api/v1/statuses/" + result["posts"][label]))
    require(status["account"]["id"] == result["account"] and label in status["content"], "Status mismatch")
    if label == labels[0]:
        image = get(urlsplit(status["media_attachments"][0]["url"]).path)
        require(hashlib.sha256(image).hexdigest() == result["media"], "Media mismatch")
if index or not seed:
    baseline = home / "log" / (VERSIONS[index-1] + ".json") if seed else history
    previous = json.loads(baseline.read_text())
    require(previous["account"] == result["account"] and previous["media"] == result["media"]
            and previous["posts"].items() <= result["posts"].items(), "Lost data")
migrations = {f.name.split("_")[0] for directory in ("migrate", "post_migrate")
              for f in (home / "live/db" / directory).glob("[0-9]*_*.rb")}
applied = set(out("psql", "-XAt", "-d", "mastodon_lab", "-c", "SELECT version FROM schema_migrations").splitlines())
require(migrations and not migrations - applied, "There are unapplied migrations")
result.update(assets_checked=len(assets.checked), migrations=len(applied), pending=0, retries=int(out("redis-cli", "zcard", "retry")))
require(result["retries"] == 0, "Sidekiq retries pending")
if seed:
    history.write_text(json.dumps(result) + "\n")
print(json.dumps(result))
