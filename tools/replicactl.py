#!/usr/bin/env python3
"""Explicit CAS export, Ed25519 receipts and verified restore over Rclone."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.artifacts import ArtifactStore
from atlas.replication import Replica, push, pull
from atlas.replication_receipt import generate_key, verify_receipt, write_receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, help="Private local CAS vault.")
    parser.add_argument(
        "--remote", action="append", default=[],
        help="Configured Rclone remote:relative-vault; repeat for replicas.",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    sub = parser.add_subparsers(dest="action", required=True)

    keygen = sub.add_parser("keygen", help="Create a new Ed25519 receipt signing key.")
    keygen.add_argument("--key", type=Path, required=True)

    upload = sub.add_parser("push")
    upload.add_argument("sha256")
    upload.add_argument("--allow-export", action="store_true", required=True)
    upload.add_argument("--receipt", type=Path, help="New owner-private receipt path (no overwrite).")
    upload.add_argument("--signing-key", type=Path, help="Owner-private Ed25519 private key.")

    restore = sub.add_parser("pull")
    restore.add_argument("sha256")
    restore.add_argument("--manifest-sha256")
    restore.add_argument("--receipt", type=Path, help="Ed25519-signed receipt to verify before restore.")
    restore.add_argument("--public-key", help="Base64 Ed25519 SPKI pin delivered out of band.")

    args = parser.parse_args(argv)
    try:
        if args.action == "keygen":
            print(json.dumps(generate_key(args.key), sort_keys=True))
            return 0

        if args.vault is None or not args.remote:
            raise ValueError("push/pull require --vault and at least one --remote.")

        replicas = [Replica(remote, timeout=args.timeout) for remote in args.remote]
        store = ArtifactStore(args.vault)

        if args.action == "push":
            if (args.receipt is None) != (args.signing_key is None):
                raise ValueError("--receipt and --signing-key must be supplied together.")
            result = push(store, args.sha256, replicas, workers=args.workers)
            if args.receipt is not None:
                write_receipt(args.receipt, result, args.signing_key)
                result = {**result, "receipt": str(args.receipt)}
        else:
            receipt_mode = args.receipt is not None or args.public_key is not None
            expected_size = None
            if receipt_mode:
                if args.receipt is None or args.public_key is None or args.manifest_sha256 is not None:
                    raise ValueError("Receipt restore requires --receipt and --public-key only; do not combine --manifest-sha256.")
                verified = verify_receipt(
                    args.receipt,
                    args.public_key,
                    expected_artifact_sha256=args.sha256,
                )
                manifest_sha256 = verified["manifest_sha256"]
                expected_size = verified["size_bytes"]
            else:
                if args.manifest_sha256 is None:
                    raise ValueError("pull requires --manifest-sha256 or a verified --receipt with --public-key.")
                manifest_sha256 = args.manifest_sha256
            result = pull(
                store,
                args.sha256,
                manifest_sha256,
                replicas,
                workers=args.workers,
                expected_size=expected_size,
            )

        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError) as exc:
        print("REPLICATION ERROR: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
