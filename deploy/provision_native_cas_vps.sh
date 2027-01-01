#!/usr/bin/env bash
set -euo pipefail

# Idempotent VPS provisioning for the sovereign Native CAS daemon.
# Run on the target VPS as root from a checked-out Server commit.
: "${OMEGA_CAS_DOMAIN:?set OMEGA_CAS_DOMAIN to the DNS name pointing at this VPS}"
: "${OMEGA_CAS_ACME_EMAIL:?set OMEGA_CAS_ACME_EMAIL for ACME renewal notices}"
: "${OMEGA_CAS_DATA_ROOT:?set OMEGA_CAS_DATA_ROOT to a dedicated mounted filesystem}"
: "${OMEGA_CAS_BACKUP_ROOT:?set OMEGA_CAS_BACKUP_ROOT to a separate backup filesystem}"

OMEGA_CAS_PORT="${OMEGA_CAS_PORT:-8446}"
OMEGA_CAS_BIND="${OMEGA_CAS_BIND:-0.0.0.0}"
OMEGA_CAS_ACME_STAGING="${OMEGA_CAS_ACME_STAGING:-false}"
case "$OMEGA_CAS_ACME_STAGING" in true|false) ;; *) echo "OMEGA_CAS_ACME_STAGING must be true or false" >&2; exit 1 ;; esac
SERVER_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

[[ "$(id -u)" == 0 ]] || { echo "root required" >&2; exit 1; }
require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "missing command: $1" >&2; exit 1; }; }
require_cmd findmnt
require_cmd mountpoint
[[ -d "$OMEGA_CAS_DATA_ROOT" && -d "$OMEGA_CAS_BACKUP_ROOT" ]] || { echo "data/backup mount must exist before provisioning" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_ROOT" != "/" && "$OMEGA_CAS_BACKUP_ROOT" != "/" ]] || { echo "data/backup roots may not be filesystem root" >&2; exit 1; }
[[ "$OMEGA_CAS_DATA_ROOT" != "$OMEGA_CAS_BACKUP_ROOT" ]] || { echo "backup must be on a separate path/filesystem" >&2; exit 1; }
mountpoint -q "$OMEGA_CAS_DATA_ROOT" || { echo "data root is not a mount point: $OMEGA_CAS_DATA_ROOT" >&2; exit 1; }
mountpoint -q "$OMEGA_CAS_BACKUP_ROOT" || { echo "backup root is not a mount point: $OMEGA_CAS_BACKUP_ROOT" >&2; exit 1; }
DATA_DEVICE="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_DATA_ROOT")"
BACKUP_DEVICE="$(findmnt -no MAJ:MIN -T "$OMEGA_CAS_BACKUP_ROOT")"
[[ -n "$DATA_DEVICE" && -n "$BACKUP_DEVICE" && "$DATA_DEVICE" != "$BACKUP_DEVICE" ]] || {
  echo "data and backup must be on different mounted devices (data=$DATA_DEVICE backup=$BACKUP_DEVICE)" >&2
  exit 1
}

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3 openssl curl ufw certbot
# HTTP-01 challenge and automatic renewal require inbound TCP/80.
ufw allow 80/tcp
id omega-cas >/dev/null 2>&1 || useradd --system --home-dir /var/lib/omega-cas --shell /usr/sbin/nologin omega-cas

install -d -o omega-cas -g omega-cas -m 0700 /var/lib/omega-cas /var/lib/omega-cas/receipts
install -d -o root -g root -m 0700 /etc/omega-cas /etc/omega-cas/tls /etc/omega-cas/keys
install -d -o omega-cas -g omega-cas -m 0700 "$OMEGA_CAS_DATA_ROOT/native-cas"
install -d -o root -g root -m 0700 "$OMEGA_CAS_BACKUP_ROOT/native-cas"

if [[ ! -s /etc/omega-cas/token ]]; then
  umask 077
  openssl rand -base64 48 | tr -d '=+/\n' | cut -c1-64 > /etc/omega-cas/token
fi
if [[ ! -s /etc/omega-cas/keys/receipt-private.pem ]]; then
  openssl genpkey -algorithm ED25519 -out /etc/omega-cas/keys/receipt-private.pem
  chmod 0600 /etc/omega-cas/keys/receipt-private.pem
fi

ACME_FLAGS=(--standalone --non-interactive --agree-tos --keep-until-expiring --email "$OMEGA_CAS_ACME_EMAIL" -d "$OMEGA_CAS_DOMAIN")
if [[ "$OMEGA_CAS_ACME_STAGING" == true ]]; then
  ACME_FLAGS+=(--test-cert)
fi
certbot certonly "${ACME_FLAGS[@]}"
install -m 0600 -o root -g root "/etc/letsencrypt/live/$OMEGA_CAS_DOMAIN/fullchain.pem" /etc/omega-cas/tls/server.crt
install -m 0600 -o root -g root "/etc/letsencrypt/live/$OMEGA_CAS_DOMAIN/privkey.pem" /etc/omega-cas/tls/server.key

cat > /etc/omega-cas/roots.json <<EOF
{"roots":{"vault":"$OMEGA_CAS_DATA_ROOT/native-cas"}}
EOF
chmod 0600 /etc/omega-cas/roots.json
cat > /etc/omega-cas/native-cas.env <<EOF
OMEGA_CAS_ROOTS_FILE=/etc/omega-cas/roots.json
OMEGA_CAS_TOKEN_FILE=/etc/omega-cas/token
OMEGA_CAS_CERT_FILE=/etc/omega-cas/tls/server.crt
OMEGA_CAS_KEY_FILE=/etc/omega-cas/tls/server.key
OMEGA_CAS_RECEIPT_DIR=/var/lib/omega-cas/receipts
OMEGA_CAS_RECEIPT_KEY=/etc/omega-cas/keys/receipt-private.pem
OMEGA_CAS_DATA_ROOT=$OMEGA_CAS_DATA_ROOT
OMEGA_CAS_BACKUP_ROOT=$OMEGA_CAS_BACKUP_ROOT
OMEGA_CAS_BIND=$OMEGA_CAS_BIND
OMEGA_CAS_PORT=$OMEGA_CAS_PORT
EOF
chmod 0600 /etc/omega-cas/native-cas.env

install -o root -g root -m 0755 "$SERVER_ROOT/atlas/native_cas_gateway.py" /opt/omega-server-native-cas.py
cat > /etc/systemd/system/omega-native-cas.service <<UNIT
[Unit]
Description=OMEGA Native CAS Gateway (Rclone replacement)
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=omega-cas
Group=omega-cas
UMask=0077
ExecStart=/usr/bin/python3 /opt/omega-server-native-cas.py --roots /etc/omega-cas/roots.json --token-file /etc/omega-cas/token --cert /etc/omega-cas/tls/server.crt --key /etc/omega-cas/tls/server.key --receipt-dir /var/lib/omega-cas/receipts --receipt-key /etc/omega-cas/keys/receipt-private.pem --bind $OMEGA_CAS_BIND --port $OMEGA_CAS_PORT
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/omega-cas
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
CapabilityBoundingSet=
AmbientCapabilities=
[Install]
WantedBy=multi-user.target
UNIT
chmod 0644 /etc/systemd/system/omega-native-cas.service
install -o root -g root -m 0755 "$SERVER_ROOT/deploy/backup_native_cas.sh" /usr/local/sbin/backup-native-cas
cat > /etc/systemd/system/omega-native-cas-backup.service <<UNIT
[Unit]
Description=OMEGA Native CAS backup to dedicated backup disk
After=local-fs.target omega-native-cas.service
Requires=omega-native-cas.service
[Service]
Type=oneshot
User=root
UMask=0077
EnvironmentFile=/etc/omega-cas/native-cas.env
ExecStart=/usr/local/sbin/backup-native-cas
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$OMEGA_CAS_BACKUP_ROOT
CapabilityBoundingSet=
NoNewPrivileges=true
UNIT
cat > /etc/systemd/system/omega-native-cas-backup.timer <<UNIT
[Unit]
Description=Hourly OMEGA Native CAS backup
[Timer]
OnCalendar=hourly
Persistent=true
RandomizedDelaySec=5m
Unit=omega-native-cas-backup.service
[Install]
WantedBy=timers.target
UNIT
chmod 0644 /etc/systemd/system/omega-native-cas-backup.service /etc/systemd/system/omega-native-cas-backup.timer

ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow "$OMEGA_CAS_PORT/tcp"
ufw --force enable
systemctl daemon-reload
systemctl enable --now omega-native-cas.service
systemctl enable --now omega-native-cas-backup.timer
systemctl enable --now cron.service || true

curl --fail --silent --show-error --max-time 10 "https://127.0.0.1:$OMEGA_CAS_PORT/health" --insecure
echo "Native CAS provisioned for $OMEGA_CAS_DOMAIN; verify the certificate pin before connecting Android."

