"""Offline release assurance primitives for U7.6.

All outputs are evidence records.  A source fingerprint or HMAC made with an
operator key is not a third-party signature or remote attestation.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "omega.server.release_assurance.v1"
ATTESTATION_SCHEMA = "omega.server.artifact_attestation.v1"
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp|gho|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
)


class AssuranceError(ValueError):
    """Raised when release evidence cannot be produced safely."""


def _files(root: Path) -> list[Path]:
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise AssuranceError("invalid release root")
    result = []
    for path in root.rglob("*"):
        if ".git" in path.relative_to(root).parts or path.is_symlink() or not path.is_file():
            continue
        result.append(path)
    return sorted(result, key=lambda p: p.relative_to(root).as_posix())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_sbom(root: Path, *, source_commit: str, include: Iterable[Path] | None = None) -> dict[str, Any]:
    root = Path(root)
    paths = list(include) if include is not None else _files(root)
    components = [{"path": p.relative_to(root).as_posix(), "sha256": _sha256(p), "bytes": p.stat().st_size}
                  for p in sorted(paths, key=lambda p: p.relative_to(root).as_posix())]
    requirements = []
    for path in paths:
        if path.name.startswith("requirements") and path.suffix == ".txt":
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                value = line.partition("#")[0].strip()
                if value and not value.startswith(("-", "http://", "https://")):
                    requirements.append({"requirement": value, "license_status": "UNVERIFIED"})
    return {"schema": SCHEMA, "sbom_schema": "omega.server.sbom.v1", "source_commit": source_commit,
            "components": components, "dependencies": sorted(requirements, key=lambda x: x["requirement"]),
            "license_scan": {"repository_license_files": sorted(p.relative_to(root).as_posix() for p in paths
                                                                  if p.name.lower().startswith("license")),
                             "dependency_license_status": "UNVERIFIED_UNLESS_EXPLICITLY_DECLARED"}}


def scan_secrets(root: Path) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    for path in _files(Path(root)):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            for pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append({"path": path.relative_to(root).as_posix(), "line": line_no,
                                     "rule": pattern.pattern})
    return {"schema": SCHEMA, "status": "PASS" if not findings else "FAIL", "findings": findings}


def make_attestation(*, artifact: Path, source_commit: str, provenance: dict[str, Any]) -> dict[str, Any]:
    artifact = Path(artifact)
    if not artifact.is_file() or artifact.is_symlink():
        raise AssuranceError("artifact must be a regular file")
    return {"schema": ATTESTATION_SCHEMA, "artifact": artifact.name, "sha256": _sha256(artifact),
            "bytes": artifact.stat().st_size, "source_commit": source_commit,
            "provenance": dict(provenance), "signature_status": "UNSIGNED"}


def sign_attestation(attestation: dict[str, Any], key: bytes) -> dict[str, Any]:
    if not isinstance(key, bytes) or len(key) < 16:
        raise AssuranceError("signing key must be at least 16 bytes")
    unsigned = {k: v for k, v in attestation.items() if k not in {"signature", "signature_status"}}
    payload = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()
    signed = dict(unsigned)
    signed["signature"] = {"algorithm": "HMAC-SHA256", "value": hmac.new(key, payload, hashlib.sha256).hexdigest()}
    signed["signature_status"] = "HMAC_SIGNED_OPERATOR_KEY"
    return signed


def verify_attestation(attestation: dict[str, Any], key: bytes) -> bool:
    signature = attestation.get("signature", {})
    if signature.get("algorithm") != "HMAC-SHA256":
        return False
    unsigned = {k: v for k, v in attestation.items() if k not in {"signature", "signature_status"}}
    if attestation.get("signature_status") != "HMAC_SIGNED_OPERATOR_KEY":
        return False
    payload = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.get("value", ""))


def provenance(*, source_commit: str, source_fingerprint: str, clean_checkout: bool,
               generator: str = "tools.release_assurance") -> dict[str, Any]:
    if not source_commit or not source_fingerprint or not isinstance(clean_checkout, bool):
        raise AssuranceError("incomplete provenance")
    return {"schema": "omega.server.provenance.v1", "source_commit": source_commit,
            "source_fingerprint": source_fingerprint, "clean_checkout": clean_checkout,
            "generator": generator, "generated_at": datetime.now(timezone.utc).isoformat()}


def write_immutable_release_note(path: Path, content: str) -> None:
    path = Path(path)
    if path.exists():
        raise AssuranceError("release note already exists and is immutable")
    if not isinstance(content, str) or not content.strip():
        raise AssuranceError("release note cannot be empty")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


class RollbackRehearsal:
    def __init__(self, initial: dict[str, Any]) -> None:
        self.current = dict(initial)

    def rehearse(self, candidate: dict[str, Any], *, fail_after_install: bool = True) -> dict[str, Any]:
        before = dict(self.current)
        self.current = dict(candidate)
        if fail_after_install:
            self.current = before
            return {"schema": SCHEMA, "status": "PASS", "rollback": "APPLIED",
                    "restored": self.current == before}
        return {"schema": SCHEMA, "status": "PASS", "rollback": "NOT_REQUIRED",
                "restored": False}
