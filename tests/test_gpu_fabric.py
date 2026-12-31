import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from atlas.gpu_fabric import (
    BLACKWELL_SERVER, RTX6000_ADA, SUPPORT_CAPABILITIES, GPUAdmissionError, PROFILES, admit, canonical_digest, plan_with_gpu,
    validate_inventory,
)

CATALOG = {
    "ltx": {
        "bytes": 100,
        "format": "gguf",
        "role": "video",
        "lineage_verified": True,
    },
}

NOW = 1_800_000_000


def inventory(*, license_state="ACTIVE", edition="vWS", seats_total=128,
              seats_used=0, observed_at=NOW, mode="vgpu_mig", profile="DC-4-96Q MIG",
              free=96, active=0, health="healthy", numa=0, mig_profile="4g.96gb+gfx",
              model=BLACKWELL_SERVER, vram=96, cuda_index=0):
    return {
        "schema": "omega.gpu.inventory.v1",
        "observed_at": observed_at,
        "host_compatibility": {
            "status": "VERIFIED", "matrix_sha256": "a" * 64,
            "hypervisor_release": "KVM 9.0", "vgpu_manager_release": "21.1",
            "vgpu_branch": "21.1", "support_phase": "FS",
            "support_phase_verified": True, "hypervisor_support": "SUPPORTED",
            "support_evidence_sha256": "b" * 64,
        },
        "license": {
            "edition": edition, "state": license_state, "valid_from": NOW - 100,
            "valid_until": NOW + 100_000, "seats_total": seats_total, "seats_used": seats_used,
        },
        "gpus": [{
            "id": "gpu0", "node_id": "gpu-node", "model": model, "mode": mode,
            "profile": profile, "vram_gb": vram, "free_vram_gb": free,
            "active_vgpus": active, "numa_node": numa, "driver_version": "580.126.09",
            "hypervisor": "kvm", "health": health, "mig_profile": mig_profile,
            "cuda_device_index": cuda_index,
        }],
    }


def request(*, mode="vgpu_mig", profile="DC-4-96Q MIG", min_vram=80,
            license_edition="vWS", numa=0, passthrough=False,
            allow_passthrough=None):
    if allow_passthrough is not None:
        passthrough = allow_passthrough
    return {
        "schema": "omega.gpu.request.v1", "id": "job-1", "node_id": "gpu-node", "mode": mode,
        "profile": profile, "min_vram_gb": min_vram,
        "license_edition": license_edition, "numa_node": numa,
        "allow_passthrough": passthrough, "requires_new_features": False,
        "requires_new_hypervisor_support": False,
    }


class GPUFabricTests(unittest.TestCase):
    def test_blackwell_server_edition_q_profile_requires_vws(self):
        self.assertIn("vWS", PROFILES["DC-96Q"]["license"])

    def test_blackwell_server_edition_b_profile_accepts_vpc_or_vws(self):
        self.assertEqual(PROFILES["DC-3B"]["license"], ("vPC", "vWS"))

    def test_sums_phase_capabilities_preserve_nvidia_categories(self):
        self.assertTrue(SUPPORT_CAPABILITIES["FS"]["feature_enhancements"])
        self.assertTrue(SUPPORT_CAPABILITIES["EFS"]["new_hypervisors_guest_os"])
        self.assertTrue(SUPPORT_CAPABILITIES["MS"]["maintenance_fixes"])
        self.assertFalse(SUPPORT_CAPABILITIES["MS"]["technical_support"])
        self.assertTrue(SUPPORT_CAPABILITIES["MS"]["knowledge_base_self_help"])
        self.assertTrue(SUPPORT_CAPABILITIES["EOSL"]["knowledge_base_self_help"])
        self.assertFalse(SUPPORT_CAPABILITIES["EOSL"]["security_updates"])

    def ada_inventory(self, profile, vram, license_edition, active=0):
        doc = inventory(
            mode="vgpu_timesliced", profile=profile, mig_profile=None,
            model=RTX6000_ADA, vram=vram, free=vram, active=active,
        )
        doc["license"]["edition"] = license_edition
        doc["gpus"][0]["driver_version"] = "535.104.05"
        return doc

    def test_rtx_6000_ada_q_profile_uses_vws_and_time_slicing(self):
        doc = self.ada_inventory("RTX 6000 Ada-24Q", 48, "vWS")
        req = request(mode="vgpu_timesliced", profile="RTX 6000 Ada-24Q",
                      min_vram=24, license_edition="vWS")
        result = admit(doc, req, NOW)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["candidate"]["profile"], "RTX 6000 Ada-24Q")

    def test_rtx_6000_ada_b_profile_accepts_vpc(self):
        doc = self.ada_inventory("RTX 6000 Ada-3B", 48, "vPC")
        req = request(mode="vgpu_timesliced", profile="RTX 6000 Ada-3B",
                      min_vram=3, license_edition="vPC")
        self.assertEqual(admit(doc, req, NOW)["status"], "READY")

    def test_rtx_6000_ada_a_profile_requires_vapps(self):
        doc = self.ada_inventory("RTX 6000 Ada-4A", 48, "vApps")
        req = request(mode="vgpu_timesliced", profile="RTX 6000 Ada-4A",
                      min_vram=4, license_edition="vApps")
        self.assertEqual(admit(doc, req, NOW)["status"], "READY")

    def test_rtx_6000_ada_profile_rejects_blackwell_gpu_model(self):
        doc = inventory(
            model=BLACKWELL_SERVER, mode="vgpu_timesliced",
            profile="RTX 6000 Ada-24Q", mig_profile=None, vram=96,
        )
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_rtx_6000_ada_cannot_claim_blackwell_mig_profile(self):
        doc = self.ada_inventory("RTX 6000 Ada-24Q", 48, "vWS")
        doc["gpus"][0]["mode"] = "vgpu_mig"
        doc["gpus"][0]["mig_profile"] = "2g.48gb+gfx"
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_rtx_6000_ada_vgpu_profile_license_mismatch_blocks(self):
        doc = self.ada_inventory("RTX 6000 Ada-48Q", 48, "vPC")
        req = request(mode="vgpu_timesliced", profile="RTX 6000 Ada-48Q",
                      min_vram=48, license_edition="vWS")
        self.assertEqual(admit(doc, req, NOW)["reason"], "LICENSE_EDITION_MISMATCH")

    def test_rtx_6000_ada_q_b_a_caps_match_conservative_mixed_limits(self):
        self.assertEqual(PROFILES["RTX 6000 Ada-16Q"]["max_per_gpu"], 2)
        self.assertEqual(PROFILES["RTX 6000 Ada-1Q"]["max_per_gpu"], 16)
        self.assertEqual(PROFILES["RTX 6000 Ada-1B"]["max_per_gpu"], 16)
        self.assertEqual(PROFILES["RTX 6000 Ada-1A"]["max_per_gpu"], 16)

    def test_rtx_6000_ada_profile_capacity_uses_conservative_mixed_limit(self):
        doc = self.ada_inventory("RTX 6000 Ada-16Q", 48, "vWS", active=2)
        req = request(mode="vgpu_timesliced", profile="RTX 6000 Ada-16Q",
                      min_vram=16, license_edition="vWS")
        self.assertEqual(admit(doc, req, NOW)["reason"], "NO_ELIGIBLE_GPU")

    def test_rtx_6000_ada_passthrough_is_separate_from_vgpu_profiles(self):
        doc = inventory(
            model=RTX6000_ADA, mode="passthrough", profile=None,
            mig_profile=None, vram=48, free=48,
        )
        doc["license"]["state"] = "UNKNOWN"
        doc["license"]["edition"] = "none"
        doc["license"]["seats_total"] = 0
        req = request(mode="passthrough", profile=None, license_edition="none",
                      passthrough=True, min_vram=48)
        self.assertEqual(admit(doc, req, NOW)["status"], "READY")

    def test_unhashable_profile_is_rejected_as_policy_error(self):
        doc = inventory()
        doc["gpus"][0]["profile"] = {"not": "a profile"}
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_unhashable_request_profile_is_rejected_as_policy_error(self):
        with self.assertRaises(GPUAdmissionError):
            admit(inventory(), request(profile=["DC-4-96Q MIG"]), NOW)


    def test_blackwell_mig_profile_caps_match_nvidia_reference(self):
        expected = {
            "DC-4-96Q MIG": 1, "DC-2-48Q MIG": 1, "DC-4-48Q MIG": 2,
            "DC-4-32Q MIG": 3, "DC-1-24Q MIG": 1, "DC-2-24Q MIG": 2,
            "DC-4-24Q MIG": 4, "DC-2-16Q MIG": 3, "DC-1-12Q MIG": 2,
            "DC-2-12Q MIG": 4, "DC-1-8Q MIG": 3, "DC-1-6Q MIG": 4,
            "DC-1-4Q MIG": 6, "DC-1-3Q MIG": 8, "DC-1-2Q MIG": 12,
            "DC-1-3B MIG": 8, "DC-1-2B MIG": 12,
        }
        self.assertEqual(
            {name: PROFILES[name]["max_per_gpu"] for name in expected},
            expected,
        )

    def test_blackwell_mig_capacity_blocks_when_per_gpu_limit_reached(self):
        doc = inventory(
            profile="DC-4-48Q MIG", mig_profile="4g.96gb+gfx",
            active=2, free=48, vram=96,
        )
        req = request(profile="DC-4-48Q MIG", min_vram=48)
        result = admit(doc, req, NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_ada_all_q_b_a_mixed_profile_caps_match_nvidia_reference(self):
        expected = {
            "RTX 6000 Ada-48Q": 1, "RTX 6000 Ada-24Q": 2,
            "RTX 6000 Ada-16Q": 2, "RTX 6000 Ada-12Q": 4,
            "RTX 6000 Ada-8Q": 4, "RTX 6000 Ada-6Q": 8,
            "RTX 6000 Ada-4Q": 8, "RTX 6000 Ada-3Q": 16,
            "RTX 6000 Ada-2Q": 16, "RTX 6000 Ada-1Q": 16,
            "RTX 6000 Ada-3B": 16, "RTX 6000 Ada-2B": 16,
            "RTX 6000 Ada-1B": 16, "RTX 6000 Ada-48A": 1,
            "RTX 6000 Ada-24A": 2, "RTX 6000 Ada-16A": 2,
            "RTX 6000 Ada-12A": 4, "RTX 6000 Ada-8A": 4,
            "RTX 6000 Ada-6A": 8, "RTX 6000 Ada-4A": 8,
            "RTX 6000 Ada-3A": 16, "RTX 6000 Ada-2A": 16,
            "RTX 6000 Ada-1A": 16,
        }
        self.assertEqual(
            {name: PROFILES[name]["max_per_gpu"] for name in expected},
            expected,
        )

    def test_inventory_rejects_duplicate_cuda_device_indices_on_one_node(self):
        doc = inventory()
        second = copy.deepcopy(doc["gpus"][0])
        second["id"] = "gpu1"
        doc["gpus"].append(second)
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_admission_candidate_returns_explicit_cuda_device_index(self):
        doc = inventory()
        doc["gpus"][0]["cuda_device_index"] = 3
        result = admit(doc, request(), NOW)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["candidate"]["cuda_device_index"], 3)

    def test_inventory_rejects_boolean_cuda_device_index(self):
        doc = inventory()
        doc["gpus"][0]["cuda_device_index"] = True
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_legacy_v1_inventory_without_cuda_index_remains_admissible(self):
        doc = inventory()
        del doc["gpus"][0]["cuda_device_index"]
        result = admit(doc, request(), NOW)
        self.assertEqual(result["status"], "READY")
        self.assertIsNone(result["candidate"]["cuda_device_index"])

    def test_legacy_v1_gpu_plan_does_not_invent_cuda_device_index(self):
        doc = inventory()
        del doc["gpus"][0]["cuda_device_index"]
        decision = admit(doc, request(), NOW)
        self.assertIsNone(decision["candidate"]["cuda_device_index"])

    def test_vgpu_profile_requires_full_profile_memory_not_only_job_floor(self):
        doc = inventory(
            mode="vgpu_timesliced", profile="DC-96Q",
            mig_profile=None, vram=96, free=48,
        )
        req = request(
            mode="vgpu_timesliced", profile="DC-96Q",
            min_vram=8, license_edition="vWS",
        )
        result = admit(doc, req, NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_passthrough_uses_operator_minimum_not_vgpu_profile_memory(self):
        doc = inventory(
            mode="passthrough", profile=None, mig_profile=None,
            vram=96, free=8,
        )
        doc["license"]["edition"] = "none"
        doc["license"]["state"] = "UNKNOWN"
        req = request(
            mode="passthrough", profile=None, min_vram=8,
            license_edition="none", allow_passthrough=True,
        )
        self.assertEqual(admit(doc, req, NOW)["status"], "READY")

    def test_profile_catalog_separates_mig_and_timeslicing(self):
        self.assertEqual(PROFILES["DC-4-96Q MIG"]["mode"], "vgpu_mig")
        self.assertEqual(PROFILES["DC-96Q"]["mode"], "vgpu_timesliced")
        self.assertNotEqual(PROFILES["DC-4-96Q MIG"]["mig_profile"], None)

    def test_valid_mig_request_admitted_without_mutating_inventory(self):
        doc = inventory()
        before = copy.deepcopy(doc)
        result = admit(doc, request(), NOW)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["candidate"]["gpu_id"], "gpu0")
        self.assertEqual(doc, before)

    def test_time_sliced_profile_admitted(self):
        doc = inventory(mode="vgpu_timesliced", profile="DC-96Q", mig_profile=None)
        result = admit(doc, request(mode="vgpu_timesliced", profile="DC-96Q",
                                    min_vram=90), NOW)
        self.assertEqual(result["status"], "READY")

    def test_unverified_host_driver_hypervisor_matrix_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["status"] = "UNVERIFIED"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "HOST_COMPATIBILITY_UNVERIFIED")

    def test_incompatible_host_driver_hypervisor_matrix_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["status"] = "INCOMPATIBLE"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "HOST_COMPATIBILITY_INCOMPATIBLE")

    def test_malformed_host_compatibility_digest_is_rejected(self):
        doc = inventory()
        doc["host_compatibility"]["matrix_sha256"] = "not-a-digest"
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_unverified_vgpu_lifecycle_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase_verified"] = False
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "VGPU_LIFECYCLE_UNVERIFIED")

    def test_unknown_vgpu_lifecycle_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "UNKNOWN"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "VGPU_LIFECYCLE_UNVERIFIED")

    def test_eosl_blocks_new_vgpu_admission(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "EOSL"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "VGPU_SUPPORT_EOSL")

    def test_withdrawn_hypervisor_release_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["hypervisor_support"] = "WITHDRAWN"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "HYPERVISOR_SUPPORT_WITHDRAWN")

    def test_release_21_0_known_azure_local_withdrawal_overrides_false_positive(self):
        doc = inventory()
        compat = doc["host_compatibility"]
        compat["vgpu_branch"] = "21.0"
        compat["hypervisor_release"] = "Microsoft Azure Local 12.2504"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "HYPERVISOR_SUPPORT_WITHDRAWN")

    def test_release_21_0_known_openshift_withdrawal_overrides_false_positive(self):
        doc = inventory()
        compat = doc["host_compatibility"]
        compat["vgpu_branch"] = "21.0"
        compat["hypervisor_release"] = "Red Hat OpenShift Virtualization 4.15"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "HYPERVISOR_SUPPORT_WITHDRAWN")

    def test_unknown_hypervisor_release_blocks_admission(self):
        doc = inventory()
        doc["host_compatibility"]["hypervisor_support"] = "UNKNOWN"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "VGPU_LIFECYCLE_UNVERIFIED")

    def test_maintenance_phase_allows_existing_supported_workload(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "MS"
        result = admit(doc, request(), NOW)
        self.assertEqual(result["status"], "READY")

    def test_maintenance_phase_blocks_new_features(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "MS"
        req = request()
        req["requires_new_features"] = True
        result = admit(doc, req, NOW)
        self.assertEqual(result["reason"], "VGPU_MAINTENANCE_NO_NEW_FEATURES")

    def test_maintenance_phase_blocks_new_hypervisor_support(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "MS"
        req = request()
        req["requires_new_hypervisor_support"] = True
        result = admit(doc, req, NOW)
        self.assertEqual(result["reason"], "VGPU_MAINTENANCE_NO_NEW_HYPERVISORS")

    def test_unknown_support_phase_enum_rejected(self):
        doc = inventory()
        doc["host_compatibility"]["support_phase"] = "SUNSET"
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_entitlement_without_activation_is_blocked(self):
        result = admit(inventory(license_state="ENTITLED"),
                       request(), NOW)
        self.assertEqual((result["status"], result["reason"]),
                         ("BLOCKED", "LICENSE_NOT_ACTIVE"))

    def test_unknown_license_state_rejected(self):
        doc = inventory(license_state="UNKNOWN")
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_expired_license_is_blocked(self):
        doc = inventory()
        doc["license"]["valid_until"] = NOW
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "LICENSE_OUTSIDE_VALIDITY")

    def test_license_not_yet_valid_is_blocked(self):
        doc = inventory()
        doc["license"]["valid_from"] = NOW + 1
        result = admit(doc, request(), NOW)
        self.assertEqual(result["reason"], "LICENSE_OUTSIDE_VALIDITY")

    def test_invalid_license_time_range_is_rejected(self):
        doc = inventory()
        doc["license"]["valid_until"] = doc["license"]["valid_from"]
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_license_seat_exhaustion_blocks(self):
        result = admit(inventory(seats_used=128), request(), NOW)
        self.assertEqual(result["reason"], "LICENSE_SEATS_EXHAUSTED")

    def test_license_edition_mismatch_blocks(self):
        result = admit(inventory(edition="vPC"), request(), NOW)
        self.assertEqual(result["reason"], "LICENSE_EDITION_MISMATCH")

    def test_wrong_mode_profile_pair_rejected(self):
        with self.assertRaises(GPUAdmissionError):
            admit(inventory(), request(mode="vgpu_timesliced"), NOW)

    def test_wrong_mig_instance_profile_rejected(self):
        doc = inventory(mig_profile="2g.48gb+gfx")
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_unknown_gpu_model_rejected(self):
        doc = inventory()
        doc["gpus"][0]["model"] = "NVIDIA GeForce"
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_stale_inventory_rejected(self):
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(inventory(observed_at=NOW - 301), NOW)

    def test_future_inventory_rejected(self):
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(inventory(observed_at=NOW + 1), NOW)

    def test_failed_gpu_is_not_candidate(self):
        result = admit(inventory(health="failed"), request(), NOW)
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_degraded_gpu_is_not_candidate(self):
        result = admit(inventory(health="degraded"), request(), NOW)
        self.assertEqual(result["status"], "BLOCKED")

    def test_insufficient_free_memory_blocks(self):
        result = admit(inventory(free=79), request(), NOW)
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_active_vgpu_limit_blocks(self):
        result = admit(inventory(active=1), request(), NOW)
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_numa_affinity_is_enforced(self):
        result = admit(inventory(numa=1), request(numa=0), NOW)
        self.assertEqual(result["reason"], "NO_ELIGIBLE_GPU")

    def test_profile_memory_below_request_is_rejected(self):
        with self.assertRaises(GPUAdmissionError):
            admit(inventory(), request(min_vram=97), NOW)

    def test_passthrough_is_separate_and_does_not_consume_vgpu_license(self):
        doc = inventory(license_state="UNKNOWN", edition="none", seats_total=0,
                        mode="passthrough", profile=None, mig_profile=None)
        result = admit(doc, request(mode="passthrough", profile=None, min_vram=90,
                                    license_edition="none", passthrough=True), NOW)
        self.assertEqual(result["status"], "READY")

    def test_passthrough_must_be_explicitly_allowed(self):
        with self.assertRaises(GPUAdmissionError):
            admit(inventory(mode="passthrough", profile=None, mig_profile=None),
                  request(mode="passthrough", profile=None, license_edition="none"), NOW)

    def test_duplicate_gpu_ids_rejected(self):
        doc = inventory()
        doc["gpus"].append(copy.deepcopy(doc["gpus"][0]))
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_unknown_fields_fail_closed(self):
        doc = inventory()
        doc["gpus"][0]["fabricated"] = True
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_cli_rejects_symlinked_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            real = Path(temp) / "real.json"
            link = Path(temp) / "inventory.json"
            ask = Path(temp) / "request.json"
            real.write_text(json.dumps(inventory()))
            ask.write_text(json.dumps(request()))
            os.symlink(real, link)
            cp = subprocess.run([sys.executable, "atlas/gpu_fabric.py",
                                 "--inventory", str(link), "--request", str(ask),
                                 "--now", str(NOW)], capture_output=True, text=True, timeout=5)
        self.assertEqual(cp.returncode, 1)

    def test_duplicate_json_keys_rejected_by_cli(self):
        doc = json.dumps(inventory()).replace('"schema": "omega.gpu.inventory.v1"',
                                                '"schema": "omega.gpu.inventory.v1", "schema": "omega.gpu.inventory.v1"')
        req = json.dumps(request())
        with tempfile.TemporaryDirectory() as temp:
            inv = Path(temp) / "inventory.json"
            ask = Path(temp) / "request.json"
            inv.write_text(doc)
            ask.write_text(req)
            cp = subprocess.run([sys.executable, "atlas/gpu_fabric.py",
                                 "--inventory", str(inv), "--request", str(ask),
                                 "--now", str(NOW)], capture_output=True, text=True, timeout=5)
        self.assertEqual(cp.returncode, 1)
        self.assertIn("Duplicate JSON field", cp.stderr)

    def test_atlas_plan_binds_gpu_to_the_selected_compute_node(self):
        nodes = [
            {"id": "gpu-node", "trust": "trusted", "ram_available_mb": 32000,
             "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
             "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 1},
            {"id": "cpu-node", "trust": "trusted", "ram_available_mb": 32000,
             "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
             "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 2},
        ]
        tasks = [{"id": "render", "engine": "sd-cli", "models": ["ltx"],
                  "ram_mb": 8000, "requires_gpu": True}]
        gpu_requests = {"render": request()}
        result = plan_with_gpu(tasks, nodes, CATALOG, inventory(), gpu_requests, NOW)
        stage = result["stages"][0]
        self.assertEqual(stage["status"], "READY")
        self.assertEqual(stage["node"], "gpu-node")
        self.assertEqual(stage["gpu"]["node_id"], stage["node"])

    def test_atlas_plan_blocks_when_selected_node_has_no_gpu(self):
        nodes = [
            {"id": "cpu-node", "trust": "trusted", "ram_available_mb": 32000,
             "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
             "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 0},
            {"id": "gpu-node", "trust": "trusted", "ram_available_mb": 32000,
             "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
             "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 1},
        ]
        tasks = [{"id": "render", "engine": "sd-cli", "models": ["ltx"],
                  "ram_mb": 8000, "requires_gpu": True}]
        result = plan_with_gpu(tasks, nodes, CATALOG, inventory(),
                               {"render": request()}, NOW)
        self.assertEqual(result["stages"][0]["status"], "BLOCKED_GPU")
        self.assertIn("GPU_NO_ELIGIBLE_GPU", result["stages"][0]["reasons"])

    def test_atlas_plan_requires_gpu_request_for_gpu_required_task(self):
        nodes = [{"id": "gpu-node", "trust": "trusted", "ram_available_mb": 32000,
                  "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
                  "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 0}]
        tasks = [{"id": "render", "engine": "sd-cli", "models": ["ltx"],
                  "ram_mb": 8000, "requires_gpu": True}]
        result = plan_with_gpu(tasks, nodes, CATALOG, inventory(), {}, NOW)
        self.assertEqual(result["stages"][0]["status"], "BLOCKED_GPU")
        self.assertEqual(result["stages"][0]["reasons"], ["GPU_REQUEST_MISSING"])

    def test_atlas_plan_keeps_non_gpu_task_unchanged(self):
        nodes = [{"id": "gpu-node", "trust": "trusted", "ram_available_mb": 32000,
                  "ram_headroom_mb": 1000, "disk_free_bytes": 100000, "thermal_c": 30,
                  "capabilities": ["sd-cli"], "models": ["ltx"], "priority": 0}]
        tasks = [{"id": "render", "engine": "sd-cli", "models": ["ltx"],
                  "ram_mb": 8000}]
        result = plan_with_gpu(tasks, nodes, CATALOG, inventory(), {}, NOW)
        self.assertEqual(result["stages"][0]["status"], "READY")
        self.assertNotIn("gpu", result["stages"][0])

    def test_digest_is_stable(self):
        doc = inventory()
        self.assertEqual(canonical_digest(doc), canonical_digest(copy.deepcopy(doc)))


if __name__ == "__main__":
    unittest.main()
