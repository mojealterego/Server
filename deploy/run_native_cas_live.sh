#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="$(mktemp -d -t omega-native-cas-live.XXXXXX)"
cleanup() {
  status=$?
  if [[ $status -ne 0 && -f "$STATE/server.log" ]]; then
    echo "--- native CAS daemon log ---" >&2
    cat "$STATE/server.log" >&2
  fi
  [[ -n "${PID:-}" ]] && kill "$PID" 2>/dev/null || true
  rm -rf "$STATE"
  return "$status"
}
trap cleanup EXIT
install -d -m 700 "$STATE/data" "$STATE/receipts" "$STATE/keys" "$STATE/tls"
printf 'local-native-cas-token-012345678901234567890123456789\n' > "$STATE/token"
chmod 600 "$STATE/token"
openssl genpkey -algorithm ED25519 -out "$STATE/keys/receipt.pem" >/dev/null 2>&1
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -keyout "$STATE/tls/key.pem" -out "$STATE/tls/cert.pem" -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' >/dev/null 2>&1
chmod 600 "$STATE/tls/key.pem" "$STATE/keys/receipt.pem"
printf '{"roots":{"vault":"%s"}}\n' "$STATE/data" > "$STATE/roots.json"
chmod 600 "$STATE/roots.json"
PORT="${OMEGA_CAS_LIVE_PORT:-18446}"
python3 "$ROOT/atlas/native_cas_gateway.py" \
  --roots "$STATE/roots.json" --token-file "$STATE/token" \
  --cert "$STATE/tls/cert.pem" --key "$STATE/tls/key.pem" \
  --receipt-dir "$STATE/receipts" --receipt-key "$STATE/keys/receipt.pem" \
  --bind 127.0.0.1 --port "$PORT" > "$STATE/server.log" 2>&1 &
PID=$!
HEALTH_OK=0
for _ in $(seq 1 100); do
  if ! kill -0 "$PID" 2>/dev/null; then break; fi
  if curl --fail --silent --show-error --insecure "https://127.0.0.1:$PORT/health"; then HEALTH_OK=1; break; fi
  sleep 0.1
done
[[ "$HEALTH_OK" == 1 ]] || { echo "native CAS health check failed" >&2; exit 1; }
PAYLOAD='github-native-cas-live-e2e'
DIGEST="$(printf '%s' "$PAYLOAD" | sha256sum | cut -d' ' -f1)"
ENCODED="$(printf '%s' "$PAYLOAD" | base64 -w0)"
AUTH="Authorization: Bearer local-native-cas-token-012345678901234567890123456789"
curl --fail --silent --insecure -H "$AUTH" -H 'Content-Type: application/json' -d "{\"op\":\"put-if-absent\",\"namespace\":\"vault\",\"key\":\"blocks/$DIGEST\",\"data\":\"$ENCODED\"}" "https://127.0.0.1:$PORT/v1/replica/put-if-absent"
curl --fail --silent --insecure -H "$AUTH" -H 'Content-Type: application/json' -d "{\"op\":\"read\",\"namespace\":\"vault\",\"key\":\"blocks/$DIGEST\"}" "https://127.0.0.1:$PORT/v1/replica/read"
echo
python3 -m unittest -v "$ROOT/tests/test_native_cas_gateway.py"
