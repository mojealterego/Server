"""Deterministic Docker/FTPS/SFTP/SMB contract simulations; no daemon is invoked."""
from pathlib import Path
import unittest

from tools.docker_runtime_sim import (
    FtpsSimulator, ProtocolDenied, RuntimeContract, RuntimeLifecycleSimulator,
    SftpSimulator, SmbSimulator, run_qualification,
)

ROOT = Path(__file__).resolve().parents[1]


class DockerRuntimeSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = RuntimeContract.from_repository(ROOT)

    def test_checked_in_runtime_contract_is_complete(self):
        self.assertEqual(self.contract.validate(), [])

    def test_all_compose_services_have_bounded_runtime_resources(self):
        self.assertEqual(set(self.contract.bounded_services), {"ftps", "sftp", "smb", "media-worker"})

    def test_ftps_tls12_and_tls13_passive_roundtrip(self):
        for version in ("TLSv1.2", "TLSv1.3"):
            with self.subTest(version=version):
                service = FtpsSimulator(self.contract, "a-strong-fixture-password")
                service.auth_tls(version)
                service.login("a-strong-fixture-password")
                service.protect_data(True)
                service.upload("folder/sample.bin", b"roundtrip", self.contract.passive_ports[0])
                self.assertEqual(service.download("folder/sample.bin", self.contract.passive_ports[1]), b"roundtrip")

    def test_ftps_rejects_cleartext_login(self):
        with self.assertRaises(ProtocolDenied):
            FtpsSimulator(self.contract, "fixture-secret").login("fixture-secret", cleartext=True)

    def test_ftps_rejects_login_before_tls_upgrade(self):
        with self.assertRaises(ProtocolDenied):
            FtpsSimulator(self.contract, "fixture-secret").login("fixture-secret")

    def test_ftps_rejects_tls_below_minimum(self):
        with self.assertRaises(ProtocolDenied):
            FtpsSimulator(self.contract, "fixture-secret").auth_tls("TLSv1.1")

    def test_ftps_rejects_wrong_password(self):
        service = FtpsSimulator(self.contract, "correct-secret")
        service.auth_tls("TLSv1.2")
        with self.assertRaises(ProtocolDenied):
            service.login("wrong-secret")

    def test_ftps_requires_private_data_channel(self):
        service = FtpsSimulator(self.contract, "fixture-secret")
        service.auth_tls("TLSv1.3")
        service.login("fixture-secret")
        with self.assertRaises(ProtocolDenied):
            service.protect_data(False)

    def test_ftps_rejects_data_channel_and_transfer_before_login(self):
        service = FtpsSimulator(self.contract, "fixture-secret")
        service.auth_tls("TLSv1.2")
        with self.assertRaises(ProtocolDenied):
            service.protect_data(True)
        with self.assertRaises(ProtocolDenied):
            service.upload("unauthenticated.bin", b"blocked", self.contract.passive_ports[0])
        with self.assertRaises(ProtocolDenied):
            service.download("unauthenticated.bin", self.contract.passive_ports[0])

    def test_ftps_tls_renegotiation_invalidates_authenticated_data_session(self):
        service = FtpsSimulator(self.contract, "fixture-secret")
        service.auth_tls("TLSv1.2")
        service.login("fixture-secret")
        service.protect_data(True)
        service.auth_tls("TLSv1.3")
        with self.assertRaises(ProtocolDenied):
            service.upload("stale-session.bin", b"blocked", self.contract.passive_ports[0])
        service.login("fixture-secret")
        service.protect_data(True)
        service.upload("fresh-session.bin", b"allowed", self.contract.passive_ports[0])
        self.assertEqual(service.download("fresh-session.bin", self.contract.passive_ports[0]), b"allowed")

    def test_ftps_passive_ports_are_bounded(self):
        service = FtpsSimulator(self.contract, "fixture-secret")
        service.auth_tls("TLSv1.2")
        service.login("fixture-secret")
        service.protect_data(True)
        with self.assertRaises(ProtocolDenied):
            service.upload("sample.bin", b"x", self.contract.passive_ports[1] + 1)

    def test_ftps_rejects_path_escape(self):
        service = FtpsSimulator(self.contract, "fixture-secret")
        service.auth_tls("TLSv1.2")
        service.login("fixture-secret")
        service.protect_data(True)
        with self.assertRaises(ProtocolDenied):
            service.upload("../outside.bin", b"x", self.contract.passive_ports[0])

    def test_ftps_event_log_does_not_expose_password_or_payload(self):
        secret = "never-log-this-secret"
        payload = b"private-fixture-payload"
        service = FtpsSimulator(self.contract, secret)
        service.auth_tls("TLSv1.3")
        service.login(secret)
        service.protect_data(True)
        service.upload("sample.bin", payload, self.contract.passive_ports[0])
        events = " ".join(service.events)
        self.assertNotIn(secret, events)
        self.assertNotIn(payload.decode(), events)

    def test_sftp_public_key_roundtrip(self):
        service = SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA")
        service.authenticate(public_key="ssh-ed25519 AAAA-OMEGA")
        service.write("/files/sample.bin", b"sftp-data")
        self.assertEqual(service.read("sample.bin"), b"sftp-data")

    def test_sftp_rejects_read_and_write_before_authentication(self):
        service = SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA")
        with self.assertRaises(ProtocolDenied):
            service.write("unauthenticated.bin", b"blocked")
        with self.assertRaises(ProtocolDenied):
            service.read("existing-or-missing.bin")

    def test_sftp_rejects_wrong_public_key(self):
        with self.assertRaises(ProtocolDenied):
            SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA").authenticate(public_key="ssh-ed25519 WRONG")

    def test_sftp_rejects_password_authentication(self):
        with self.assertRaises(ProtocolDenied):
            SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA").authenticate(password="password")

    def test_sftp_chroot_blocks_parent_traversal(self):
        service = SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA")
        service.authenticate(public_key="ssh-ed25519 AAAA-OMEGA")
        with self.assertRaises(ProtocolDenied):
            service.write("../../etc/passwd", b"bad")

    def test_sftp_absolute_paths_stay_inside_chroot(self):
        service = SftpSimulator(self.contract, "ssh-ed25519 AAAA-OMEGA")
        service.authenticate(public_key="ssh-ed25519 AAAA-OMEGA")
        service.write("/files/docs/data.bin", b"inside")
        self.assertEqual(service.read("docs/data.bin"), b"inside")

    def test_smb2_signed_compatibility_roundtrip(self):
        service = SmbSimulator(self.contract)
        service.connect("omega-compat", "omega-compat", "SMB2_10", signed=True, encrypted=False)
        service.write("omega-compat", "sample.bin", b"smb2-data")
        self.assertEqual(service.read("omega-compat", "sample.bin"), b"smb2-data")

    def test_smb3_encrypted_secure_roundtrip(self):
        service = SmbSimulator(self.contract)
        service.connect("omega-secure", "omega-secure", "SMB3_11", signed=True, encrypted=True)
        service.write("omega-secure", "sample.bin", b"smb3-data")
        self.assertEqual(service.read("omega-secure", "sample.bin"), b"smb3-data")

    def test_smb_models_are_readable_but_not_writable(self):
        service = SmbSimulator(self.contract)
        service.connect("omega-models", "omega-model-reader", "SMB3_11", signed=True, encrypted=True)
        with self.assertRaises(ProtocolDenied):
            service.write("omega-models", "weights.bin", b"forbidden")

    def test_smb_rejects_smb1_downgrade(self):
        with self.assertRaises(ProtocolDenied):
            SmbSimulator(self.contract).connect("omega-compat", "omega-compat", "NT1", signed=True, encrypted=False)

    def test_smb_rejects_unknown_share_read_without_leaking_key_error(self):
        with self.assertRaises(ProtocolDenied):
            SmbSimulator(self.contract).read("unknown-share", "secret.bin")

    def test_smb_rejects_wrong_account(self):
        with self.assertRaises(ProtocolDenied):
            SmbSimulator(self.contract).connect("omega-secure", "omega-compat", "SMB3_11", signed=True, encrypted=True)

    def test_smb_rejects_unsigned_session(self):
        with self.assertRaises(ProtocolDenied):
            SmbSimulator(self.contract).connect("omega-compat", "omega-compat", "SMB2_10", signed=False, encrypted=False)

    def test_smb_rejects_unencrypted_secure_share(self):
        with self.assertRaises(ProtocolDenied):
            SmbSimulator(self.contract).connect("omega-secure", "omega-secure", "SMB3_11", signed=True, encrypted=False)

    def test_lifecycle_starts_all_services(self):
        results = RuntimeLifecycleSimulator(self.contract).start_profile()
        self.assertEqual(set(results), {"ftps", "sftp", "smb", "media-worker"})
        self.assertTrue(all(result.status == "PASS" for result in results.values()))

    def test_lifecycle_recovers_from_transient_crash(self):
        result = RuntimeLifecycleSimulator(self.contract).start("ftps", "crash_once")
        self.assertEqual((result.status, result.attempts), ("PASS", 2))

    def test_lifecycle_fails_closed_for_missing_secret(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("ftps", "missing_secret")
        self.assertEqual(result.status, "FAIL")
        self.assertNotIn("ftps", runtime.started)

    def test_lifecycle_fails_closed_for_missing_volume(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("smb", "missing_volume")
        self.assertEqual(result.status, "FAIL")
        self.assertNotIn("smb", runtime.started)

    def test_lifecycle_fails_closed_for_port_conflict(self):
        self.assertEqual(RuntimeLifecycleSimulator(self.contract).start("sftp", "port_conflict").status, "FAIL")

    def test_lifecycle_bounds_restart_attempts(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("media-worker", "crash_always")
        self.assertEqual((result.status, result.attempts), ("FAIL", runtime.MAX_ATTEMPTS))
        self.assertEqual(runtime.events.count("MEDIA-WORKER_CRASH"), runtime.MAX_ATTEMPTS)
        self.assertEqual(runtime.events.count("MEDIA-WORKER_RESTART"), runtime.MAX_ATTEMPTS)

    def test_lifecycle_readiness_timeout_exhausts_retry_budget(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("sftp", "readiness_timeout")
        self.assertEqual((result.status, result.attempts), ("FAIL", runtime.MAX_ATTEMPTS))
        self.assertNotIn("sftp", runtime.started)
        self.assertEqual(runtime.events.count("SFTP_READINESS_TIMEOUT"), runtime.MAX_ATTEMPTS)

    def test_lifecycle_resource_limit_violation_fails_closed(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("media-worker", "resource_limit_exceeded")
        self.assertEqual((result.status, result.attempts), ("FAIL", 1))
        self.assertNotIn("media-worker", runtime.started)

    def test_lifecycle_secret_permission_failure_fails_closed(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("ftps", "secret_permission_denied")
        self.assertEqual((result.status, result.attempts), ("FAIL", 1))
        self.assertNotIn("ftps", runtime.started)

    def test_lifecycle_unknown_fault_mode_fails_closed(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.start("ftps", "misspelled_fault")
        self.assertEqual((result.status, result.attempts), ("FAIL", 0))
        self.assertNotIn("ftps", runtime.started)

    def test_failed_restart_removes_service_from_ready_set(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        self.assertEqual(runtime.start("smb").status, "PASS")
        failed = runtime.start("smb", "readiness_timeout")
        self.assertEqual(failed.status, "FAIL")
        self.assertNotIn("smb", runtime.started)

    def test_operator_stop_is_not_restarted(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        runtime.start("smb")
        runtime.stop("smb")
        self.assertEqual(runtime.start("smb").status, "STOPPED")

    def test_operator_stop_rejects_unknown_service_without_creating_state(self):
        runtime = RuntimeLifecycleSimulator(self.contract)
        result = runtime.stop("unknown-service")
        self.assertEqual(result.status, "FAIL")
        self.assertNotIn("unknown-service", runtime.stopped_by_operator)

    def test_machine_qualification_reports_all_simulations_pass(self):
        report = run_qualification(ROOT)
        self.assertEqual(report["status"], "SIM_PASS", report["failed_scenarios"])
        self.assertEqual(report["passed_scenarios"], report["executed_scenarios"])
        self.assertGreaterEqual(report["executed_scenarios"], 20)
        self.assertTrue(any("No Docker daemon" in item for item in report["limitations"]))


if __name__ == "__main__":
    unittest.main()
