"""Offline-first artifact pinning and region-index validation for the HCP pipeline.

This module never downloads data. It verifies operator-staged source files against
explicit SHA-256 pins and checks a separately pinned region-index sidecar. A valid
sidecar is structural evidence, not independent proof that its labels came from
the source artifact.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Any, Mapping


ARTIFACT_REQUIREMENTS_SCHEMA = "omega.hcp_artifact_requirements.v1"
REGION_CATALOG_SCHEMA = "omega.hcp_region_catalog.v1"
MAX_CATALOG_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_ARTIFACT_BYTES = 2 * 1024 * 1024 * 1024


class HCPArtifactError(ValueError):
    """Raised when an HCP source artifact or its region index cannot be trusted."""


@dataclass(frozen=True)
class ArtifactRequirement:
    artifact_id: str
    role: str
    expected_region_count: int
    source_family: str
    required: bool
    standard_atlas: bool
    hemisphere_counts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class VerifiedArtifact:
    artifact_id: str
    role: str
    region_count: int
    sha256: str
    size_bytes: int
    catalog_sha256: str
    region_labels: tuple[str, ...] = ()


ARTIFACT_REQUIREMENTS = (
    ArtifactRequirement(
        "hcp-mmp1.0-cortical-core", "cortical_core", 360,
        "HCP-MMP1.0", True, True, (("L", 180), ("R", 180)),
    ),
    ArtifactRequirement(
        "super-brain-custom-cortical-extension", "custom_cortical_extension", 47,
        "Super-Brain custom extension", False, False,
    ),
    ArtifactRequirement(
        "super-brain-subcortical-extension", "subcortical_extension", 47,
        "Operator-supplied subcortical extension", True, False,
    ),
    ArtifactRequirement(
        "hcp-tractography-454-connectome", "tractography_source", 454,
        "Operator-supplied HCP tractography", True, False,
    ),
)


def artifact_requirements_manifest() -> dict[str, Any]:
    """Return explicit staging requirements without inventing URLs or digests."""
    return {
        "schema": ARTIFACT_REQUIREMENTS_SCHEMA,
        "status": "BLOCKED_ARTIFACTS_NOT_STAGED",
        "download_policy": "MANUAL_OR_AUTHORIZED_STAGING_ONLY",
        "artifacts": [
            {
                **asdict(item),
                "hemisphere_counts": dict(item.hemisphere_counts),
                "expected_sha256": None,
                "staged_path": None,
                "status": "NOT_STAGED",
            }
            for item in ARTIFACT_REQUIREMENTS
        ],
        "limitations": [
            "No atlas or tractography bytes are bundled by this repository.",
            "A custom 47-region cortical extension is not part of standard HCP-MMP1.0.",
            "The 47-region subcortical extension requires its own source and digest.",
            "A region-index sidecar must be separately pinned and structurally validated.",
            "A valid sidecar is not independent proof of source-label correspondence.",
        ],
    }


def _sha256_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise HCPArtifactError(f"{field} must be a 64-character SHA-256 digest")
    lowered = value.lower()
    if any(char not in "0123456789abcdef" for char in lowered):
        raise HCPArtifactError(f"{field} must be a hexadecimal SHA-256 digest")
    return lowered


def _read_pinned_file(
    path: str | os.PathLike[str],
    *,
    max_bytes: int,
    retain_bytes: bool,
) -> tuple[bytes | None, str, int]:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise HCPArtifactError("max_bytes must be a positive integer")
    try:
        flags = (
            os.O_RDONLY
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        descriptor = os.open(os.fspath(path), flags)
    except OSError as exc:
        raise HCPArtifactError("Artifact cannot be opened safely") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise HCPArtifactError("Artifact must be a regular file")
        if before.st_size < 0 or before.st_size > max_bytes:
            raise HCPArtifactError("Artifact exceeds the configured byte limit")
        digest = hashlib.sha256()
        chunks: list[bytes] | None = [] if retain_bytes else None
        total = 0
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HCPArtifactError("Artifact grew beyond the configured byte limit")
                digest.update(chunk)
                if chunks is not None:
                    chunks.append(chunk)
        after = os.fstat(descriptor)
        if (
            before.st_dev != after.st_dev
            or before.st_ino != after.st_ino
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or total != after.st_size
        ):
            raise HCPArtifactError("Artifact changed while it was being verified")
        return (b"".join(chunks) if chunks is not None else None), digest.hexdigest(), total
    finally:
        os.close(descriptor)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HCPArtifactError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise HCPArtifactError(f"Non-standard JSON numeric constant is not accepted: {value}")


def _load_region_catalog(
    path: str | os.PathLike[str],
    *,
    expected_catalog_sha256: str,
) -> tuple[dict[str, Any], str]:
    expected = _sha256_text(expected_catalog_sha256, "expected_catalog_sha256")
    raw, observed, _size = _read_pinned_file(
        path, max_bytes=MAX_CATALOG_BYTES, retain_bytes=True
    )
    if raw is None:
        raise HCPArtifactError("Region catalog bytes were not retained")
    if observed != expected:
        raise HCPArtifactError("Region catalog SHA-256 does not match the supplied pin")
    try:
        document = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise HCPArtifactError("Region catalog is not valid UTF-8 JSON") from exc
    if not isinstance(document, dict):
        raise HCPArtifactError("Region catalog root must be a JSON object")
    return document, observed


def verify_artifact_bundle(
    requirement: ArtifactRequirement,
    artifact_path: str | os.PathLike[str],
    region_catalog_path: str | os.PathLike[str],
    *,
    expected_artifact_sha256: str,
    expected_catalog_sha256: str,
    max_artifact_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
) -> VerifiedArtifact:
    """Verify raw artifact bytes and an independently pinned region-index sidecar."""
    if not isinstance(requirement, ArtifactRequirement):
        raise HCPArtifactError("A declared ArtifactRequirement is required")
    artifact_expected = _sha256_text(expected_artifact_sha256, "expected_artifact_sha256")
    _raw, artifact_digest, artifact_size = _read_pinned_file(
        artifact_path, max_bytes=max_artifact_bytes, retain_bytes=False
    )
    if artifact_digest != artifact_expected:
        raise HCPArtifactError("Source artifact SHA-256 does not match the supplied pin")

    catalog, catalog_digest = _load_region_catalog(
        region_catalog_path, expected_catalog_sha256=expected_catalog_sha256
    )
    if catalog.get("schema") != REGION_CATALOG_SCHEMA:
        raise HCPArtifactError("Unsupported region catalog schema")
    if catalog.get("artifact_id") != requirement.artifact_id:
        raise HCPArtifactError("Region catalog artifact_id does not match the requirement")
    if catalog.get("source_artifact_sha256") != artifact_digest:
        raise HCPArtifactError("Region catalog does not bind to the verified source artifact")
    regions = catalog.get("regions")
    if not isinstance(regions, list) or len(regions) != requirement.expected_region_count:
        raise HCPArtifactError(
            f"Region catalog must contain exactly {requirement.expected_region_count} regions"
        )

    identifiers: set[int] = set()
    labels: set[str] = set()
    hemisphere_counts: dict[str, int] = {}
    region_labels_by_id: dict[int, str] = {}
    for index, region in enumerate(regions):
        if not isinstance(region, Mapping):
            raise HCPArtifactError(f"regions[{index}] must be an object")
        region_id = region.get("id")
        label = region.get("label")
        if type(region_id) is not int or region_id < 0 or region_id in identifiers:
            raise HCPArtifactError("Region IDs must be unique non-negative integers")
        if not isinstance(label, str) or not label.strip():
            raise HCPArtifactError("Every region must have a non-empty label")
        normalized_label = label.strip().casefold()
        if normalized_label in labels:
            raise HCPArtifactError("Region labels must be unique within an artifact")
        identifiers.add(region_id)
        labels.add(normalized_label)
        region_labels_by_id[region_id] = label.strip()

        if requirement.role == "cortical_core":
            if region.get("kind") != "cortical":
                raise HCPArtifactError("HCP-MMP1.0 core regions must be cortical")
            hemisphere = region.get("hemisphere")
            if hemisphere not in ("L", "R"):
                raise HCPArtifactError("HCP-MMP1.0 core regions require hemisphere L or R")
            hemisphere_counts[hemisphere] = hemisphere_counts.get(hemisphere, 0) + 1
        elif requirement.role == "custom_cortical_extension":
            if region.get("kind") != "cortical":
                raise HCPArtifactError("Custom cortical extension regions must be cortical")
        elif requirement.role == "subcortical_extension":
            if region.get("kind") != "subcortical":
                raise HCPArtifactError("Subcortical extension regions must be subcortical")
        elif requirement.role == "tractography_source":
            expected_kind = "cortical" if region_id < 407 else "subcortical"
            expected_group = (
                "HCP-MMP1.0" if region_id < 360
                else "custom_cortical_extension" if region_id < 407
                else "subcortical_extension"
            )
            if region.get("kind") != expected_kind or region.get("source_group") != expected_group:
                raise HCPArtifactError(
                    "Tractography source index must preserve the 360+47+47 source-group partition"
                )
        else:
            raise HCPArtifactError("Unknown artifact role")

    if identifiers != set(range(requirement.expected_region_count)):
        raise HCPArtifactError("Region IDs must form a contiguous zero-based range")
    if requirement.hemisphere_counts and hemisphere_counts != dict(requirement.hemisphere_counts):
        raise HCPArtifactError("HCP-MMP1.0 core must contain 180 left and 180 right regions")

    return VerifiedArtifact(
        artifact_id=requirement.artifact_id,
        role=requirement.role,
        region_count=len(regions),
        sha256=artifact_digest,
        size_bytes=artifact_size,
        catalog_sha256=catalog_digest,
        region_labels=tuple(region_labels_by_id[index] for index in range(len(regions))),
    )


def verify_artifact_set(
    verified: Mapping[str, VerifiedArtifact],
    *,
    include_custom_cortical_extension: bool,
) -> dict[str, Any]:
    """Check that the required verified artifacts form the selected 407/454 profile."""
    if not isinstance(verified, Mapping):
        raise HCPArtifactError("verified artifacts must be a mapping")
    required_ids = {
        "hcp-mmp1.0-cortical-core",
        "super-brain-subcortical-extension",
    }
    if include_custom_cortical_extension:
        required_ids.update({
            "super-brain-custom-cortical-extension",
            "hcp-tractography-454-connectome",
        })
    if set(verified) != required_ids:
        raise HCPArtifactError("Verified artifact set does not match the selected atlas profile")
    expected = {
        "hcp-mmp1.0-cortical-core": (360, "cortical_core"),
        "super-brain-subcortical-extension": (47, "subcortical_extension"),
        "super-brain-custom-cortical-extension": (47, "custom_cortical_extension"),
        "hcp-tractography-454-connectome": (454, "tractography_source"),
    }
    for artifact_id, item in verified.items():
        if not isinstance(item, VerifiedArtifact) or item.artifact_id != artifact_id:
            raise HCPArtifactError("Verified artifact mapping contains an invalid entry")
        expected_count, expected_role = expected[artifact_id]
        if item.region_count != expected_count or item.role != expected_role:
            raise HCPArtifactError("Verified artifact role/count does not match the atlas profile")
    return {
        "status": "ARTIFACT_SET_VERIFIED",
        "profile": "HCP-MMP1.0-360+CUSTOM-CORTICAL-47+SUBCORTICAL-47"
        if include_custom_cortical_extension else "HCP-MMP1.0-360+SUBCORTICAL-47",
        "cortical_regions": 407 if include_custom_cortical_extension else 360,
        "subcortical_regions": 47,
        "total_regions": 454 if include_custom_cortical_extension else 407,
        "artifact_sha256": {
            artifact_id: verified[artifact_id].sha256
            for artifact_id in sorted(required_ids)
        },
        "region_catalog_sha256": {
            artifact_id: verified[artifact_id].catalog_sha256
            for artifact_id in sorted(required_ids)
        },
        "tractography_sha256": (
            verified["hcp-tractography-454-connectome"].sha256
            if include_custom_cortical_extension else None
        ),
        "source_label_attestation": "STRUCTURAL_ONLY_NOT_INDEPENDENTLY_ATTESTED",
    }



def verify_connectome_artifact_binding(connectome: Any, artifact_profile: Mapping[str, Any]) -> dict[str, Any]:
    """Bind the production graph pins, ordered labels and source groups to verified artifacts."""
    if not isinstance(artifact_profile, Mapping):
        raise HCPArtifactError("Verified artifact profile must be an object")
    if (
        artifact_profile.get("status") != "ARTIFACT_SET_VERIFIED"
        or artifact_profile.get("profile")
        != "HCP-MMP1.0-360+CUSTOM-CORTICAL-47+SUBCORTICAL-47"
        or artifact_profile.get("total_regions") != 454
    ):
        raise HCPArtifactError("A verified 454-region artifact profile is required")

    pins = artifact_profile.get("artifact_sha256")
    records = artifact_profile.get("verified_artifacts")
    if not isinstance(pins, Mapping) or not isinstance(records, Mapping):
        raise HCPArtifactError("Verified artifact profile is missing hashes or region indexes")
    required_ids = (
        "hcp-mmp1.0-cortical-core",
        "super-brain-custom-cortical-extension",
        "super-brain-subcortical-extension",
        "hcp-tractography-454-connectome",
    )
    if set(pins) != set(required_ids) or set(records) != set(required_ids):
        raise HCPArtifactError("Verified artifact profile does not contain exactly four source artifacts")

    provenance = getattr(connectome, "provenance", None)
    if provenance is None:
        raise HCPArtifactError("Connectome provenance is required")
    pin_fields = {
        "hcp-mmp1.0-cortical-core": "atlas_core_sha256",
        "super-brain-custom-cortical-extension": "cortical_extension_sha256",
        "super-brain-subcortical-extension": "subcortical_extension_sha256",
        "hcp-tractography-454-connectome": "source_artifact_sha256",
    }
    for artifact_id, field in pin_fields.items():
        if getattr(provenance, field, None) != pins[artifact_id]:
            raise HCPArtifactError(f"Connectome provenance pin mismatch for {artifact_id}")
    if artifact_profile.get("tractography_sha256") != pins["hcp-tractography-454-connectome"]:
        raise HCPArtifactError("Tractography pin is inconsistent within the verified artifact profile")

    expected_counts = {
        "hcp-mmp1.0-cortical-core": 360,
        "super-brain-custom-cortical-extension": 47,
        "super-brain-subcortical-extension": 47,
        "hcp-tractography-454-connectome": 454,
    }
    labels_by_id: dict[str, list[str]] = {}
    for artifact_id, expected_count in expected_counts.items():
        record = records[artifact_id]
        if not isinstance(record, Mapping) or record.get("region_count") != expected_count:
            raise HCPArtifactError(f"Region-index count mismatch for {artifact_id}")
        labels = record.get("region_labels")
        if (
            not isinstance(labels, list)
            or len(labels) != expected_count
            or any(not isinstance(label, str) or not label.strip() for label in labels)
        ):
            raise HCPArtifactError(f"Region-index labels are incomplete for {artifact_id}")
        labels_by_id[artifact_id] = labels

    nodes = getattr(connectome, "nodes", None)
    if not isinstance(nodes, (list, tuple)) or len(nodes) != 454:
        raise HCPArtifactError("Production connectome must contain exactly 454 ordered nodes")
    node_labels = [getattr(node, "label", None) for node in nodes]
    if node_labels != labels_by_id["hcp-tractography-454-connectome"]:
        raise HCPArtifactError("Connectome node labels/order do not match the pinned tractography region index")
    partitions = (
        (0, 360, "HCP-MMP1.0", "hcp-mmp1.0-cortical-core"),
        (360, 407, "custom_cortical_extension", "super-brain-custom-cortical-extension"),
        (407, 454, "subcortical_extension", "super-brain-subcortical-extension"),
    )
    for start, end, source_group, artifact_id in partitions:
        segment = nodes[start:end]
        if [node.label for node in segment] != labels_by_id[artifact_id]:
            raise HCPArtifactError(f"Connectome labels differ from the pinned region catalog for {artifact_id}")
        if any(getattr(node, "source_group", None) != source_group for node in segment):
            raise HCPArtifactError(f"Connectome source_group partition is invalid for {artifact_id}")

    return {
        "status": "CONNECTOME_SOURCE_BINDING_PASS",
        "node_count": len(nodes),
        "source_artifact_hashes_matched": True,
        "region_catalog_labels_matched": True,
        "source_group_partition_matched": True,
        "source_label_attestation": "STRUCTURAL_ONLY_NOT_INDEPENDENTLY_ATTESTED",
        "tractography_payload_sha256": pins["hcp-tractography-454-connectome"],
        "region_catalog_sha256": artifact_profile.get("region_catalog_sha256"),
    }
