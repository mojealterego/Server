#!/usr/bin/env python3
"""Back up the mobile node's existing data while its supervisor is stopped."""
from __future__ import annotations

import argparse
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from collections.abc import Sequence

if __package__:
    from .node_guard import ensure_quiescent
else:
    from node_guard import ensure_quiescent

REMOTE = re.compile(r'[A-Za-z][A-Za-z0-9_-]*:[A-Za-z0-9_./-]+')
BACKUP_SCRIPT = Path(__file__).resolve().parents[1] / 'cloud' / 'backup.sh'


def validate_remotes(remotes: Sequence[str]) -> None:
    if len(remotes) < 2:
        raise ValueError('At least two independent encrypted remote aliases are required')
    aliases = set()
    for remote in remotes:
        if not REMOTE.fullmatch(remote) or '..' in remote:
            raise ValueError('Invalid backup remote')
        alias = remote.split(':', 1)[0]
        if alias in aliases:
            raise ValueError('Duplicate backup remote alias')
        aliases.add(alias)


def private_directory(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError('Backup requires owner-private non-symlink directories: ' + str(path))


def run(root: Path, remotes: Sequence[str], script: Path = BACKUP_SCRIPT) -> int:
    validate_remotes(remotes)
    root = Path(root).expanduser().absolute()
    private_directory(root)
    root = root.resolve(strict=True)
    data = root / 'data'
    private_directory(data)
    # Same lock as omega_node.supervise; do not truncate or remove an existing lock.
    fd = os.open(root / '.node.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    if fd < 10:
        try:
            inherited = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10)
        finally:
            os.close(fd)
        fd = inherited
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise ValueError('Unsafe mobile node lock')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        private_directory(root)
        private_directory(data)
        current = (root / '.node.lock').lstat()
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('Mobile node lock changed')
        ensure_quiescent(root)
        # Inherit the locked descriptor so the backup stays protected even if
        # this parent dies while the backup shell is still running.
        result = subprocess.run(['bash', str(script), str(data), *remotes],
                                pass_fds=(fd,), check=False)
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    finally:
        os.close(fd)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.home() / 'omega-node')
    parser.add_argument('remotes', nargs='+', help='Existing rclone crypt aliases, each with a path')
    args = parser.parse_args(argv)
    try:
        return run(args.root, args.remotes)
    except BlockingIOError:
        print('Stop the mobile node before starting an offline backup.', file=sys.stderr)
        return 75
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print('Mobile backup failed: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
