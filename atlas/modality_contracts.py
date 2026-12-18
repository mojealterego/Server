"""Versioned input contracts for the nine Super-Brain modality groups.

The module validates metadata and tensor envelopes only. It never loads or copies
recordings, and a valid descriptor is not a data-quality or biological validation.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Mapping

from .neuro_model import MODALITIES as UNIVERSAL_BRAIN_MODALITIES

CONTRACT_SCHEMA = "omega.super_brain.modality_contracts.v1"
STREAM_SCHEMA = "omega.super_brain.modality_stream.v1"
REPORT_SCHEMA = "omega.super_brain.modality_validation.v1"

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
_MAX_AXIS = 1_000_000
_MAX_ELEMENTS = 1_000_000_000_000
_ALLOWED_DTYPES = {"float16", "float32", "float64", "int16", "int32", "int64", "uint8"}


GROUPS = (
    {"key": "eeg", "members": ("eeg",), "description": "scalp electroencephalography"},
    {"key": "meg", "members": ("meg",), "description": "magnetoencephalography"},
    {"key": "ieeg", "members": ("ieeg",), "description": "intracranial EEG"},
    {"key": "fmri", "members": ("fmri",), "description": "functional MRI/BOLD"},
    {"key": "fnirs_scr", "members": ("fnirs", "virtual_short_channel_scr"),
     "description": "fNIRS plus a derived virtual short-channel regression stream"},
    {"key": "neuropixels", "members": ("neuropixels_spikes",),
     "description": "Neuropixels spike-event stream"},
    {"key": "calcium_2p", "members": ("two_photon_calcium",),
     "description": "two-photon calcium imaging"},
    {"key": "structural_mri_dti", "members": ("smri", "dti"),
     "description": "structural MRI and diffusion tensor imaging"},
    {"key": "peripheral_biosignals", "members": ("peripheral_biosignals",),
     "description": "operator-declared peripheral physiological channels"},
)


# Exact rates/windows for the first five streams are inherited from the
# repository's Universal Brain processor contract. Super-Brain-specific
# dimensions for the remaining streams are not specified by the source PDF.
_STREAMS = (
    {"modality": "eeg", "group": "eeg", "data_kind": "continuous",
     "axes": ("time", "channel"), "sampling_policy": "UNIVERSAL_BRAIN_FIXED",
     "source_modality": "eeg"},
    {"modality": "meg", "group": "meg", "data_kind": "continuous",
     "axes": ("time", "channel"), "sampling_policy": "UNIVERSAL_BRAIN_FIXED",
     "source_modality": "meg"},
    {"modality": "ieeg", "group": "ieeg", "data_kind": "continuous",
     "axes": ("time", "channel"), "sampling_policy": "UNIVERSAL_BRAIN_FIXED",
     "source_modality": "ieeg"},
    {"modality": "fmri", "group": "fmri", "data_kind": "continuous",
     "axes": ("time", "grayordinate"), "sampling_policy": "UNIVERSAL_BRAIN_FIXED",
     "source_modality": "fmri"},
    {"modality": "fnirs", "group": "fnirs_scr", "data_kind": "continuous",
     "axes": ("time", "optode_chromophore"), "sampling_policy": "UNIVERSAL_BRAIN_FIXED",
     "source_modality": "fnirs"},
    {"modality": "virtual_short_channel_scr", "group": "fnirs_scr",
     "data_kind": "derived_regressor", "axes": ("time", "regressor"),
     "sampling_policy": "INHERIT_VERIFIED_FNIRS_PARENT"},
    {"modality": "neuropixels_spikes", "group": "neuropixels",
     "data_kind": "event_table", "axes": ("event",),
     "sampling_policy": "IRREGULAR_EVENT_CLOCK"},
    {"modality": "two_photon_calcium", "group": "calcium_2p",
     "data_kind": "imaging_timeseries", "axes": ("frame", "roi"),
     "sampling_policy": "OPERATOR_DECLARED_FRAME_CLOCK"},
    {"modality": "smri", "group": "structural_mri_dti", "data_kind": "spatial_volume",
     "axes": ("i", "j", "k"), "sampling_policy": "NOT_TEMPORAL"},
    {"modality": "dti", "group": "structural_mri_dti", "data_kind": "diffusion_volume",
     "axes": ("volume", "i", "j", "k"), "sampling_policy": "NOT_TEMPORAL"},
    {"modality": "peripheral_biosignals", "group": "peripheral_biosignals",
     "data_kind": "continuous", "axes": ("time", "channel"),
     "sampling_policy": "OPERATOR_DECLARED_PER_STREAM_CLOCK"},
)


class ModalityContractError(ValueError):
    """Raised when a modality stream violates its versioned input contract."""


def _fail(condition: bool, message: str) -> None:
    if not condition:
        raise ModalityContractError(message)


def _mapping(value: Any, field: str) -> Mapping[str, Any]:
    _fail(isinstance(value, Mapping), f"{field} must be an object")
    return value


def _exact_fields(value: Mapping[str, Any], fields: set[str], field: str) -> None:
    _fail(set(value) == fields, f"{field} has unknown or missing fields")


def _text(value: Any, field: str, *, identifier: bool = False) -> str:
    _fail(isinstance(value, str) and 1 <= len(value.strip()) <= 256, f"{field} must be non-empty text")
    result = value.strip()
    if identifier:
        _fail(_ID.fullmatch(result) is not None, f"{field} has an invalid identifier")
    _fail(not any(ord(char) < 32 for char in result), f"{field} contains control characters")
    return result


def _number(value: Any, field: str, *, minimum: float | None = None) -> float:
    _fail(type(value) in (int, float) and math.isfinite(float(value)), f"{field} must be finite")
    result = float(value)
    if minimum is not None:
        _fail(result >= minimum, f"{field} must be at least {minimum}")
    return result


def _integer(value: Any, field: str, *, minimum: int = 1, maximum: int = _MAX_AXIS) -> int:
    _fail(type(value) is int and minimum <= value <= maximum, f"{field} is outside supported integer bounds")
    return value


def _digest(value: Any, field: str) -> str:
    _fail(isinstance(value, str) and _SHA256.fullmatch(value) is not None,
          f"{field} must be a lowercase SHA-256 digest")
    return value


def _vector(value: Any, field: str, length: int) -> list[float]:
    _fail(isinstance(value, list) and len(value) == length, f"{field} must contain {length} values")
    return [_number(item, field) for item in value]


def _shape(payload: Mapping[str, Any], *, axes: tuple[str, ...]) -> tuple[int, ...]:
    _exact_fields(payload, {"dtype", "shape", "axes"}, "payload")
    _fail(payload["dtype"] in _ALLOWED_DTYPES | {"event-table"}, "payload.dtype is unsupported")
    _fail(payload["axes"] == list(axes), "payload.axes does not match the canonical axis order")
    raw_shape = payload["shape"]
    _fail(isinstance(raw_shape, list) and len(raw_shape) == len(axes),
          "payload.shape rank does not match payload.axes")
    dims = tuple(_integer(item, f"payload.shape[{index}]") for index, item in enumerate(raw_shape))
    product = math.prod(dims)
    _fail(product <= _MAX_ELEMENTS, "payload.shape exceeds the total element safety limit")
    if payload["dtype"] == "event-table":
        _fail(axes == ("event",), "event-table dtype is reserved for event streams")
    else:
        _fail(axes != ("event",), "event streams must use event-table dtype")
    return dims


def _validate_provenance(value: Any) -> Mapping[str, Any]:
    provenance = _mapping(value, "provenance")
    _exact_fields(provenance, {
        "recording_sha256", "conversion_code_sha256", "dataset_ref", "authorization"
    }, "provenance")
    _digest(provenance["recording_sha256"], "provenance.recording_sha256")
    _digest(provenance["conversion_code_sha256"], "provenance.conversion_code_sha256")
    _text(provenance["dataset_ref"], "provenance.dataset_ref", identifier=True)
    _fail(provenance["authorization"] in {
        "public_research_dataset", "consented_research", "institutional_approval"
    }, "provenance.authorization must identify an approved research basis")
    return provenance


def _validate_channels(value: Any, *, expected_count: int,
                       allowed_fields: set[str]) -> list[Mapping[str, Any]]:
    _fail(isinstance(value, list) and len(value) == expected_count,
          "channels count must match the channel/ROI tensor axis")
    result = []
    identifiers = set()
    for index, raw in enumerate(value):
        channel = _mapping(raw, f"channels[{index}]")
        _exact_fields(channel, allowed_fields, f"channels[{index}]")
        identifier = _text(channel["id"], f"channels[{index}].id", identifier=True)
        _fail(identifier not in identifiers, "channel IDs must be unique")
        identifiers.add(identifier)
        if "kind" in channel:
            _text(channel["kind"], f"channels[{index}].kind")
        if "unit" in channel:
            _text(channel["unit"], f"channels[{index}].unit")
        if "pair_id" in channel:
            _text(channel["pair_id"], f"channels[{index}].pair_id", identifier=True)
        if "chromophore" in channel:
            _fail(channel["chromophore"] in {"HbO", "HbR"},
                  f"channels[{index}].chromophore must be HbO or HbR")
        result.append(channel)
    return result


def _continuous_contract(
    acquisition: Any,
    shape: tuple[int, ...],
    *,
    fixed_source: str | None = None,
    axes: tuple[str, ...] = ("time", "channel"),
) -> tuple[float, float]:
    acquisition = _mapping(acquisition, "acquisition")
    _exact_fields(acquisition, {"sample_rate_hz", "window_duration_s"}, "acquisition")
    rate = _number(acquisition["sample_rate_hz"], "acquisition.sample_rate_hz", minimum=0.000001)
    duration = _number(acquisition["window_duration_s"], "acquisition.window_duration_s", minimum=0.000001)
    if fixed_source is not None:
        expected = UNIVERSAL_BRAIN_MODALITIES[fixed_source]
        _fail(rate == expected["sample_rate_hz"],
              f"{fixed_source} sample rate differs from the published Universal Brain contract")
        _fail(duration == expected["window_duration_s"],
              f"{fixed_source} window length differs from the published Universal Brain contract")
    sample_count = rate * duration
    rounded_count = round(sample_count)
    _fail(math.isclose(sample_count, rounded_count, rel_tol=0.0, abs_tol=1e-9),
          "sample_rate_hz multiplied by window_duration_s must be an integer sample count")
    _fail(shape[0] == rounded_count, "payload time/frame axis does not match the declared sampling window")
    _fail(len(axes) == len(shape), "internal axis contract mismatch")
    return rate, duration


def _affine(value: Any, field: str) -> list[list[float]]:
    _fail(isinstance(value, list) and len(value) == 4, f"{field} must be a 4x4 matrix")
    matrix = [_vector(row, f"{field}[{index}]", 4) for index, row in enumerate(value)]
    _fail(all(abs(matrix[3][index] - target) <= 1e-9
              for index, target in enumerate((0.0, 0.0, 0.0, 1.0))),
          f"{field} must use a homogeneous final row [0,0,0,1]")
    a, b, c = matrix[0][:3], matrix[1][:3], matrix[2][:3]
    determinant = (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    _fail(abs(determinant) > 1e-12, f"{field} spatial transform must be invertible")
    return matrix


def _validate_eeg_channels(channels: list[Mapping[str, Any]]) -> None:
    for index, channel in enumerate(channels):
        _fail(channel["position_status"] in {"known", "unknown"},
              f"channels[{index}].position_status must be known or unknown")
        position = channel["position_m"]
        if channel["position_status"] == "known":
            _vector(position, f"channels[{index}].position_m", 3)
        else:
            _fail(position is None, f"channels[{index}].position_m must be null when position is unknown")


def validate_stream_descriptor(
    document: Any,
    *,
    parent_fnirs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate a metadata-only descriptor; no recording bytes are opened."""
    item = _mapping(document, "descriptor")
    _exact_fields(item, {
        "schema", "stream_id", "modality", "timebase_id",
        "payload", "acquisition", "channels", "details", "provenance"
    }, "descriptor")
    _fail(item["schema"] == STREAM_SCHEMA, "Unsupported modality stream schema")
    stream_id = _text(item["stream_id"], "stream_id", identifier=True)
    modality = _text(item["modality"], "modality", identifier=True)
    specs = {spec["modality"]: spec for spec in _STREAMS}
    _fail(modality in specs, "Unsupported Super-Brain modality stream")
    spec = specs[modality]
    timebase_id = _text(item["timebase_id"], "timebase_id", identifier=True)
    shape = _shape(_mapping(item["payload"], "payload"), axes=tuple(spec["axes"]))
    channels_raw = item["channels"]
    details = _mapping(item["details"], "details")
    provenance = _validate_provenance(item["provenance"])
    data_kind = spec["data_kind"]
    acquisition = item["acquisition"]

    if modality in {"eeg", "meg", "ieeg"}:
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "continuous electrophysiology requires float32/float64")
        _fail(len(shape) == 2, "continuous electrophysiology must be rank two")
        _continuous_contract(acquisition, shape, fixed_source=modality)
        if modality == "eeg":
            _exact_fields(details, {"position_frame", "position_unit"}, "details")
            _fail(details["position_frame"] == "MNI305" and details["position_unit"] == "m",
                  "EEG positions must use MNI305 metres")
            channels = _validate_channels(
                channels_raw, expected_count=shape[1],
                allowed_fields={"id", "kind", "unit", "position_status", "position_m"},
            )
            _validate_eeg_channels(channels)
        elif modality == "meg":
            _exact_fields(details, {"position_frame", "position_unit", "direction_unit"}, "details")
            _fail(details == {"position_frame": "MNI305", "position_unit": "m",
                              "direction_unit": "unit_vector"},
                  "MEG geometry must use MNI305 metres and unit direction vectors")
            channels = _validate_channels(
                channels_raw, expected_count=shape[1],
                allowed_fields={"id", "kind", "unit", "sensor_type", "position_m", "direction"},
            )
            for index, channel in enumerate(channels):
                _fail(channel["sensor_type"] in {"magnetometer", "gradiometer"},
                      f"channels[{index}].sensor_type is unsupported")
                _vector(channel["position_m"], f"channels[{index}].position_m", 3)
                direction = _vector(channel["direction"], f"channels[{index}].direction", 3)
                norm = math.sqrt(sum(value * value for value in direction))
                _fail(abs(norm - 1.0) <= 0.01, f"channels[{index}].direction must be a unit vector")
        else:
            _exact_fields(details, {"position_frame", "coordinate_scale_to_model"}, "details")
            _fail(details["position_frame"] == "head" and details["coordinate_scale_to_model"] == 4.348,
                  "iEEG coordinates must preserve the published head-frame scale of 4.348")
            channels = _validate_channels(
                channels_raw, expected_count=shape[1],
                allowed_fields={"id", "kind", "unit", "position_status", "position_head_frame_m"},
            )
            for index, channel in enumerate(channels):
                _fail(channel["position_status"] in {"known", "unknown"},
                      f"channels[{index}].position_status must be known or unknown")
                if channel["position_status"] == "known":
                    _vector(channel["position_head_frame_m"], f"channels[{index}].position_head_frame_m", 3)
                else:
                    _fail(channel["position_head_frame_m"] is None,
                          f"channels[{index}].position_head_frame_m must be null when unknown")

    elif modality == "fmri":
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "fMRI requires float32/float64")
        _continuous_contract(acquisition, shape, fixed_source="fmri", axes=("time", "grayordinate"))
        _exact_fields(details, {"spatial_layout", "grayordinate_count", "standard_order"}, "details")
        _fail(details["spatial_layout"] == "fs_LR_91k" and details["standard_order"] is True,
              "fMRI must declare standard-order fs_LR 91k grayordinates")
        _fail(_integer(details["grayordinate_count"], "grayordinate_count") == shape[1],
              "grayordinate_count does not match the tensor")
        _validate_channels(
            channels_raw, expected_count=shape[1],
            allowed_fields={"id", "kind", "unit"},
        )

    elif modality == "fnirs":
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "fNIRS requires float32/float64")
        _continuous_contract(acquisition, shape, fixed_source="fnirs",
                             axes=("time", "optode_chromophore"))
        _exact_fields(details, {"channel_order", "minimum_pair_distance_mm"}, "details")
        _fail(details["channel_order"] == "HbO_then_HbR",
              "fNIRS channel order must be HbO followed by HbR within each pair")
        distance = _number(details["minimum_pair_distance_mm"],
                           "minimum_pair_distance_mm", minimum=15.0)
        _fail(distance >= 15.0, "fNIRS pairs closer than 15 mm must be excluded")
        _fail(shape[1] % 2 == 0, "fNIRS channels must contain complete HbO/HbR pairs")
        channels = _validate_channels(
            channels_raw, expected_count=shape[1],
            allowed_fields={"id", "unit", "pair_id", "chromophore"},
        )
        for index in range(0, len(channels), 2):
            left, right = channels[index:index + 2]
            _fail(left["pair_id"] == right["pair_id"]
                  and left["chromophore"] == "HbO"
                  and right["chromophore"] == "HbR",
                  "fNIRS channels must be paired and ordered HbO then HbR")
        _fail(len({channels[index]["pair_id"] for index in range(0, len(channels), 2)})
              == len(channels) // 2, "fNIRS pair IDs must be unique")

    elif modality == "virtual_short_channel_scr":
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "virtual short-channel regression requires float32/float64")
        rate, duration = _continuous_contract(
            acquisition, shape, axes=("time", "regressor")
        )
        _exact_fields(details, {
            "parent_fnirs_stream_id", "parent_recording_sha256", "regression_method"
        }, "details")
        _text(details["parent_fnirs_stream_id"], "parent_fnirs_stream_id", identifier=True)
        _digest(details["parent_recording_sha256"], "parent_recording_sha256")
        _text(details["regression_method"], "regression_method")
        _validate_channels(
            channels_raw, expected_count=shape[1],
            allowed_fields={"id", "kind", "unit"},
        )
        _fail(parent_fnirs is not None, "virtual short-channel regression requires --parent-fnirs")
        parent = validate_stream_descriptor(parent_fnirs)
        _fail(parent["modality"] == "fnirs", "parent-fnirs descriptor must be an fNIRS stream")
        _fail(parent["stream_id"] == details["parent_fnirs_stream_id"],
              "virtual short-channel parent stream ID does not match")
        _fail(parent["timebase_id"] == timebase_id,
              "virtual short-channel and fNIRS parent must share a timebase")
        _fail(parent["provenance"]["recording_sha256"] == details["parent_recording_sha256"]
              == provenance["recording_sha256"],
              "virtual short-channel and fNIRS must bind the same raw recording digest")
        _fail(parent["sampling"]["sample_rate_hz"] == rate
              and parent["sampling"]["window_duration_s"] == duration
              and parent["payload_shape"][0] == shape[0],
              "virtual short-channel stream must align exactly to the fNIRS time axis")

    elif modality == "neuropixels_spikes":
        _fail(item["payload"]["dtype"] == "event-table", "Neuropixels spikes must use event-table payload dtype")
        _fail(channels_raw == [], "Neuropixels event streams do not use a dense channel axis")
        _exact_fields(acquisition, {"clock_id", "timestamp_unit", "time_resolution_s"}, "acquisition")
        _fail(_text(acquisition["clock_id"], "clock_id", identifier=True) == timebase_id,
              "Neuropixels clock_id must equal timebase_id")
        _fail(acquisition["timestamp_unit"] == "s", "Neuropixels event timestamps must be expressed in seconds")
        resolution = _number(acquisition["time_resolution_s"], "time_resolution_s", minimum=1e-12)
        _exact_fields(details, {
            "probe_id", "unit_count", "electrode_count", "event_count", "timestamp_order"
        }, "details")
        event_count = _integer(details["event_count"], "event_count", maximum=1_000_000)
        _integer(details["unit_count"], "unit_count")
        _integer(details["electrode_count"], "electrode_count")
        _text(details["probe_id"], "probe_id", identifier=True)
        _fail(details["timestamp_order"] == "nondecreasing",
              "Neuropixels events must be ordered by nondecreasing acquisition time")
        _fail(event_count == shape[0], "event_count does not match the event-table axis")
        _fail(math.isfinite(resolution), "time resolution must be finite")

    elif modality == "two_photon_calcium":
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "two-photon calcium requires float32/float64")
        _fail(len(shape) == 2, "two-photon calcium must be [frame, roi]")
        rate, duration = _continuous_contract(acquisition, shape, axes=("frame", "roi"))
        _exact_fields(details, {
            "frame_timestamps_sha256", "signal_representation", "signal_unit"
        }, "details")
        _digest(details["frame_timestamps_sha256"], "frame_timestamps_sha256")
        _fail(details["signal_representation"] in {
            "raw_fluorescence", "delta_f_over_f", "neuropil_corrected_delta_f_over_f"
        }, "unsupported two-photon signal representation")
        _text(details["signal_unit"], "signal_unit")
        _validate_channels(
            channels_raw, expected_count=shape[1],
            allowed_fields={"id", "kind", "unit"},
        )
        _fail(all(channel["kind"] == "roi" for channel in channels_raw),
              "two-photon channels must identify ROI series")
        sampling = {"sample_rate_hz": rate, "window_duration_s": duration}

    elif modality in {"smri", "dti"}:
        _fail(channels_raw == [], "spatial volumes do not use a channel list")
        _exact_fields(acquisition, {"coordinate_system"}, "acquisition")
        _fail(acquisition["coordinate_system"] in {"RAS", "LPS", "NIFTI_IMAGE_AXES"},
              "unsupported image coordinate system")
        if modality == "smri":
            _fail(item["payload"]["dtype"] in {"float32", "float64", "int16", "int32"},
                  "sMRI requires a numeric scalar volume")
            _exact_fields(details, {
                "contrast", "voxel_spacing_mm", "affine", "intensity_unit"
            }, "details")
            _text(details["contrast"], "contrast")
            _text(details["intensity_unit"], "intensity_unit")
            spacing = _vector(details["voxel_spacing_mm"], "voxel_spacing_mm", 3)
            _fail(all(value > 0 for value in spacing), "voxel spacing must be strictly positive")
            _affine(details["affine"], "affine")
            _fail(len(shape) == 3, "sMRI payload must be [i,j,k]")
        else:
            _fail(item["payload"]["dtype"] in {"float32", "float64"}, "DTI requires float32/float64")
            _exact_fields(details, {
                "b_values_s_per_mm2", "b_vectors_image_axes", "gradient_frame",
                "voxel_spacing_mm", "affine"
            }, "details")
            _fail(len(shape) == 4, "DTI payload must be [volume,i,j,k]")
            volume_count = shape[0]
            b_values = details["b_values_s_per_mm2"]
            b_vectors = details["b_vectors_image_axes"]
            _fail(isinstance(b_values, list) and len(b_values) == volume_count,
                  "DTI b-value count must match the volume axis")
            _fail(isinstance(b_vectors, list) and len(b_vectors) == volume_count,
                  "DTI b-vector count must match the volume axis")
            _fail(details["gradient_frame"] == "NIFTI_IMAGE_AXES",
                  "DTI gradients must be expressed relative to NIfTI image axes")
            spacing = _vector(details["voxel_spacing_mm"], "voxel_spacing_mm", 3)
            _fail(all(value > 0 for value in spacing), "voxel spacing must be strictly positive")
            _affine(details["affine"], "affine")
            baseline_count = 0
            for index, (raw_b, raw_vector) in enumerate(zip(b_values, b_vectors)):
                b_value = _number(raw_b, f"b_values_s_per_mm2[{index}]", minimum=0.0)
                vector = _vector(raw_vector, f"b_vectors_image_axes[{index}]", 3)
                norm = math.sqrt(sum(value * value for value in vector))
                if b_value == 0.0:
                    baseline_count += 1
                    _fail(norm <= 1e-6, "b=0 DTI volumes must have a zero b-vector")
                else:
                    _fail(abs(norm - 1.0) <= 0.01,
                          "non-zero DTI b-vectors must have unit norm")
            _fail(baseline_count > 0, "DTI must include at least one b=0 baseline volume")

    elif modality == "peripheral_biosignals":
        _fail(item["payload"]["dtype"] in {"float32", "float64"}, "peripheral biosignals require float32/float64")
        _fail(len(shape) == 2, "peripheral biosignals must be [time,channel]")
        rate, duration = _continuous_contract(acquisition, shape)
        _exact_fields(details, {"clock_id", "alignment_status"}, "details")
        _fail(_text(details["clock_id"], "clock_id", identifier=True) == timebase_id,
              "peripheral clock_id must equal timebase_id")
        _fail(details["alignment_status"] in {
            "synchronized_to_session", "independent_clock", "unknown"
        }, "invalid peripheral clock-alignment status")
        channels = _validate_channels(
            channels_raw, expected_count=shape[1],
            allowed_fields={"id", "kind", "unit"},
        )
    else:
        raise ModalityContractError("Modality implementation is missing")

    sampling = locals().get("sampling")
    if sampling is None and data_kind in {"continuous", "derived_regressor"}:
        rate = _number(acquisition["sample_rate_hz"], "acquisition.sample_rate_hz", minimum=0.000001)
        duration = _number(acquisition["window_duration_s"], "acquisition.window_duration_s", minimum=0.000001)
        sampling = {"sample_rate_hz": rate, "window_duration_s": duration}
    return {
        "schema": REPORT_SCHEMA,
        "status": "METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED",
        "stream_id": stream_id,
        "modality": modality,
        "group": spec["group"],
        "data_kind": data_kind,
        "timebase_id": timebase_id,
        "payload_shape": list(shape),
        "payload_axes": list(spec["axes"]),
        "sampling": sampling,
        "provenance": dict(provenance),
        "limitations": [
            "Only descriptor metadata, shape declarations and digest syntax were checked; recording bytes were not opened or hashed here.",
            "The source conversion, signal values, channel labeling, clock synchronization and scientific suitability require independent validation.",
            "A metadata-contract result is not training, inference, biological validation, clinical validation or production qualification."
        ],
    }


def modality_contract_manifest() -> dict[str, Any]:
    """Return the deterministic registry and source-vs-operator sampling boundary."""
    streams = []
    for spec in _STREAMS:
        item = {
            "modality": spec["modality"],
            "group": spec["group"],
            "data_kind": spec["data_kind"],
            "canonical_axes": list(spec["axes"]),
            "sampling_policy": spec["sampling_policy"],
        }
        source_modality = spec.get("source_modality")
        if source_modality is not None:
            source = UNIVERSAL_BRAIN_MODALITIES[source_modality]
            item["source"] = "atlas.neuro_model.MODALITIES / official Universal Brain processor configuration"
            item["fixed_sampling"] = {
                "sample_rate_hz": source["sample_rate_hz"],
                "window_duration_s": source["window_duration_s"],
                "token_patch_seconds": source["token_patch_seconds"],
            }
            item["preprocessing"] = source["preprocessing"]
        elif spec["sampling_policy"] == "INHERIT_VERIFIED_FNIRS_PARENT":
            item["source"] = "inherits sampling/timebase from the verified parent fNIRS descriptor"
        elif spec["sampling_policy"] == "IRREGULAR_EVENT_CLOCK":
            item["source"] = "source-independent event timestamps; no fixed sample rate is assumed"
        elif spec["sampling_policy"] == "NOT_TEMPORAL":
            item["source"] = "spatial volume geometry; no temporal sampling rate"
        else:
            item["source"] = "operator-declared acquisition profile; no source rate is specified"
        streams.append(item)

    body = {
        "schema": CONTRACT_SCHEMA,
        "status": "CANONICAL_ENVELOPES_FROZEN_DYNAMIC_DEVICE_DIMS_REMAIN_OPERATOR_DECLARED",
        "top_level_group_count": len(GROUPS),
        "stream_count": len(streams),
        "groups": [
            {"key": group["key"], "members": list(group["members"]),
             "description": group["description"]}
            for group in GROUPS
        ],
        "streams": streams,
        "common_descriptor_fields": [
            "schema", "stream_id", "modality", "timebase_id", "payload",
            "acquisition", "channels", "details", "provenance"
        ],
        "provenance_fields": [
            "recording_sha256", "conversion_code_sha256", "dataset_ref", "authorization"
        ],
        "dimension_policy": (
            "Axis order and modality-specific structural constraints are frozen. "
            "Channel, ROI, event, grayordinate and spatial-volume dimensions remain data-dependent; "
            "the contract never invents a universal channel count."
        ),
        "data_validation_boundary": "METADATA_ONLY_NO_RECORDING_BYTES_READ",
        "container_interoperability": {
            "bids": "Recommended for EEG/MEG/iEEG, MRI, fNIRS and physiological recordings; preserve required sidecars and acquisition metadata.",
            "nwb": "Recommended interchange target for extracellular electrophysiology and optical physiology, including Neuropixels and two-photon data.",
            "ome_ngff": "Suitable for large multi-dimensional microscopy arrays when axis and coordinate metadata are retained.",
            "rule": "Container conversion must preserve source checksums, units, timestamps, axis order, coordinate transforms and sidecar provenance."
        },
    }
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                         allow_nan=False).encode("ascii")
    body["manifest_sha256"] = hashlib.sha256(encoded).hexdigest()
    return body
