"""Report only release requirements and numeric versions, never client output."""
import json
import os
import re
import subprocess
import sys

VIPS = """import ctypes
v = ctypes.CDLL('libvips.so.42')
print('.'.join(str(v.vips_version(i)) for i in range(3)))"""


def read_version(argv, pattern, auth=None):
    env = os.environ.copy()
    for name in ('PGPASSWORD', 'REDISCLI_AUTH'):
        if name != auth or not env.get(name):
            env.pop(name, None)
    try:
        result = subprocess.run(argv, cwd='/', env=env, check=True, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=8, text=True)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    match = re.search(pattern, result.stdout, re.MULTILINE)
    return match[1] if match else None


def parts(version):
    return tuple(map(int, version.split('.'))) + (0,) * (3 - version.count('.'))


def compare(minimum, actual):
    if not minimum:
        return 'not_specified'
    if not actual:
        return 'unknown'
    return 'ok' if parts(actual) >= parts(minimum) else 'below_minimum'


def inspect(config):
    pg = config['postgresql']
    redis = config['redis']
    version = r'(\d+(?:\.\d+){1,3})'
    probes = {
        'ruby': ([config['ruby'], '--disable-gems', '-e', 'print RUBY_VERSION'], '^' + version + '$'),
        'node': ([config['node'], '--version'], '^v' + version + '$'),
        'postgresql': ([pg['client'], '-XAtw', '-h', pg['host'], '-p', str(pg['port']), '-U', pg['user'],
                        '-d', pg['database'], '-c', 'SHOW server_version'], '^' + version + r'(?:\s|$)', 'PGPASSWORD'),
        'redis': ([redis['client'], '-h', redis['host'], '-p', str(redis['port']), '--raw', 'INFO', 'server'],
                  '^redis_version:' + version + '$', 'REDISCLI_AUTH'),
        'libvips': (([config['vips'], '--version'] if config['vips'] else [sys.executable, '-c', VIPS]),
                    '^(?:vips-)?' + version + '$'),
        'ffmpeg': ([config['ffmpeg'], '-version'], '^ffmpeg version (?:n)?' + version + r'(?:[-\s]|$)'),
    }
    report = {}
    for key, args in probes.items():
        minimum = config['minimum'].get(key)
        actual = read_version(*args) if minimum else None
        report[key] = dict(minimum=minimum, installed=actual, status=compare(minimum, actual))
    return report


if __name__ == '__main__':
    print(json.dumps(inspect(json.loads(sys.argv[1]))))
