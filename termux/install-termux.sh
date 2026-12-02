#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
if [[ ! -d /data/data/com.termux/files/usr ]]; then
  echo 'Run in Termux app on Android' >&2; exit 1
fi
START=0
if [[ "${1:-}" == '--start' ]]; then
  START=1; shift
elif (( $# > 0 )); then
  echo 'Usage: install-termux.sh [--start [omega_node run options]]' >&2; exit 2
fi
pkg update
pkg install -y python rclone openssh apache2 coreutils findutils util-linux git cmake ninja clang samba
for arg in "$@"; do
  if [[ "$arg" == '--with-ftps' ]]; then
    pkg install -y python-pip python-cryptography openssl
    if ! python -c 'import setuptools' >/dev/null 2>&1; then
      python -m pip install --no-deps --require-hashes -r <(printf '%s\n' 'setuptools==84.2.1 --hash=sha256:3ff8b3b5492a0aa66960f4419365a86b84e013070d4313e4d4a6894f5d64d6bc')
    fi
    python -m pip install --no-build-isolation --no-deps --require-hashes -r <(cat <<'FTPS_REQUIREMENTS'
pyftpdlib==2.2.0 --hash=sha256:4ba0642078792df63dd3b2e9c8f838f2a3ecf428c7518d5921c0530d53512acf
pyOpenSSL==26.4.0 --hash=sha256:f0eb0cb2d581d3ad2b9c489468485e7f2ab6727d08401bcf9d824c3caddf3c1c
FTPS_REQUIREMENTS
)
    python -c 'from pyftpdlib.handlers import TLS_FTPHandler; from OpenSSL import SSL; assert hasattr(SSL.Context,"set_min_proto_version")'
    break
  fi
done
if [[ ! -d "$HOME/storage/shared" ]]; then
  termux-setup-storage
  echo 'Grant Android storage permission; re-run if not immediately available.'
fi
MODEL_DIR="${OMEGA_MODEL_DIR:-$HOME/storage/shared/1.GGUF-UNCENSORED}"
if [[ ! -d "$MODEL_DIR" ]]; then
  echo "Model directory not found: $MODEL_DIR" >&2
  echo 'Existing model files are not moved, renamed, or copied automatically.' >&2
fi
mkdir -p "$HOME/.omega-x"
chmod 700 "$HOME/.omega-x"
command -v ssh-keygen >/dev/null
command -v rclone >/dev/null
command -v htpasswd >/dev/null
for binary in smbd smbclient smbpasswd testparm; do command -v "$binary" >/dev/null; done
if (( ! START )); then
  python "$(dirname "$0")/omega_node.py" init
fi
python "$(dirname "$0")/model_inventory.py" --dir "$MODEL_DIR" --json-out "$HOME/.omega-x/models.json" || true
if (( START )); then
  exec python "$(dirname "$0")/omega_node.py" init-run "$@"
fi
printf '\nOMEGA Termux installed. Start: python termux/omega_node.py run\n'
