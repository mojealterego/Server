#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
PYCACHE_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/omega-v47-pycache.XXXXXX")"
trap 'rm -rf "$PYCACHE_ROOT"' EXIT
export PYTHONPYCACHEPREFIX="$PYCACHE_ROOT"
cd "$ROOT"

"$PYTHON_BIN" --version

suites=(
  test_export_policy.py
  test_replicactl_receipts.py
  test_replication.py
  test_replication_gc_plan.py
  test_replication_gc_cli.py
  test_replication_queue.py
  test_replication_worker.py
  test_replication_mesh.py
  test_replication_rclone_faults.py
)

for suite in "${suites[@]}"; do
  printf '\n===== %s =====\n' "$suite"
  "$PYTHON_BIN" -m unittest discover -s tests -p "$suite" -v
done

printf '\n===== compileall =====\n'
"$PYTHON_BIN" -m compileall -q atlas tools tests

printf '\nV4.7_FOCUSED_VERIFICATION_PASS\n'
