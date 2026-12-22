# Server Ultra — M0 source inventory (2026-12-22)

## Scope and evidence

- Repository: `mojealterego/Server`
- Branch: `main`
- Observed HEAD at the M0 inventory baseline cut: `61933595d9e64aecab94c322970becb407596638`
- Observed Git tree SHA: `23424accc42f60aaa9010183fbab0c9f6e8c1747`
- Tree endpoint: https://api.github.com/repos/mojealterego/Server/git/trees/23424accc42f60aaa9010183fbab0c9f6e8c1747?recursive=1
- GitHub returned `truncated=false`; the tree snapshot is complete for this commit.
- This is a source-tree inventory, not a functional-completeness or runtime qualification report.

## Exact tree counts

| Scope | Entries |
|---|---:|
| Entire Git tree | 387 |
| Files (blob entries) | 371 |
| Directories (tree entries) | 16 |
| `atlas/` | 63 |
| `catalog/` | 7 |
| `cloud/` | 3 |
| `docs/` | 73 |
| `examples/` | 5 |
| `reports/` | 28 |
| `samples/` | 1 |
| `scripts/` | 1 |
| `termux/` | 14 |
| `tests/` | 128 |
| `tools/` | 26 |
| `vps/` | 20 |
| Root-level entries | 18 |

Python source inventory:

| Scope | Python files |
|---|---:|
| Total | 228 |
| `atlas/` | 63 |
| `tests/` | 128 |
| `tools/` | 24 |
| `termux/` | 10 |
| `vps/` | 2 |
| `scripts/` | 1 |

The 128 files under `tests/` are test modules in the current tree. Their presence does not mean they have been executed on this snapshot.

## Existing implementation areas found by path inventory

| Area | Existing source evidence | Boundary / caution |
|---|---|---|
| OMEGA-X / ATLAS execution | `atlas/cli.py`, `planner.py`, `scheduler.py`, `dispatch.py`, `dispatch_worker.py`, `execution.py`, `runner.py` | Must inspect call paths and lifecycle contracts; filenames do not prove one complete end-to-end execution path. |
| Authority and security | `distributed_authority.py`, `authority_checkpoint.py`, `edge_enrollment.py`, `egress_gate.py`, `export_policy.py`, `secure_fabric.py`, `runtime_gate.py` | Real multi-host authority, hardware trust and deployment qualification remain separate gates. |
| Compute and resources | `capacity_fabric.py`, `gpu_fabric.py`, `workload_opt.py`, `locality_advisor.py`, `provider_registry.py`, `scheduler.py` | Inventory, simulation and scheduler plans must not be reported as measured heterogeneous compute. |
| Model plane | `mesh.py`, `llama_job.py`, `virtual_model.py`, `provider_registry.py`, `modality_contracts.py`, `multimodal.py` | Existing pieces do not prove the common multi-runtime Model Mesh acceptance condition (at least two real runtime round-trips). |
| Storage and replication | `merkle.py`, `global_namespace.py`, `storage_fabric.py`, `storage_cache.py`, `storage_recovery.py`, `storage_snapshot.py`, `replication.py`, `replication_mesh.py`, `replication_queue.py`, `replication_worker.py`, `replication_receipt.py`, `replica_gateway.py`, `erasure_archive.py`, `pooled_archive.py`, `reed_solomon.py` | Existing CAS/replication components are not by themselves a qualified SMBv multi-node service. |
| Super-Brain / neural | `super_brain.py`, `neuro_model.py`, `neuro_executor.py`, `dint_calibration.py`, `dint_routing.py`, `hcp_connectome.py`, `hcp_spectral.py`, `hcp_artifacts.py` | No claim that Super-Brain weights or distributed inference exist without real artifacts and runtime evidence. |
| HA / recovery | `failover.py`, `ha_authority.py`, `ha_checkpoint.py`, `phaselease.py`, `phaseshift.py`, `recovery.py`, `ransomware_recovery.py`, `quorum_simulation.py` | Simulation, single-host SQLite and physical cross-host failover are distinct proof classes. |
| Android / edge | `termux/` (10 Python files plus shell scripts) | Termux components do not establish device qualification on a physical Android device. |
| Integration registry | `catalog/server_ultra_repositories.json` | A registry entry is not a tested API/CLI adapter or a pinned integration. |
| Game Mind Server | No dedicated Game Mind Server source path is present in this tree snapshot. | Treat Game Mind integration as not implemented until a real adapter and build/test pipeline exist. |
| Omnitemporal Memory | No dedicated Omnitemporal Memory adapter/module path is present in this tree snapshot. | Existing queues, caches and checkpoint stores are not substitutes for temporal/semantic memory semantics. |

## Delivery and verification inventory

- Test files: 128 under `tests/`.
- Verification entrypoints: `tools/verify.py`, `tools/verify.sh`.
- Packaging/fingerprint-related tools: `tools/package.py`, `tools/release_fingerprint.py`, `tools/atomic_publish.py`.
- Operational CLIs include `tools/atlasctl.py`, `capctl.py`, `casctl.py`, `multictl.py`, `replicactl.py`, `smbctl.py`, `phase*`, `smb_start.py`, and `oci_runtime_preflight.py`.
- Existing documentation includes architecture, execution, security, threat model, storage, replication, Model/LLM, Super-Brain, Universal Brain, mobile, VPS, OCI and release runbooks.
- No `.github/workflows/` directory is present in this complete tree snapshot. This does not block local verification, but no repository workflow can be cited as current CI evidence.
- A complete AST-level index of every public function/class, CLI command, HTTP/API route and import edge has **not** yet been generated. This subcriterion of M0 remains OPEN.

## M0 inventory generator added to main

After the original path snapshot, the following source and test artifacts were added:

- `tools/repository_inventory.py` — offline tracked-file inventory with bounded no-follow reads, SHA-256 file records, Python AST symbols, internal import edges, argparse command/argument inventory, decorated HTTP route detection, test case and test-import mapping, versioned schema-ID extraction and cross-file location index, documentation/configuration/shell inventories, and syntax-error reporting.
- `tests/test_repository_inventory.py` — 16 committed unit tests covering symbols, sync/async methods, imports, CLI, routes, test mapping, syntax errors, unsafe paths, deterministic hashes, binary assets, tracked Git files, symlink/hardlink refusal, atomic no-overwrite output, and file categories.

The scanner reads tracked files from a clean Git checkout and handles binary assets without attempting UTF-8 decoding. It extracts schema IDs matching the repository versioned namespaces, groups their file/line locations, and reports IDs occurring in multiple files for subsequent duplicate/conflict review. It does not execute application code or tests. The scanner output has **not** been generated on the full Server checkout. The committed 16-test module has **not** been invoked by the repository runner. An isolated local harness ran 15 scanner scenarios against the analyzer/filesystem logic **before** the later schema-ID extraction feature was added: 15/15 passed. That earlier harness is not evidence for the latest schema index implementation or the new 16th test. It is not a run of the committed test module, a clean Server checkout, or the full repository verifier. Thus the latest scanner revision and the full M0 inventory remain NOT_RUN.

## Additional M0 artifacts committed after the initial inventory

- `docs/SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md` — discovered schema IDs, versions, owners, test sources, license constraints and versioning ambiguities. It explicitly distinguishes SMB storage from SMBv, mTLS admission mesh from Model Mesh, local SQLite authority from distributed consensus, and release fingerprint from signature.
- `docs/SERVER_ULTRA_M0_TRACEABILITY_2026-12-22.md` — architecture dependency graph and requirement → source → test inventory → acceptance-gap matrix for M0 and TOR A–N. It is a static traceability baseline, not a generated runtime call graph.
- `docs/THREAT_MODEL.md` — M0 supplement maps the inspected source boundaries to controls and residual risks for provider/model supply chain, Super-Brain weights, execution, authority, compute telemetry, storage, SMB, Android, multimodal data, release and repository integration.
- `docs/ROADMAP.md` — refreshed exact HEAD/tree snapshot and linked the inventory, traceability and contract records.

At the latest recorded snapshot above, the Git tree contains 387 entries (371 files, 16 directories), including 73 files under docs/ and 128 under tests/. The tree API reported `truncated=false`.

## Contract inventory follow-up

The contract register was extended after the first pass with the additional code-confirmed families for DINT datasets/results and feature layout, HCP region catalogs and harmonics, coordinator checkpoints, SMB snapshot/recovery, model cache, general snapshots, locality/egress, node capabilities, provider registry and Server Ultra resource/workload/plan outputs. Each entry is mapped to its source and corresponding existing test module. Planner outputs with PLAN_ONLY or ESTIMATE_ONLY are explicitly not promoted to service/runtime contracts. The full list is in `docs/SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md`.

## Verification attempt and hard boundary

A clean checkout was attempted with:

```bash
git clone --depth 1 --branch main https://github.com/mojealterego/Server.git /tmp/server-main
```

The runner returned:

```
fatal: unable to access 'https://github.com/mojealterego/Server.git/':
Could not resolve host: github.com
```

Therefore, on this runner:

- `tools/verify.py`: **NOT_RUN** (the checkout and its dependencies are unavailable).
- Full test suite: **NOT_RUN**.
- Fresh source fingerprint generated by the repository verifier: **NOT_RUN**.
- Hardware, Android, GPU/NPU, live VPS, Docker/OCI and real cloud E2E: **NOT_RUN**.

The GitHub tree snapshot is valid evidence of committed source paths at the stated SHA. It is not a substitute for executing the verifier. Historical reports are not silently promoted to current PASS results.

## M0 completion state

| M0 criterion | State | Reason |
|---|---|---|
| Full files/modules/public symbols/CLI/API/tests/docs inventory | OPEN | Path-level counts and major source areas are captured; AST/public-symbol and endpoint inventory is still outstanding. |
| Dependency graph and requirement → implementation → test → evidence matrix | OPEN | Requires source-symbol and test-reference analysis; not inferred from filenames. |
| Contracts, formats, versions, duplicate/conflict register | OPEN | Requires contract/schema/config source audit. |
| Run `tools/verify.py` on clean checkout and classify/fix all failures | BLOCKED | Git clone failed due DNS resolution; no clean local checkout. |
| Current verification report and fresh allowlisted fingerprint | BLOCKED | Must be produced by the actual verifier from the exact clean commit. |
| Threat model and risk register aligned with current code | OPEN | A path-level inventory is not enough to safely replace the code-level threat analysis. |

**M0 is not complete.** The next permitted work is to finish the remaining M0 source analysis and resolve the verification-environment blocker. Do not start M1/U1 implementation while M0's critical gates remain open.
