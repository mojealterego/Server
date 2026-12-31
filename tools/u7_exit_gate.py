"""Final U7 clean-checkout gate for Server Ultra."""
from __future__ import annotations
import copy, json, subprocess
from pathlib import Path
from typing import Any

SCHEMA = "omega.server.u7_exit_gate.v1"
COMPONENTS = (
    "atlas/repository_registry.py", "atlas/repository_contracts.py",
    "atlas/repository_adapters.py", "atlas/repository_integration.py",
    "tools/release_assurance.py", "tools/release_gate.py",
    "tests/test_repository_registry.py", "tests/test_repository_contracts.py",
    "tests/test_repository_adapters.py", "tests/test_repository_integration.py",
    "tests/test_release_assurance.py", "tests/test_release_gate.py",
)

class ExitGateError(ValueError):
    pass

def _sha(value: Any, field: str, length: int) -> str:
    if not isinstance(value, str) or len(value) != length or any(c not in "0123456789abcdef" for c in value):
        raise ExitGateError(f"invalid {field}")
    return value

def clean_checkout(root: Path, expected_commit: str, components: tuple[str, ...] = COMPONENTS) -> dict[str, Any]:
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ExitGateError("invalid checkout root")
    try:
        status = subprocess.run(["git", "-C", str(root), "status", "--porcelain=v1"], check=True, capture_output=True, text=True, timeout=15)
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=15).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ExitGateError("cannot inspect checkout") from exc
    _sha(expected_commit, "commit_sha", 40)
    if status.stdout or head != expected_commit:
        raise ExitGateError("checkout is dirty or HEAD mismatches expected commit")
    missing = [p for p in components if not (root / p).is_file() or (root / p).is_symlink()]
    if missing:
        raise ExitGateError(f"missing release components: {missing}")
    return {"status": "PASS", "clean": True, "commit_sha": head, "components": list(components)}

def build_exit_manifest(*, commit_sha: str, component_commits: dict[str, str], test_report: dict[str, Any], source_fingerprint: str, package_checksum: str) -> dict[str, Any]:
    _sha(commit_sha, "commit_sha", 40); _sha(source_fingerprint, "source_fingerprint", 64); _sha(package_checksum, "package_checksum", 64)
    if set(component_commits) != set(COMPONENTS) or any(v != commit_sha for v in component_commits.values()):
        raise ExitGateError("every component must be pinned to the release commit")
    if not isinstance(test_report, dict) or test_report.get("status") != "PASS" or test_report.get("failures") != 0 or test_report.get("errors") != 0 or test_report.get("tests", 0) <= 0:
        raise ExitGateError("final test report is not passing")
    return {"schema": SCHEMA, "status": "PASS", "clean_checkout": True, "commit_sha": commit_sha,
            "component_commits": dict(sorted(component_commits.items())), "test_report": copy.deepcopy(test_report),
            "source_fingerprint": source_fingerprint, "package_checksum": package_checksum,
            "limitations": ["PASS-SIM", "mobile_hil_NOT_RUN", "docker_runtime_NOT_RUN"]}

def verify_exit_manifest(root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise ExitGateError("unsupported exit manifest")
    clean_checkout(root, manifest["commit_sha"])
    expected = build_exit_manifest(commit_sha=manifest["commit_sha"], component_commits=manifest["component_commits"], test_report=manifest["test_report"], source_fingerprint=manifest["source_fingerprint"], package_checksum=manifest["package_checksum"])
    if json.dumps(expected, sort_keys=True, separators=(",", ":")) != json.dumps(manifest, sort_keys=True, separators=(",", ":")):
        raise ExitGateError("exit manifest binding mismatch")
    return {"status": "PASS", "commit_sha": manifest["commit_sha"], "components": len(COMPONENTS)}
