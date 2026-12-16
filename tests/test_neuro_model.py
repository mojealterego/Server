import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from atlas.neuro_model import (
    CODE_LICENSE, MANIFEST_SCHEMA, MODEL_SIZES, MODALITIES, SCHEMA,
    SOURCE_REPOSITORY, WEIGHTS_LICENSE, NeuroAdmissionError, admit_request,
    canonical_digest, plan_with_neuro_model, validate_request,
    verify_checkpoint_bundle,
)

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

    def test_cli_rejects_duplicate_json_keys(self):
        job, manifest = self.job()
        job_path = self.root / "job.json"
        manifest_path = self.root / "manifest.json"
        validation_path = self.root / "validation.json"
        job_path.write_text('{"schema":"omega.universal_brain.request.v1","schema":"omega.universal_brain.request.v1"}')
        manifest_path.write_text(json.dumps(manifest))
        validation_path.write_text(json.dumps(self.validation_report()))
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
