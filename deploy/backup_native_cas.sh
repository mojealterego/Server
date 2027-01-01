#!/usr/bin/env bash
set -euo pipefail

: "${OMEGA_CAS_DATA_ROOT:?set OMEGA_CAS_DATA_ROOT}"
: "${OMEGA_CAS_BACKUP_ROOT:?set OMEGA_CAS_BACKUP_ROOT}"
command -v findmnt >/dev/null 2>&1 || { echo "findmnt is required" >&2; exit 1; }
command -v mountpoint >/dev/null 2>&1 || { echo "mountpoint is required" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_ROOT" != "/" && "$OMEGA_CAS_BACKUP_ROOT" != "/" ]] || { echo "backup roots may not be filesystem root" >&2; exit 1; }
mountpoint -q "$OMEGA_CAS_DATA_ROOT" || { echo "data root is not mounted" >&2; exit 1; }
mountpoint -q "$OMEGA_CAS_BACKUP_ROOT" || { echo "backup root is not mounted" >&2; exit 1; }
DATA_DEVICE="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_DATA_ROOT")"
BACKUP_DEVICE="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_BACKUP_ROOT")"
[[ -n "$DATA_DEVICE" && -n "$BACKUP_DEVICE" && "$DATA_DEVICE" != "$BACKUP_DEVICE" ]] || {
  echo "data and backup must be different mounted devices" >&2
  exit 1
}
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="$OMEGA_CAS_BACKUP_ROOT/native-cas/$STAMP"
install -d -m 0700 "$DEST"
tar --xattrs --acls --numeric-owner --sort=name -C "$OMEGA_CAS_DATA_ROOT" -czf "$DEST/cas.tar.gz" native-cas
sha256sum "$DEST/cas.tar.gz" > "$DEST/cas.tar.gz.sha256"
sync
find "$OMEGA_CAS_BACKUP_ROOT/native-cas" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' | sort -nr | tail -n +8 | cut -d' ' -f2- | while read -r old; do rm -rf -- "$old"; done
echo "$DEST/cas.tar.gz"

