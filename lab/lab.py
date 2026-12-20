"""Run the isolated, local Mastodon upgrade lab. Never load a deployment inventory."""
import base64
import json
import os
import secrets
import subprocess
import argparse
import fcntl
import hashlib
from urllib.parse import urlsplit
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = Path.home() / ".local/share/mstdn-lab"
ENV = STATE / "app.env"
VERSIONS = ("v4.7.2", "v4.7.10", "v5.0.4")
PROJECT = "mstdn-upgrade-lab"


def create_env():
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = ec.generate_private_key(ec.SECP256R1())
    def encode(data):
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    values = dict(LOCAL_DOMAIN="mastodon.test", RAILS_ENV="production", NODE_ENV="production",
                  DB_HOST="db", DB_PORT=5432, DB_NAME="mastodon_lab", DB_USER="postgres",
                  DB_PASS=secrets.token_hex(32), REDIS_HOST="redis", REDIS_PORT=6379,
                  SMTP_DELIVERY_METHOD="test", SMTP_SERVER="127.0.0.1", SMTP_PORT=2525, WEB_CONCURRENCY=1, SIDEKIQ_CONCURRENCY=3,
                  RAILS_LOG_LEVEL="warn", RAILS_SERVE_STATIC_FILES="true",
                  SECRET_KEY_BASE=secrets.token_hex(64),
                  VAPID_PRIVATE_KEY=encode(key.private_numbers().private_value.to_bytes(32, "big")),
                  VAPID_PUBLIC_KEY=encode(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)))
    for name in ("PRIMARY_KEY", "DETERMINISTIC_KEY", "KEY_DERIVATION_SALT"):
        values["ACTIVE_RECORD_ENCRYPTION_" + name] = secrets.token_hex(32)
    with ENV.open("x") as out:
        for name, value in values.items():
            print(f"{name}={value}", file=out)


def compose(tag, *args, **kwargs):
    if tag not in VERSIONS:
        raise ValueError(tag)
    password = dict(line.split("=", 1) for line in ENV.read_text().splitlines())["DB_PASS"]
    env = dict(PATH=os.environ["PATH"], HOME=str(Path.home()), LAB_PASSWORD=password,
               LAB_ENV=str(ENV), LAB_TAG=tag)
    return subprocess.run(["docker", "--context", "default", "compose", "--env-file", "/dev/null",
                           "-p", PROJECT, "-f", str(ROOT / "compose.yml"), *args],
                          env=env, check=True, **kwargs)


def rails(tag, *args, **kwargs):
    return compose(tag, "run", "--rm", "--no-deps", "-T", "web", "bundle", "exec", "rails", *args, **kwargs)


def init():
    if ENV.exists():
        raise SystemExit("Existing lab credentials found. Refusing to initialize again.")
    volumes = subprocess.check_output(["docker", "--context", "default", "volume", "ls", "-q",
                                       "--filter", f"label=com.docker.compose.project={PROJECT}"])
    if volumes.strip():
        raise SystemExit("Existing project volumes found. Refusing to initialize.")
    create_env()
    tag = VERSIONS[0]
    compose(tag, "up", "-d", "--wait", "db", "redis")
    rails(tag, "db:setup")


def start(tag):
    compose(tag, "up", "-d", "--wait", "--wait-timeout", "150", "web", "streaming", "worker")


def inside(tag, service, *args):
    return compose(tag, "exec", "-T", service, *args, stdout=subprocess.PIPE).stdout


def api(tag, path):
    return inside(tag, "web", "curl", "-fsS", "--max-time", "15", "-H", "Host: mastodon.test",
                  "-H", "X-Forwarded-Proto: https", "http://localhost:3000" + path)


def sql(tag, query):
    return inside(tag, "db", "psql", "-XAt", "-U", "postgres", "-d", "mastodon_lab", "-c", query).decode().strip()


def verify(tag, seed=False):
    instance = json.loads(api(tag, "/api/v2/instance"))
    if instance["domain"] != "mastodon.test" or instance["version"] != tag[1:]:
        raise RuntimeError("Unexpected instance or version")
    for service, port, path in (("web", 3000, "/health"), ("streaming", 4000, "/api/v1/streaming/health")):
        inside(tag, service, "curl", "-fsS", f"http://localhost:{port}{path}")
    with (ROOT / "probe.rb").open() as src:
        data = compose(tag, "run", "--rm", "--no-deps", "-T", "-e",
                       "LAB_SEED=" + ("yes" if seed else "no"), "web", "bundle", "exec", "rails",
                       "runner", "-", stdin=src, stdout=subprocess.PIPE).stdout.decode()
    result = json.loads(next(line[11:] for line in data.splitlines() if line.startswith("LAB_RESULT=")))
    if result["version"] != instance["version"]:
        raise RuntimeError("Rails and web versions differ")
    expected = ["Mastodon upgrade probe " + t[1:] for t in VERSIONS[:VERSIONS.index(tag)+1]]
    if set(result["posts"]) != set(expected):
        raise RuntimeError("Unexpected posts")
    for label in expected:
        status = json.loads(api(tag, "/api/v1/statuses/" + result["posts"][label]))
        if label not in status["content"] or status["account"]["id"] != result["account"]:
            raise RuntimeError("Post content or author mismatch")
        if label == expected[0]:
            url = urlsplit(status["media_attachments"][0]["url"])
            if hashlib.sha256(api(tag, url.path)).hexdigest() != result["media"]:
                raise RuntimeError("Media checksum mismatch")
    previous = STATE / (VERSIONS[max(0, VERSIONS.index(tag)-1)] + ".json")
    if not seed:
        previous = STATE / (tag + ".json")
    if not seed or tag != VERSIONS[0]:
        old = json.loads(previous.read_text())
        if (old["account"] != result["account"] or old["media"] != result["media"]
                or not old["posts"].items() <= result["posts"].items()):
            raise RuntimeError("Fixture changed during upgrade")
    result["migrations"] = int(sql(tag, "SELECT count(*) FROM schema_migrations"))
    files = inside(tag, "web", "sh", "-c", "ls db/migrate db/post_migrate").decode().splitlines()
    expected_ids = {name.split("_", 1)[0] for name in files if name.endswith(".rb") and name[:1].isdigit()}
    applied = set(sql(tag, "SELECT version FROM schema_migrations").splitlines())
    if not expected_ids or expected_ids - applied:
        raise RuntimeError(f"Pending migrations: {sorted(expected_ids - applied)}")
    result["pending"] = 0
    result["retries"] = int(inside(tag, "redis", "redis-cli", "zcard", "retry"))
    result["processed"] = int(inside(tag, "redis", "redis-cli", "get", "stat:processed").strip() or 0)
    if result["retries"]:
        raise RuntimeError("Unexpected Sidekiq retries")
    print(json.dumps(result), flush=True)
    if not seed:
        return
    (STATE / (tag + ".json")).write_text(json.dumps(result, indent=2) + "\n")
    (STATE / "current").write_text(tag)


def snapshot(tag):
    backup = STATE / (tag + ".dump")
    temp = backup.with_suffix(".partial")
    with temp.open("wb") as out:
        compose(tag, "exec", "-T", "db", "pg_dump", "-U", "postgres", "-Fc", "mastodon_lab", stdout=out)
    with temp.open("rb") as src:
        compose(tag, "exec", "-T", "db", "pg_restore", "--list", stdin=src, stdout=subprocess.DEVNULL)
    temp.replace(backup)


def upgrade(tag):
    before = (STATE / "current").read_text()
    if VERSIONS.index(tag) != VERSIONS.index(before) + 1:
        raise RuntimeError("Only the next lab release may be installed")
    if json.loads(api(before, "/api/v2/instance"))["version"] != before[1:]:
        raise RuntimeError("Unexpected source version")
    snapshot(before)
    if tag.startswith("v5."):
        compose(tag, "run", "--rm", "--no-deps", "-T", "-e", "SKIP_POST_DEPLOYMENT_MIGRATIONS=true",
                "-e", "PGOPTIONS=-c lock_timeout=5s", "web", "bundle", "exec", "rails", "db:migrate")
        print("after pre-deployment:", sql(before, "SELECT count(*) FROM schema_migrations"), flush=True)
    start(tag)
    if tag.startswith("v5."):
        compose(tag, "run", "--rm", "--no-deps", "-T", "-e", "PGOPTIONS=-c lock_timeout=5s",
                "web", "bundle", "exec", "rails", "db:migrate")
    verify(tag, seed=True)


def main():
    global STATE, ENV, PROJECT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "patch", "major", "verify", "start", "stop", "status"])
    parser.add_argument("--trial", action="store_true", help="Use a second, independent Compose project")
    args = parser.parse_args()
    if args.trial:
        PROJECT += "-trial"
        STATE = STATE / "trial"
        ENV = STATE / "app.env"
    os.umask(0o077)
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "init":
            init()
            start(VERSIONS[0])
            verify(VERSIONS[0], seed=True)
            return
        tag = (STATE / "current").read_text()
        if args.action == "patch":
            upgrade(VERSIONS[1])
        elif args.action == "major":
            upgrade(VERSIONS[2])
        elif args.action == "verify":
            verify(tag)
        elif args.action == "stop":
            compose(tag, "stop")
        elif args.action == "start":
            start(tag)
            verify(tag)
        else:
            compose(tag, "ps")


if __name__ == "__main__":
    main()
