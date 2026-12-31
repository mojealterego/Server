"""Fail-closed release gate binding source, tests, package and approval."""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "omega.server.release_gate.v1"
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA64 = re.compile(r"^[0-9a-f]{64}$")


class ReleaseGateError(ValueError):
    """Raised when any release binding is missing or inconsistent."""


def sha256_file(path: Path) -> str:
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ReleaseGateError("package must be a regular file")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_sha(value: Any, pattern: re.Pattern[str], field: str) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ReleaseGateError(f"invalid {field}")
    return value


def _check_report(report: Any) -> dict[str, Any]:
    if not isinstance(report, dict) or report.get("status") != "PASS":
        raise ReleaseGateError("test report is not PASS")
    for field in ("tests", "failures", "errors"):
        if type(report.get(field)) is not int or report[field] < 0:
            raise ReleaseGateError(f"invalid test report field: {field}")
    if report["tests"] <= 0 or report["failures"] != 0 or report["errors"] != 0:
        raise ReleaseGateError("test report contains failures or no tests")
    return copy.deepcopy(report)


def _check_approval(value: Any) -> dict[str, Any]:
    required = {"approval_id", "actor", "scope", "decision", "recorded_at"}
    if not isinstance(value, dict) or not required.issubset(value) or value["decision"] != "APPROVED":
        raise ReleaseGateError("invalid approval record")
    if any(not isinstance(value[k], str) or not value[k].strip() for k in required):
        raise ReleaseGateError("approval record contains empty fields")
    return copy.deepcopy(value)


def build_release_gate(*, commit_sha: str, test_report: dict[str, Any], source_fingerprint: str,
                       package_checksum: str, approval_record: dict[str, Any],
                       clean_checkout: bool = True) -> dict[str, Any]:
    if type(clean_checkout) is not bool or not clean_checkout:
        raise ReleaseGateError("release must originate from a clean checkout")
    gate = {"schema": SCHEMA, "status": "RELEASE_QUALIFIED",
            "commit_sha": _check_sha(commit_sha, SHA40, "commit_sha"),
            "test_report": _check_report(test_report),
            "source_fingerprint": _check_sha(source_fingerprint, SHA64, "source_fingerprint"),
            "package_checksum": _check_sha(package_checksum, SHA64, "package_checksum"),
            "approval_record": _check_approval(approval_record),
            "signature_status": "NOT_SIGNED_INDEPENDENTLY"}
    return copy.deepcopy(gate)


def verify_release_gate(gate: dict[str, Any], *, commit_sha: str, test_report: dict[str, Any],
                        source_fingerprint: str, package_checksum: str,
                        approval_record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(gate, dict) or gate.get("schema") != SCHEMA:
        raise ReleaseGateError("unsupported release gate schema")
    expected = build_release_gate(commit_sha=commit_sha, test_report=test_report,
                                 source_fingerprint=source_fingerprint,
                                 package_checksum=package_checksum,
                                 approval_record=approval_record,
                                 clean_checkout=True)
    actual_bytes = json.dumps(gate, sort_keys=True, separators=(",", ":")).encode()
    expected_bytes = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
    if not hmac.compare_digest(hashlib.sha256(actual_bytes).digest(), hashlib.sha256(expected_bytes).digest()):
        raise ReleaseGateError("release gate binding mismatch")
    return {"status": "PASS", "schema": SCHEMA, "commit_sha": commit_sha,
            "package_checksum": package_checksum, "approval_id": approval_record["approval_id"]}
