# Super-Brain modality input contracts — v1

**Status:** metadata contract implemented; physical source/data qualification remains open.  
**Module:** \`atlas/modality_contracts.py\`  
**CLI:** \`modality-contract\`, \`modality-validate\`  
**Schema:** \`omega.super_brain.modality_contracts.v1\` / \`omega.super_brain.modality_stream.v1\`

## 1. Scope and boundary

This stage freezes a versioned descriptor envelope, canonical axis ordering, source-vs-operator sampling policy, required geometry/clock metadata, provenance fields and fail-closed validation for all nine logical Super-Brain front-end groups.

It does **not** invent a universal channel count, ROI count, probe count, volume shape, acquisition rate or tensor dimension. Those depend on the specific recording, device, acquisition protocol and approved source conversion. A successful descriptor check means only:

\`METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED\`

The validator reads descriptor JSON only. It does not open, hash, preprocess, resample, synchronize, upload or infer from recording bytes. Digest fields are syntactically checked; the claimed digest is not compared with a recording in this stage. Signal quality, conversion fidelity, labels, consent, coordinate correctness and scientific suitability require separate checks.

## 2. Nine groups and eleven leaf streams

| Logical group | Leaf stream(s) | Data representation |
|---|---|---|
| EEG | \`eeg\` | Continuous time × channel |
| MEG | \`meg\` | Continuous time × sensor |
| iEEG | \`ieeg\` | Continuous time × electrode |
| fMRI | \`fmri\` | Continuous time × fs_LR grayordinate |
| fNIRS + virtual short-channel regression | \`fnirs\`, \`virtual_short_channel_scr\` | Continuous HbO/HbR; derived regression stream |
| Neuropixels | \`neuropixels_spikes\` | Irregular event table |
| Two-photon calcium | \`two_photon_calcium\` | Frame × ROI |
| Structural MRI / DTI | \`smri\`, \`dti\` | Spatial volume; diffusion volume × i × j × k |
| Peripheral biosignals | \`peripheral_biosignals\` | Operator-described continuous channels |

The logical group count is nine. Composite groups retain their leaf streams and are not flattened into a fictional single tensor.

## 3. Sampling policy

The first five streams reuse the explicit sampling/window policy already present in \`atlas.neuro_model.MODALITIES\`, which is the repository's transcription of the supplied official Universal Brain processor configuration. This does not claim that those rates are the only valid acquisition rates for every Super-Brain device. At the adapter boundary, they are fixed only for the Universal Brain-compatible processing profile.

| Stream | Rate | Window | Source policy |
|---|---:|---:|---|
| EEG | 200 Hz | 8 s | Existing Universal Brain processor contract |
| MEG | 200 Hz | 8 s | Existing Universal Brain processor contract |
| iEEG | 500 Hz | 8 s | Existing Universal Brain processor contract |
| fMRI | 1 Hz | 16 s | Existing Universal Brain processor contract |
| fNIRS | 5 Hz | 16 s | Existing Universal Brain processor contract |
| Virtual short-channel regression | Inherits parent | Inherits parent | Must bind to the exact fNIRS parent stream, raw-recording digest and timebase |
| Neuropixels spikes | No fixed rate | Event timestamps | Event clock and timestamp resolution are explicit |
| Two-photon calcium | Operator-declared | Operator-declared | Frame clock; timestamp sidecar digest required |
| sMRI | Not temporal | Not temporal | Spatial volume geometry |
| DTI | Not temporal | Not temporal | Volume geometry, b-values and image-axis b-vectors |
| Peripheral biosignals | Operator-declared | Operator-declared | Explicit clock and synchronization declaration |

Every continuous descriptor must satisfy an integer sample count:

\[
N_{\text{samples}} = f_s \cdot T_{\text{window}} \in \mathbb{N}
\]

The frame/channel/ROI/spatial sizes remain data-dependent. A descriptor cannot pass merely by specifying a rate: the declared tensor's first axis must match the sample count implied by the rate and window.

## 4. Canonical axes and per-modality checks

| Stream | Canonical axes | Additional metadata checks |
|---|---|---|
| EEG | \`time, channel\` | MNI305 metre positions; explicit known/unknown position status |
| MEG | \`time, channel\` | MNI305 metre positions, unit direction vectors and magnetometer/gradiometer type |
| iEEG | \`time, channel\` | Head-frame metre coordinates and the existing model scale factor 4.348 |
| fMRI | \`time, grayordinate\` | fs_LR 91k layout, standard order and count matching the tensor axis |
| fNIRS | \`time, optode_chromophore\` | HbO then HbR per pair; unique pair IDs; minimum pair distance at least 15 mm |
| Virtual short-channel regression | \`time, regressor\` | Required parent fNIRS descriptor; same recording digest, timebase, rate, window and sample axis |
| Neuropixels | \`event\` | Event-table dtype, probe ID, bounded event count, ordered timestamp declaration, clock ID and resolution |
| Two-photon calcium | \`frame, roi\` | Explicit signal representation/unit and timestamp digest |
| sMRI | \`i, j, k\` | Coordinate system, invertible affine, positive voxel spacing, contrast and intensity unit |
| DTI | \`volume, i, j, k\` | b-value and b-vector count equals volume count; b=0 requires zero vector; nonzero b-vectors are unit length in NIfTI image axes |
| Peripheral biosignals | \`time, channel\` | Operator-defined positive sample rate/window, clock ID and explicit alignment state |

All shapes are positive bounded integers, rank must match the canonical axes, the total element count is bounded and duplicate channel identifiers are rejected. Numeric inputs must be finite. Unknown or extra descriptor fields fail closed to prevent silent schema drift.

The DTI b-vector/b-value conventions are aligned with the BIDS diffusion metadata definitions. The validator checks declarations, not the contents of a NIfTI file or its gradient table.

## 5. Descriptor envelope

Every leaf-stream descriptor has exactly these top-level fields:

- \`schema\`: \`omega.super_brain.modality_stream.v1\`
- \`stream_id\`: stable unique identifier for the stream
- \`modality\`: one of the eleven leaf stream names
- \`timebase_id\`: explicit clock identity (including spatial-only streams, where it identifies the acquisition/session context)
- \`payload\`: \`dtype\`, positive \`shape\` and ordered \`axes\`
- \`acquisition\`: modality-specific acquisition/clock declaration
- \`channels\`: exact channel/ROI metadata, or an empty array for spatial/event streams
- \`details\`: modality-specific metadata
- \`provenance\`: source recording, conversion implementation, dataset reference and authorization declaration

The \`provenance\` object requires:

- \`recording_sha256\`: 64-character lowercase SHA-256 claim;
- \`conversion_code_sha256\`: 64-character lowercase SHA-256 claim;
- \`dataset_ref\`: stable dataset/recording reference;
- \`authorization\`: one of \`public_research_dataset\`, \`consented_research\`, or \`institutional_approval\`.

This authorization field is a declared basis, not legal adjudication or external consent verification. Do not put participant names, raw identifiers, access tokens or secrets in descriptor metadata.

## 6. CLI

Print the current machine-readable registry:

\`\`\`bash
python -m atlas.cli modality-contract
python -m atlas.cli modality-contract --output reports/modality-contract-v1.json
\`\`\`

Validate a single descriptor (the file must be local JSON):

\`\`\`bash
python -m atlas.cli modality-validate --descriptor /secure/staging/eeg-stream.json
\`\`\`

A virtual short-channel regression stream must be bound to the exact fNIRS parent descriptor:

\`\`\`bash
python -m atlas.cli modality-validate \\
  --descriptor /secure/staging/virtual-short-channel.json \\
  --parent-fnirs /secure/staging/fnirs-parent.json \\
  --output reports/virtual-short-channel-validation.json
\`\`\`

The command never writes over an existing output file. For a virtual stream, omitting \`--parent-fnirs\` blocks validation.

## 7. Data interchange recommendations

The contract is intentionally independent of a single storage container:

- [BIDS](https://bids-specification.readthedocs.io/en/stable/) is the recommended organization layer for applicable EEG, MEG, iEEG, MRI, fNIRS, physiological and event-related recordings. Preserve modality JSON/TSV sidecars and coordinate metadata during conversion.
- [Neurodata Without Borders (NWB)](https://nwb.org/) is a strong interchange option for neurophysiology, extracellular electrophysiology and optical physiology, including event/timestamp-rich streams.
- [OME-NGFF](https://ngff.openmicroscopy.org/0.6/) is an appropriate representation for large multidimensional microscopy arrays when axis names, units, transforms and coordinate metadata are retained.

The chosen container does not replace this input contract or its provenance rules. Converters must preserve raw-source checksums, timestamps, units, axis order, coordinate transforms, sidecar relationships and conversion-code identity.

## 8. Verification and remaining gates

Committed test source covers registry counts, all eleven leaf stream types, channel/axis/shape bounds, fixed versus operator-defined sampling, fNIRS parent binding, event metadata, spatial affine/voxel geometry, DTI gradient declarations, provenance and CLI behavior.

**Execution status for this change: NOT_RUN in this session.** GitHub source writes do not execute Python tests. Run on a clean repository checkout:

\`\`\`bash
python -m unittest -v tests.test_modality_contracts tests.test_modality_contract_cli
python -m unittest -v tests.test_super_brain tests.test_super_brain_cli
python tools/verify.py
\`\`\`

Still open after this stage:

1. Acquire real, authorized files and independently compare their SHA-256 with the descriptor claims.
2. Freeze per-device channel/ROI counts, physical tensor dimensions, sampling clocks and preprocessing from authoritative acquisition protocols; do not infer them from the architecture PDF.
3. Implement modality-specific raw-file readers/converters with BIDS/NWB/OME-NGFF sidecar preservation and integration fixtures.
4. Validate actual clock drift, missing samples, coordinate transforms, signal units and preprocessing against raw datasets.
5. Establish source-reviewed DINT calibration targets and thresholds, followed by the separate HCP production-basis and model-training stages.

No clinical, biological-equivalence, production-inference or hardware-performance claim follows from metadata validation.
