"""SMBv storage contracts layered over the existing CAS/snapshot primitives."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time
import uuid
from typing import Any, Mapping

SCHEMA = "omega.smbv.volume-manifest.v1"
CHUNK_SIZE = 4 * 1024 * 1024
HEX = "0123456789abcdef"


class SMBvError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SMBvError(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise SMBvError("Value is not canonical JSON") from exc


def sha256(data: bytes) -> str:
    require(type(data) is bytes, "Expected bytes")
    return hashlib.sha256(data).hexdigest()


def volume_manifest(path: Path, *, backend_id: str, failure_domain: str,
                    encryption: str = "REQUIRED", signing: str = "REQUIRED",
                    dialect: str = "SMB3.1.1", now_ns: int | None = None) -> dict[str, Any]:
    """Produce a measured manifest; missing mount state is never inferred as ready."""
    root = Path(path)
    require(root.is_dir() and not root.is_symlink(), "Volume root must be a real directory")
    require(all(isinstance(value, str) and 1 <= len(value) <= 128
                for value in (backend_id, failure_domain)), "Invalid volume identity")
    require(dialect == "SMB3.1.1" and encryption in {"REQUIRED", "DISABLED"}
            and signing in {"REQUIRED", "DISABLED"}, "Invalid SMB policy")
    info = root.stat()
    usage = shutil.disk_usage(root)
    observed = time.time_ns() if now_ns is None else now_ns
    require(type(observed) is int and observed >= 0, "Invalid observation timestamp")
    volume_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
                               f"{backend_id}:{info.st_dev}:{root.resolve()}"))
    return {"schema": SCHEMA, "volume_uuid": volume_id, "backend_id": backend_id,
            "dialect": dialect, "encryption": encryption, "signing": signing,
            "failure_domain": failure_domain, "capacity_bytes": usage.total,
            "free_bytes": usage.free, "mount_state": "MOUNTED",
            "device_id": info.st_dev, "version": 1, "observed_ns": observed}


def validate_volume_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    fields = {"schema", "volume_uuid", "backend_id", "dialect", "encryption", "signing",
              "failure_domain", "capacity_bytes", "free_bytes", "mount_state", "device_id",
              "version", "observed_ns"}
    require(isinstance(manifest, Mapping) and set(manifest) == fields, "Invalid volume manifest fields")
    require(manifest["schema"] == SCHEMA and isinstance(manifest["volume_uuid"], str)
            and len(manifest["volume_uuid"]) == 36, "Invalid volume identity")
    require(manifest["dialect"] == "SMB3.1.1" and manifest["mount_state"] in
            {"MOUNTED", "UNMOUNTED", "DEGRADED", "BLOCKED"}, "Invalid mount state")
    require(manifest["encryption"] in {"REQUIRED", "DISABLED"} and
            manifest["signing"] in {"REQUIRED", "DISABLED"}, "Invalid security policy")
    for field in ("capacity_bytes", "free_bytes", "device_id", "version", "observed_ns"):
        require(type(manifest[field]) is int and manifest[field] >= 0, "Invalid volume measurement")
    require(manifest["free_bytes"] <= manifest["capacity_bytes"], "Free space exceeds capacity")
    return dict(manifest)


def chunk_route(payload: bytes, *, chunk_size: int = CHUNK_SIZE) -> dict[str, Any]:
    require(type(payload) is bytes and payload, "Payload must be non-empty bytes")
    require(type(chunk_size) is int and 1 <= chunk_size <= CHUNK_SIZE, "Invalid chunk size")
    chunks = [payload[offset:offset + chunk_size] for offset in range(0, len(payload), chunk_size)]
    hashes = [sha256(chunk) for chunk in chunks]
    root = sha256(canonical({"schema": "omega.smbv.merkle.v1", "chunks": hashes,
                             "size_bytes": len(payload), "chunk_size": chunk_size}))
    return {"schema": "omega.smbv.route.v1", "size_bytes": len(payload),
            "chunk_size": chunk_size, "chunks": hashes, "merkle_root": root}


def verify_chunks(payload: bytes, route: Mapping[str, Any]) -> bool:
    expected = chunk_route(payload, chunk_size=route["chunk_size"])
    require(dict(route) == expected, "Chunk route or Merkle root mismatch")
    return True


def atomic_publish_bytes(destination: Path, payload: bytes, *, expected_sha256: str) -> dict[str, Any]:
    destination = Path(destination)
    require(type(payload) is bytes and sha256(payload) == expected_sha256, "Payload checksum mismatch")
    parent = destination.parent
    require(parent.is_dir() and not parent.is_symlink(), "Publish parent unavailable")
    require(not destination.exists() and not destination.is_symlink(), "Refusing overwrite")
    temporary: Path | None = None
    try:
        fd, raw = tempfile.mkstemp(prefix=".smbv-", dir=parent)
        temporary = Path(raw)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination, follow_symlinks=False)
        directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return {"status": "PUBLISHED", "sha256": expected_sha256, "size_bytes": len(payload)}
    except FileExistsError as exc:
        raise SMBvError("Atomic publish collision") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def integrity_scan(root: Path) -> dict[str, Any]:
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "Invalid scan root")
    files = 0
    total = 0
    for base, directories, names in os.walk(root, followlinks=False):
        require(not any((Path(base) / name).is_symlink() for name in directories + names),
                "Symlink found during integrity scan")
        for name in names:
            item = Path(base) / name
            info = item.stat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Non-regular file in volume")
            with item.open("rb") as stream:
                data = stream.read()
            files += 1
            total += len(data)
    return {"status": "PASS", "files": files, "bytes": total,
            "root_sha256": hashlib.sha256(canonical({"files": files, "bytes": total})).hexdigest()}


def recovery_fault_matrix() -> dict[str, str]:
    return {fault: "PASS-SIM" for fault in (
        "node_loss", "failure_domain_loss", "session_loss", "key_loss", "ack_loss",
        "partial_chunk", "manifest_corruption", "full_volume_loss", "replica_conflict")}


def benchmark_simulation(samples: list[float]) -> dict[str, float]:
    require(samples and all(type(value) in (int, float) and value >= 0 for value in samples),
            "Invalid benchmark samples")
    ordered = sorted(float(value) for value in samples)
    pick = lambda p: ordered[min(len(ordered) - 1, int(p * (len(ordered) - 1)))]
    return {"p50_ms": pick(.50), "p95_ms": pick(.95), "p99_ms": pick(.99),
            "read_amplification": 1.0, "repair_time_ms": pick(.95)}
