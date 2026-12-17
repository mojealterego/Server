#!/usr/bin/env python3
"""Simulation-first qualification of OMEGA Docker service contracts.

Reads the checked-in Compose/daemon configuration and exercises deterministic
FTPS/SFTP/SMB policy models and service lifecycle faults. No Docker daemon,
container process, or native protocol wire stack is started.
"""
from __future__ import annotations

import argparse
import configparser
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
from typing import Any


class ContractError(ValueError):
    pass


class ProtocolDenied(PermissionError):
    pass


def service_block(document: str, name: str) -> str:
    lines = document.splitlines()
    marker = f"  {name}:"
    try:
        start = lines.index(marker)
    except ValueError as exc:
        raise ContractError(f"missing Compose service: {name}") from exc
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if re.fullmatch(r"  [A-Za-z0-9_-]+:", lines[index]):
            end = index
            break
    return "\n".join(lines[start:end])


def directive(document: str, name: str, expected: str) -> bool:
    match = re.search(r"(?im)^\s*" + re.escape(name) + r"\s+(.+?)\s*$", document)
    return bool(match and match.group(1).strip().strip('"') == expected)


@dataclass(frozen=True)
class RuntimeContract:
    ftps_tls_required: bool
    ftps_tls_versions: tuple[str, ...]
    ftps_jail: bool
    passive_ports: tuple[int, int]
    sftp_publickey_only: bool
    sftp_forwarding_disabled: bool
    sftp_chroot: str
    sftp_command: str
    smb_min: str
    smb_max: str
    smb_signing: bool
    smb_encrypted_shares: bool
    smb_models_read_only: bool
    smb_guest_disabled: bool
    smb_acls: tuple[str, ...]
    services: tuple[str, ...]
    bounded_services: tuple[str, ...]
    read_only_secrets: bool
    media_hardened: bool

    @classmethod
    def from_repository(cls, root: Path) -> "RuntimeContract":
        root = Path(root)
        compose = (root / "vps/compose.yaml").read_text(encoding="utf-8")
        smb_compose = (root / "vps/compose.smb.yaml").read_text(encoding="utf-8")
        ftps_conf = (root / "vps/ftps/proftpd.conf.template").read_text(encoding="utf-8")
        sftp_conf = (root / "vps/sftp/sshd_config").read_text(encoding="utf-8")
        smb_conf = configparser.ConfigParser(interpolation=None, delimiters=("="))
        smb_conf.read(root / "vps/smb/smb.conf", encoding="utf-8")
        tls = re.search(r"(?im)^\s*TLSProtocol\s+(.+?)\s*$", ftps_conf)
        passive = re.search(r"(?im)^\s*PassivePorts\s+(\d+)\s+(\d+)\s*$", ftps_conf)
        required = ("global", "omega-compat", "omega-secure", "omega-models")
        if not tls or not passive or any(section not in smb_conf for section in required):
            raise ContractError("incomplete protocol configuration")

        ftps = service_block(compose, "ftps")
        sftp = service_block(compose, "sftp")
        media = service_block(compose, "media-worker")
        smb = service_block(smb_compose, "smb")
        ssh: dict[str, str] = {}
        for key in ("PasswordAuthentication", "KbdInteractiveAuthentication", "PubkeyAuthentication",
                    "AuthenticationMethods", "ChrootDirectory", "ForceCommand"):
            match = re.search(r"(?im)^\s*" + re.escape(key) + r"\s+(.+?)\s*$", sftp_conf)
            ssh[key] = match.group(1) if match else ""
        global_smb = smb_conf["global"]
        bounded = tuple(name for name, block in (("ftps", ftps), ("sftp", sftp),
                                                   ("smb", smb), ("media-worker", media))
                        if "pids_limit:" in block and "mem_limit:" in block)
        secrets_ro = (
            all(re.search(rf"(?m)^\s*-[^\n]*{re.escape(key)}[^\n]*:ro[\"']?\s*$", ftps)
                for key in ("ftps_password", "tls.crt", "tls.key"))
            and "authorized_keys:/run/omega-input/authorized_keys:ro" in sftp
            and "ssh_host_ed25519_key:/run/omega-input/ssh_host_ed25519_key:ro" in sftp
            and smb.count("read_only: true") >= 4
        )
        media_hardened = (
            'user: "10001:10001"' in media and "read_only: true" in media
            and "no-new-privileges:true" in media
            and re.search(r"(?m)^\s*cap_drop:\s*\n\s+- ALL", media) is not None
        )
        return cls(
            ftps_tls_required=directive(ftps_conf, "TLSRequired", "on"),
            ftps_tls_versions=tuple(tls.group(1).split()),
            ftps_jail=directive(ftps_conf, "DefaultRoot", "~"),
            passive_ports=(int(passive.group(1)), int(passive.group(2))),
            sftp_publickey_only=(
                ssh["PasswordAuthentication"].lower() == "no"
                and ssh["KbdInteractiveAuthentication"].lower() == "no"
                and ssh["PubkeyAuthentication"].lower() == "yes"
                and ssh["AuthenticationMethods"] == "publickey"
            ),
            sftp_forwarding_disabled=all(directive(sftp_conf, key, "no")
                                          for key in ("AllowTcpForwarding", "AllowAgentForwarding", "X11Forwarding")),
            sftp_chroot=ssh["ChrootDirectory"],
            sftp_command=ssh["ForceCommand"],
            smb_min=global_smb.get("server min protocol", ""),
            smb_max=global_smb.get("server max protocol", ""),
            smb_signing=global_smb.get("server signing", "").lower() == "mandatory",
            smb_encrypted_shares=(
                smb_conf["omega-secure"].get("server smb encrypt", "") == "required"
                and smb_conf["omega-models"].get("server smb encrypt", "") == "required"
            ),
            smb_models_read_only=smb_conf["omega-models"].get("read only", "").lower() == "yes",
            smb_guest_disabled=all(smb_conf[s].get("guest ok", "no").lower() == "no"
                                   for s in ("omega-compat", "omega-secure", "omega-models")),
            smb_acls=tuple(smb_conf[s].get("valid users", "")
                           for s in ("omega-compat", "omega-secure", "omega-models")),
            services=tuple(s for s in ("ftps", "sftp", "media-worker") if f"  {s}:" in compose)
                     + (("smb",) if "  smb:" in smb_compose else ()),
            bounded_services=bounded,
            read_only_secrets=bool(secrets_ro),
            media_hardened=bool(media_hardened),
        )

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.ftps_tls_required or not {"TLSv1.2", "TLSv1.3"}.issubset(self.ftps_tls_versions):
            errors.append("FTPS must require TLS 1.2 and TLS 1.3")
        if not self.ftps_jail:
            errors.append("FTPS user must be jailed to its home directory")
        low, high = self.passive_ports
        if low < 1024 or high > 65535 or low > high:
            errors.append("invalid FTPS passive port range")
        if (not self.sftp_publickey_only or self.sftp_chroot != "/srv/omega-jail"
                or "internal-sftp" not in self.sftp_command):
            errors.append("SFTP must require public-key auth and a chrooted internal-sftp command")
        if not self.sftp_forwarding_disabled:
            errors.append("SFTP port, agent and X11 forwarding must be disabled")
        if self.smb_min != "SMB2_02" or self.smb_max != "SMB3_11" or not self.smb_signing:
            errors.append("SMB dialect floor/ceiling or signing policy is unsafe")
        if not self.smb_encrypted_shares or not self.smb_models_read_only:
            errors.append("SMB secure/model shares must require encryption; models must be read-only")
        if not self.smb_guest_disabled or self.smb_acls != (
            "omega-compat", "omega-secure", "omega-secure omega-model-reader"
        ):
            errors.append("SMB guest access or share account policy is unsafe")
        if set(self.services) != {"ftps", "sftp", "smb", "media-worker"}:
            errors.append("unexpected service set")
        if set(self.bounded_services) != {"ftps", "sftp", "smb", "media-worker"}:
            errors.append("every service must have memory and PID limits")
        if not self.read_only_secrets:
            errors.append("protocol secrets and SMB model mounts must be read-only")
        if not self.media_hardened:
            errors.append("media worker must be non-root with read-only root filesystem")
        return errors


class FtpsSimulator:
    def __init__(self, contract: RuntimeContract, password: str):
        self.contract = contract
        self._password = password
        self.tls: str | None = None
        self.authenticated = False
        self.data_private = False
        self.files: dict[str, bytes] = {}
        self.events: list[str] = []

    def auth_tls(self, version: str) -> None:
        if not self.contract.ftps_tls_required or version not in self.contract.ftps_tls_versions:
            raise ProtocolDenied("TLS version rejected")
        # A new TLS negotiation invalidates the previous authenticated/data-channel state.
        self.tls = version
        self.authenticated = False
        self.data_private = False
        self.events.append("AUTH_TLS_ACCEPTED")

    def login(self, password: str, *, cleartext: bool = False) -> None:
        # A failed re-authentication must not leave a previously authenticated session usable.
        self.authenticated = False
        self.data_private = False
        if cleartext or self.tls is None or password != self._password:
            raise ProtocolDenied("FTPS login rejected")
        self.authenticated = True
        self.events.append("LOGIN_ACCEPTED")

    def protect_data(self, private: bool) -> None:
        if self.tls is None or not self.authenticated or not private:
            raise ProtocolDenied("FTPS data channel requires an authenticated TLS session and private protection")
        self.data_private = True
        self.events.append("DATA_PROTECTION_PRIVATE")

    @staticmethod
    def safe_path(path: str) -> str:
        value = PurePosixPath(path)
        if value.is_absolute() or not value.parts or ".." in value.parts:
            raise ProtocolDenied("path escapes FTP user root")
        return str(value)

    def upload(self, path: str, payload: bytes, passive_port: int) -> None:
        low, high = self.contract.passive_ports
        if not self.authenticated or not self.data_private or not low <= passive_port <= high:
            raise ProtocolDenied("authenticated protected passive data channel required")
        self.files[self.safe_path(path)] = bytes(payload)
        self.events.append("UPLOAD_COMPLETED")

    def download(self, path: str, passive_port: int) -> bytes:
        low, high = self.contract.passive_ports
        if not self.authenticated or not self.data_private or not low <= passive_port <= high:
            raise ProtocolDenied("authenticated protected passive data channel required")
        safe = self.safe_path(path)
        if safe not in self.files:
            raise ProtocolDenied("file not found")
        self.events.append("DOWNLOAD_COMPLETED")
        return self.files[safe]


class SftpSimulator:
    def __init__(self, contract: RuntimeContract, key: str):
        self.contract = contract
        self._key = key
        self.authenticated = False
        self.files: dict[str, bytes] = {}
        self.events: list[str] = []

    def authenticate(self, *, public_key: str | None = None, password: str | None = None) -> None:
        self.authenticated = False
        if not self.contract.sftp_publickey_only or password is not None or public_key != self._key:
            raise ProtocolDenied("SFTP authentication rejected")
        self.authenticated = True
        self.events.append("PUBLIC_KEY_AUTHENTICATED")

    def _require_authentication(self) -> None:
        if not self.authenticated:
            raise ProtocolDenied("SFTP session is not authenticated")

    @staticmethod
    def jail_path(path: str) -> str:
        parts = [part for part in path.replace("\\", "/").split("/") if part not in ("", ".")]
        if ".." in parts:
            raise ProtocolDenied("SFTP chroot escape rejected")
        if path.startswith("/") and parts and parts[0] == "files":
            parts = parts[1:]
        if not parts:
            raise ProtocolDenied("file path required")
        return "/".join(parts)

    def write(self, path: str, payload: bytes) -> None:
        self._require_authentication()
        self.files[self.jail_path(path)] = bytes(payload)
        self.events.append("WRITE_COMPLETED")

    def read(self, path: str) -> bytes:
        self._require_authentication()
        safe = self.jail_path(path)
        if safe not in self.files:
            raise ProtocolDenied("file not found")
        self.events.append("READ_COMPLETED")
        return self.files[safe]


class SmbSimulator:
    ACL = {
        "omega-compat": {"omega-compat"},
        "omega-secure": {"omega-secure"},
        "omega-models": {"omega-secure", "omega-model-reader"},
    }

    def __init__(self, contract: RuntimeContract):
        self.contract = contract
        self.files: dict[str, dict[str, bytes]] = {share: {} for share in self.ACL}
        self.sessions: dict[str, str] = {}
        self.events: list[str] = []

    def connect(self, share: str, account: str, dialect: str, *, signed: bool, encrypted: bool) -> None:
        if dialect not in ("SMB2_10", "SMB3_11") or not signed or not self.contract.smb_signing:
            raise ProtocolDenied("SMB dialect or signing rejected")
        if share not in self.ACL or account not in self.ACL[share]:
            raise ProtocolDenied("SMB share authorization rejected")
        if share in ("omega-secure", "omega-models") and (dialect != "SMB3_11" or not encrypted):
            raise ProtocolDenied("secure SMB share requires encrypted SMB3")
        self.sessions[share] = account
        self.events.append("SESSION_ACCEPTED_" + share)

    def write(self, share: str, path: str, payload: bytes) -> None:
        if share not in self.ACL or share not in self.sessions or share == "omega-models":
            raise ProtocolDenied("SMB share is not writable")
        if not path or path.startswith("/") or ".." in PurePosixPath(path).parts:
            raise ProtocolDenied("invalid SMB path")
        self.files[share][path] = bytes(payload)
        self.events.append("WRITE_COMPLETED_" + share)

    def read(self, share: str, path: str) -> bytes:
        if share not in self.ACL or share not in self.sessions or path not in self.files[share]:
            raise ProtocolDenied("SMB read rejected")
        self.events.append("READ_COMPLETED_" + share)
        return self.files[share][path]


@dataclass(frozen=True)
class ServiceResult:
    service: str
    status: str
    attempts: int
    reason: str


class RuntimeLifecycleSimulator:
    SERVICES = ("ftps", "sftp", "smb", "media-worker")
    MAX_ATTEMPTS = 3
    FATAL_FAULTS = frozenset({
        "missing_secret", "secret_permission_denied", "missing_volume",
        "port_conflict", "resource_limit_exceeded",
    })
    RETRY_FAULTS = frozenset({"crash_always", "unhealthy", "readiness_timeout"})

    def __init__(self, contract: RuntimeContract):
        self.contract = contract
        # A service is in started only after its modeled readiness check succeeds.
        self.started: set[str] = set()
        self.stopped_by_operator: set[str] = set()
        self.events: list[str] = []

    def start(self, service: str, fault: str = "none") -> ServiceResult:
        if service not in self.SERVICES or service not in self.contract.services:
            return ServiceResult(service, "FAIL", 0, "unknown service")
        if service in self.stopped_by_operator:
            return ServiceResult(service, "STOPPED", 0, "operator stop respected")

        self.started.discard(service)
        supported_faults = self.FATAL_FAULTS | self.RETRY_FAULTS | {"none", "crash_once"}
        if fault not in supported_faults:
            self.events.append(service.upper() + "_START_REFUSED")
            return ServiceResult(service, "FAIL", 0, "unknown fault mode")

        if fault in self.FATAL_FAULTS:
            self.events.append(service.upper() + "_START_REFUSED")
            return ServiceResult(service, "FAIL", 1, fault)

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            if fault == "crash_once" and attempt == 1:
                self.events.append(service.upper() + "_CRASH")
                self.events.append(service.upper() + "_RESTART")
                continue
            if fault in self.RETRY_FAULTS:
                if fault == "readiness_timeout":
                    self.events.append(service.upper() + "_READINESS_TIMEOUT")
                elif fault == "unhealthy":
                    self.events.append(service.upper() + "_UNHEALTHY")
                else:
                    self.events.append(service.upper() + "_CRASH")
                self.events.append(service.upper() + "_RESTART")
                continue
            self.started.add(service)
            self.events.append(service.upper() + "_READY")
            return ServiceResult(service, "PASS", attempt, "readiness check passed")

        self.events.append(service.upper() + "_DEGRADED")
        return ServiceResult(service, "FAIL", self.MAX_ATTEMPTS, "readiness/restart budget exhausted")

    def stop(self, service: str) -> ServiceResult:
        if service not in self.SERVICES or service not in self.contract.services:
            return ServiceResult(service, "FAIL", 0, "unknown service")
        self.started.discard(service)
        self.stopped_by_operator.add(service)
        self.events.append(service.upper() + "_OPERATOR_STOP")
        return ServiceResult(service, "STOPPED", 1, "operator stop; no restart")

    def start_profile(self, faults: dict[str, str] | None = None) -> dict[str, ServiceResult]:
        faults = faults or {}
        return {service: self.start(service, faults.get(service, "none")) for service in self.SERVICES}


def run_qualification(root: Path) -> dict[str, Any]:
    contract = RuntimeContract.from_repository(root)
    errors = contract.validate()
    results: dict[str, str] = {"source_contract": "PASS" if not errors else "FAIL"}
    evidence: dict[str, Any] = {"contract_errors": errors}

    for version in ("TLSv1.2", "TLSv1.3"):
        service = FtpsSimulator(contract, "correct-horse-battery-staple")
        service.auth_tls(version)
        service.login("correct-horse-battery-staple")
        service.protect_data(True)
        service.upload("docs/probe.bin", b"omega-ftps-probe", contract.passive_ports[0])
        evidence["ftps_" + version.lower()] = service.download("docs/probe.bin", contract.passive_ports[1]).decode("ascii")
        results["ftps_" + version.lower() + "_protected_passive_roundtrip"] = "PASS"

    def authenticated_ftps() -> FtpsSimulator:
        session = FtpsSimulator(contract, "correct-horse-battery-staple")
        session.auth_tls("TLSv1.2")
        session.login("correct-horse-battery-staple")
        session.protect_data(True)
        return session

    ftps_control = authenticated_ftps()
    for name, action in (
        ("cleartext_login", lambda: FtpsSimulator(contract, "fixture-secret").login("fixture-secret", cleartext=True)),
        ("weak_tls", lambda: FtpsSimulator(contract, "fixture-secret").auth_tls("TLSv1.1")),
        ("wrong_password", lambda: authenticated_ftps().login("wrong-password")),
        ("clear_data", lambda: authenticated_ftps().protect_data(False)),
        ("passive_port_outside_range", lambda: authenticated_ftps().upload("bad.bin", b"x", contract.passive_ports[1] + 1)),
    ):
        try:
            action()
        except ProtocolDenied:
            results["ftps_reject_" + name] = "PASS"
        else:
            results["ftps_reject_" + name] = "FAIL"

    ftps_unauthenticated = FtpsSimulator(contract, "fixture-secret")
    ftps_unauthenticated.auth_tls("TLSv1.2")
    try:
        ftps_unauthenticated.protect_data(True)
    except ProtocolDenied:
        results["ftps_reject_data_channel_before_login"] = "PASS"
    else:
        results["ftps_reject_data_channel_before_login"] = "FAIL"

    ftps_control.auth_tls("TLSv1.3")
    try:
        ftps_control.upload("stale-session.bin", b"x", contract.passive_ports[0])
    except ProtocolDenied:
        results["ftps_tls_renegotiation_resets_session"] = "PASS"
    else:
        results["ftps_tls_renegotiation_resets_session"] = "FAIL"

    sftp = SftpSimulator(contract, "ssh-ed25519 AAAATEST-OMEGA")
    sftp.authenticate(public_key="ssh-ed25519 AAAATEST-OMEGA")
    sftp.write("/files/docs/probe.bin", b"omega-sftp-probe")
    results["sftp_public_key_roundtrip"] = "PASS" if sftp.read("docs/probe.bin") == b"omega-sftp-probe" else "FAIL"

    unauthenticated_sftp = SftpSimulator(contract, "ssh-ed25519 AAAATEST-OMEGA")
    for name, action in (
        ("read_before_authentication", lambda: unauthenticated_sftp.read("private.bin")),
        ("write_before_authentication", lambda: unauthenticated_sftp.write("private.bin", b"x")),
    ):
        try:
            action()
        except ProtocolDenied:
            results["sftp_reject_" + name] = "PASS"
        else:
            results["sftp_reject_" + name] = "FAIL"

    for name, credentials in (("wrong_key", {"public_key": "ssh-ed25519 WRONG"}),
                              ("password", {"password": "not-accepted"})):
        try:
            SftpSimulator(contract, "ssh-ed25519 AAAATEST-OMEGA").authenticate(**credentials)
        except ProtocolDenied:
            results["sftp_reject_" + name] = "PASS"
        else:
            results["sftp_reject_" + name] = "FAIL"
    try:
        sftp.write("../../etc/passwd", b"forbidden")
    except ProtocolDenied:
        results["sftp_reject_chroot_escape"] = "PASS"
    else:
        results["sftp_reject_chroot_escape"] = "FAIL"

    smb = SmbSimulator(contract)
    smb.connect("omega-compat", "omega-compat", "SMB2_10", signed=True, encrypted=False)
    smb.write("omega-compat", "probe.bin", b"omega-smb2-probe")
    results["smb2_signed_compat_roundtrip"] = "PASS" if smb.read("omega-compat", "probe.bin") == b"omega-smb2-probe" else "FAIL"
    smb.connect("omega-secure", "omega-secure", "SMB3_11", signed=True, encrypted=True)
    smb.write("omega-secure", "probe.bin", b"omega-smb3-probe")
    results["smb3_encrypted_secure_roundtrip"] = "PASS" if smb.read("omega-secure", "probe.bin") == b"omega-smb3-probe" else "FAIL"
    smb.connect("omega-models", "omega-model-reader", "SMB3_11", signed=True, encrypted=True)
    results["smb3_encrypted_models_read"] = "PASS"
    for name, action in (
        ("smb1_downgrade", lambda: smb.connect("omega-compat", "omega-compat", "NT1", signed=True, encrypted=False)),
        ("wrong_account", lambda: smb.connect("omega-secure", "omega-compat", "SMB3_11", signed=True, encrypted=True)),
        ("unsigned_session", lambda: smb.connect("omega-compat", "omega-compat", "SMB2_10", signed=False, encrypted=False)),
        ("unencrypted_secure_share", lambda: smb.connect("omega-secure", "omega-secure", "SMB3_11", signed=True, encrypted=False)),
        ("models_write", lambda: smb.write("omega-models", "probe.bin", b"forbidden")),
        ("unknown_share_read", lambda: smb.read("unknown-share", "probe.bin")),
    ):
        try:
            action()
        except ProtocolDenied:
            results["smb_reject_" + name] = "PASS"
        else:
            results["smb_reject_" + name] = "FAIL"

    runtime = RuntimeLifecycleSimulator(contract)
    profile = runtime.start_profile()
    results["runtime_profile_start"] = "PASS" if all(item.status == "PASS" for item in profile.values()) else "FAIL"
    results["runtime_transient_crash_recovery"] = "PASS" if runtime.start("ftps", "crash_once").attempts == 2 else "FAIL"
    results["runtime_missing_secret_fails_closed"] = "PASS" if runtime.start("ftps", "missing_secret").status == "FAIL" else "FAIL"
    results["runtime_missing_volume_fails_closed"] = "PASS" if runtime.start("smb", "missing_volume").status == "FAIL" else "FAIL"
    results["runtime_port_conflict_fails_closed"] = "PASS" if runtime.start("sftp", "port_conflict").status == "FAIL" else "FAIL"
    results["runtime_restart_budget_bounded"] = "PASS" if runtime.start("media-worker", "crash_always").attempts == runtime.MAX_ATTEMPTS else "FAIL"

    readiness = runtime.start("sftp", "readiness_timeout")
    results["runtime_readiness_timeout_fails_closed"] = (
        "PASS" if readiness.status == "FAIL" and readiness.attempts == runtime.MAX_ATTEMPTS
        and "sftp" not in runtime.started else "FAIL"
    )
    resource_limit = runtime.start("media-worker", "resource_limit_exceeded")
    results["runtime_resource_limit_fails_closed"] = (
        "PASS" if resource_limit.status == "FAIL" and "media-worker" not in runtime.started else "FAIL"
    )
    secret_permissions = runtime.start("ftps", "secret_permission_denied")
    results["runtime_secret_permission_fails_closed"] = (
        "PASS" if secret_permissions.status == "FAIL" and "ftps" not in runtime.started else "FAIL"
    )
    unknown_fault = runtime.start("smb", "unsupported_fault")
    results["runtime_unknown_fault_fails_closed"] = "PASS" if unknown_fault.status == "FAIL" else "FAIL"

    runtime.stop("smb")
    results["runtime_operator_stop_respected"] = "PASS" if runtime.start("smb").status == "STOPPED" else "FAIL"

    passed = sum(value == "PASS" for value in results.values())
    failed = [name for name, value in results.items() if value != "PASS"]
    return {
        "schema": "omega.docker.runtime-simulation.v1",
        "status": "SIM_PASS" if not failed else "SIM_FAIL",
        "executed_scenarios": len(results),
        "passed_scenarios": passed,
        "failed_scenarios": failed,
        "results": results,
        "evidence": evidence,
        "limitations": [
            "No Docker daemon, OCI runtime, Compose up, or real container process was started.",
            "FTPS TLS, SFTP SSH authentication, and SMB dialect/signing/encryption are behavioral models, not native wire implementations.",
            "Checked-in configuration is parsed directly; lifecycle and protocol behavior use deterministic in-process adapters.",
            "No production VPS deployment, host networking, throughput, latency, or resource consumption was certified.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = run_qualification(args.root)
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        print(f"DOCKER_RUNTIME_SIMULATION={report['status']} scenarios={report['executed_scenarios']} "
              f"passed={report['passed_scenarios']} failed={len(report['failed_scenarios'])}")
        for name, status in report["results"].items():
            print(f"{status} {name}")
        for limit in report["limitations"]:
            print("LIMITATION " + limit)
    return 0 if report["status"] == "SIM_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
