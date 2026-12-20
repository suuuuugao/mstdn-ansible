"""Generate new keys for the offline Jammy lab, never read another instance's environment."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lab

os.umask(0o077)
with tempfile.TemporaryDirectory() as tmp:
    lab.ENV = Path(tmp) / "app.env"
    lab.create_env()
    config = dict(line.split("=", 1) for line in lab.ENV.read_text().splitlines())
config.update(DB_HOST="/var/run/postgresql", DB_USER="mastodon", REDIS_HOST="127.0.0.1",
              BIND="127.0.0.1", MAX_THREADS="3", SIDEKIQ_CONCURRENCY="2", WEB_CONCURRENCY="0")
del config["DB_PASS"]
with Path(sys.argv[1]).open("x") as output:
    for key, value in config.items():
        print(f"{key}={value}", file=output)
