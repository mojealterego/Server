"""Fail-closed admission policy for PHASESHIFT workflow artifact export."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
from typing import Any

SCHEMA = "omega.atlas.replication-remote-policy.v1"
MAX_POLICY_BYTES = 64 * 1024
_REMOTE = re.compile(
    r"[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z"
)


class ExportPolicyError(ValueError):
    """Artifact export is not authorized by its verified workflow policy."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ExportPolicyError("Duplicate JSON field in remote trust policy.")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise ExportPolicyError("Non-finite JSON values are not permitted.")


def _read_private_policy(path: Path) -> dict[str, Any]:
    path = Path(path)
    try:
        parent = path.parent.lstat()
        if (
            not stat.S_ISDIR(parent.st_mode)
            or parent.st_uid != os.getuid()
            or parent.st_mode & 0o077
        ):
            raise ExportPolicyError("Remote trust policy parent must be owner-private (0700).")
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
        )
    except ExportPolicyError:
        raise
    except OSError as exc:
        raise ExportPolicyError("Remote trust policy could not be opened safely.") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or before.st_nlink != 1
            or before.st_mode & 0o077
            or before.st_size > MAX_POLICY_BYTES
        ):
            raise ExportPolicyError("Remote trust policy must be a bounded owner-private regular file.")
        raw = bytearray()
        while len(raw) <= MAX_POLICY_BYTES:
            chunk = os.read(descriptor, min(65536, MAX_POLICY_BYTES + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(descriptor)
        if len(raw) > MAX_POLICY_BYTES:
            raise ExportPolicyError("Remote trust policy exceeds its size limit.")
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            raise ExportPolicyError("Remote trust policy changed while being read.")
    finally:
        os.close(descriptor)

    try:
        value = json.loads(
            bytes(raw).decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ExportPolicyError("Invalid remote trust policy JSON.") from exc
    if not isinstance(value, dict) or set(value) != {"schema", "remotes"}:
        raise ExportPolicyError("Invalid remote trust policy structure.")
    if value["schema"] != SCHEMA or not isinstance(value["remotes"], dict):
        raise ExportPolicyError("Unsupported remote trust policy schema.")
    remotes = value["remotes"]
    if not 1 <= len(remotes) <= 8:
        raise ExportPolicyError("Remote trust policy must contain 1..8 remotes.")
    for root, trust in remotes.items():
        if not isinstance(root, str) or len(root) > 512 or _REMOTE.fullmatch(root) is None:
            raise ExportPolicyError("Invalid remote root in trust policy.")
        if trust not in ("trusted", "untrusted"):
            raise ExportPolicyError("Remote trust must be trusted or untrusted.")
    return remotes


def authorize_export(
    lease_store: Any,
    artifact_sha256: str,
    replicas: list[Any],
    *,
    remote_policy: Path | None = None,
) -> dict[str, Any]:
    """Authorize an exact completed artifact for the exact configured remote set.

    local_only is never remotely exported. trusted_only needs an owner-private
    policy that marks every selected exact remote root as trusted. any requires
    only the explicit CLI export confirmation.
    """
    provenance = lease_store.export_privacy(artifact_sha256)
    privacy = provenance.get("privacy")
    roots = [getattr(replica, "root", None) for replica in replicas]
    if not replicas or any(not isinstance(root, str) or _REMOTE.fullmatch(root) is None for root in roots):
        raise ExportPolicyError("Invalid or empty replica destination set.")
    if len(set(roots)) != len(roots):
        raise ExportPolicyError("Duplicate replica destinations are not permitted.")

    if privacy == "local_only":
        raise ExportPolicyError("local_only artifact cannot be exported to a remote replica.")
    if privacy == "any":
        return {**provenance, "authorized_remotes": roots, "remote_trust": "not_required"}
    if privacy != "trusted_only":
        raise ExportPolicyError("Unknown workflow privacy classification.")
    if remote_policy is None:
        raise ExportPolicyError("trusted_only export requires an explicit remote trust policy.")

    trust = _read_private_policy(remote_policy)
    if set(trust) != set(roots):
        raise ExportPolicyError("Remote trust policy must exactly match the selected remote roots.")
    untrusted = [root for root in roots if trust[root] != "trusted"]
    if untrusted:
        raise ExportPolicyError("trusted_only artifact includes an untrusted remote destination.")
    return {**provenance, "authorized_remotes": roots, "remote_trust": "trusted"}
