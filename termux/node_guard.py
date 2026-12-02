#!/usr/bin/env python3
"""Durable fail-closed supervisor marker. Call only under the node flock."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import stat

MARKER = '.node-active'
BOOT_ID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}')


def boot_id() -> str | None:
    try:
        value = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
    except (OSError, UnicodeError):
        return None
    return value if BOOT_ID.fullmatch(value) else None


def private_root(root: Path) -> None:
    st = root.lstat()
    if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid()
            or stat.S_IMODE(st.st_mode) != 0o700):
        raise ValueError('Node guard requires an owner-private non-symlink root')


@contextmanager
def locked(root: Path):
    private_root(root)
    path = root / '.node.lock'
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise ValueError('Unsafe node lock')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('An OMEGA node is already active or backup is running') from exc
        current = path.lstat()
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('Node lock changed')
        yield
    finally:
        os.close(fd)


def sync_directory(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def remove_marker(root: Path, expected: os.stat_result) -> None:
    path = root / MARKER
    actual = path.lstat()
    if (actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino):
        raise RuntimeError('Node marker changed; refusing cleanup')
    path.unlink()
    sync_directory(root)


def ensure_quiescent(root: Path) -> None:
    private_root(root)
    try:
        fd = os.open(root / MARKER, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError('Unsafe node marker')
        value = stream.read(80).decode('ascii')
    if value != '-\n' and (not value.endswith('\n') or not BOOT_ID.fullmatch(value[:-1])):
        raise ValueError('Invalid node marker; refusing to assume quiescence')
    current = boot_id()
    if current is None or value == '-\n' or value[:-1] == current:
        raise RuntimeError('Unclean node shutdown or active node; reboot before recovery')
    # A different kernel boot ID proves processes from the previous boot are gone.
    remove_marker(root, info)


@contextmanager
def running(root: Path):
    ensure_quiescent(root)
    fd = os.open(root / MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        info = os.fstat(stream.fileno())
        stream.write(((boot_id() or '-') + '\n').encode('ascii'))
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(root)
    cleaned = False

    def mark_clean() -> None:
        nonlocal cleaned
        cleaned = True

    # An exception preserves the marker unless the caller has explicitly
    # confirmed that all managed resources have already closed successfully.
    try:
        yield mark_clean
    except BaseException:
        if cleaned:
            remove_marker(root, info)
        raise
    else:
        remove_marker(root, info)
