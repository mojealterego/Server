#!/usr/bin/env python3
"""Read-only preflight for the Server Docker/OCI runtime qualification gate.

This command checks the Docker CLI, daemon metadata, Linux OCI runtime and
Compose plugin. It never creates or removes containers/images, changes daemon
settings, writes to cgroups, enters namespaces, or prints daemon endpoints.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
import shutil
import subprocess
import sys
from typing import Callable, Mapping, Sequence
from urllib.parse import urlsplit

SCHEMA = "omega.oci_runtime_preflight.v1"
MAX_INFO_BYTES = 512 * 1024


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class PreflightReport:
    schema: str
    status: str
    engine: str
    daemon_scope: str
    checks: tuple[Check, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": self.schema,
            "status": self.status,
            "engine": self.engine,
            "daemon_scope": self.daemon_scope,
            "checks": [asdict(check) for check in self.checks],
            "limitations": list(self.limitations),
        }


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]
Which = Callable[[str], str | None]


def _run_command(args: Sequence[str], *, timeout: int) -> subprocess.CompletedProcess[str]:
    """Run a fixed argv without a shell; callers never expose stdout/stderr."""
    return subprocess.run(
        list(args),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _daemon_scope(env: Mapping[str, str]) -> str:
    """Classify scope without returning the possibly sensitive endpoint value."""
    host = env.get("DOCKER_HOST", "").strip()
    if host:
        try:
            scheme = urlsplit(host).scheme.lower()
        except ValueError:
            return "explicit_endpoint_unknown"
        if scheme in {"unix", "npipe"}:
            return "explicit_local_endpoint"
        if scheme in {"tcp", "ssh", "http", "https"}:
            return "explicit_remote_endpoint"
        return "explicit_endpoint_unknown"
    if env.get("DOCKER_CONTEXT"):
        return "selected_context_endpoint_not_resolved"
    return "default_context_endpoint_not_resolved"


def _check(name: str, ok: bool, success: str, failure: str) -> Check:
    return Check(name, "PASS" if ok else "FAIL", success if ok else failure)


def evaluate_docker_info(info: object) -> tuple[list[Check], bool, bool]:
    """Evaluate only non-secret Docker info fields; return checks/rootless/runtime."""
    checks: list[Check] = []
    if not isinstance(info, dict):
        return [Check("daemon_info", "FAIL", "Daemon metadata is not a JSON object.")], False, False

    server_version = info.get("ServerVersion")
    checks.append(_check(
        "daemon_api", isinstance(server_version, str) and bool(server_version.strip()),
        "Docker daemon responded with a server version.",
        "Docker daemon did not provide a usable server version.",
    ))

    os_type = info.get("OSType")
    checks.append(_check(
        "linux_engine", isinstance(os_type, str) and os_type.lower() == "linux",
        "Daemon reports a Linux container host.",
        "Server requires a Linux container host; daemon OSType is missing or not Linux.",
    ))

    cgroup_version = str(info.get("CgroupVersion", "")).strip()
    checks.append(_check(
        "cgroup_version", cgroup_version in {"1", "2"},
        f"Daemon reports cgroup v{cgroup_version}.",
        "Daemon did not report a supported cgroup version (1 or 2).",
    ))

    cgroup_driver = info.get("CgroupDriver")
    checks.append(_check(
        "cgroup_driver", isinstance(cgroup_driver, str) and bool(cgroup_driver.strip()),
        "Daemon reports its cgroup driver.",
        "Daemon did not report a cgroup driver.",
    ))

    security_options = info.get("SecurityOptions", [])
    if not isinstance(security_options, list):
        security_options = []
    rootless = any("rootless" in str(value).lower() for value in security_options)
    if rootless and cgroup_version != "2":
        checks.append(Check(
            "rootless_cgroups", "FAIL",
            "Rootless Docker requires cgroup v2 for this qualification profile.",
        ))
    elif rootless:
        checks.append(Check(
            "rootless_cgroups", "WARN",
            "Rootless Docker reports cgroup v2; user-service delegation and container creation still require the live OCI probe.",
        ))
    else:
        checks.append(Check(
            "rootless_cgroups", "PASS",
            "Daemon is not reporting rootless mode; daemon-side cgroup delegation is not inferred from this client process.",
        ))

    default_runtime = info.get("DefaultRuntime")
    runtimes = info.get("Runtimes")
    runtime_ok = (
        isinstance(default_runtime, str)
        and bool(default_runtime.strip())
        and isinstance(runtimes, dict)
        and default_runtime in runtimes
    )
    checks.append(_check(
        "oci_runtime", runtime_ok,
        "Default OCI runtime is present in the daemon runtime registry.",
        "Default OCI runtime is missing or is not present in the daemon runtime registry.",
    ))
    return checks, rootless, runtime_ok


def run_preflight(
    *,
    which: Which = shutil.which,
    runner: CommandRunner = _run_command,
    env: Mapping[str, str] | None = None,
    timeout: int = 8,
) -> PreflightReport:
    """Collect a fail-closed, non-mutating readiness report."""
    environment = os.environ if env is None else env
    checks: list[Check] = []
    scope = _daemon_scope(environment)
    docker_path = which("docker")
    if not docker_path:
        checks.append(Check("docker_cli", "FAIL", "Docker CLI is not installed or is not on PATH."))
        return PreflightReport(
            SCHEMA, "BLOCKED", "docker", scope, tuple(checks),
            ("No daemon or container was started.", "READY would mean preconditions only, not a successful OCI container start."),
        )
    checks.append(Check("docker_cli", "PASS", "Docker CLI is available."))

    try:
        info_result = runner([docker_path, "info", "--format", "{{json .}}"], timeout=timeout)
    except subprocess.TimeoutExpired:
        checks.append(Check("daemon_api", "FAIL", f"Docker daemon metadata request exceeded {timeout}s."))
        info_result = None
    except OSError:
        checks.append(Check("daemon_api", "FAIL", "Docker CLI could not be executed."))
        info_result = None

    if info_result is not None:
        if info_result.returncode != 0:
            checks.append(Check("daemon_api", "FAIL", "Docker daemon is unavailable or denied the API request."))
        elif not isinstance(info_result.stdout, str) or len(info_result.stdout.encode("utf-8")) > MAX_INFO_BYTES:
            checks.append(Check("daemon_api", "FAIL", "Docker daemon metadata is empty or exceeds the safe parsing limit."))
        else:
            try:
                info = json.loads(info_result.stdout)
            except (json.JSONDecodeError, TypeError):
                checks.append(Check("daemon_api", "FAIL", "Docker daemon returned malformed JSON metadata."))
            else:
                info_checks, _rootless, _runtime_ok = evaluate_docker_info(info)
                checks.extend(info_checks)

    try:
        compose_result = runner([docker_path, "compose", "version"], timeout=timeout)
        compose_ok = compose_result.returncode == 0 and bool((compose_result.stdout or "").strip())
        checks.append(_check(
            "compose_plugin", compose_ok,
            "Docker Compose plugin is executable.",
            "Docker Compose plugin is unavailable or did not return a version.",
        ))
    except subprocess.TimeoutExpired:
        checks.append(Check("compose_plugin", "FAIL", f"Docker Compose version request exceeded {timeout}s."))
    except OSError:
        checks.append(Check("compose_plugin", "FAIL", "Docker Compose plugin could not be executed."))

    blocked = any(check.status == "FAIL" for check in checks)
    limitations = [
        "This is a read-only preflight: it does not create/remove containers or images, alter cgroups, enter namespaces, or change daemon configuration.",
        "READY confirms only CLI/daemon/OCI metadata/Compose preconditions; it does not certify OCI container creation, health, protocol interoperability, or deployment.",
        "A selected Docker context may be remote; its endpoint is deliberately not emitted. Daemon-side cgroup delegation must be confirmed by the next isolated runtime probe.",
    ]
    return PreflightReport(
        SCHEMA, "BLOCKED" if blocked else "READY", "docker", scope,
        tuple(checks), tuple(limitations),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print a machine-readable report")
    parser.add_argument("--timeout", type=int, default=8, help="per-command timeout in seconds (1..30)")
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 30:
        parser.error("--timeout must be between 1 and 30 seconds")
    report = run_preflight(timeout=args.timeout)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, sort_keys=True))
    else:
        print(f"OCI_RUNTIME_PREFLIGHT={report.status}")
        print(f"ENGINE={report.engine}")
        print(f"DAEMON_SCOPE={report.daemon_scope}")
        for check in report.checks:
            print(f"{check.status} {check.name}: {check.detail}")
        for limitation in report.limitations:
            print(f"NOTE: {limitation}")
    return 0 if report.status == "READY" else 2


if __name__ == "__main__":
    sys.exit(main())
