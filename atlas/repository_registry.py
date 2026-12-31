"""Canonical repository registry for the U7 integration gate.

This module is deliberately metadata-only.  It never clones, executes, or
writes to a listed repository.  Values that cannot be established from the
available repository metadata are represented as ``UNVERIFIED`` rather than
being guessed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA = "omega.server.repository_registry.v2"
UNVERIFIED = "UNVERIFIED"
LIFECYCLE = (
    "REPOSITORY_DISCOVERED",
    "METADATA_VERIFIED",
    "SOURCE_VERIFIED",
    "CONTRACT_TESTED",
    "INTEGRATED",
    "RELEASE_QUALIFIED",
)


class LifecycleError(ValueError):
    """Raised when a repository tries to skip or reverse a lifecycle gate."""

_GITHUB = "https://github.com/"
_HEADS = {
    "mojealterego/Digital-Life": ("main", "private", "d15adb82d90b9527b24eb17f9637fc268f099c58"),
    "mojealterego/Knowledge-projects": ("main", "private", "f4534ce8379c7578f533a569479c3c0ffed33421"),
    "mojealterego/ocaf-runtime": ("main", "public", "ae7d806f931ea2d9ca5c4a5c2d168979887481f7"),
    "mojealterego/Omnitemporal-memory": ("main", "private", "6b06e8a14f8697041fab0c503cc34d4c706aca79"),
    "mojealterego/New-Math-Engine": ("main", "private", "811fc437a06856b697d02e7495e69a96f249101d"),
    "mojealterego/Synapse": ("main", "public", "424847f102499129ca5ce2c2cde7775a2f5a549a"),
    "mojealterego/Cisza": ("main", "public", "362b22c8afadd538940005437e5774ab12653417"),
    "mojealterego/Nem-master": ("main", "public", "7e556ec0b81cacefb8276d2a9e94c5a163389aa4"),
    "mojealterego/AdultCam-Omega-": ("main", "public", "cd8471d96a650ac0b1d284a58733bca1539e8c58"),
    "mojealterego/omega-x-neuromesh": ("main", "public", "11651780a96eac458eaae3113f439bfe14b80e05"),
    "mojealterego/Problemy-milenijne": ("main", "private", "fd2ef4a85021c637e941207f5926583e1ec1dfc3"),
    "mojealterego/Matematyka": ("main", "private", "21e0b0cca1191a8e4b40b3df8da961edb91c1977"),
    "mojealterego/ToolNeuron": ("re-write", "public", "5df5f8eaa1f199d6920ebe5cdd30cdf0db37f290"),
    "mojealterego/Agent-God-Level-Omega": ("main", "public", "2e57235f0df11ef6027582f352cd90fc2905c23d"),
    "mojealterego/MCP-Server-Eleven-Labs": ("main", "private", "8931ed955b5d3d6d3b3c628cf28a872ea95a4e96"),
}


def _unverified() -> dict[str, Any]:
    return {"status": UNVERIFIED, "items": []}


def build_registry(source: Path | None = None) -> dict[str, Any]:
    source = source or Path(__file__).parents[1] / "catalog" / "server_ultra_repositories.json"
    catalog = json.loads(source.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = []
    for item in catalog["repositories"]:
        path = item["path"]
        host = item["host"]
        default_branch, visibility, head_sha = _HEADS.get(path, (None, None, None))
        entries.append({
            "id": item["id"],
            "canonical_url": f"{_GITHUB}{path}" if host == "github.com" else f"https://{host}/{path}",
            "host": host,
            "owner": path.split("/", 1)[0],
            "name": path.split("/", 1)[1],
            "path": path,
            "role": item.get("role"),
            "default_branch": default_branch or UNVERIFIED,
            "visibility": visibility or UNVERIFIED,
            "head_sha": head_sha or UNVERIFIED,
            "license": _unverified(),
            "dependencies": _unverified(),
            "version": _unverified(),
            "source_status": "METADATA_VERIFIED" if head_sha else item.get("status", UNVERIFIED).upper(),
            "lifecycle_status": "METADATA_VERIFIED" if head_sha else "REPOSITORY_DISCOVERED",
            "lifecycle_history": [],
        })
    return {"schema": SCHEMA, "repositories": entries}


def validate_registry(registry: dict[str, Any]) -> None:
    if registry.get("schema") != SCHEMA:
        raise ValueError("unsupported repository registry schema")
    seen: set[str] = set()
    required = {"id", "canonical_url", "host", "owner", "name", "path", "default_branch", "visibility", "head_sha", "license", "dependencies", "version", "source_status", "lifecycle_status", "lifecycle_history"}
    for entry in registry.get("repositories", []):
        missing = required - entry.keys()
        if missing:
            raise ValueError(f"missing registry fields for {entry.get('path')}: {sorted(missing)}")
        if entry["path"] in seen:
            raise ValueError(f"duplicate repository path: {entry['path']}")
        seen.add(entry["path"])
        if entry["lifecycle_status"] not in LIFECYCLE or not isinstance(entry["lifecycle_history"], list):
            raise ValueError(f"invalid lifecycle state for {entry['path']}")
        if not entry["canonical_url"].startswith(("https://github.com/", "https://gitlab.com/")):
            raise ValueError(f"unsupported canonical URL: {entry['canonical_url']}")
        for field in ("license", "dependencies", "version"):
            value = entry[field]
            if not isinstance(value, dict) or value.get("status") not in {"VERIFIED", UNVERIFIED}:
                raise ValueError(f"invalid {field} status for {entry['path']}")


def advance_lifecycle(entry: dict[str, Any], target: str, evidence: dict[str, Any]) -> dict[str, Any]:
    """Advance exactly one lifecycle gate with non-empty, auditable evidence."""
    current = entry.get("lifecycle_status")
    if current not in LIFECYCLE or target not in LIFECYCLE:
        raise LifecycleError("unknown lifecycle state")
    if LIFECYCLE.index(target) != LIFECYCLE.index(current) + 1:
        raise LifecycleError(f"cannot advance {current} directly to {target}")
    if not isinstance(evidence, dict) or not evidence or any(value in (None, "") for value in evidence.values()):
        raise LifecycleError("transition evidence must be a non-empty object without empty values")
    updated = dict(entry)
    updated["lifecycle_status"] = target
    updated["lifecycle_history"] = [*entry.get("lifecycle_history", []), {
        "from": current,
        "to": target,
        "evidence": dict(evidence),
    }]
    return updated

