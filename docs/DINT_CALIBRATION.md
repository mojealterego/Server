# DINT spatial coefficient calibration and routing — v2

**Status:** calibration protocol and route-admission contract implemented; no real coefficient dataset or production route selected.  
**Code:** \`atlas/dint_calibration.py\`, \`atlas/dint_routing.py\`  
**CLI:** \`dint-calibrate\`, \`dint-routing-policy\`, \`dint-route-plan\`  
**Dataset schema:** \`omega.dint_calibration_dataset.v2\`  
**Result schema:** \`omega.dint_calibration_result.v2\`

## 1. Source boundary and DINT equations

The DINT paper separates the signal/integration attention, the differential attention, and the causal prefix-integral importance term. The published DINT equations define the interaction of those components, but the Super-Brain source PDF only gives a spatial-bias shape of 64×260, 256 graph harmonics and \(L_{\max}=4\). It does not specify the 260-column packing, coefficient targets, preprocessing or whether the extra spatial prior is applied to the signal or differential branch. [DINT Transformer, Cang et al., EMNLP 2025, pp. 9801–9809](https://aclanthology.org/2025.emnlp-main.495/) [The paper's DINT equations](https://aclanthology.org/2025.emnlp-main.495.pdf#page=3)

The repository preserves an explicit Server-v1 engineering convention rather than presenting it as recovered source truth:

| Columns | Contract meaning |
|---|---|
| 0–255 | HCP harmonic pair products \(U_{i,m}U_{j,m}\) |
| 256–259 | Spherical Legendre \(P_1\) through \(P_4\) |
| \(P_0\) | Omitted because a query-row constant cancels under row-wise softmax |

Feature order is pinned by \`DINT_FEATURE_CONTRACT_SHA256\`:

\`\`\`text
2928a51eec8130cfed30e7694a8ca7d025a277d53bdd5c8d23bb9c8c1dc1d6f9
\`\`\`

This digest identifies the Server-v1 feature convention. It does not prove that the source PDF intended this packing.

## 2. Calibration v2 protocol

The v2 calibrator fits the external 64×260 coefficient interface only. It does not train DINT projections, Mamba-3 weights, experts or a complete Super-Brain checkpoint.

The dataset uses these observation and split units:

- One row represents one query/key pair's 260 spatial features and 64 externally defined targets.
- \`split_unit\` declares the independent source unit: participant, animal, recording, session or an explicitly reviewed independent source unit.
- Every sample and source-group identifier is represented by a 64-character lowercase digest. Use keyed pseudonyms/HMAC-SHA-256 derived from private IDs; never put names, direct participant identifiers or the HMAC secret in the JSON file.
- No sample hash can appear in more than one split. No source-group hash may cross train, validation and held-out splits. Multiple rows from one source unit may exist inside that unit's single split.

The v2 schema requires an explicit \`authorization_basis\` declaration: \`public_research_dataset\`, \`consented_research\` or \`institutional_approval\`. This is an operator declaration, not independent consent or legal verification.

### Candidate selection and holdout discipline

1. Fit each predeclared positive ridge regularization candidate on **train only**.
2. Select the candidate using the **validation** mean RMSE. Ties are resolved toward the higher regularization value.
3. Refit once using train + validation with the selected regularization.
4. Evaluate the final coefficients on the held-out split once.
5. Apply the three thresholds that were frozen in the dataset before the fit: mean RMSE, worst-head RMSE and mean MAE.

The held-out data is not used to select the regularization, adjust the thresholds or choose the DINT branch. Do not repeatedly inspect the same held-out split and tune against it. For repeated development rounds, keep an independent sealed test source group.

The result includes:
- 64×260 coefficients and a deterministic model digest;
- feature, preprocessing, target-source, evaluation-code and split-manifest digest claims;
- validation scores for every regularization candidate;
- in-sample train+validation metrics and one held-out metric report;
- threshold checks and sample/group counts.

A result with acceptable numeric thresholds is still reported as \`HELDOUT_THRESHOLDS_MET_REQUIRES_INDEPENDENT_REVIEW\`. The output always has \`production_accepted=false\`. A threshold failure is \`HELDOUT_THRESHOLDS_NOT_MET\`.

The ridge solver currently forms normal equations and solves them by Cholesky. It checks finite intermediate and aggregate values and refuses overflow, but this method can still amplify conditioning problems on poorly scaled or highly collinear features. The input feature extraction/preprocessing must therefore be frozen and hashed before calibration; large-scale or ill-conditioned data requires a separately reviewed numerically robust solver before production use.

## 3. Dataset v2 structure

The complete machine-readable shape is in [\`catalog/dint_calibration_v2.schema.json\`](../catalog/dint_calibration_v2.schema.json). Its pinned feature-contract digest must match the value above.

The required fields are:

\`\`\`json
{
  "schema": "omega.dint_calibration_dataset.v2",
  "feature_layout": "server-v1-hcp256-legendre-p1-p4",
  "observation_unit": "QUERY_KEY_PAIR",
  "split_unit": "participant",
  "feature_count": 260,
  "output_heads": 64,
  "feature_contract_sha256": "2928a51eec8130cfed30e7694a8ca7d025a277d53bdd5c8d23bb9c8c1dc1d6f9",
  "preprocessing_code_sha256": "sha256-of-frozen-feature-extractor",
  "authorization_basis": "public_research_dataset",
  "target_definition": "operator-reviewed definition of the 64 per-head targets",
  "target_source_sha256": "sha256-of-authorized-target-source",
  "evaluation_code_sha256": "sha256-of-frozen-evaluator",
  "split_manifest_sha256": "sha256-of-frozen-disjoint-split-manifest",
  "regularization_candidates": [0.0001, 0.001],
  "acceptance_thresholds": {
    "max_mean_rmse": 0.05,
    "max_head_rmse": 0.10,
    "max_mean_mae": 0.04
  },
  "train": [
    {
      "sample_id_sha256": "digest-of-pseudonymized-query-key-observation",
      "group_id_sha256": "digest-of-pseudonymized-participant-or-recording",
      "features": ["exactly 260 finite numeric values"],
      "targets": ["exactly 64 finite target values"]
    }
  ],
  "validation": ["same sample shape as train"],
  "heldout": ["same sample shape as train"]
}
\`\`\`

The example shows the field layout only. The threshold numbers and digest strings above are illustrative, not approved calibration values. Replace them with frozen, source-backed values before running a real calibration. The implementation enforces at least 260 train observations, a non-empty validation and held-out split, and a maximum of 10,000 observations across all three splits.

## 4. CLI and private input requirements

Create the dataset outside the repository or in an owner-private staging directory. Set file permissions before running:

\`\`\`bash
umask 077
chmod 600 /secure/staging/dint-calibration-v2.json
python -m atlas.cli dint-calibrate \\
  --dataset /secure/staging/dint-calibration-v2.json \\
  --output /secure/staging/dint-calibration-result.json
\`\`\`

The \`--regularization\` option is **legacy v1 only**. In v2, the candidate set is part of the hashed dataset manifest; passing the legacy override is rejected rather than silently ignored.

The CLI reads the calibration file using a no-follow file descriptor and checks that it is regular, current-user-owned, single-link and mode 0600 or stricter. Spatial-bias input is capped at 256 MiB. It checks the file size and metadata stability while reading, rejects duplicate JSON keys and rejects non-finite JSON constants. Output creation is no-overwrite and owner-only.

Legacy v1 remains accepted for compatibility:

\`\`\`bash
python -m atlas.cli dint-calibrate \\
  --dataset /secure/staging/dint-calibration-v1.json \\
  --regularization 0.0001 \\
  --output /secure/staging/dint-calibration-v1-result.json
\`\`\`

V1 lacks the v2 group-leakage checks, predeclared thresholds and validation-selected regularization. It remains labelled \`COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED\` and should not be used as evidence for production acceptance.

## 5. DINT branch routing is explicit and disabled by default

The routing contract exposes four choices:

| Route | Signal branch | Differential branch | Status |
|---|---:|---:|---|
| \`disabled\` | No | No | Safe default |
| \`signal_only\` | Yes | No | Experimental; held-out ablation required |
| \`differential_only\` | No | Yes | Experimental; held-out ablation required |
| \`both_experimental\` | Yes | Yes | Experimental comparison only; never production-admissible as currently defined |

Inspect policy:

\`\`\`bash
python -m atlas.cli dint-routing-policy
\`\`\`

Prepare explicit arguments for an experiment:

\`\`\`bash
python -m atlas.cli dint-route-plan --route disabled
python -m atlas.cli dint-route-plan \\
  --route signal_only \\
  --bias /secure/staging/hcp-spatial-bias.json \\
  --output /secure/staging/dint-signal-route.json
\`\`\`

The route planner validates the spatial-bias schema/layout, feature packing declaration, connectome and basis digests, solver identity, head/sequence dimensions, matrix size (up to 14 million elements for the 64×454 profile), and finite values. It only returns explicit \`signal_bias\` and \`differential_bias\` keyword values. It does not silently mutate or invoke the DINT layer, choose a route from the data, or claim branch selection evidence. All enabled routes return \`production_accepted=false\`.

A future task-level ablation must compare at least: no spatial bias, signal-only bias and differential-only bias on identical data, frozen preprocessing, identical split manifests and predeclared acceptance metrics. The both-branch variant may be measured as an exploratory comparator, not admitted as the default. Branch choice requires independent held-out evidence and explicit review.

## 6. Verification and current open gates

Committed source test inventory for this stage:

- \`tests/test_dint_calibration_v2.py\`: 13 tests for v2 split selection, determinism, leakage rejection, feature pinning, authorization, thresholds and v1 compatibility.
- \`tests/test_dint_routing.py\`: 8 tests for disabled defaults, branch separation, malformed matrix rejection and explicit experimental routes.
- \`tests/test_dint_calibration_cli.py\`: 5 CLI tests for v2 output, private input permissions and route planning.
- Existing \`tests/test_dint_calibration.py\`: legacy v1 regression tests remain in place.

**Execution status: NOT_RUN in this session.** GitHub source writes and tree reads do not execute Python. Direct clone from this environment could not resolve \`github.com\`; no paid runner was started. Run on a clean, authorized checkout:

\`\`\`bash
python -m unittest -v \\
  tests.test_dint_calibration \\
  tests.test_dint_calibration_v2 \\
  tests.test_dint_routing \\
  tests.test_dint_calibration_cli

python -m unittest -v tests.test_super_brain tests.test_super_brain_cli
python tools/verify.py
\`\`\`

Remaining gates:
1. Supply a real authorized, provenance-tracked query/key-pair calibration dataset and independently verify its hashes and split units.
2. Freeze the 260-feature source mapping or provide an authoritative mapping that supersedes the explicitly marked Server-v1 convention.
3. Predeclare task-relevant thresholds from a reviewed baseline; the JSON Schema does not decide acceptable scientific error values.
4. Run v2 on the real source, retain the result digest and conduct independent held-out review.
5. Run branch ablation on authorized held-out source units before selecting signal or differential routing.
6. Only after a selected route is validated, integrate it into the production execution graph.

No model weights are trained or created in this stage. No biological, clinical, GPU throughput or production inference claim follows from coefficient calibration.
