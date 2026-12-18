import copy
import unittest

from atlas.modality_contracts import (
    CONTRACT_SCHEMA,
    ModalityContractError,
    modality_contract_manifest,
    validate_stream_descriptor,
)


DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
AFFINE = [
    [1.0, 0.0, 0.0, 0.0],
    [0.0, 1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0, 0.0],
    [0.0, 0.0, 0.0, 1.0],
]


def provenance(recording=DIGEST_A):
    return {
        "recording_sha256": recording,
        "conversion_code_sha256": DIGEST_B,
        "dataset_ref": "dataset:public-demo",
        "authorization": "public_research_dataset",
    }


def descriptor(modality, shape, dtype, acquisition, channels, details,
               *, stream_id=None, timebase="session-1", recording=DIGEST_A):
    return {
        "schema": "omega.super_brain.modality_stream.v1",
        "stream_id": stream_id or modality + "-stream",
        "modality": modality,
        "timebase_id": timebase,
        "payload": {
            "dtype": dtype,
            "shape": list(shape),
            "axes": {
                "eeg": ["time", "channel"],
                "meg": ["time", "channel"],
                "ieeg": ["time", "channel"],
                "fmri": ["time", "grayordinate"],
                "fnirs": ["time", "optode_chromophore"],
                "virtual_short_channel_scr": ["time", "regressor"],
                "neuropixels_spikes": ["event"],
                "two_photon_calcium": ["frame", "roi"],
                "smri": ["i", "j", "k"],
                "dti": ["volume", "i", "j", "k"],
                "peripheral_biosignals": ["time", "channel"],
            }[modality],
        },
        "acquisition": acquisition,
        "channels": channels,
        "details": details,
        "provenance": provenance(recording),
    }


def eeg_descriptor():
    return descriptor(
        "eeg", (1600, 2), "float32",
        {"sample_rate_hz": 200, "window_duration_s": 8},
        [
            {"id": "Fz", "kind": "eeg", "unit": "uV",
             "position_status": "known", "position_m": [0.0, 0.02, 0.08]},
            {"id": "Cz", "kind": "eeg", "unit": "uV",
             "position_status": "unknown", "position_m": None},
        ],
        {"position_frame": "MNI305", "position_unit": "m"},
    )


def fnirs_descriptor(*, stream_id="fnirs-stream", timebase="session-1",
                     recording=DIGEST_A):
    return descriptor(
        "fnirs", (80, 2), "float32",
        {"sample_rate_hz": 5, "window_duration_s": 16},
        [
            {"id": "S1_D1_HbO", "unit": "uM", "pair_id": "S1-D1", "chromophore": "HbO"},
            {"id": "S1_D1_HbR", "unit": "uM", "pair_id": "S1-D1", "chromophore": "HbR"},
        ],
        {"channel_order": "HbO_then_HbR", "minimum_pair_distance_mm": 15.0},
        stream_id=stream_id, timebase=timebase, recording=recording,
    )


class ModalityRegistryTests(unittest.TestCase):
    def test_registry_has_nine_groups_and_eleven_leaf_streams(self):
        manifest = modality_contract_manifest()
        self.assertEqual(manifest["schema"], CONTRACT_SCHEMA)
        self.assertEqual(manifest["top_level_group_count"], 9)
        self.assertEqual(manifest["stream_count"], 11)
        self.assertEqual(len(manifest["manifest_sha256"]), 64)
        groups = {item["key"]: item["members"] for item in manifest["groups"]}
        self.assertEqual(groups["fnirs_scr"], ["fnirs", "virtual_short_channel_scr"])
        self.assertEqual(groups["structural_mri_dti"], ["smri", "dti"])
        self.assertIn("DYNAMIC_DEVICE_DIMS_REMAIN_OPERATOR_DECLARED", manifest["status"])

    def test_registry_only_freezes_published_universal_brain_rates(self):
        manifest = modality_contract_manifest()
        streams = {item["modality"]: item for item in manifest["streams"]}
        self.assertEqual(streams["eeg"]["fixed_sampling"]["sample_rate_hz"], 200)
        self.assertEqual(streams["meg"]["fixed_sampling"]["window_duration_s"], 8)
        self.assertEqual(streams["ieeg"]["fixed_sampling"]["sample_rate_hz"], 500)
        self.assertEqual(streams["fmri"]["fixed_sampling"]["sample_rate_hz"], 1)
        self.assertEqual(streams["fnirs"]["fixed_sampling"]["sample_rate_hz"], 5)
        self.assertNotIn("fixed_sampling", streams["neuropixels_spikes"])
        self.assertNotIn("fixed_sampling", streams["two_photon_calcium"])
        self.assertNotIn("fixed_sampling", streams["peripheral_biosignals"])


class ContinuousStreamTests(unittest.TestCase):
    def test_eeg_metadata_contract(self):
        result = validate_stream_descriptor(eeg_descriptor())
        self.assertEqual(result["status"], "METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED")
        self.assertEqual(result["payload_shape"], [1600, 2])
        self.assertEqual(result["sampling"]["sample_rate_hz"], 200)

    def test_meg_requires_valid_sensor_geometry(self):
        item = descriptor(
            "meg", (1600, 1), "float32",
            {"sample_rate_hz": 200, "window_duration_s": 8},
            [{"id": "MEG001", "kind": "meg", "unit": "T",
              "sensor_type": "magnetometer", "position_m": [0.0, 0.0, 0.1],
              "direction": [0.0, 0.0, 1.0]}],
            {"position_frame": "MNI305", "position_unit": "m",
             "direction_unit": "unit_vector"},
        )
        self.assertEqual(validate_stream_descriptor(item)["modality"], "meg")
        item["channels"][0]["sensor_type"] = "unknown"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_ieeg_requires_published_coordinate_scale(self):
        item = descriptor(
            "ieeg", (4000, 1), "float32",
            {"sample_rate_hz": 500, "window_duration_s": 8},
            [{"id": "E1", "kind": "ieeg", "unit": "uV",
              "position_status": "known", "position_head_frame_m": [0.01, 0.02, 0.03]}],
            {"position_frame": "head", "coordinate_scale_to_model": 4.348},
        )
        self.assertEqual(validate_stream_descriptor(item)["sampling"]["sample_rate_hz"], 500)
        item["details"]["coordinate_scale_to_model"] = 1.0
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_fmri_uses_fs_lr_order_and_matches_grayordinate_axis(self):
        item = descriptor(
            "fmri", (16, 3), "float32",
            {"sample_rate_hz": 1, "window_duration_s": 16},
            [{"id": f"g{i}", "kind": "grayordinate", "unit": "z"}
             for i in range(3)],
            {"spatial_layout": "fs_LR_91k", "grayordinate_count": 3,
             "standard_order": True},
        )
        self.assertEqual(validate_stream_descriptor(item)["payload_axes"],
                         ["time", "grayordinate"])
        item["details"]["grayordinate_count"] = 4
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_fnirs_requires_complete_hbo_hbr_pairs(self):
        item = fnirs_descriptor()
        self.assertEqual(validate_stream_descriptor(item)["sampling"]["sample_rate_hz"], 5)
        item["channels"][0]["chromophore"] = "HbR"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)
        item = fnirs_descriptor()
        item["details"]["minimum_pair_distance_mm"] = 10.0
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_virtual_short_channel_requires_same_parent_recording_and_timebase(self):
        parent = fnirs_descriptor()
        virtual = descriptor(
            "virtual_short_channel_scr", (80, 1), "float32",
            {"sample_rate_hz": 5, "window_duration_s": 16},
            [{"id": "virtual-S1", "kind": "regressor", "unit": "uM"}],
            {"parent_fnirs_stream_id": "fnirs-stream",
             "parent_recording_sha256": DIGEST_A,
             "regression_method": "least_squares_short_channel"},
        )
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(virtual)
        self.assertEqual(
            validate_stream_descriptor(virtual, parent_fnirs=parent)["modality"],
            "virtual_short_channel_scr",
        )
        virtual["timebase_id"] = "other-session"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(virtual, parent_fnirs=parent)

    def test_peripheral_stream_requires_operator_declared_clock(self):
        item = descriptor(
            "peripheral_biosignals", (100, 2), "float32",
            {"sample_rate_hz": 50, "window_duration_s": 2},
            [
                {"id": "ecg", "kind": "ecg", "unit": "mV"},
                {"id": "resp", "kind": "respiration", "unit": "a.u."},
            ],
            {"clock_id": "session-1", "alignment_status": "synchronized_to_session"},
        )
        self.assertEqual(validate_stream_descriptor(item)["sampling"]["sample_rate_hz"], 50)
        item["details"]["alignment_status"] = "probably_sync"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)


class EventAndImagingTests(unittest.TestCase):
    def test_neuropixels_is_an_event_table_without_invented_fixed_rate(self):
        item = descriptor(
            "neuropixels_spikes", (4,), "event-table",
            {"clock_id": "probe-clock-1", "timestamp_unit": "s",
             "time_resolution_s": 1e-6},
            [],
            {"probe_id": "probe-1", "unit_count": 2, "electrode_count": 384,
             "event_count": 4, "timestamp_order": "nondecreasing"},
            timebase="probe-clock-1",
        )
        result = validate_stream_descriptor(item)
        self.assertIsNone(result["sampling"])
        self.assertEqual(result["data_kind"], "event_table")

    def test_two_photon_calcium_requires_timestamp_fingerprint_and_roi_axis(self):
        item = descriptor(
            "two_photon_calcium", (20, 2), "float32",
            {"sample_rate_hz": 10, "window_duration_s": 2},
            [
                {"id": "roi-1", "kind": "roi", "unit": "dF/F"},
                {"id": "roi-2", "kind": "roi", "unit": "dF/F"},
            ],
            {"frame_timestamps_sha256": DIGEST_A,
             "signal_representation": "delta_f_over_f", "signal_unit": "dF/F"},
        )
        self.assertEqual(validate_stream_descriptor(item)["payload_shape"], [20, 2])
        item["details"]["frame_timestamps_sha256"] = "bad"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_smri_requires_positive_voxel_spacing_and_invertible_affine(self):
        item = descriptor(
            "smri", (4, 4, 4), "int16", {"coordinate_system": "RAS"}, [],
            {"contrast": "T1w", "voxel_spacing_mm": [1.0, 1.0, 1.0],
             "affine": AFFINE, "intensity_unit": "arbitrary"},
        )
        self.assertEqual(validate_stream_descriptor(item)["payload_axes"], ["i", "j", "k"])
        item["details"]["voxel_spacing_mm"] = [1.0, 0.0, 1.0]
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_dti_bvalues_and_bvectors_match_volume_axis(self):
        item = descriptor(
            "dti", (2, 3, 3, 3), "float32", {"coordinate_system": "NIFTI_IMAGE_AXES"}, [],
            {"b_values_s_per_mm2": [0, 1000],
             "b_vectors_image_axes": [[0, 0, 0], [1, 0, 0]],
             "gradient_frame": "NIFTI_IMAGE_AXES",
             "voxel_spacing_mm": [2.0, 2.0, 2.0], "affine": AFFINE},
        )
        self.assertEqual(validate_stream_descriptor(item)["payload_axes"],
                         ["volume", "i", "j", "k"])
        item["details"]["b_vectors_image_axes"][1] = [2, 0, 0]
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)


class MalformedInputTests(unittest.TestCase):
    def test_wrong_fixed_sampling_rate_fails_closed(self):
        item = eeg_descriptor()
        item["acquisition"]["sample_rate_hz"] = 250
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_shape_axis_order_and_rank_are_enforced(self):
        item = eeg_descriptor()
        item["payload"]["axes"] = ["channel", "time"]
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)
        item = eeg_descriptor()
        item["payload"]["shape"] = [1600, 2, 1]
        item["payload"]["axes"] = ["time", "channel", "other"]
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_duplicate_channel_identifiers_are_rejected(self):
        item = eeg_descriptor()
        item["channels"][1]["id"] = item["channels"][0]["id"]
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_provenance_digest_and_authorization_are_required(self):
        item = eeg_descriptor()
        item["provenance"]["recording_sha256"] = "not-a-digest"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)
        item = eeg_descriptor()
        item["provenance"]["authorization"] = "unknown"
        with self.assertRaises(ModalityContractError):
            validate_stream_descriptor(item)

    def test_invalid_descriptor_does_not_mutate_input(self):
        item = eeg_descriptor()
        before = copy.deepcopy(item)
        validate_stream_descriptor(item)
        self.assertEqual(item, before)


if __name__ == "__main__":
    unittest.main()
