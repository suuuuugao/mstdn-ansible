"""Report available space on the destination filesystem without creating paths."""
import os
from pathlib import Path
import sys


def available(path):
    target = Path(path)
    if not target.is_absolute():
        raise ValueError('An absolute destination is required')
    while True:
        try:
            info = os.statvfs(target)
            return target, info.f_bavail * info.f_frsize
        except PermissionError as error:
            raise PermissionError(f"Cannot inspect available storage at {target}") from error
        except FileNotFoundError:
            if target == target.parent or target.is_symlink():
                raise
            target = target.parent


def check(path, minimum):
    if not minimum.isdecimal() or int(minimum) < 1:
        raise ValueError('Set the minimum to a positive number of MiB')
    existing, free = available(path)
    print(f'{path} via {existing}: {free // (1024 ** 2)} MiB available, {minimum} MiB required')
    return free >= int(minimum) * 1024 ** 2


if __name__ == '__main__':
    sys.exit(0 if check(*sys.argv[1:]) else 1)
