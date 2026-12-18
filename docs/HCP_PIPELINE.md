# HCP connectome, spectral basis and DINT calibration pipeline

## Scope and evidence boundaries

This pipeline stages and verifies source artifacts locally. It does not download licensed or access-controlled HCP files, fabricate missing regions, synthesize tractography, or claim that a generated calibration is a trained DINT model.

The repository distinguishes four inputs:

| Artifact | Regions | Status / role |
|---|---:|---|
| HCP-MMP1.0 cortical core | 360 (180 L + 180 R) | Standard atlas |
| Super-Brain custom cortical extension | 47 | Optional custom data; not part of HCP-MMP1.0 |
| Subcortical extension | 47 | Separate operator-supplied source |
| Tractography source | 454-node index | Raw graph source bound to the 360+47+47 profile |

No real source files or digest values are currently supplied. `catalog/hcp_artifact_requirements.json` therefore intentionally reports `NOT_STAGED`; `null` pins mean absent evidence, not digest placeholders.

## Artifact and sidecar contracts

Every raw artifact must be pinned by its SHA-256. A separately pinned UTF-8 JSON region catalog uses schema `omega.hcp_region_catalog.v1` and contains:

- `artifact_id` matching the requirement;
- `source_artifact_sha256` matching the verified raw file;
- a `regions` array with exactly the declared region count;
- unique, zero-based contiguous `id` values and unique non-empty `label` values;
- `kind` for all regions; the HCP core also requires `hemisphere` values with exactly 180 `L` and 180 `R`;
- the tractography index requires `source_group` partitioning IDs 0–359 as `HCP-MMP1.0`, 360–406 as `custom_cortical_extension`, and 407–453 as `subcortical_extension`.

The catalog sidecar is itself SHA-256 pinned. This proves byte identity and structural consistency. It does not prove that a sidecar's labels were correctly derived from the underlying atlas; that requires provenance from the authorized source/conversion process. Before a production eigensolve, the 454 connectome's node labels and source-group partition must exactly match the pinned tractography index and the three component region catalogs (360 core, 47 custom cortical, 47 subcortical). A matching numeric SHA claim without this ordered label comparison is insufficient.

An artifact-set request uses schema `omega.hcp_artifact_set_request.v1`, a boolean `include_custom_cortical_extension`, and an `artifacts` object keyed by artifact ID. Each entry must contain exactly `artifact_path`, `region_catalog_path`, `artifact_sha256`, and `catalog_sha256`. Relative paths are resolved relative to the manifest file. Paths are not downloaded or rewritten.

## Commands

Print the current requirements:

```bash
python -m atlas.cli hcp-artifact-requirements
```

Verify a local artifact set and write a machine-readable report (output must not already exist):

```bash
python -m atlas.cli hcp-artifact-set --manifest /secure/staging/hcp-artifact-set.json --output reports/hcp-artifact-set.json
```

Validate a standard 360-region HCP core plus the 47-region subcortical extension (407 graph nodes):

```bash
python -m atlas.cli hcp-preflight --connectome /secure/staging/connectome.json --cortical-nodes 360 --subcortical-nodes 47 --output reports/hcp-preflight.json
```

Generate the full 454-node production basis only after all four source bundles have passed verification and the connectome provenance pins match those exact artifacts:

```bash
pip install -r requirements-hcp-spectral.txt
python -m atlas.cli hcp-harmonics --connectome /secure/staging/connectome-454.json --artifact-manifest /secure/staging/hcp-artifact-set-454.json --cortical-nodes 407 --subcortical-nodes 47 --harmonics 256 --output reports/hcp-harmonics-454.json
```

The spectral command rejects disconnected graphs, mismatched source hashes, wrong atlas profiles, missing SciPy dependencies, and incomplete eigenpair convergence. It verifies (U^T U \approx I) and (L U \approx U\Lambda) before writing the result. The output contains 256 eigenvalues, a 454×256 eigenvector matrix, solver/runtime fingerprint, connectome digest and residual metrics.

The solver fingerprint includes the `eigsh` Python driver plus selected NumPy/SciPy native modules and exact package versions. It does not include every dynamically linked BLAS/LAPACK dependency. Retain the package lock and original wheel hashes alongside the runtime report before calling the solver stack supply-chain pinned. Sign ambiguities inside repeated-eigenvalue subspaces can also make a valid basis differ between runtimes.

## DINT coefficient calibration

`atlas.dint_calibration` implements ridge fitting of the external spatial coefficient interface only. Dataset schema: `omega.dint_calibration_dataset.v1`; `feature_layout` must be `server-v1-hcp256-legendre-p1-p4`; feature width is 260; target width is 64. `train` and `heldout` arrays contain unique `sample_id`, `features`, and `targets`. Training and held-out IDs must be disjoint; at least 260 training rows and at least one held-out row are required. The dataset also binds an explicit `target_definition`, `target_source_sha256`, and `evaluation_code_sha256`. These are operator-supplied provenance claims included in the dataset digest; this CLI does not independently fetch or attest the target source or evaluator implementation. Train and held-out arrays are limited to 10,000 rows each. Features must already follow the frozen Server-v1 ordering and preprocessing; no automatic scaling, intercept fitting, or label synthesis is performed.

```bash
python -m atlas.cli dint-calibrate --dataset /secure/staging/dint-calibration.json --regularization 0.0001 --output reports/dint-calibration-result.json
```

The result is always labelled `COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED`. It contains the 64×260 coefficients, dataset/model hashes and training/held-out MAE/RMSE. No acceptance threshold is invented. A separately approved, predeclared held-out acceptance rule and provenance-reviewed targets are required before these coefficients can be admitted to production. This command does not train DINT Transformer weights, settle the PDF's unspecified 260-column source packing, or decide which DINT branch consumes the bias.

## Test and verification entrypoints

Focused suites:

```bash
python -m unittest -v tests.test_hcp_artifacts
python -m unittest -v tests.test_hcp_spectral
python -m unittest -v tests.test_dint_calibration
python -m unittest -v tests.test_hcp_pipeline_cli
python -m unittest -v tests.test_hcp_connectome tests.test_hcp_connectome_cli
```

Full local verification:

```bash
python tools/verify.py
```

The test files are committed source, not a test result. Until those commands run on an authorized clean checkout, their status is `NOT_RUN`. The current ChatGPT session cannot execute the local GDP checkout because the GDP account is not linked.

## Open gates and risks

1. Obtain authorized raw files for all four sources; retain source terms, version, provenance, SHA-256 and sidecar-conversion provenance.
2. Run focused and full tests on a real clean checkout; preserve actual output and `reports/verification.json`.
3. Reconcile tractography node ordering to the pinned region catalogs and review the connectome builder's upstream conversion.
4. Execute the sparse eigensolver on the real 454-node graph, independently reproduce residual/orthogonality checks and retain package lock/wheel hashes.
5. Produce provenance-reviewed calibration targets, predeclare acceptance thresholds and independently validate the held-out results.
6. Only after these gates, decide whether to wire coefficients into a DINT attention branch. Full model weights, training, 48-layer execution, GPU scheduling and inference remain separate open work.

`NOT_STAGED`, `NOT_RUN`, and `COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED` must not be changed to `PASS` based only on manifests, source counts, toy fixtures, or a successful mathematical solve over synthetic data.
