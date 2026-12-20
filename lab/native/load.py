"""Bounded loopback reads on the synthetic lab account, with response validation."""
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import ProxyHandler, HTTPRedirectHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(path):
    client = build_opener(ProxyHandler({}), NoRedirect())
    with client.open("http://127.0.0.1:8080" + path, timeout=10) as response:
        return json.load(response)


def read_status(status_id):
    start = time.monotonic()
    data = get("/api/v1/statuses/" + status_id)
    if data["id"] != status_id or data["account"]["username"] != "loadprobe" or "負荷検証" not in data["content"]:
        raise RuntimeError("unexpected status")
    return 1000 * (time.monotonic() - start)


subprocess.run(["/usr/local/bin/lab-verify-guest"], check=True)
if get("/api/v2/instance")["domain"] != "mastodon.test":
    raise SystemExit("Wrong guest")
sql = """SELECT s.id FROM statuses s JOIN accounts a ON a.id=s.account_id
         WHERE a.username='loadprobe' AND a.domain IS NULL AND s.text LIKE '負荷検証 %'
         ORDER BY s.id DESC LIMIT 200"""
ids = subprocess.check_output(["psql", "-XAt", "-d", "mastodon_lab", "-c", sql], text=True).splitlines()
if len(ids) != 200:
    raise SystemExit("Missing load fixture")
for workers, batch in [(1, ids[:40]), (8, ids[40:])]:
    start = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        times = sorted(pool.map(read_status, batch))
    elapsed = time.monotonic() - start
    print(json.dumps(dict(concurrency=workers, responses=len(times), seconds=round(elapsed, 2),
                          rps=round(len(times) / elapsed, 1), p95_ms=round(times[len(times)*95//100-1], 1),
                          max_ms=round(times[-1], 1))))
