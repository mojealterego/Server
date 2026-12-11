"""Unit tests for read-only Docker/OCI runtime preflight."""
from __future__ import annotations

import json
import subprocess
import unittest

from tools.oci_runtime_preflight import evaluate_docker_info, run_preflight


GOOD_INFO = {
    "ServerVersion": "27.5.1",
    "OSType": "linux",
    "CgroupVersion": "2",
    "CgroupDriver": "systemd",
    "SecurityOptions": ["name=seccomp,profile=builtin"],
    "DefaultRuntime": "runc",
    "Runtimes": {"runc": {"path": "runc"}, "io.containerd.runc.v2": {}},
}


class FakeRunner:
    def __init__(self, *, info=None, info_result=None, compose_result=None):
        self.info = GOOD_INFO if info is None and info_result is None else info
        self.info_result = info_result
        self.compose_result = compose_result or subprocess.CompletedProcess([], 0, "Docker Compose version v2.39.1\n", "")
        self.calls = []

    def __call__(self, args, *, timeout):
        self.calls.append((list(args), timeout))
        if args[1:3] == ["info", "--format"]:
            if self.info_result is not None:
                if isinstance(self.info_result, BaseException):
                    raise self.info_result
                return self.info_result
            return subprocess.CompletedProcess(args, 0, json.dumps(self.info), "")
        if args[1:3] == ["compose", "version"]:
            if isinstance(self.compose_result, BaseException):
                raise self.compose_result
            return self.compose_result
        raise AssertionError(f"unexpected command: {args}")


def docker_available(name):
    return "/usr/bin/docker" if name == "docker" else None


class EvaluateDockerInfoTests(unittest.TestCase):
    def test_valid_linux_cgroup2_runtime_passes(self):
        checks, rootless, runtime_ok = evaluate_docker_info(GOOD_INFO)
        self.assertTrue(all(c.status != "FAIL" for c in checks))
        self.assertFalse(rootless)
        self.assertTrue(runtime_ok)

    def test_rejects_non_linux_engine(self):
        info = {**GOOD_INFO, "OSType": "windows"}
        checks, _, _ = evaluate_docker_info(info)
        self.assertEqual(next(c for c in checks if c.name == "linux_engine").status, "FAIL")

    def test_rejects_unknown_cgroup_version(self):
        info = {**GOOD_INFO, "CgroupVersion": ""}
        checks, _, _ = evaluate_docker_info(info)
        self.assertEqual(next(c for c in checks if c.name == "cgroup_version").status, "FAIL")

    def test_rejects_missing_default_oci_runtime(self):
        info = {**GOOD_INFO, "DefaultRuntime": "kata", "Runtimes": {"runc": {}}}
        checks, _, runtime_ok = evaluate_docker_info(info)
        self.assertFalse(runtime_ok)
        self.assertEqual(next(c for c in checks if c.name == "oci_runtime").status, "FAIL")

    def test_rootless_requires_cgroup_v2(self):
        info = {**GOOD_INFO, "CgroupVersion": "1", "SecurityOptions": ["name=rootless"]}
        checks, rootless, _ = evaluate_docker_info(info)
        self.assertTrue(rootless)
        self.assertEqual(next(c for c in checks if c.name == "rootless_cgroups").status, "FAIL")

    def test_rootless_cgroup2_is_warning_not_runtime_certification(self):
        info = {**GOOD_INFO, "SecurityOptions": ["name=rootless"]}
        checks, rootless, _ = evaluate_docker_info(info)
        self.assertTrue(rootless)
        self.assertEqual(next(c for c in checks if c.name == "rootless_cgroups").status, "WARN")

    def test_non_object_metadata_fails_closed(self):
        checks, _, _ = evaluate_docker_info(["not", "an", "object"])
        self.assertEqual(checks[0].status, "FAIL")


class RunPreflightTests(unittest.TestCase):
    def test_missing_cli_blocks_without_running_commands(self):
        runner = FakeRunner()
        report = run_preflight(which=lambda _: None, runner=runner, env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertEqual(runner.calls, [])

    def test_daemon_unavailable_blocks(self):
        runner = FakeRunner(info_result=subprocess.CompletedProcess([], 1, "", "socket details"))
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertEqual(next(c for c in report.checks if c.name == "daemon_api").status, "FAIL")

    def test_malformed_daemon_json_blocks(self):
        runner = FakeRunner(info_result=subprocess.CompletedProcess([], 0, "not-json", ""))
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertTrue(any("malformed JSON" in c.detail for c in report.checks))

    def test_oversized_daemon_metadata_blocks(self):
        oversized = subprocess.CompletedProcess([], 0, "x" * (512 * 1024 + 1), "")
        report = run_preflight(which=docker_available, runner=FakeRunner(info_result=oversized), env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertTrue(any("safe parsing limit" in c.detail for c in report.checks))

    def test_malformed_endpoint_is_not_echoed_or_fatal(self):
        report = run_preflight(which=docker_available, runner=FakeRunner(), env={"DOCKER_HOST": "tcp://[broken"})
        self.assertEqual(report.daemon_scope, "explicit_endpoint_unknown")
        self.assertEqual(report.status, "READY")

    def test_daemon_error_output_is_not_copied_to_report(self):
        secret_error = "authorization failed for secret-user@example.invalid"
        runner = FakeRunner(info_result=subprocess.CompletedProcess([], 1, "", secret_error))
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertNotIn(secret_error, json.dumps(report.to_dict()))

    def test_compose_missing_blocks(self):
        runner = FakeRunner(compose_result=subprocess.CompletedProcess([], 1, "", "plugin failure"))
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertEqual(next(c for c in report.checks if c.name == "compose_plugin").status, "FAIL")

    def test_ready_is_preflight_not_container_start(self):
        runner = FakeRunner()
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual(report.status, "READY")
        self.assertTrue(any("does not certify OCI container creation" in x for x in report.limitations))
        self.assertEqual(len(runner.calls), 2)

    def test_timeout_blocks_without_exposing_exception_details(self):
        runner = FakeRunner(info_result=subprocess.TimeoutExpired("docker info", 8))
        report = run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual(report.status, "BLOCKED")
        self.assertTrue(any("exceeded 8s" in c.detail for c in report.checks))

    def test_selected_context_takes_precedence_over_docker_host_environment(self):
        report = run_preflight(
            which=docker_available, runner=FakeRunner(),
            env={"DOCKER_CONTEXT": "lab-context", "DOCKER_HOST": "tcp://host.invalid:2376"},
        )
        self.assertEqual(report.daemon_scope, "selected_context_endpoint_not_resolved")

    def test_remote_endpoint_is_classified_without_echoing_endpoint(self):
        endpoint = "tcp://secret-host.example:2376"
        report = run_preflight(which=docker_available, runner=FakeRunner(), env={"DOCKER_HOST": endpoint})
        self.assertEqual(report.daemon_scope, "explicit_remote_endpoint")
        rendered = json.dumps(report.to_dict())
        self.assertNotIn(endpoint, rendered)
        self.assertNotIn("secret-host", rendered)

    def test_no_command_uses_a_shell_or_container_mutation(self):
        runner = FakeRunner()
        run_preflight(which=docker_available, runner=runner, env={})
        self.assertEqual([call[0][1:] for call in runner.calls], [
            ["info", "--format", "{{json .}}"], ["compose", "version"]
        ])
        self.assertFalse(any("run" in call[0] or "rm" in call[0] for call in runner.calls))


if __name__ == "__main__":
    unittest.main()
