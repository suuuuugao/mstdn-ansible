"""Send only state changes to the explicitly selected operator endpoint."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def deliver(config):
    url = config["endpoint"]
    parsed = urlsplit(url)
    local = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "::1")
    if not parsed.hostname or parsed.username is not None or (parsed.scheme != "https" and not local):
        raise ValueError
    label = config["label"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", label):
        raise ValueError
    conditions = sorted(set(config["conditions"]))
    for item in conditions:
        if not re.fullmatch(r"(cpu_pct|memory_pct|disk_pct|sidekiq_seconds|collection)\.(alert|unknown)", item):
            raise ValueError
    directory = Path(config["state"])
    if not directory.is_absolute() or directory.resolve() != directory:
        raise ValueError
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    if directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise ValueError
    key = hashlib.sha256((label + "\n" + url).encode()).hexdigest()
    state = directory / (key + ".json")
    with (directory / (key + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = json.loads(state.read_text()) if state.exists() else []
        if previous == conditions:
            return "unchanged"
        payload = dict(label=label, event="alert" if conditions else "recovery", conditions=conditions)
        request = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
        with opener.open(request, timeout=8) as response:
            if not 200 <= response.status < 300:
                raise ValueError
        tmp = state.with_suffix(".tmp")
        tmp.write_text(json.dumps(conditions))
        tmp.replace(state)
        return "sent"


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(deliver(json.load(sys.stdin)))
    except Exception:
        sys.exit("Unable to deliver or record monitoring event")
