#!/usr/bin/env bash
set -euo pipefail

# Mount two operator-provisioned filesystems without formatting or deleting data.
: "${OMEGA_CAS_DATA_DEVICE:?set block device or partition for CAS data}"
: "${OMEGA_CAS_BACKUP_DEVICE:?set block device or partition for CAS backups}"
: "${OMEGA_CAS_DATA_MOUNT:?set mount point for CAS data}"
: "${OMEGA_CAS_BACKUP_MOUNT:?set mount point for CAS backups}"

[[ "$(id -u)" == 0 ]] || { echo "root required" >&2; exit 1; }
command -v blkid >/dev/null || { echo "blkid required" >&2; exit 1; }
command -v findmnt >/dev/null || { echo "findmnt required" >&2; exit 1; }
command -v mountpoint >/dev/null || { echo "mountpoint required" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_DEVICE" != "$OMEGA_CAS_BACKUP_DEVICE" ]] || { echo "data and backup devices must differ" >&2; exit 1; }
[[ -b "$OMEGA_CAS_DATA_DEVICE" && -b "$OMEGA_CAS_BACKUP_DEVICE" ]] || { echo "both devices must be block devices; refusing to format anything" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_MOUNT" != "/" && "$OMEGA_CAS_BACKUP_MOUNT" != "/" ]] || { echo "root mount is forbidden" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_MOUNT" != "$OMEGA_CAS_BACKUP_MOUNT" ]] || { echo "mount points must differ" >&2; exit 1; }

DATA_UUID="$(blkid -s UUID -o value "$OMEGA_CAS_DATA_DEVICE")"
BACKUP_UUID="$(blkid -s UUID -o value "$OMEGA_CAS_BACKUP_DEVICE")"
DATA_TYPE="$(blkid -s TYPE -o value "$OMEGA_CAS_DATA_DEVICE")"
BACKUP_TYPE="$(blkid -s TYPE -o value "$OMEGA_CAS_BACKUP_DEVICE")"
[[ -n "$DATA_UUID" && -n "$BACKUP_UUID" && -n "$DATA_TYPE" && -n "$BACKUP_TYPE" ]] || {
  echo "both devices need an existing filesystem UUID/type; no mkfs is performed" >&2
  exit 1
}
[[ "$DATA_UUID" != "$BACKUP_UUID" ]] || { echo "data and backup UUIDs must differ" >&2; exit 1; }

install -d -m 0700 "$OMEGA_CAS_DATA_MOUNT" "$OMEGA_CAS_BACKUP_MOUNT"
for entry in   "UUID=$DATA_UUID $OMEGA_CAS_DATA_MOUNT $DATA_TYPE defaults,nofail,nodev 0 2"   "UUID=$BACKUP_UUID $OMEGA_CAS_BACKUP_MOUNT $BACKUP_TYPE defaults,nofail,nodev 0 2"; do
  mount_path="$(awk '{print $2}' <<<"$entry")"
  if ! awk -v p="$mount_path" '$2 == p { found=1 } END { exit(found ? 0 : 1) }' /etc/fstab; then
    printf '%s
' "$entry" >> /etc/fstab
  fi
done
mount "$OMEGA_CAS_DATA_MOUNT" 2>/dev/null || mount "$OMEGA_CAS_DATA_DEVICE" "$OMEGA_CAS_DATA_MOUNT"
mount "$OMEGA_CAS_BACKUP_MOUNT" 2>/dev/null || mount "$OMEGA_CAS_BACKUP_DEVICE" "$OMEGA_CAS_BACKUP_MOUNT"
mountpoint -q "$OMEGA_CAS_DATA_MOUNT" || { echo "data mount failed" >&2; exit 1; }
mountpoint -q "$OMEGA_CAS_BACKUP_MOUNT" || { echo "backup mount failed" >&2; exit 1; }
DATA_MAJOR_MINOR="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_DATA_MOUNT")"
BACKUP_MAJOR_MINOR="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_BACKUP_MOUNT")"
[[ "$DATA_MAJOR_MINOR" != "$BACKUP_MAJOR_MINOR" ]] || { echo "mounted devices are not independent" >&2; exit 1; }
echo "mounted data=$OMEGA_CAS_DATA_MOUNT backup=$OMEGA_CAS_BACKUP_MOUNT"
