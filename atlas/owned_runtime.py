"""Owned, rootless runtime primitives for deterministic Docker/mobile simulation.

This is an auditable process runtime and an Android HIL emulator.  It does not
pretend to be Docker Engine, a kernel namespace, or an OEM device.  Physical
qualification remains a separate evidence class.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RUNTIME_SCHEMA = "omega.server.owned_runtime.result.v1"
HIL_SCHEMA = "omega.server.mobile_hil.result.v1"


class OwnedRuntimeError(ValueError):
    pass


@dataclass(frozen=True)
class ContainerSpec:
    name: str
    command: tuple[str, ...]
    image_sha256: str
    timeout_s: float = 5.0
    output_limit: int = 64 * 1024
    network: str = "OFFLINE"
    environment: tuple[tuple[str, str], ...] = ()

    def validate(self) -> None:
        if not self.name or not self.command or not self.image_sha256:
            raise OwnedRuntimeError("container manifest is incomplete")
        if self.command[0].endswith(("sh", "bash", "zsh", "cmd", "powershell")):
            raise OwnedRuntimeError("shell entrypoints are forbidden")
        if not 0.1 <= self.timeout_s <= 60 or not 1 <= self.output_limit <= 4 * 1024 * 1024:
            raise OwnedRuntimeError("runtime bounds are outside the safe range")
        if self.network not in {"OFFLINE", "LOOPBACK"}:
            raise OwnedRuntimeError("only OFFLINE or LOOPBACK network policy is supported")
        if len({key for key, _ in self.environment}) != len(self.environment):
            raise OwnedRuntimeError("duplicate environment key")


class OmegaOwnedRuntime:
    """Deterministic bounded process runtime; no shell, no implicit network."""

    def run(self, spec: ContainerSpec) -> dict[str, Any]:
        spec.validate()
        executable = shutil.which(spec.command[0]) if not os.path.isabs(spec.command[0]) else spec.command[0]
        if not executable or not os.path.isfile(executable) or not os.access(executable, os.X_OK):
            raise OwnedRuntimeError("executable is unavailable")
        with tempfile.TemporaryDirectory(prefix="omega-owned-runtime-") as directory:
            env = {"PATH": "/usr/bin:/bin", "PYTHONNOUSERSITE": "1"}
            env.update(dict(spec.environment))
            started = time.monotonic()
            try:
                completed = subprocess.run(
                    [executable, *spec.command[1:]], cwd=directory, env=env,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=spec.timeout_s, check=False, text=True, encoding="utf-8",
                    errors="replace", shell=False,
                )
                output = (completed.stdout + completed.stderr).encode("utf-8")
                truncated = len(output) > spec.output_limit
                output = output[:spec.output_limit]
                return {"schema": RUNTIME_SCHEMA, "status": "PASS" if completed.returncode == 0 else "FAIL",
                        "evidence": "EMULATED", "container": spec.name,
                        "image_sha256": spec.image_sha256, "network": spec.network,
                        "returncode": completed.returncode, "output": output.decode("utf-8", "replace"),
                        "output_truncated": truncated, "duration_ms": round((time.monotonic() - started) * 1000, 3)}
            except subprocess.TimeoutExpired:
                return {"schema": RUNTIME_SCHEMA, "status": "TIMEOUT", "evidence": "EMULATED",
                        "container": spec.name, "image_sha256": spec.image_sha256,
                        "network": spec.network, "returncode": None, "output": ""}


@dataclass
class MobileProfile:
    device_id: str
    api_level: int
    abi: str
    capabilities: frozenset[str]


class OmegaMobileHIL:
    """Android HIL emulator with lifecycle, scoped permissions and global STOP."""

    def __init__(self, profile: MobileProfile) -> None:
        if not profile.device_id or profile.api_level < 21 or not profile.abi:
            raise OwnedRuntimeError("invalid mobile profile")
        self.profile = profile
        self.state = "ABSENT"
        self.artifact_sha256: str | None = None
        self.permissions: set[str] = set()
        self.audit: list[dict[str, Any]] = []
        self.stop_requested = False

    def _record(self, event: str, status: str = "PASS", **details: Any) -> dict[str, Any]:
        item = {"event": event, "status": status, **details}
        self.audit.append(item)
        return item

    def install(self, artifact: bytes, expected_sha256: str) -> dict[str, Any]:
        actual = hashlib.sha256(artifact).hexdigest()
        if actual != expected_sha256:
            raise OwnedRuntimeError("mobile artifact SHA-256 mismatch")
        self.artifact_sha256 = actual; self.state = "INSTALLED"
        return self._record("INSTALL", artifact_sha256=actual)

    def boot(self) -> dict[str, Any]:
        if self.state != "INSTALLED":
            raise OwnedRuntimeError("device must be installed before boot")
        self.state = "BOOTED"
        return self._record("BOOT", api_level=self.profile.api_level, abi=self.profile.abi)

    def grant(self, scope: str) -> dict[str, Any]:
        if self.state != "BOOTED" or scope not in self.profile.capabilities:
            raise OwnedRuntimeError("permission scope is unavailable")
        self.permissions.add(scope)
        return self._record("GRANT", scope=scope)

    def run(self, action: str, required_scope: str | None = None) -> dict[str, Any]:
        if self.stop_requested:
            return self._record("STOP_GUARD", "BLOCKED")
        if self.state != "BOOTED" or (required_scope and required_scope not in self.permissions):
            raise OwnedRuntimeError("mobile action is not admitted")
        return self._record("RUN", action=action, scope=required_scope)

    def stop(self) -> dict[str, Any]:
        self.stop_requested = True; self.state = "STOPPED"
        return self._record("GLOBAL_STOP")

    def report(self) -> dict[str, Any]:
        return {"schema": HIL_SCHEMA, "status": "PASS-SIM", "evidence": "EMULATED",
                "device": self.profile.device_id, "state": self.state,
                "artifact_sha256": self.artifact_sha256, "permissions": sorted(self.permissions),
                "audit": list(self.audit), "physical_hil": "NOT_RUN"}
