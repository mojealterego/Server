#!/usr/bin/env bash
set -euo pipefail

: "${OMEGA_CAS_DATA_ROOT:?set OMEGA_CAS_DATA_ROOT}"
: "${OMEGA_CAS_BACKUP_ROOT:?set OMEGA_CAS_BACKUP_ROOT}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="$OMEGA_CAS_BACKUP_ROOT/native-cas/$STAMP"
install -d -m 0700 "$DEST"
tar --xattrs --acls --numeric-owner --sort=name -C "$OMEGA_CAS_DATA_ROOT" -czf "$DEST/cas.tar.gz" native-cas
sha256sum "$DEST/cas.tar.gz" > "$DEST/cas.tar.gz.sha256"
sync
find "$OMEGA_CAS_BACKUP_ROOT/native-cas" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' | sort -nr | tail -n +8 | cut -d' ' -f2- | while read -r old; do rm -rf -- "$old"; done
echo "$DEST/cas.tar.gz"

