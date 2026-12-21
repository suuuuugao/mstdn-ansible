"""Sample system usage and Sidekiq latency without exposing job payloads."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


def sample_cpu():
    fields = Path("/proc/stat").read_text().splitlines()[0].split()
    if fields[0] != "cpu" or len(fields) < 9:
        raise ValueError
    return [int(n) for n in fields[1:9]]


def cpu_percent():
    before = sample_cpu()
    time.sleep(1)
    delta = [b - a for a, b in zip(before, sample_cpu())]
    # On multi-core Linux the iowait counter can decrease between samples.
    delta[4] = max(0, delta[4])
    if min(delta) < 0 or not sum(delta):
        raise ValueError
    return 100 * (1 - (delta[3] + delta[4]) / sum(delta))


def memory_percent():
    data = {key: int(rest.split()[0]) for key, rest in
            (line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())}
    return 100 * (1 - data["MemAvailable"] / data["MemTotal"])


def disk_percent(directory):
    usage = shutil.disk_usage(directory)
    return 100 * (1 - usage.free / usage.total)


def redis(config, *command):
    args = [config["client"], "-h", config["host"], "-p", str(config["port"]), "-e", "--raw"]
    env = os.environ.copy()
    if not env.get("REDISCLI_AUTH"):
        env.pop("REDISCLI_AUTH", None)
    return subprocess.check_output([*args, *command], timeout=3, text=True, env=env,
                                   stderr=subprocess.DEVNULL).strip()


def queue_seconds(config):
    queues = redis(config, "SMEMBERS", "queues").splitlines()
    if len(queues) > 100:
        raise ValueError
    oldest = 0
    for queue in queues:
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", queue):
            raise ValueError
        job = redis(config, "LINDEX", "queue:" + queue, "-1")
        if not job:
            continue
        timestamp = json.loads(job)["enqueued_at"]
        if type(timestamp) not in (int, float) or not math.isfinite(timestamp) or timestamp <= 0:
            raise ValueError
        if timestamp >= 10**12:
            timestamp /= 1000
        # A job may have been queued while fetching the list.
        now = time.time()
        if timestamp > now + 1:
            raise ValueError
        oldest = max(oldest, now - timestamp)
    return oldest


def assess(probe, limit, percent=True):
    if isinstance(limit, str) and re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", limit):
        limit = float(limit)
    if type(limit) not in (int, float) or not math.isfinite(limit) or limit <= 0 or (percent and limit > 100):
        raise ValueError("Invalid alert threshold")
    try:
        value = probe()
        if not math.isfinite(value) or value < 0 or (percent and value > 100):
            raise ValueError
    except (OSError, subprocess.SubprocessError, LookupError, ValueError, TypeError, ArithmeticError):
        return {"status": "unknown", "value": None, "limit": limit}
    return {"status": "alert" if value >= limit else "ok", "value": round(value, 2), "limit": limit}


def collect(config):
    probes = {"cpu_pct": cpu_percent, "memory_pct": memory_percent,
              "disk_pct": lambda: disk_percent(config["directory"]),
              "sidekiq_seconds": lambda: queue_seconds(config)}
    return {key: assess(probe, config["limits"][key], key.endswith("_pct")) for key, probe in probes.items()}


if __name__ == "__main__":
    print(json.dumps(collect(json.loads(sys.argv[1]))))
