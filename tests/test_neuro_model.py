import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from atlas.neuro_model import (
    CODE_LICENSE, MANIFEST_SCHEMA, MODEL_SIZES, MODALITIES, SCHEMA,
    SOURCE_REPOSITORY, WEIGHTS_LICENSE, NeuroAdmissionError, _read_json, admit_request,
    canonical_digest, plan_with_neuro_model, validate_request,
    verify_checkpoint_bundle,
)
from atlas.cli import _absolute_cli_path, main as atlas_cli_main
from atlas.neuro_executor import (
    NeuroExecutionError, UPSTREAM_RUNTIME_VERSION, find_unshare_binary,
    offline_executor_environment, require_supported_python, run_local_inference,
    validate_runtime_version, validate_unshare_binary,
)
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import nullcontext, redirect_stderr

REVISION = "a" * 40


class UniversalBrainPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.root.chmod(0o700)
        (self.root / "config.json").write_text('{"model":"universal-brain"}', encoding="utf-8")
        (self.root / "model.safetensors").write_bytes(b"synthetic-checkpoint-bytes")

    def manifest(self, **overrides):
        files = {
            "config.json": hashlib.sha256((self.root / "config.json").read_bytes()).hexdigest(),
            "model.safetensors": hashlib.sha256((self.root / "model.safetensors").read_bytes()).hexdigest(),
        }
        value = {
            "schema": MANIFEST_SCHEMA,
            "repository": SOURCE_REPOSITORY,
            "model_id": MODEL_SIZES["xtiny"]["model_id"],
            "model_size": "xtiny",
            "revision": REVISION,
            "code_license": CODE_LICENSE,
            "weights_license": WEIGHTS_LICENSE,
            "files": files,
        }
        value.update(overrides)
        return value

    def validation_report(self, **overrides):
        value = {
            "schema": "omega.universal_brain.validation.v1",
            "model_revision": REVISION,
            "modality": "eeg",
            "model_size": "xtiny",
            "target_population": "adult research volunteers",
            "target_device": "64-channel EEG device",
            "target_task": "four-class visual stimulus decoding",
            "dataset_id": "synthetic-public-research-set",
            "dataset_version": "v1",
            "dataset_sha256": "d" * 64,
            "split_manifest_sha256": "e" * 64,
            "evaluation_code_sha256": "f" * 64,
            "split_unit": "participant",
            "train_units": 80,
            "validation_units": 20,
            "test_units": 20,
            "unit_hashes": {
                "train": [hashlib.sha256(f"train-{i}".encode()).hexdigest() for i in range(80)],
                "validation": [hashlib.sha256(f"validation-{i}".encode()).hexdigest() for i in range(20)],
                "test": [hashlib.sha256(f"test-{i}".encode()).hexdigest() for i in range(20)],
            },
            "no_unit_overlap": True,
            "test_set_held_out": True,
            "metric": "balanced_accuracy",
            "direction": "higher_is_better",
            "score": 0.78,
            "acceptance_threshold": 0.70,
            "evaluation_protocol": "fixed held-out participant split; aggregate metric only",
            "passed": True,
        }
        value.update(overrides)
        return value

    def job(self, **overrides):
        manifest = self.manifest()
        report = self.validation_report()
        value = {
            "schema": SCHEMA,
            "id": "brain-job-1",
            "modality": "eeg",
            "model_size": "xtiny",
            "sample_rate_hz": 200,
            "window_duration_s": 8,
            "model_revision": REVISION,
            "bundle_manifest_sha256": canonical_digest(manifest),
            "purpose": "research",
            "privacy_scope": "local_only",
            "accelerator": "cpu",
            "ram_mb": 2048,
            "min_vram_gb": 0,
            "num_windows": 2,
            "license_accepted": True,
            "commercial_use": False,
            "network_access": False,
            "remote_dispatch": False,
            "raw_data_export": False,
            "diagnostic_output": False,
            "clinical_monitoring": False,
            "individual_decision": False,
            "sensitive_inference": False,
            "target_validation_sha256": canonical_digest(report),
        }
        value.update(overrides)
        return value, manifest

    def admit(self, job, manifest, report=None):
        return admit_request(job, manifest, self.root, report or self.validation_report())

    def fake_runtime(self):
        class FakeArray:
            ndim = 2
            shape = (2, 3)
            nbytes = 24

        class FakeTensor:
            def __init__(self, shape, device="cpu"):
                self.shape = shape
                self.ndim = len(shape)
                self.device = device

            def to(self, device):
                return FakeTensor(self.shape, str(device))

            def mean(self, dim):
                return FakeTensor((self.shape[0], self.shape[2]), self.device)

            def detach(self):
                return self

            def float(self):
                return self

            def cpu(self):
                return self

            def numpy(self):
                return FakeArray()

        class FakeFinite:
            def all(self):
                return SimpleNamespace(item=lambda: True)

        class FakeCuda:
            available = False
            device = None

            @classmethod
            def is_available(cls):
                return cls.available

            @classmethod
            def device_count(cls):
                return 2

            @classmethod
            def mem_get_info(cls, index):
                return 16 * 1024**3, 32 * 1024**3

            @classmethod
            def set_device(cls, index):
                cls.device = index

        class FakeTorch:
            cuda = FakeCuda

            @staticmethod
            def is_tensor(value):
                return isinstance(value, FakeTensor)

            @staticmethod
            def isfinite(value):
                return FakeFinite()

            @staticmethod
            def no_grad():
                return nullcontext()

        class FakeEncoder:
            def to(self, device):
                self.device = device
                return self

            def eval(self):
                return self

            def __call__(self, **inputs):
                return FakeTensor((inputs["x"].shape[0], 4, 3))

        class FakeProcessor:
            input_devices = {}

            def __call__(self, recording, *, starts, duration):
                if not Path(recording).is_file():
                    raise RuntimeError("recording snapshot missing")
                return {
                    "x": FakeTensor((len(starts), 4, 16)),
                    "channel_positions": FakeTensor((len(starts), 4, 3)),
                    "non_tensor_metadata": "synthetic",
                }

        def savez(stream, **values):
            stream.write(b"synthetic-npz-content")

        fake_numpy = SimpleNamespace(
            isfinite=lambda value: SimpleNamespace(all=lambda: True),
            savez_compressed=savez,
            asarray=lambda value: value,
        )
        processor = FakeProcessor()
        return SimpleNamespace(
            torch=FakeTorch(), np=fake_numpy,
            load_encoder=lambda path, **kwargs: FakeEncoder(),
            load_processor=lambda path, **kwargs: processor,
            processor=processor,
            package_version=UPSTREAM_RUNTIME_VERSION,
        )

    def local_nodes(self):
        return [{
            "id": "local-neuro", "trust": "local",
            "ram_available_mb": 8192, "ram_headroom_mb": 512,
            "disk_free_bytes": 10000000, "thermal_c": 30,
            "capabilities": ["universal-brain"],
            "models": ["universal-brain-xtiny"],
        }]

    def execution(self, **overrides):
        value = {
            "schema": "omega.universal_brain.execution.v1",
            "request_id": "brain-job-1",
            "node_id": "local-neuro",
            "recording_path": str(self.root / "sample.edf"),
            "window_starts_s": [0.0, 8.0],
        }
        value.update(overrides)
        return value

    def passthrough_gpu_inventory(self, cuda_index=1):
        now = int(time.time())
        return {
            "schema": "omega.gpu.inventory.v1",
            "observed_at": now,
            "license": {
                "edition": "none", "state": "UNKNOWN",
                "valid_from": 0, "valid_until": now + 3600,
                "seats_total": 0, "seats_used": 0,
            },
            "host_compatibility": {
                "status": "VERIFIED", "matrix_sha256": "a" * 64,
                "hypervisor_release": "Bare metal",
                "vgpu_manager_release": "not-applicable",
                "vgpu_branch": "21.1", "support_phase": "FS",
                "support_phase_verified": True,
                "hypervisor_support": "SUPPORTED",
                "support_evidence_sha256": "b" * 64,
            },
            "gpus": [{
                "id": "local-gpu-0", "node_id": "local-neuro",
                "model": "NVIDIA RTX PRO 6000 Blackwell Server Edition",
                "mode": "passthrough", "profile": None,
                "vram_gb": 96, "free_vram_gb": 48,
                "active_vgpus": 0, "numa_node": 0,
                "driver_version": "580.126.09", "hypervisor": "bare_metal",
                "health": "healthy", "mig_profile": None,
                "cuda_device_index": cuda_index,
            }],
        }

    def passthrough_gpu_request(self):
        return {
            "schema": "omega.gpu.request.v1",
            "id": "brain-gpu-request",
            "node_id": "local-neuro",
            "mode": "passthrough",
            "profile": None,
            "min_vram_gb": 8,
            "license_edition": "none",
            "numa_node": None,
            "allow_passthrough": True,
            "requires_new_features": False,
            "requires_new_hypervisor_support": False,
        }

    def execute_fake(self, job, manifest, execution=None, *, report=None):
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            return run_local_inference(
                job, manifest, self.root, report or self.validation_report(),
                execution or self.execution(), self.local_nodes(), {}, self.root,
                runtime=self.fake_runtime(),
            )

    def test_valid_local_checkpoint_returns_precheck_only(self):
        job, manifest = self.job()
        result = self.admit(job, manifest)
        self.assertEqual(result["status"], "PRECHECK_PASS_NOT_EXECUTED")
        self.assertEqual(result["execution_status"], "NOT_EXECUTED")
        self.assertEqual(result["privacy_scope"], "local_only")
        self.assertEqual(result["weights_license"], "CC-BY-NC-4.0")

    def test_all_five_modalities_use_published_sample_rates_and_windows(self):
        expected = {
            "eeg": (200, 8), "meg": (200, 8), "ieeg": (500, 8),
            "fmri": (1, 16), "fnirs": (5, 16),
        }
        self.assertEqual(
            {key: (value["sample_rate_hz"], value["window_duration_s"])
             for key, value in MODALITIES.items()},
            expected,
        )

    def test_non_string_modality_is_rejected_as_policy_error(self):
        job, _ = self.job(modality=["eeg"])
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_non_string_model_size_is_rejected_as_policy_error(self):
        job, _ = self.job(model_size=[])
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_non_object_manifest_is_rejected_as_policy_error(self):
        job, _ = self.job()
        with self.assertRaises(NeuroAdmissionError):
            admit_request(job, None, self.root, self.validation_report())

    def test_modality_sample_rate_mismatch_rejected(self):
        job, _ = self.job(sample_rate_hz=250)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_modality_window_mismatch_rejected(self):
        job, _ = self.job(window_duration_s=16)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_released_sizes_only_large_is_not_admitted(self):
        self.assertEqual(set(MODEL_SIZES), {"xtiny", "tiny", "small", "base"})
        job, _ = self.job(model_size="large")
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_remote_dispatch_is_rejected(self):
        job, _ = self.job(remote_dispatch=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_network_access_is_rejected(self):
        job, _ = self.job(network_access=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_raw_neural_data_export_is_rejected(self):
        job, _ = self.job(raw_data_export=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_non_local_privacy_scope_is_rejected(self):
        job, _ = self.job(privacy_scope="trusted_only")
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_diagnostic_output_is_rejected(self):
        job, _ = self.job(diagnostic_output=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_target_validation_rejects_participant_overlap_between_splits(self):
        job, manifest = self.job()
        report = self.validation_report()
        report["unit_hashes"]["test"][0] = report["unit_hashes"]["train"][0]
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, report)

    def test_target_validation_rejects_unit_count_hash_count_mismatch(self):
        job, manifest = self.job()
        report = self.validation_report()
        report["unit_hashes"]["validation"].pop()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, report)

    def test_target_validation_rejects_duplicate_unit_inside_split(self):
        job, manifest = self.job()
        report = self.validation_report()
        report["unit_hashes"]["train"][1] = report["unit_hashes"]["train"][0]
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, report)

    def test_target_validation_rejects_malformed_dataset_digest(self):
        job, manifest = self.job()
        report = self.validation_report(dataset_sha256="not-a-digest")
        job["target_validation_sha256"] = canonical_digest(report)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, report)

    def test_target_validation_requires_held_out_unit_disjoint_report(self):
        job, manifest = self.job()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, self.validation_report(no_unit_overlap=False))

    def test_target_validation_requires_held_out_test_set(self):
        job, manifest = self.job()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, self.validation_report(test_set_held_out=False))

    def test_target_validation_requires_matching_modality(self):
        job, manifest = self.job()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, self.validation_report(modality="fmri"))

    def test_target_validation_requires_passing_threshold(self):
        job, manifest = self.job()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, self.validation_report(score=0.4))

    def test_target_validation_report_hash_is_enforced(self):
        job, manifest = self.job()
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest, self.validation_report(score=0.8))

    def test_missing_validation_evidence_digest_is_rejected(self):
        job, _ = self.job(target_validation_sha256="")
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_malformed_validation_evidence_digest_is_rejected(self):
        job, _ = self.job(target_validation_sha256="not-a-sha256")
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_individual_decision_is_rejected(self):
        job, _ = self.job(individual_decision=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_sensitive_trait_or_health_inference_is_rejected(self):
        job, _ = self.job(sensitive_inference=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_clinical_monitoring_is_rejected(self):
        job, _ = self.job(clinical_monitoring=True)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_commercial_use_is_blocked_by_weights_license(self):
        job, manifest = self.job(commercial_use=True)
        result = self.admit(job, manifest)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "WEIGHTS_NON_COMMERCIAL_LICENSE")

    def test_unaccepted_weights_license_is_rejected(self):
        job, _ = self.job(license_accepted=False)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_cuda_requires_operator_declared_vram_floor(self):
        job, _ = self.job(accelerator="cuda", min_vram_gb=0)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_cpu_must_not_reserve_gpu_memory(self):
        job, _ = self.job(min_vram_gb=1)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_oversized_window_batch_is_rejected(self):
        job, _ = self.job(num_windows=257)
        with self.assertRaises(NeuroAdmissionError):
            validate_request(job)

    def test_wrong_checkpoint_repository_is_rejected(self):
        job, manifest = self.job()
        manifest["repository"] = "untrusted/universal-brain"
        job["bundle_manifest_sha256"] = canonical_digest(manifest)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)

    def test_manifest_digest_mismatch_is_rejected(self):
        job, manifest = self.job(bundle_manifest_sha256="b" * 64)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)

    def test_revision_and_model_size_must_match_request(self):
        job, manifest = self.job()
        manifest["revision"] = "b" * 40
        manifest["files"]["config.json"] = hashlib.sha256(
            (self.root / "config.json").read_bytes()
        ).hexdigest()
        manifest["files"]["model.safetensors"] = hashlib.sha256(
            (self.root / "model.safetensors").read_bytes()
        ).hexdigest()
        job["bundle_manifest_sha256"] = canonical_digest(manifest)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)

    def test_checkpoint_hash_mismatch_is_rejected(self):
        job, manifest = self.job()
        (self.root / "model.safetensors").write_bytes(b"changed")
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)

    def test_symlinked_checkpoint_file_is_rejected(self):
        job, manifest = self.job()
        target = self.root / "other.safetensors"
        target.write_bytes(b"other")
        (self.root / "model.safetensors").unlink()
        (self.root / "model.safetensors").symlink_to(target)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)

    def test_checkpoint_path_dot_segments_are_rejected(self):
        job, manifest = self.job()
        unsafe = self.root / ".." / self.root.name
        with self.assertRaises(NeuroAdmissionError):
            admit_request(job, manifest, unsafe)

    def test_symlinked_checkpoint_directory_is_rejected(self):
        job, manifest = self.job()
        link = self.root.parent / (self.root.name + "-link")
        link.symlink_to(self.root, target_is_directory=True)
        self.addCleanup(lambda: link.unlink(missing_ok=True))
        with self.assertRaises(NeuroAdmissionError):
            admit_request(job, manifest, link)

    def test_manifest_rejects_unexpected_files(self):
        job, manifest = self.job()
        manifest["files"]["extra.bin"] = "c" * 64
        job["bundle_manifest_sha256"] = canonical_digest(manifest)
        with self.assertRaises(NeuroAdmissionError):
            self.admit(job, manifest)


    def test_atlas_planner_places_only_on_local_node(self):
        job, manifest = self.job()
        alias = "universal-brain-xtiny"
        nodes = [{
            "id": "local-neuro", "trust": "local",
            "ram_available_mb": 8192, "ram_headroom_mb": 512,
            "disk_free_bytes": 10000000, "thermal_c": 30,
            "capabilities": ["universal-brain"], "models": [alias],
        }]
        result = plan_with_neuro_model(
            job, manifest, self.root, self.validation_report(), nodes, {},
        )
        self.assertEqual(result["status"], "PRECHECK_PASS_NOT_EXECUTED")
        self.assertEqual(result["placement"]["node_id"], "local-neuro")
        self.assertEqual(result["execution_status"], "NOT_EXECUTED")

    def test_atlas_planner_refuses_remote_node_for_local_only_job(self):
        job, manifest = self.job()
        alias = "universal-brain-xtiny"
        nodes = [{
            "id": "remote-neuro", "trust": "trusted",
            "ram_available_mb": 8192, "ram_headroom_mb": 512,
            "disk_free_bytes": 10000000, "thermal_c": 30,
            "capabilities": ["universal-brain"], "models": [alias],
        }]
        result = plan_with_neuro_model(
            job, manifest, self.root, self.validation_report(), nodes, {},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIsNone(result["placement"]["node_id"])

    def test_atlas_planner_requires_gpu_inventory_for_cuda(self):
        job, manifest = self.job(accelerator="cuda", min_vram_gb=8)
        alias = "universal-brain-xtiny"
        nodes = [{
            "id": "local-neuro", "trust": "local",
            "ram_available_mb": 8192, "ram_headroom_mb": 512,
            "disk_free_bytes": 10000000, "thermal_c": 30,
            "capabilities": ["universal-brain"], "models": [alias],
        }]
        with self.assertRaises(NeuroAdmissionError):
            plan_with_neuro_model(
                job, manifest, self.root, self.validation_report(), nodes, {},
            )

    def test_relative_cli_paths_are_bound_to_callers_working_directory(self):
        relative = Path("private-data") / "job.json"
        expected = Path.cwd() / relative
        self.assertEqual(_absolute_cli_path(relative), str(expected))

    def test_absolute_cli_paths_are_preserved(self):
        absolute = self.root / "job.json"
        self.assertEqual(_absolute_cli_path(absolute), str(absolute))

    def test_namespace_launcher_accepts_private_executable(self):
        launcher = self.root / "unshare"
        launcher.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        launcher.chmod(0o700)
        self.assertEqual(validate_unshare_binary(launcher), str(launcher.resolve()))

    def test_namespace_launcher_rejects_missing_binary_path(self):
        with self.assertRaises(NeuroExecutionError) as caught:
            validate_unshare_binary(self.root / "missing-unshare")
        self.assertEqual(caught.exception.code, "UNSAFE_NETWORK_NAMESPACE_TOOL")

    def test_namespace_launcher_rejects_symlink_loop(self):
        launcher_a = self.root / "unshare-a"
        launcher_b = self.root / "unshare-b"
        launcher_a.symlink_to(launcher_b)
        launcher_b.symlink_to(launcher_a)
        with self.assertRaises(NeuroExecutionError) as caught:
            validate_unshare_binary(launcher_a)
        self.assertEqual(caught.exception.code, "UNSAFE_NETWORK_NAMESPACE_TOOL")

    def test_namespace_launcher_rejects_world_writable_parent_directory(self):
        directory = self.root / "shared"
        directory.mkdir(mode=0o700)
        directory.chmod(0o777)
        launcher = directory / "unshare"
        launcher.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        launcher.chmod(0o700)
        with self.assertRaises(NeuroExecutionError) as caught:
            validate_unshare_binary(launcher)
        self.assertEqual(caught.exception.code, "UNSAFE_NETWORK_NAMESPACE_TOOL")

    def test_namespace_launcher_rejects_group_or_world_writable_executable(self):
        launcher = self.root / "unshare"
        launcher.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        launcher.chmod(0o777)
        with self.assertRaises(NeuroExecutionError) as caught:
            validate_unshare_binary(launcher)
        self.assertEqual(caught.exception.code, "UNSAFE_NETWORK_NAMESPACE_TOOL")

    def test_namespace_launcher_rejects_non_executable_file(self):
        launcher = self.root / "unshare"
        launcher.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        launcher.chmod(0o600)
        with self.assertRaises(NeuroExecutionError):
            validate_unshare_binary(launcher)

    def test_executor_environment_filters_unsafe_path_entries(self):
        safe = self.root / "safe-bin"
        unsafe = self.root / "shared-bin"
        safe.mkdir(mode=0o700)
        unsafe.mkdir(mode=0o700)
        unsafe.chmod(0o777)
        env = offline_executor_environment({
            "PATH": os.pathsep.join((str(safe), str(unsafe))),
        })
        self.assertEqual(env["PATH"], str(safe.resolve()))

    def test_executor_environment_rejects_mixed_safe_and_unsafe_library_paths(self):
        safe = self.root / "safe-lib"
        unsafe = self.root / "shared-lib"
        safe.mkdir(mode=0o700)
        unsafe.mkdir(mode=0o700)
        unsafe.chmod(0o777)
        with self.assertRaises(NeuroExecutionError) as caught:
            offline_executor_environment({
                "LD_LIBRARY_PATH": os.pathsep.join((str(safe), str(unsafe))),
            })
        self.assertEqual(caught.exception.code, "UNSAFE_EXECUTION_ENVIRONMENT")

    def test_executor_environment_rejects_world_writable_path_directory(self):
        unsafe = self.root / "public-bin"
        unsafe.mkdir(mode=0o700)
        unsafe.chmod(0o777)
        with self.assertRaises(NeuroExecutionError) as caught:
            offline_executor_environment({"PATH": str(unsafe)})
        self.assertEqual(caught.exception.code, "UNSAFE_EXECUTION_ENVIRONMENT")

    def test_executor_environment_rejects_relative_library_search_path(self):
        with self.assertRaises(NeuroExecutionError) as caught:
            offline_executor_environment({"LD_LIBRARY_PATH": "relative/lib"})
        self.assertEqual(caught.exception.code, "UNSAFE_EXECUTION_ENVIRONMENT")

    def test_executor_environment_drops_credentials_and_proxy_settings(self):
        env = offline_executor_environment({
            "PATH": "/usr/bin",
            "HOME": "/tmp/private-home",
            "CUDA_VISIBLE_DEVICES": "2",
            "LD_LIBRARY_PATH": "/opt/cuda/lib",
            "HF_TOKEN": "secret-hf-token",
            "AWS_ACCESS_KEY_ID": "secret-aws-key",
            "HTTPS_PROXY": "http://proxy.invalid",
            "ALL_PROXY": "socks5://proxy.invalid",
        })
        self.assertEqual(env["PATH"], "/usr/bin")
        self.assertEqual(env["CUDA_VISIBLE_DEVICES"], "2")
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")
        self.assertEqual(env["PYTHONNOUSERSITE"], "1")
        self.assertNotIn("HF_TOKEN", env)
        self.assertNotIn("AWS_ACCESS_KEY_ID", env)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertNotIn("ALL_PROXY", env)

    def test_exact_upstream_runtime_version_is_accepted(self):
        self.assertEqual(validate_runtime_version("0.1.1"), "0.1.1")

    def test_unexpected_upstream_runtime_version_is_rejected(self):
        with self.assertRaises(NeuroExecutionError) as caught:
            validate_runtime_version("0.2.0")
        self.assertEqual(caught.exception.code, "UNIVERSAL_BRAIN_VERSION_MISMATCH")

    def test_executor_requires_python_312_before_loading_optional_runtime(self):
        with patch("atlas.neuro_executor.sys.version_info", (3, 11)):
            with self.assertRaises(NeuroExecutionError) as caught:
                require_supported_python()
        self.assertEqual(caught.exception.code, "PYTHON_312_REQUIRED")

    def test_local_executor_writes_only_private_embedding_archive(self):
        job, manifest = self.job()
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        result = self.execute_fake(job, manifest)
        self.assertEqual(result["status"], "COMPLETED_LOCAL_ONLY")
        self.assertEqual(result["embedding_shape"], [2, 3])
        output = self.root / result["output_file"]
        self.assertTrue(output.is_file())
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertFalse(any(path.name.startswith(".neuro-") for path in self.root.iterdir()))

    def test_local_executor_blocks_when_live_ram_is_below_job_plus_headroom(self):
        job, manifest = self.job()
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=2000):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root,
                    runtime=self.fake_runtime(),
                )

    def test_cuda_executor_moves_all_processor_tensors_to_selected_device(self):
        job, manifest = self.job(accelerator="cuda", min_vram_gb=8)
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        runtime = self.fake_runtime()
        runtime.torch.cuda.available = True
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            result = run_local_inference(
                job, manifest, self.root, self.validation_report(),
                self.execution(), self.local_nodes(), {}, self.root,
                gpu_inventory=self.passthrough_gpu_inventory(1),
                gpu_request=self.passthrough_gpu_request(),
                now=int(time.time()), runtime=runtime,
            )
        self.assertEqual(result["compute_device"], "cuda:1")
        self.assertEqual(runtime.processor.input_devices["x"], "cuda:1")
        self.assertEqual(runtime.processor.input_devices["channel_positions"], "cuda:1")
        self.assertEqual(runtime.processor.input_devices.get("non_tensor_metadata"), None)

    def test_cuda_executor_uses_the_gpu_fabric_selected_device_index(self):
        job, manifest = self.job(accelerator="cuda", min_vram_gb=8)
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        runtime = self.fake_runtime()
        runtime.torch.cuda.available = True
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            result = run_local_inference(
                job, manifest, self.root, self.validation_report(),
                self.execution(), self.local_nodes(), {},
                self.root, gpu_inventory=self.passthrough_gpu_inventory(1),
                gpu_request=self.passthrough_gpu_request(),
                now=int(time.time()), runtime=runtime,
            )
        self.assertEqual(result["compute_device"], "cuda:1")
        self.assertEqual(result["cuda_device_index"], 1)
        self.assertEqual(runtime.torch.cuda.device, 1)

    def test_cuda_executor_refuses_legacy_gpu_inventory_without_device_index(self):
        job, manifest = self.job(accelerator="cuda", min_vram_gb=8)
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        runtime = self.fake_runtime()
        runtime.torch.cuda.available = True
        inventory = self.passthrough_gpu_inventory(1)
        del inventory["gpus"][0]["cuda_device_index"]
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root,
                    gpu_inventory=inventory,
                    gpu_request=self.passthrough_gpu_request(),
                    now=int(time.time()), runtime=runtime,
                )

    def test_cuda_local_executor_requires_gpu_fabric_request(self):
        job, manifest = self.job(accelerator="cuda", min_vram_gb=8)
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o600)
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root,
                    runtime=self.fake_runtime(),
                )

    def test_local_executor_rejects_private_but_non_writable_output_directory(self):
        job, manifest = self.job()
        output_dir = self.root / "readonly-results"
        output_dir.mkdir(mode=0o700)
        output_dir.chmod(0o500)
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, output_dir,
                    runtime=self.fake_runtime(),
                )

    def test_local_executor_refuses_a_second_concurrent_request_id(self):
        job, manifest = self.job()
        lock_path = self.root / ".brain-job-1.neuro.lock"
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True):
                with self.assertRaises(NeuroExecutionError) as caught:
                    run_local_inference(
                        job, manifest, self.root, self.validation_report(),
                        self.execution(), self.local_nodes(), {}, self.root,
                        runtime=self.fake_runtime(),
                    )
            self.assertEqual(caught.exception.code, "REQUEST_ALREADY_RUNNING")
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)

    def test_local_executor_rejects_insecure_existing_request_lock(self):
        job, manifest = self.job()
        lock_path = self.root / ".brain-job-1.neuro.lock"
        lock_path.write_bytes(b"")
        lock_path.chmod(0o644)
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root,
                    runtime=self.fake_runtime(),
                )

    def test_local_executor_refuses_shared_network_namespace(self):
        job, manifest = self.job()
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=False):
            with self.assertRaises(NeuroExecutionError) as caught:
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root, runtime=self.fake_runtime(),
                )
        self.assertEqual(caught.exception.code, "NETWORK_NAMESPACE_NOT_ISOLATED")

    def test_local_executor_refuses_recording_with_group_permissions(self):
        job, manifest = self.job()
        recording = self.root / "sample.edf"
        recording.write_bytes(b"synthetic private EEG recording")
        recording.chmod(0o640)
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root, runtime=self.fake_runtime(),
                )

    def test_local_executor_refuses_nirx_hdr_until_sidecar_snapshotting_exists(self):
        report = self.validation_report(modality="fnirs")
        job, manifest = self.job(
            modality="fnirs", sample_rate_hz=5, window_duration_s=16,
            target_validation_sha256=canonical_digest(report),
        )
        execution = self.execution(
            recording_path=str(self.root / "sample.hdr"),
            window_starts_s=[5.0, 21.0],
        )
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, report,
                    execution, self.local_nodes(), {}, self.root,
                    runtime=self.fake_runtime(),
                )

    def test_local_executor_refuses_unsupported_recording_format(self):
        job, manifest = self.job()
        execution = self.execution(recording_path=str(self.root / "sample.vhdr"))
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True):
            with self.assertRaises(NeuroAdmissionError):
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    execution, self.local_nodes(), {}, self.root, runtime=self.fake_runtime(),
                )

    def test_local_executor_refuses_duplicate_output_instead_of_overwrite(self):
        job, manifest = self.job()
        (self.root / "brain-job-1.embeddings.npz").write_bytes(b"existing")
        with patch("atlas.neuro_executor.network_namespace_isolated", return_value=True), \
             patch("atlas.neuro_executor.available_ram_mb", return_value=16384), \
             patch("atlas.neuro_executor.available_disk_bytes", return_value=10**10):
            with self.assertRaises(NeuroExecutionError) as caught:
                run_local_inference(
                    job, manifest, self.root, self.validation_report(),
                    self.execution(), self.local_nodes(), {}, self.root, runtime=self.fake_runtime(),
                )
        self.assertEqual(caught.exception.code, "OUTPUT_ALREADY_EXISTS")

    def test_neuro_run_returns_controlled_error_when_namespace_tool_is_unavailable(self):
        stderr = io.StringIO()
        with patch("atlas.cli.find_unshare_binary",
                   side_effect=NeuroExecutionError("NETWORK_NAMESPACE_UNAVAILABLE")):
            with redirect_stderr(stderr):
                result = atlas_cli_main([
                    "neuro-run",
                    "--job", "job.json",
                    "--manifest", "manifest.json",
                    "--checkpoint-dir", "checkpoint",
                    "--validation-report", "validation.json",
                    "--execution", "execution.json",
                    "--nodes", "nodes.json",
                    "--model-catalog", "model-catalog.json",
                    "--output-dir", "results",
                ])
        self.assertEqual(result, 1)
        self.assertIn("NETWORK_NAMESPACE_UNAVAILABLE", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_atlas_cli_exposes_universal_brain_local_plan(self):
        job, manifest = self.job()
        job_path = self.root / "job.json"
        manifest_path = self.root / "manifest.json"
        validation_path = self.root / "validation.json"
        nodes_path = self.root / "nodes.json"
        catalog_path = self.root / "model-catalog.json"
        alias = "universal-brain-xtiny"
        nodes = [{
            "id": "local-neuro", "trust": "local",
            "ram_available_mb": 8192, "ram_headroom_mb": 512,
            "disk_free_bytes": 10000000, "thermal_c": 30,
            "capabilities": ["universal-brain"], "models": [alias],
        }]
        job_path.write_text(json.dumps(job))
        manifest_path.write_text(json.dumps(manifest))
        validation_path.write_text(json.dumps(self.validation_report()))
        nodes_path.write_text(json.dumps(nodes))
        catalog_path.write_text("{}")
        for private_json in (job_path, manifest_path, validation_path, nodes_path, catalog_path):
            private_json.chmod(0o600)
        proc = subprocess.run(
            [sys.executable, "-m", "atlas.cli", "neuro-plan",
             "--job", str(job_path), "--manifest", str(manifest_path),
             "--checkpoint-dir", str(self.root),
             "--validation-report", str(validation_path),
             "--nodes", str(nodes_path), "--model-catalog", str(catalog_path)],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "PRECHECK_PASS_NOT_EXECUTED")
        self.assertEqual(result["placement"]["node_id"], "local-neuro")
        self.assertEqual(result["execution_status"], "NOT_EXECUTED")

    def test_cli_rejects_json_file_through_symlinked_parent_directory(self):
        job, manifest = self.job()
        real = self.root / "real-inputs"
        real.mkdir(mode=0o700)
        job_path = real / "job.json"
        manifest_path = real / "manifest.json"
        validation_path = real / "validation.json"
        job_path.write_text(json.dumps(job))
        manifest_path.write_text(json.dumps(manifest))
        validation_path.write_text(json.dumps(self.validation_report()))
        for private_json in (job_path, manifest_path, validation_path):
            private_json.chmod(0o600)
        link = self.root / "linked-inputs"
        link.symlink_to(real, target_is_directory=True)
        cli = Path(__file__).resolve().parents[1] / "atlas" / "neuro_model.py"
        proc = subprocess.run(
            [sys.executable, str(cli), "--job", str(link / "job.json"),
             "--manifest", str(link / "manifest.json"),
             "--checkpoint-dir", str(self.root),
             "--validation-report", str(link / "validation.json")],
            text=True, capture_output=True, timeout=5,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("symlinked directory component", proc.stderr.lower())

    def test_json_input_rejects_group_or_world_read_permissions(self):
        path = self.root / "public-job.json"
        path.write_text("{}")
        path.chmod(0o644)
        with self.assertRaises(NeuroAdmissionError):
            _read_json(path)

    def test_cli_rejects_duplicate_json_keys(self):
        job, manifest = self.job()
        job_path = self.root / "job.json"
        manifest_path = self.root / "manifest.json"
        validation_path = self.root / "validation.json"
        job_path.write_text('{"schema":"omega.universal_brain.request.v1","schema":"omega.universal_brain.request.v1"}')
        manifest_path.write_text(json.dumps(manifest))
        validation_path.write_text(json.dumps(self.validation_report()))
        for private_json in (job_path, manifest_path, validation_path):
            private_json.chmod(0o600)
        cli = Path(__file__).resolve().parents[1] / "atlas" / "neuro_model.py"
        proc = subprocess.run(
            [sys.executable, str(cli), "--job", str(job_path),
             "--manifest", str(manifest_path), "--checkpoint-dir", str(self.root),
             "--validation-report", str(validation_path)],
            text=True, capture_output=True, timeout=5,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Duplicate JSON key", proc.stderr)


if __name__ == "__main__":
    unittest.main()
