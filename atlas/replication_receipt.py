"""Ed25519-authenticated receipts for OMEGA-X CAS replication.

A receipt attests that the signer observed a successful replication result
with verified read-back. Verification needs an independently pinned public
key. It does not prove future remote availability or physical independence.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import time
from typing import Any

SCHEMA = "omega.atlas.replication-receipt.v1"
DOMAIN = b"OMEGA-X replication receipt v1\x00"
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PRIVATE_KEY_BYTES = 64 * 1024
MAX_ARTIFACT_BYTES = 16 * 1024**3
MAX_REPLICAS = 8
MAX_CHUNKS = 2_000_000
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_REMOTE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}:[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\Z")
_ED25519_SPKI = bytes.fromhex("302a300506032b6570032100")
_PAYLOAD_FIELDS = frozenset({
    "schema", "issued_ns", "public_key", "artifact_sha256",
    "manifest_sha256", "size_bytes", "replicas",
})
_ENVELOPE_FIELDS = _PAYLOAD_FIELDS | {"signature"}


class ReceiptError(ValueError):
    """Receipt, key, or signature validation failed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReceiptError(message)


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise ReceiptError("Receipt data is not canonical JSON.") from exc


def _private_parent(path: Path) -> Path:
    parent = Path(path).parent
    try:
        info = parent.lstat()
    except OSError as exc:
        raise ReceiptError("Key/receipt parent directory is unavailable.") from exc
    _require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o077,
        "Key/receipt parent directory must be owner-private (0700).",
    )
    return parent


def _read_private_file(path: Path, limit: int, *, purpose: str) -> bytes:
    path = Path(path)
    _private_parent(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ReceiptError(f"{purpose} could not be opened safely.") from exc
    try:
        before = os.fstat(descriptor)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and before.st_nlink == 1
            and not before.st_mode & 0o077
            and before.st_size <= limit,
            f"{purpose} must be an owner-private regular file within its size limit.",
        )
        content = bytearray()
        while len(content) <= limit:
            chunk = os.read(descriptor, min(65536, limit + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        after = os.fstat(descriptor)
        _require(len(content) <= limit, f"{purpose} exceeds its size limit.")
        _require(
            (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"{purpose} changed while being read.",
        )
        return bytes(content)
    finally:
        os.close(descriptor)


def _openssl(*args: str | Path) -> bytes:
    try:
        result = subprocess.run(
            ["openssl", *map(str, args)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=10,
            check=True,
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReceiptError("OpenSSL Ed25519 operation failed.") from exc


def _public_bytes(encoded: str) -> bytes:
    _require(isinstance(encoded, str) and len(encoded) <= 128, "Invalid Ed25519 public key.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ReceiptError("Invalid Ed25519 public-key encoding.") from exc
    _require(
        len(raw) == 44
        and raw.startswith(_ED25519_SPKI)
        and base64.b64encode(raw).decode("ascii") == encoded,
        "Expected canonical Ed25519 SPKI DER public key.",
    )
    return raw


def _write_new(path: Path, data: bytes, *, purpose: str) -> None:
    path = Path(path)
    parent = _private_parent(path)
    temporary = parent / (".omega-" + secrets.token_hex(16))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "wb", closefd=True) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.link(temporary, path, follow_symlinks=False)
        except FileExistsError as exc:
            raise ReceiptError(f"Refusing to overwrite an existing {purpose}.") from exc
        directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except ReceiptError:
        raise
    except OSError as exc:
        raise ReceiptError(f"Could not publish {purpose} atomically.") from exc
    finally:
        temporary.unlink(missing_ok=True)


def generate_key(path: Path) -> dict[str, str]:
    """Generate an unencrypted Ed25519 PEM key without overwriting existing files."""
    path = Path(path)
    _private_parent(path)
    private_pem = _openssl("genpkey", "-algorithm", "ED25519")
    _require(
        len(private_pem) <= MAX_PRIVATE_KEY_BYTES
        and private_pem.startswith(b"-----BEGIN PRIVATE KEY-----")
        and private_pem.endswith(b"-----END PRIVATE KEY-----\n"),
        "OpenSSL returned an invalid Ed25519 private key.",
    )
    with tempfile.TemporaryDirectory(prefix="omega-receipt-key-") as directory:
        key_file = Path(directory) / "private.pem"
        key_file.write_bytes(private_pem)
        key_file.chmod(0o600)
        public_der = _openssl("pkey", "-in", key_file, "-passin", "pass:", "-pubout", "-outform", "DER")
    public_key = base64.b64encode(public_der).decode("ascii")
    _public_bytes(public_key)
    _write_new(path, private_pem, purpose="Ed25519 private key")
    return {"algorithm": "Ed25519", "public_key": public_key}


def _validate_payload(payload: Any) -> dict[str, Any]:
    _require(isinstance(payload, dict) and set(payload) == _PAYLOAD_FIELDS, "Invalid replication receipt fields.")
    _require(payload["schema"] == SCHEMA, "Unsupported replication receipt schema.")
    issued = payload["issued_ns"]
    _require(type(issued) is int and 1 <= issued <= 2**63 - 1, "Invalid receipt issuance timestamp.")
    public_key = payload["public_key"]
    _public_bytes(public_key)
    for name in ("artifact_sha256", "manifest_sha256"):
        value = payload[name]
        _require(isinstance(value, str) and _HEX64.fullmatch(value) is not None, f"Invalid {name}.")
    size = payload["size_bytes"]
    _require(type(size) is int and 0 <= size <= MAX_ARTIFACT_BYTES, "Invalid artifact size.")
    replicas = payload["replicas"]
    _require(isinstance(replicas, list) and 1 <= len(replicas) <= MAX_REPLICAS, "Receipt must contain 1..8 replicas.")
    seen: set[str] = set()
    normalized = []
    for replica in replicas:
        _require(
            isinstance(replica, dict) and set(replica) == {"root", "uploaded_blocks", "status"},
            "Invalid replica receipt fields.",
        )
        root = replica["root"]
        _require(isinstance(root, str) and len(root) <= 512 and _REMOTE.fullmatch(root) is not None, "Invalid replica root.")
        _require(root not in seen, "Duplicate replica root.")
        seen.add(root)
        uploaded = replica["uploaded_blocks"]
        _require(type(uploaded) is int and 0 <= uploaded <= MAX_CHUNKS, "Invalid uploaded block count.")
        _require(replica["status"] == "VERIFIED_READBACK", "Only verified read-back replicas may be signed.")
        normalized.append({
            "root": root,
            "uploaded_blocks": uploaded,
            "status": "VERIFIED_READBACK",
        })
    return {
        "schema": SCHEMA,
        "issued_ns": issued,
        "public_key": public_key,
        "artifact_sha256": payload["artifact_sha256"],
        "manifest_sha256": payload["manifest_sha256"],
        "size_bytes": size,
        "replicas": normalized,
    }


def _payload_from_push(result: dict[str, Any], public_key: str, issued_ns: int | None) -> dict[str, Any]:
    _require(
        isinstance(result, dict)
        and set(result) == {"sha256", "manifest_sha256", "size_bytes", "replicas"},
        "Unexpected replication result shape.",
    )
    payload = {
        "schema": SCHEMA,
        "issued_ns": time.time_ns() if issued_ns is None else issued_ns,
        "public_key": public_key,
        "artifact_sha256": result["sha256"],
        "manifest_sha256": result["manifest_sha256"],
        "size_bytes": result["size_bytes"],
        "replicas": result["replicas"],
    }
    return _validate_payload(payload)


def sign_result(
    result: dict[str, Any],
    private_key: Path,
    *,
    issued_ns: int | None = None,
) -> dict[str, Any]:
    """Sign a successful push result. Public key pinning remains out-of-band."""
    key_bytes = _read_private_file(Path(private_key), MAX_PRIVATE_KEY_BYTES, purpose="Ed25519 private key")
    with tempfile.TemporaryDirectory(prefix="omega-replication-sign-") as directory:
        root = Path(directory)
        key_file = root / "private.pem"
        message_file = root / "message"
        key_file.write_bytes(key_bytes)
        key_file.chmod(0o600)
        public_der = _openssl("pkey", "-in", key_file, "-passin", "pass:", "-pubout", "-outform", "DER")
        public_key = base64.b64encode(public_der).decode("ascii")
        _public_bytes(public_key)
        payload = _payload_from_push(result, public_key, issued_ns)
        message_file.write_bytes(DOMAIN + canonical(payload))
        signature = _openssl("pkeyutl", "-sign", "-inkey", key_file, "-passin", "pass:", "-rawin", "-in", message_file)
    _require(len(signature) == 64, "Unexpected Ed25519 signature length.")
    return {**payload, "signature": base64.b64encode(signature).decode("ascii")}


def write_receipt(path: Path, result: dict[str, Any], private_key: Path, *, issued_ns: int | None = None) -> dict[str, Any]:
    envelope = sign_result(result, private_key, issued_ns=issued_ns)
    raw = json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
    _require(len(raw) <= MAX_RECEIPT_BYTES, "Replication receipt exceeds its size limit.")
    _write_new(Path(path), raw, purpose="replication receipt")
    return envelope


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate JSON field.")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise ReceiptError("Non-finite JSON numbers are not permitted.")


def public_key_for_private(private_key: Path) -> str:
    """Derive the exact Ed25519 public pin from an owner-private PEM key."""
    key_bytes = _read_private_file(Path(private_key), MAX_PRIVATE_KEY_BYTES, purpose="Ed25519 private key")
    with tempfile.TemporaryDirectory(prefix="omega-replication-public-") as directory:
        key_file = Path(directory) / "private.pem"
        key_file.write_bytes(key_bytes)
        key_file.chmod(0o600)
        public_der = _openssl(
            "pkey", "-in", key_file, "-passin", "pass:", "-pubout", "-outform", "DER"
        )
    encoded = base64.b64encode(public_der).decode("ascii")
    _public_bytes(encoded)
    return encoded


def write_or_verify_receipt(
    path: Path,
    result: dict[str, Any],
    private_key: Path,
) -> dict[str, Any]:
    """Publish a receipt once, or verify/reuse an identical receipt after retry.

    This closes the crash window after receipt publication but before the
    queue marks the replication job COMPLETED. A conflicting existing receipt
    is never replaced.
    """
    path = Path(path)
    public_key = public_key_for_private(private_key)

    def verify_existing() -> dict[str, Any]:
        existing = verify_receipt(
            path,
            public_key,
            expected_artifact_sha256=result.get("sha256"),
        )
        expected_roots = {
            item["root"] for item in result.get("replicas", [])
            if isinstance(item, dict) and item.get("status") == "VERIFIED_READBACK"
        }
        existing_roots = {item["root"] for item in existing["replicas"]}
        _require(
            existing["manifest_sha256"] == result.get("manifest_sha256")
            and existing["size_bytes"] == result.get("size_bytes")
            and existing_roots == expected_roots,
            "Existing replication receipt conflicts with the completed push result.",
        )
        return existing

    if path.exists() or path.is_symlink():
        return verify_existing()
    try:
        return write_receipt(path, result, private_key)
    except ReceiptError:
        # A concurrent worker may have completed the identical publication.
        # Reuse only a receipt that verifies under this exact key and result.
        if path.exists() or path.is_symlink():
            return verify_existing()
        raise


def verify_receipt(
    path: Path,
    pinned_public_key: str,
    *,
    expected_artifact_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify receipt signature against a separately trusted public-key pin."""
    raw = _read_private_file(Path(path), MAX_RECEIPT_BYTES, purpose="Replication receipt")
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ReceiptError("Invalid replication receipt JSON.") from exc
    _require(isinstance(envelope, dict) and set(envelope) == _ENVELOPE_FIELDS, "Invalid replication receipt envelope.")
    pinned = _public_bytes(pinned_public_key)
    _require(envelope["public_key"] == pinned_public_key, "Receipt signing key does not match the trusted pin.")
    payload = _validate_payload({key: envelope[key] for key in _PAYLOAD_FIELDS})
    if expected_artifact_sha256 is not None:
        _require(
            isinstance(expected_artifact_sha256, str) and _HEX64.fullmatch(expected_artifact_sha256) is not None,
            "Invalid expected artifact SHA-256.",
        )
        _require(payload["artifact_sha256"] == expected_artifact_sha256, "Receipt is for a different artifact.")
    signature_text = envelope["signature"]
    _require(isinstance(signature_text, str) and len(signature_text) == 88, "Invalid Ed25519 signature encoding.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ReceiptError("Invalid Ed25519 signature encoding.") from exc
    _require(
        len(signature) == 64 and base64.b64encode(signature).decode("ascii") == signature_text,
        "Invalid Ed25519 signature length.",
    )
    with tempfile.TemporaryDirectory(prefix="omega-replication-verify-") as directory:
        root = Path(directory)
        message_file = root / "message"
        public_file = root / "public.der"
        signature_file = root / "signature"
        message_file.write_bytes(DOMAIN + canonical(payload))
        public_file.write_bytes(pinned)
        signature_file.write_bytes(signature)
        try:
            _openssl(
                "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                "-inkey", public_file, "-rawin", "-in", message_file,
                "-sigfile", signature_file,
            )
        except ReceiptError as exc:
            raise ReceiptError("Ed25519 replication receipt signature verification failed.") from exc
    return payload
