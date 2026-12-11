"""Static Docker/Compose security contracts; this does not certify a live daemon."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def service_block(document: str, name: str) -> str:
    lines = document.splitlines()
    marker = f"  {name}:"
    try:
        start = lines.index(marker)
    except ValueError as exc:
        raise AssertionError(f"Compose service is missing: {name}") from exc
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if re.fullmatch(r"  [A-Za-z0-9_-]+:", lines[index]):
            end = index
            break
    return "\n".join(lines[start:end])


class DockerArtifactContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose = read("vps/compose.yaml")
        cls.smb_compose = read("vps/compose.smb.yaml")
        cls.ignore = read("vps/.dockerignore")
        cls.ftps_entrypoint = read("vps/ftps/entrypoint.sh")
        cls.ftps_config = read("vps/ftps/proftpd.conf.template")
        cls.sftp_entrypoint = read("vps/sftp/entrypoint.sh")
        cls.smb_dockerfile = read("vps/smb/Dockerfile")
        cls.sshd_config = read("vps/sftp/sshd_config")

    def test_base_compose_has_expected_services_and_profiles(self):
        for service in ("ftps", "sftp", "media-worker"):
            with self.subTest(service=service):
                self.assertIn(f"  {service}:", self.compose)
        self.assertIn("profiles: [media]", service_block(self.compose, "media-worker"))

    def test_default_ftps_and_sftp_bind_only_to_loopback(self):
        self.assertIn('${FTPS_BIND_ADDRESS:-127.0.0.1}:2121:2121/tcp', service_block(self.compose, "ftps"))
        self.assertIn('${SFTP_BIND_ADDRESS:-127.0.0.1}:2222:2222/tcp', service_block(self.compose, "sftp"))
        self.assertIn('${FTPS_BIND_ADDRESS:-127.0.0.1}:50000-50015:50000-50015/tcp', service_block(self.compose, "ftps"))

    def test_base_services_use_no_new_privileges_and_capability_reduction(self):
        for service in ("ftps", "sftp"):
            block = service_block(self.compose, service)
            with self.subTest(service=service):
                self.assertIn("no-new-privileges:true", block)
                self.assertIn("cap_drop:", block)
                self.assertRegex(block, r"cap_drop:\n\s+- ALL")
                self.assertIn("pids_limit:", block)
                self.assertIn("mem_limit:", block)

    def test_base_services_have_bounded_json_logs_and_restart_policy(self):
        for service in ("ftps", "sftp", "media-worker"):
            block = service_block(self.compose, service)
            with self.subTest(service=service):
                self.assertIn("restart: unless-stopped", block)
                self.assertIn("driver: json-file", block)
                self.assertIn("max-size: 10m", block)
                self.assertIn("max-file: '3'", block)

    def test_ftps_secrets_are_read_only_mounts(self):
        block = service_block(self.compose, "ftps")
        for path in ("ftps_password", "tls.crt", "tls.key"):
            with self.subTest(path=path):
                self.assertRegex(block, rf"secrets/{re.escape(path)}:[^\n]*:ro")

    def test_sftp_keys_are_read_only_mounts(self):
        block = service_block(self.compose, "sftp")
        self.assertIn("./secrets/authorized_keys:/run/omega-input/authorized_keys:ro", block)
        self.assertIn("./secrets/ssh_host_ed25519_key:/run/omega-input/ssh_host_ed25519_key:ro", block)

    def test_media_worker_is_non_root_and_read_only(self):
        block = service_block(self.compose, "media-worker")
        self.assertIn('user: "10001:10001"', block)
        self.assertIn("read_only: true", block)
        self.assertIn("no-new-privileges:true", block)
        self.assertIn("cap_drop:\n      - ALL", block)
        self.assertIn("/tmp:rw,noexec,nosuid", block)
        self.assertIn("--verify-media", block)

    def test_no_privileged_host_network_or_docker_socket_mounts(self):
        combined = self.compose + "\n" + self.smb_compose
        self.assertNotRegex(combined, r"(?m)^\s*privileged:\s*true\s*$")
        self.assertNotRegex(combined, r"(?m)^\s*network_mode:\s*host\s*$")
        self.assertNotIn("/var/run/docker.sock", combined)

    def test_smb_image_install_is_noninteractive_and_preserves_base_conffiles(self):
        self.assertIn("ENV DEBIAN_FRONTEND=noninteractive", self.smb_dockerfile)
        self.assertIn("Dpkg::Options::=--force-confold", self.smb_dockerfile)

    def test_smb_default_bind_and_noncreating_bind_mounts(self):
        self.assertIn('${SMB_BIND_ADDRESS:-127.0.0.1}', self.smb_compose)
        self.assertIn("create_host_path: false", self.smb_compose)
        self.assertEqual(self.smb_compose.count("create_host_path: false"), 6)

    def test_smb_models_and_secret_mounts_are_read_only(self):
        self.assertRegex(self.smb_compose, r"source: ./smb-models\n\s+target: /srv/omega-smb/models\n\s+read_only: true")
        for secret in ("compat_password", "secure_password", "models_password"):
            with self.subTest(secret=secret):
                self.assertRegex(self.smb_compose, rf"source: ./smb-secrets/{secret}\n\s+target: [^\n]+\n\s+read_only: true")

    def test_dockerignore_excludes_secrets_data_and_build_payloads(self):
        for entry in ("secrets", "data", "models", "engine", ".env", ".git", "smb-data", "smb-models", "smb-secrets"):
            with self.subTest(entry=entry):
                self.assertIn(entry, self.ignore.splitlines())

    def test_sftp_requires_public_key_auth_and_chroot(self):
        for directive in (
            "PasswordAuthentication no",
            "KbdInteractiveAuthentication no",
            "PubkeyAuthentication yes",
            "AuthenticationMethods publickey",
            "AllowUsers omega",
            "ChrootDirectory /srv/omega-jail",
            "ForceCommand internal-sftp -d /files -u 027",
            "AllowTcpForwarding no",
            "AllowAgentForwarding no",
            "X11Forwarding no",
        ):
            with self.subTest(directive=directive):
                self.assertIn(directive, self.sshd_config)

    def test_sftp_entrypoint_checks_and_installs_keys_before_start(self):
        self.assertIn("if [ ! -s \"$src\" ]", self.sftp_entrypoint)
        self.assertIn("install -o root -g root -m 0644 /run/omega-input/authorized_keys", self.sftp_entrypoint)
        self.assertIn("install -o root -g root -m 0600 /run/omega-input/ssh_host_ed25519_key", self.sftp_entrypoint)
        self.assertIn("sshd -t -f /etc/ssh/sshd_config", self.sftp_entrypoint)
        self.assertIn("exec /usr/sbin/sshd -D -e", self.sftp_entrypoint)

    def test_ftps_requires_modern_tls_and_passive_port_range(self):
        self.assertIn("TLSRequired on", self.ftps_config)
        self.assertIn("TLSProtocol TLSv1.2 TLSv1.3", self.ftps_config)
        self.assertIn("PassivePorts 50000 50015", self.ftps_config)
        self.assertIn("DefaultRoot ~", self.ftps_config)

    def test_ftps_config_avoids_unsupported_ident_lookups_directive(self):
        self.assertNotRegex(self.ftps_config, r"(?mi)^\\s*IdentLookups\\s+")
        self.assertRegex(self.ftps_config, r"(?mi)^\\s*UseReverseDNS\\s+off\\s*$")

    def test_ftps_allows_only_declared_container_log_symlink_paths(self):
        self.assertRegex(self.ftps_config, r"(?mi)^\\s*AllowLogSymlinks\\s+on\\s*$")
        self.assertRegex(self.ftps_config, r"(?mi)^\\s*SystemLog\\s+/dev/stderr\\s*$")
        self.assertRegex(self.ftps_config, r"(?mi)^\\s*TransferLog\\s+/dev/stderr\\s*$")

    def test_ftps_entrypoint_validates_secret_certificate_and_key_pair(self):
        for guard in (
            "/run/omega/ftps_password",
            "FTPS_PUBLIC_HOST must be a safe DNS name or IPv4 address",
            "PASS",
            "openssl x509 -in /run/omega/tls.crt -noout",
            "openssl pkey -in /run/omega/tls.key -noout",
            'if [ "$CERT_PUB" != "$PRIV_PUB" ]',
            "proftpd -t -c /etc/proftpd/omega.conf",
        ):
            with self.subTest(guard=guard):
                self.assertIn(guard, self.ftps_entrypoint)


if __name__ == "__main__":
    unittest.main()
