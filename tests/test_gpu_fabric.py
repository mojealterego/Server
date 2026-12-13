import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from atlas.gpu_fabric import (
    BLACKWELL_SERVER, GPUAdmissionError, PROFILES, admit, canonical_digest,
    validate_inventory,
)

NOW = 1_800_000_000


def inventory(*, license_state="ACTIVE", edition="vWS", seats_total=128,
              seats_used=0, observed_at=NOW, mode="vgpu_mig", profile="DC-4-96Q MIG",
              free=96, active=0, health="healthy", numa=0, mig_profile="4g.96gb+gfx"):
    return {
        "schema": "omega.gpu.inventory.v1",
        "observed_at": observed_at,
        "host_compatibility": {
            "status": "VERIFIED", "matrix_sha256": "a" * 64,
            "hypervisor_release": "KVM 9.0", "vgpu_manager_release": "21.1",
        },
        "license": {
            "edition": edition, "state": license_state, "valid_from": NOW - 100,
            "valid_until": NOW + 100_000, "seats_total": seats_total, "seats_used": seats_used,
        },
        "gpus": [{
            "id": "gpu0", "model": BLACKWELL_SERVER, "mode": mode,
            "profile": profile, "vram_gb": 96, "free_vram_gb": free,
            "active_vgpus": active, "numa_node": numa, "driver_version": "580.126.09",
            "hypervisor": "kvm", "health": health, "mig_profile": mig_profile,
        }],
    }


def request(*, mode="vgpu_mig", profile="DC-4-96Q MIG", min_vram=80,
            license_edition="vWS", numa=0, passthrough=False):
    return {
        "schema": "omega.gpu.request.v1", "id": "job-1", "mode": mode,
        "profile": profile, "min_vram_gb": min_vram,
        "license_edition": license_edition, "numa_node": numa,
        "allow_passthrough": passthrough,
    }


class GPUFabricTests(unittest.TestCase):
    def test_blackwell_server_edition_q_profile_requires_vws(self):
        self.assertIn("vWS", PROFILES["DC-96Q"]["license"])

    def test_blackwell_server_edition_b_profile_accepts_vpc_or_vws(self):
        self.assertEqual(PROFILES["DC-3B"]["license"], ("vPC", "vWS"))

    def test_unhashable_profile_is_rejected_as_policy_error(self):
        doc = inventory()
        doc["gpus"][0]["profile"] = {"not": "a profile"}
        with self.assertRaises(GPUAdmissionError):
            validate_inventory(doc, NOW)

    def test_unhashable_request_profile_is_rejected_as_policy_error(self):
        with self.assertRaises(GPUAdmissionError):
            admit(inventory(), request(profile=["DC-4-96Q MIG"]), NOW)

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

    def test_digest_is_stable(self):
        doc = inventory()
        self.assertEqual(canonical_digest(doc), canonical_digest(copy.deepcopy(doc)))


if __name__ == "__main__":
    unittest.main()
