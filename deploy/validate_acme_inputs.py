#!/usr/bin/env python3
"""Strict, dependency-free validation for ACME/VPS workflow inputs."""
from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from pathlib import Path

EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
DOMAIN_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def fail(message: str) -> None:
    print("validation failed: " + message, file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--backup-root", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--staging", default="false")
    args = parser.parse_args()

    domain = args.domain.rstrip(".")
    if len(domain) > 253 or "." not in domain:
        fail("ACME domain must be a public DNS name")
    try:
        ipaddress.ip_address(domain)
    except ValueError:
        pass
    else:
        fail("ACME domain must be DNS, not a literal IP")
    labels = domain.split(".")
    if any(not DOMAIN_LABEL.fullmatch(label) for label in labels):
        fail("ACME domain contains an invalid DNS label")
    if not EMAIL.fullmatch(args.email) or len(args.email) > 254:
        fail("invalid ACME email")
    if not args.data_root.startswith("/") or not args.backup_root.startswith("/"):
        fail("mount paths must be absolute")
    if args.data_root == "/" or args.backup_root == "/" or args.data_root == args.backup_root:
        fail("mount paths must be distinct and non-root")
    if ".." in Path(args.data_root).parts or ".." in Path(args.backup_root).parts:
        fail("mount paths may not contain '..'")
    if not 1024 <= args.port <= 65535:
        fail("port must be between 1024 and 65535")
    if args.staging.lower() not in {"true", "false"}:
        fail("staging must be true or false")
    print("ACME/VPS input validation: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
