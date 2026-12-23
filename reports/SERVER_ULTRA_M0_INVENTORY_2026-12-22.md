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
- `tests/test_repository_inventory.py` — initially 16 committed tests covering symbols, sync/async methods, imports, argparse CLI, routes, test mapping, syntax errors, unsafe paths, deterministic hashes, binary assets, tracked Git files, symlink/hardlink refusal, atomic no-overwrite output, and file categories. The 2026-12-23 M0 hardening increment added 3 cases (Click/Typer-compatible CLI decorators, extended HTTP route methods/websocket, and normalized path collision/Windows path rejection), bringing the suite to 19 methods. A further 2026-12-23 security increment added two cases for symlinked output-parent rejection and parent traversal rejection, bringing the current suite to 21 methods.

The scanner reads tracked files from a clean Git checkout and handles binary assets without attempting UTF-8 decoding. It extracts schema IDs matching the repository versioned namespaces, groups their file/line locations, and reports IDs occurring in multiple files for subsequent duplicate/conflict review. It does not execute application code or tests. The 2026-12-23 hardening also records Click/Typer-compatible CLI decorators, additional HTTP route forms/methods, stricter path normalization, fail-closed no-follow output publishing, and package-initializer relative imports. The current 23-method test module has **not** been invoked by the repository runner. An isolated local harness ran 15 scanner scenarios against an earlier analyzer before schema-ID extraction and later CLI/API/path changes: 15/15 passed. That earlier harness is not evidence for the current scanner or current 23 test methods. The latest scanner output has **not** been generated on the full Server checkout; neither the committed test module nor the full repository verifier has been run. Thus current scanner tests, generated full M0 inventory and complete M0 remain NOT_RUN/OPEN.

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

## Source-symbol and test trace sample (commit after inventory update)

The following critical files were fetched from `main` and their public top-level symbols/classes and matching test modules were enumerated. This is a bounded, explicit sample, not yet the full 226-file AST index.

| Source | Public top-level functions / classes | Test evidence present in tree |
|---|---|---|
| `atlas/dispatch.py` | `require`, `request`, `main`; `DispatchError`, `DispatchClient`, `Coordinator`, `DispatchHandler`, `DispatchServer` | `tests/test_dispatch.py`: 14 test methods covering cross-node flow, replay, idempotency, fencing, renewal, concurrency, scheduler epochs and TLS admin limits. |
| `atlas/capacity_fabric.py` | `require`, `integer`, `identifier`, `digest`, `normalize`, `available`, `capacity`, `geometry`, `plan`, `verify`, `probe_local`, `probe_remote`, `unique_json`, `read_json`, `main`; `PolicyError` | `tests/test_capacity_fabric.py`: 17 methods covering duplicate pools, budgets, authorization, stale telemetry, failure domains, placement, tamper, quotas, live process quota and deadlines. |
| `atlas/distributed_authority.py` | `require`, `b64`, `number`, `main`; `AuthorityError`, `TLSGateway`, `Grant`, `Authority`, `AuthorityGuard`, `GuardedCoordinator` | `tests/test_distributed_authority.py`: 9 methods; fixture is explicitly an in-memory etcd-contract simulation, not a real etcd cluster. |
| `atlas/mesh.py` | `fingerprint`, `server_context`, `client_context`, `recv_frame`, `send_frame`, `submit`, `main`; `MeshError`, `MeshServer`, `MeshHandler` | `tests/test_mesh.py`: 16 methods including real TLS loopback, pinning, enrollment, replay, frame limits, hostname validation, concurrency and TLS 1.2 rejection. |
| `atlas/erasure_archive.py` | `require`, `digest`, `sign`, `verify_manifest`, `ingest`, `restore`, `repair`, `main`; `ErasureArchiveError` | `tests/test_erasure_archive.py`: 7 methods; test docstring states real on-disk AES-GCM + RS recovery, but still local test scope, not multi-host qualification. |
| `atlas/super_brain.py` | 36 public top-level functions; classes `SuperBrainContractError`, `Variant`, `TensorGroup`, `ModalityGroup`, `NeuromodulatorState` | `tests/test_super_brain.py`: 63 methods across architecture, modulation, dendritic/router, DINT, vectorized blocks, Dale matrix, state-space, memory and reference simulations. These test mathematical/reference behavior, not pretrained model weights or distributed LLM inference. |
| `atlas/storage_fabric.py` | `require`, `canonical`, `digest`, `sha`, `key`, `replicas`, `check_smb_alias`, `smb_reader`, `restore_generation`, `read_document`, `main`; `FabricError`, `ModelRoute`, `Fabric` | `tests/test_storage_fabric.py`: 8 methods; backend calls are injected through a callback, so this is routing/pinning contract coverage, not an actual SMBv multi-node backend test. |
| `tools/verify.py` | `command_test`, `suite_passed`, `docker_simulation_check`, `oci_runtime_preflight_check`, `compose_checks`, `main` | `tests/test_verify_release_gate.py`: 7 methods covering empty/skipped/expected-failure suites, aggregate Compose failure and explicit Docker NOT_RUN. |
| `tools/release_fingerprint.py` | `FingerprintError`, `fingerprint`, `verify_pin` | `tests/test_release_fingerprint.py` exists in the tree. Execution on the current checkout is still NOT_RUN. |

Additional inspected source files and observed blob SHAs:

| Source | Blob SHA |
|---|---|
| `atlas/cli.py` | `94b31b058228253ed030bb14d1e4bb4bd38794f8` |
| `atlas/dispatch.py` | `cdb389f89b55f9e3cf74249fb2038865310bb74a` |
| `atlas/scheduler.py` | `dea1b5d241f39b673cfd0e7adfb139d39a9e24cf` |
| `atlas/server_ultra.py` | `b9167aaa2a3db17d1df143cb4103c7636958b102` |
| `atlas/super_brain.py` | `bbf25f59b79273001af6caf9628968217a50a429` |
| `atlas/storage_fabric.py` | `6eada246829f107bdc583d4b7f6d6a1b4b045850` |
| `atlas/global_namespace.py` | `70ae7b182dd8eb454e6916fa971e74a8fc7c634e` |
| `atlas/mesh.py` | `44093435f84163ccf2845a6bf98206f839b2756e` |
| `atlas/dispatch_worker.py` | `6ae90037299da33a209fae4589f73b07a4532cd3` |
| `atlas/distributed_authority.py` | `29dc9323ad8d63304b24465588314d7f0aee55f6` |
| `atlas/edge_enrollment.py` | `6bedc4670983382955949c6cf816aa40ccf893da` |
| `atlas/egress_gate.py` | `54688c28dbf0f06fceba17c504dca19de5944285` |
| `atlas/erasure_archive.py` | `c9478ae656f4eed7f098a7e2cec960bc0fb91c91` |
| `atlas/execution.py` | `02947d10f56ea30f54a302245d5ca5727e2e26ce` |
| `atlas/capacity_fabric.py` | `107c3e7178ad9efe65cf89166470ac80f94f528b` |
| `atlas/dint_calibration.py` | `8858dedc7b7cf32b9bea1a6ffdbb9685c9e4361b` |
| `atlas/dint_routing.py` | `b00d065dc60e836366676c7d27fb45787da0a34e` |

### Updated M0 state

- Complete Git tree path inventory for the pinned snapshot: **DONE**.
- Critical-source public symbol and test-trace sample: **DONE (sample only)**.
- Full public-symbol/CLI/API/import graph for all source files: **OPEN**.
- Full requirement → implementation → test → evidence traceability matrix: **OPEN**.
- Clean checkout, verifier, full suite and fresh fingerprint: **BLOCKED / NOT_RUN** because the execution runner cannot resolve GitHub.
- M0 overall: **OPEN**. No downstream TOR is authorized to be marked complete based on this partial evidence.


## M0 scanner hardening — current source snapshot (2026-12-23)

The source inventory scanner and its tests were extended after the historical baseline above.

### Changes committed to `main`

- `tools/repository_inventory.py` now records statically resolvable Click/Typer-compatible `command`, `group`, `callback`, `option` and `argument` decorators, rather than only flagging the file as a CLI.
- Decorated HTTP route extraction now recognizes `api_route`, `websocket`, `websocket_route`, `options`, `head` and `trace`, and extracts literal `methods=[...]` declarations where available.
- The in-memory analyzer rejects Windows drive-qualified/backslash paths and duplicate paths after POSIX normalization. This prevents ambiguous inventory keys and cross-platform path interpretation.
- The first scanner expansion added three cases for Click/Typer-compatible decorators, API route methods/websocket routes, and path normalization, taking the historical suite from 16 to 19 methods. Subsequent security/output tests and package-initializer import coverage raised the current suite to 22 methods.

### Verification status

- Intermediate scanner expansion blobs (19-test stage): `tools/repository_inventory.py` `6edb25a2675846306a59bdfd5f32f516c2911531`, `tests/test_repository_inventory.py` `7b54f76f35fe7c78f66e63e09e821d9d8fd121e2`. Later output-safety and package-import fixes superseded those blobs; the latest SHAs are in the final hardening section below. No local execution result is claimed.
- The current 22 committed tests, latest analyzer, full `tools/verify.py`, generated full-tree inventory and release fingerprint remain **NOT_RUN**. The execution gateway has no registered GDP nodes, and this runner cannot resolve `github.com` for a clean checkout.
- Static extraction still cannot prove runtime-generated commands/routes, dynamically registered plugins, reflection-based routes or semantic test coverage. The emitted import/test map remains a traceability hint, not a coverage proof.

### Updated M0 interpretation

The static scanner implementation now has broader source coverage, but **M0 remains OPEN**. The next acceptance step is to execute all 22 scanner tests and generate the full inventory on an exact clean `main` checkout, then run `python tools/verify.py`, classify every failure, and generate the matching fresh source fingerprint. No M1/U1 implementation is started before these gates close.


## Pinned M0 tree and static module-symbol inventory (2026-12-23)

Source snapshot used for the static index and blob comparison:

- `main` source snapshot: `d4895bbd63da140684e1cb11bae134c9385e0b71` (the subsequent commits in this report only updated M0 evidence documents).
- Complete Git tree response: `truncated=false`; 388 entries = 372 files + 16 directories.
- Python files: 228 total, including 128 test modules and 100 non-test Python source modules.
- Current top-level tree counts: `atlas/` 63, `catalog/` 7, `cloud/` 3, `docs/` 73, `examples/` 5, `reports/` 29, `samples/` 1, `scripts/` 1, `termux/` 14, `tests/` 128, `tools/` 26, `vps/` 20 and 18 root entries.

A separate [static Python source symbol/import index](SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md) now enumerates all 100 non-test Python files. Every one of its 100 recorded blob SHAs was compared to the pinned source tree; there were no missing paths, extra paths or SHA mismatches.

The corrected scope-aware line-oriented static extraction counted 879 public-named declarations with lexical qualification (classes, functions and nested functions/methods), 1,131 direct import references, CLI markers in 61 files and zero detected HTTP route decorators. These are source-declaration counts from a manual textual pass. They do not prove complete AST semantics, runtime call reachability, generated routes, dynamically registered CLI commands or test coverage.

The full AST scanner remains the authoritative next step for a complete normalized inventory, but its 22 committed tests and its full-tree output remain NOT_RUN. The current snapshot counts above also do not replace the historical 387-entry baseline earlier in this report; the two figures refer to different commits.

## Inventory output publication hardening (2026-12-23)

Static review identified that the original _write_new performed the no-overwrite check before publishing but traversed output parent directories through ordinary path operations. The helper has now been hardened:

- Opens the output parent path one component at a time using directory descriptors and O_NOFOLLOW.
- Creates missing parent components with private mode 0700 and temporary files with 0600.
- Uses an exclusive temporary file, fsync, atomic same-directory hard-link publication, then removes the temporary name and fsyncs the directory.
- Refuses pre-existing destination files, symlinked parent components, backslash/unnormalized output names and traversal components. Both source reads and output publication now fail closed when `O_NOFOLLOW`/`O_DIRECTORY` are unavailable; no path-following fallback is used. The import graph also treats `__init__.py` as a package scope and resolves `from .` / `from ..` references without adding a package self-edge; a regression test covers both forms.
- Three regression definitions were added in this sequence: symlink-parent refusal, parent traversal refusal, and rejection of non-text inventory file values. A separate package-initializer import regression covers `from .` / `from ..` resolution.

Current source/test blobs:

| File | Blob SHA |
|---|---|
| tools/repository_inventory.py | df1bcce065b14625cc10607d14907d184686138d |
| tests/test_repository_inventory.py | 7497c43545323be5ece2b78f55312374991a3c14 |

The repository inventory suite now has 23 test methods. The latest source and all 23 test methods remain NOT_RUN in this session. The source change is committed, but no PASS is claimed until the full test module and tools/verify.py execute on a clean checkout. On platforms without the required dir_fd primitives, report publication fails closed rather than falling back to symlink-following path writes.
