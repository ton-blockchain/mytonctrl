"""Prepare a dedicated TON work mount for the unprivileged controller."""

import fcntl
import os
from pathlib import Path
import re
import stat
import sys


WORK = Path("/var/ton-work")
OWNER = (1000, 1000)
MARKER = ".ownership-1000"


def mounted_paths():
    paths = set()
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        target = line.split()[4]
        paths.add(Path(re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), target)))
    return paths


def owned_by_validator(info):
    return (info.st_uid, info.st_gid) == OWNER


def raise_walk_error(error):
    raise error


def migrate_tree(work, mounts):
    for path, directories, files, fd in os.fwalk(work, onerror=raise_walk_error):
        base = Path(path)
        directories[:] = [name for name in directories if base / name not in mounts]
        for name in directories + files:
            if base / name in mounts:
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode) or owned_by_validator(info):
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
                raise ValueError(f"Review ownership of hard-linked data before migrating {base / name}")
            os.chown(name, *OWNER, dir_fd=fd, follow_symlinks=False)


def prepare(work, mounts):
    state = work / "controller"
    lock = state / ".container.lock"
    if work not in mounts or state in mounts or lock in mounts:
        raise ValueError(f"Mount the dedicated TON work volume at {work}")
    state.mkdir(exist_ok=True)
    state_fd = os.open(state, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            marker = os.stat(MARKER, dir_fd=state_fd, follow_symlinks=False)
        except FileNotFoundError:
            marker = None
        else:
            if not stat.S_ISREG(marker.st_mode):
                raise ValueError(f"Expected a regular ownership marker at {state / MARKER}")
            if (owned_by_validator(marker) and owned_by_validator(work.stat())
                    and owned_by_validator(os.fstat(state_fd))):
                return  # An initialized mount can already have an active controller.
        lock_fd = os.open(lock.name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=state_fd)
        try:
            info = os.fstat(lock_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError(f"Expected a regular lock file without hard links at {lock}")
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError(f"Stop the existing controller before migrating ownership of {work}") from None
            migrate_tree(work, mounts)
            if not owned_by_validator(work.stat()):
                os.chown(work, *OWNER)
            if marker is None:
                marker_fd = os.open(MARKER, os.O_CREAT | os.O_EXCL, 0o600, dir_fd=state_fd)
                try:
                    os.fchown(marker_fd, *OWNER)
                finally:
                    os.close(marker_fd)
        finally:
            os.close(lock_fd)
    finally:
        os.close(state_fd)


if __name__ == "__main__":
    try:
        prepare(WORK, mounted_paths())
    except (OSError, ValueError) as error:
        print(f"TON work ownership: {error}", file=sys.stderr)
        sys.exit(1)
