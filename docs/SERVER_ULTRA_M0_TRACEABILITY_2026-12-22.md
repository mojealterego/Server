# Server Ultra — macierz śledzenia wymagań do kodu, testów i dowodów (M0)

**Data aktualizacji:** 2026-12-23  
**Branch:** main  
**Cel:** statyczna macierz wejściowa do M0; nie jest test report ani deklaracją zakończenia torów.

## 1. Graf zależności high-level

```mermaid
flowchart TD
  A[OMEGA-X authority / execution] --> B[Model Mesh]
  A --> C[Compute Fabric]
  A --> D[SMBv / CAS / replication]
  B --> C
  C --> D
  D --> E[Super-Brain Weight Fabric]
  B --> E
  C --> F[Super-Brain Runtime]
  D --> F
  E --> F
  F --> G[Universal Brain / DINT]
  A --> H[Universal Agent Infrastructure]
  G --> H
  H --> I[Omnitemporal Memory]
  A --> J[Mobile Edge]
  A --> K[Game Mind Server]
  B --> L[Repository adapters]
  C --> L
  D --> L
  H --> L
  I --> L
  J --> L
  K --> L
  L --> M[Global qualification / release]
```

Ten graf przedstawia zależności architektoniczne z Roadmapy, nie wszystkie rzeczywiste krawędzie wywołań między klasami. Rzeczywisty graf importów i symboli ma zostać wygenerowany narzędziem AST na clean checkout.

## 2. M0 — kryteria, implementacja i dowody

| M0 wymaganie | Aktualna implementacja / dokument | Testy / artefakty | Stan |
|---|---|---|---|
| Inwentaryzacja plików i modułów | Git tree API; tools/repository_inventory.py; reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md | tests/test_repository_inventory.py; reports/SERVER_ULTRA_M0_INVENTORY_2026-12-22.md | PARTIAL_SOURCE; pełne tree paths zweryfikowane dla snapshotu; manualny indeks 100/100 pozatestowych modułów Python jest dostępny; pełny AST inventory i testy skanera NOT_RUN |
| Inwentaryzacja publicznych symboli, CLI, API i schema IDs | tools/repository_inventory.py; reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md (100 pozatestowych modułów, 100/100 blob SHA zgodnych z przypiętym snapshotem źródeł) | 23 test cases w tests/test_repository_inventory.py | PARTIAL_SOURCE / NOT_RUN; indeks tekstowy wyliczył 879 symboli, 1 131 import references i 61 plików z CLI signals; pełny AST index (w tym metody, dynamic imports, API/CLI declaration resolution i schema-ID line index) i 23 testów nadal NOT_RUN |
| Graf zależności i matrix requirement→code→test→evidence | Niniejsza macierz; 1 131 referencji importów w statycznym indeksie źródeł | tools/repository_inventory.py ma generować import edges i test-import map | PARTIAL; graf architektoniczny i surowy indeks importów istnieją; pełny AST import graph, test-import mapping i runtime call graph NOT_RUN |
| Kontrakty / formaty / wersje | docs/SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md; 14 śledzonych plików JSON | test suites przypisane w rejestrze | PARTIAL; 14/14 JSON parsuje się składniowo; 87 wierszy danych / 86 unikalnych znormalizowanych ID, jedyny duplikat to referencja `omega.dint_calibration_dataset.v2` §1/§1A; JSON Schema validation i contract tests NOT_RUN |
| Clean checkout + tools/verify.py | tools/verify.py, tools/verify.sh | reports/verification.json (historyczne źródło, nieaktualizować bez wykonania) | BLOCKED / NOT_RUN: DNS github.com uniemożliwił clean clone |
| Aktualny verification report + fresh fingerprint | tools/verify.py, tools/package.py, tools/release_fingerprint.py | reports/verification.json, SHA256SUMS | BLOCKED / NOT_RUN; nie wolno przepisywać historycznego PASS do nowego snapshotu |
| Threat model / risk register | docs/THREAT_MODEL.md (M0 addendum), docs/SECURITY.md, docs/RELEASE_INTEGRITY.md | źródła ATLAS, OMEGA-X, storage, execution, model registry | PARTIAL_SOURCE; aktualizacja dla krytycznych granic wykonana, pełne code-to-threat review pozostaje otwarte |

## 3. TOR A–N — requirement → existing source → test inventory → acceptance gap

| TOR / wymaganie | Istniejące źródła | Test inventory w repo | Luka / warunek odbioru |
|---|---|---|---|
| A — OMEGA-X Core / Distributed Authority | atlas/dispatch.py, dispatch_worker.py, distributed_authority.py, authority_checkpoint.py, phaselease.py, phaseshift.py, phaseverify.py, capctl.py | test_dispatch.py, test_distributed_authority.py, test_authority_checkpoint.py, test_authority_tls.py, test_phaselease.py, test_phaseshift.py, test_phase_properties.py, test_capctl.py | SQLite/flock pozostaje single-host; wymagana real distributed authority, cross-host fencing, physical partition/failover qualification i uruchomiona regresja. |
| B — Universal Model Mesh (U1) | atlas/mesh.py, llama_job.py, runner.py, virtual_model.py, provider_registry.py, modality_contracts.py, multimodal.py | test_mesh.py, test_atlas_runner.py, test_virtual_model_e18.py, test_provider_registry.py, test_modality_contracts.py, test_multimodal.py, test_multimodal_integration.py | Istnieją capability mTLS mesh, loopback llama adapter, pinned hydration i provider registry. Brak dowodu co najmniej dwóch różnych rzeczywistych runtime round-trips przez wspólny contract. |
| C — Universal Compute Fabric (U2) | atlas/capacity_fabric.py, gpu_fabric.py, scheduler.py, workload_opt.py, locality_advisor.py, termux/resource_arbiter.py | test_capacity_fabric.py, test_gpu_fabric.py, test_scheduler.py, test_adaptive_scheduler.py, test_workload_opt.py, test_locality_e19.py, test_device_model_probe.py | Inventory i część plannerów/admission są źródłowe; hardware measurement, CPU/GPU/NPU cross-device reservations, fairness/preemption/thermal qualification i pomiary energii pozostają otwarte. |
| D — SMBv / OMEGA-X Storage (U3) | atlas/artifacts.py, merkle.py, global_namespace.py, storage_fabric.py, storage_cache.py, storage_recovery.py, storage_snapshot.py, replication.py, replication_mesh.py, replication_queue.py, replication_receipt.py, replication_worker.py, replica_gateway.py, erasure_archive.py | test_atlas_merkle.py, test_namespace_e16.py, test_storage_fabric.py, test_storage_cache.py, test_storage_recovery.py, test_storage_snapshot.py, test_replication.py, test_replication_mesh.py, test_replication_queue.py, test_replication_receipts.py, test_replication_worker.py, test_erasure_archive.py, test_smb_qualification.py | Częściowy CAS/replikacja/namespace i native SMB server są obecne; brak ukończonej SMBv virtual volume service, pełnego control/data plane, niezależnych failure domains, real multi-host E2E i RPO/RTO drills. |
| E — Super-Brain Weight Fabric (U4) | atlas/super_brain.py, modality_contracts.py, virtual_model.py, neuro_model.py; catalog/model_roles.json | test_super_brain.py, test_super_brain_cli.py, test_virtual_model_e18.py, test_neuro_model.py | Architektura/reference operators i generic hydration nie stanowią OWF, Weight Sharding Engine ani rzeczywistych wag Super-Brain. Katalogowe lineage_verified=false blokuje claim o zweryfikowanych artefaktach. |
| F — Super-Brain Distributed Runtime (U5) | atlas/neuro_executor.py, neuro_model.py, neuro_model registry, super_brain.py | test_neuro_model.py, test_gpu_fabric.py, test_super_brain.py, test_super_brain_cli.py | Local executor/CPU reference nie dowodzą Super-Brain inference. Brak potwierdzonego tensor/pipeline parallelism na co najmniej dwóch urządzeniach, distributed KV cache, Expert Routing i failure recovery runtime. |
| G — Universal Brain / DINT | atlas/neuro_model.py, neuro_executor.py, neuro_model.py, dint_calibration.py, dint_routing.py, hcp_connectome.py, hcp_spectral.py, hcp_artifacts.py | test_neuro_model.py, test_dint_calibration.py, test_dint_calibration_v2.py, test_dint_routing.py, test_hcp_connectome.py, test_hcp_spectral.py, test_hcp_artifacts.py | Istnieją lokalny executor, schema i research pipeline; dataset/target validation oraz hardware/scientific qualification pozostają osobne. Nie wykonywać klinicznych ani indywidualnych wniosków. |
| H — Universal Agent Infrastructure | ograniczone execution/dispatch primitives: atlas/dispatch.py, dispatch_worker.py, execution.py, runtime_gate.py | test_dispatch.py, test_supervised_execution.py, test_runtime_admission.py, test_gate_execution.py | Brak kompletnego agent registry, identity/scope broker, sandbox, tool lifecycle, delegation model i adversarial agent suite; zwykły worker nie jest agent runtime. |
| I — Omnitemporal Memory / Knowledge Fabric | brak dedykowanego adaptera/module path w drzewie tego snapshotu; queues, SQLite lease, CAS to inne semantyki | brak dedykowanego Omnitemporal adapter test file | NOT_IMPLEMENTED_SOURCE in Server snapshot; wymagany wersjonowany temporal/semantic memory adapter, provenance, conflict semantics, retention i recovery. |
| J — Mobile Agent Supreme | termux/omega_node.py, resource_arbiter.py, offload.py, mobile_backup.py, mobile_smb.py, mobile_ftps.py, mobile_qualify.py, device_model_probe.py | test_mobile.py, test_mobile_backup.py, test_mobile_ftps.py, test_mobile_qualify.py, test_mobile_readiness.py, test_mobile_shared_data.py, test_mobile_shared_supervisor.py, test_mobile_smb.py, test_offload.py, test_device_model_probe.py | Istnieją Termux node/storage/offload primitives; brak kompletnego Android Mobile Agent Supreme, USB/ADB device-control bridge i fizycznego S24 Ultra qualification. |
| K — Game Mind Server | brak dedykowanego Game Mind source path potwierdzonego w drzewie | brak dedykowanej ścieżki E2E Unity/Unreal/Godot | NOT_IMPLEMENTED_SOURCE in Server snapshot; wymagane prawdziwe engine adapters, project pipeline i build/test evidence. |
| L — wszystkie repozytoria ekosystemu | catalog/server_ultra_repositories.json | brak contract tests potwierdzających każdy repo-specific adapter | Registry zawiera metadata/HEAD snapshot (15 metadata verified, 2 unresolved w snapshot 2026-12-19); nie dowodzi API integration, runtime czy pinned acceptance. |
| M — APEX-TWIN v2 / autorskie R&D | atlas/phaseshift.py, phaseverify.py, phaselease.py, workload_opt.py, neuro_model.py, super_brain.py; docs/PHASESHIFT_RESEARCH.md | test_phaseshift.py, test_phase_properties.py, test_phaselease.py, test_workload_opt.py, test_neuro_model.py, test_super_brain.py | Poszczególne symulacje/algorytmy nie stanowią kompletnego APEX-TWIN v2 ani APEX-HRL. Wymagane formalne modele, niezależne baseline, fault fixtures, wyniki i kwalifikacja. |
| N — Zero-Cost / Open Infrastructure | atlas/provider_registry.py, egress_gate.py, quota_ledger.py, locality_advisor.py, export_policy.py, replication.py | test_provider_registry.py, test_provider_enrollment_gate.py, test_egress_gate.py, test_quota_ledger.py, test_locality_e19.py, test_export_policy.py | Open-source/local-first primitives istnieją; zero-cost service guarantee, real provider billing reconciliation i no-cost transfer remain NOT_QUALIFIED. |

## 3.1. Granularna macierz podobszarów TOR A–N

Ta tabela schodzi do podobszarów wymienionych w Roadmapzie. Wskazuje wyłącznie ścieżki faktycznie obecne w bieżącym drzewie. Obecność pliku testowego jest inventory testów, nie wynikiem wykonania; wszystkie testy poniżej pozostają NOT_RUN na aktualnym HEAD, chyba że osobny przypięty raport mówi inaczej.

| Podobszar | Źródła istniejące w Server | Moduły testowe istniejące w tree | Luka / status dowodowy |
|---|---|---|---|
| A1 — inwentaryzacja i śledzenie | tools/repository_inventory.py; reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md | tests/test_repository_inventory.py | Pełne ścieżki drzewa i 100/100 źródeł Python mają przypięte SHA; ręczny indeks jest liniowy/tekstowy. AST index i 23 testów NOT_RUN. |
| A2 — lifecycle wykonania | atlas/dispatch.py; atlas/dispatch_worker.py; atlas/execution.py; atlas/runtime_gate.py; atlas/scheduler.py; atlas/artifacts.py | tests/test_dispatch.py; tests/test_supervised_execution.py; tests/test_runtime_gate.py; tests/test_scheduler.py; tests/test_gate_execution.py | Istniejące prymitywy obejmują job, worker, lease i receipt; pełna jedna ścieżka wszystkich modułów oraz full regression na aktualnym HEAD NOT_RUN. |
| A3 — authority, fencing i recovery | atlas/distributed_authority.py; atlas/authority_checkpoint.py; atlas/ha_authority.py; atlas/ha_checkpoint.py; atlas/phaselease.py; atlas/failover.py; atlas/recovery.py | tests/test_distributed_authority.py; tests/test_authority_checkpoint.py; tests/test_authority_tls.py; tests/test_ha_authority.py; tests/test_ha_recovery.py; tests/test_failover.py | Authority fixture opisano jako in-memory etcd-contract simulation; brak dowodu realnego multi-host consensus/cross-host fencing. |
| A4 — audyt i receipts | atlas/audit.py; atlas/replication_receipt.py; atlas/replication_queue.py; atlas/replication_worker.py; atlas/phaseverify.py | tests/test_atlas_audit.py; tests/test_replication_receipts.py; tests/test_replicactl_receipts.py; tests/test_replication_queue.py; tests/test_replication_worker.py; tests/test_phaselease.py | Kod receipts/audit jest obecny; pełny chain-of-custody przez wszystkie procesy i bieżące uruchomienie testów pozostają niepotwierdzone. |
| B1 — Model Manifest i adapter contract | atlas/virtual_model.py; atlas/provider_registry.py; atlas/modality_contracts.py | tests/test_virtual_model_e18.py; tests/test_provider_registry.py; tests/test_modality_contracts.py | Istnieją pinned references, provider metadata i modality descriptors; brak jednego zaakceptowanego wspólnego multi-runtime kontraktu. |
| B2 — runtime adapters | atlas/llama_job.py; atlas/runner.py; atlas/mesh.py; atlas/virtual_model.py; atlas/provider_registry.py | tests/test_mesh.py; tests/test_atlas_runner.py; tests/test_virtual_model_e18.py; tests/test_provider_registry.py; tests/test_phasechat.py | Llama lokalny adapter i capability gateway są w źródłach; brak potwierdzenia dwóch różnych runtime round-trips przez wspólny contract. |
| B3 — adapter reliability | atlas/mesh.py; atlas/llama_job.py; atlas/runtime_gate.py; atlas/phaselease.py; atlas/runner.py | tests/test_mesh.py; tests/test_runtime_gate.py; tests/test_retry_policy.py; tests/test_phaselease.py; tests/test_atlas_runner.py | Istnieją testy częściowych granic TLS/replay/timeout; brak wspólnego contract/fault suite uruchomionego dla wszystkich adapterów. |
| C1 — Resource Inventory | atlas/capacity_fabric.py; atlas/gpu_fabric.py; termux/device_model_probe.py; termux/resource_arbiter.py | tests/test_capacity_fabric.py; tests/test_gpu_fabric.py; tests/test_device_model_probe.py | Inventory i planner są źródłowe; kwalifikacja wszystkich CPU/GPU/NPU, signed telemetry i real device measurements pozostają otwarte. |
| C2 — scheduler i rezerwacje | atlas/scheduler.py; atlas/dispatch.py; atlas/capacity_fabric.py; atlas/workload_opt.py; termux/resource_arbiter.py | tests/test_scheduler.py; tests/test_adaptive_scheduler.py; tests/test_dispatch.py; tests/test_capacity_fabric.py; tests/test_workload_opt.py | Istnieją planowanie/admission i lokalne rezerwacje; fairness, preemption, topologia multi-host i real reservations wymagają pełnej integracji. |
| C3 — benchmarki i metryki | atlas/workload_opt.py; tools/phasebench.py; tools/bench_erasure.py; reports/phaseshift_benchmark.json | tests/test_workload_opt.py; tests/test_phasebench.py; tests/test_erasure_bench.py | Część benchmarków jest syntetyczna/komponentowa; brak spójnego hardware-profiled baseline z p50/p95/p99, energią, kosztem i end-to-end. |
| C4 — neuromorphic compute | atlas/neuro_model.py; atlas/neuro_executor.py; atlas/dint_calibration.py | tests/test_neuro_model.py; tests/test_dint_calibration.py; tests/test_dint_calibration_v2.py | Software reference i modelowanie są częściowe; brak kwalifikowanego neuromorphic/CiM node, telemetry i fizycznego sprzętu. |
| D1 — namespace i volumes | atlas/global_namespace.py; atlas/storage_fabric.py; atlas/storage_cache.py | tests/test_namespace_e16.py; tests/test_storage_fabric.py; tests/test_storage_cache.py | Namespace/pinned routing są źródłowe; pełna SMBv virtual volume service i wielowęzłowy control/data plane nie istnieją jako ukończona usługa. |
| D2 — CAS, Merkle i replikacja | atlas/merkle.py; atlas/replication.py; atlas/replication_mesh.py; atlas/replication_queue.py; atlas/replication_worker.py; atlas/replication_receipt.py; atlas/erasure_archive.py; atlas/reed_solomon.py | tests/test_atlas_merkle.py; tests/test_replication.py; tests/test_replication_mesh.py; tests/test_replication_queue.py; tests/test_replication_worker.py; tests/test_replication_receipts.py; tests/test_erasure_archive.py | Komponenty CAS/replication/erasure istnieją; niezależne fizyczne failure domains, cross-host E2E i RPO/RTO pozostają otwarte. |
| D3 — protokoły i dostęp | vps/smb/limits.py; termux/mobile_smb.py; termux/mobile_ftps.py; atlas/remote.py; atlas/replica_gateway.py | tests/test_smb.py; tests/test_smb_start.py; tests/test_smb_qualification.py; tests/test_mobile_smb.py; tests/test_mobile_ftps.py; tests/test_replica_gateway.py | Są odrębne ścieżki SMB/SFTP/FTPS/WebDAV; live interoperability w niezależnych hostach i pełny test wszystkich transportów NOT_RUN. |
| D4 — consistency i failure recovery | atlas/storage_recovery.py; atlas/storage_snapshot.py; atlas/failover.py; atlas/recovery.py; atlas/ransomware_recovery.py; atlas/quorum_simulation.py | tests/test_storage_recovery.py; tests/test_storage_snapshot.py; tests/test_failover.py; tests/test_recovery.py; tests/test_ransomware_recovery.py; tests/test_quorum_simulation.py | Istnieją lokalne i symulacyjne procedury; cross-host quorum/fencing, niezależne immutable backups i fizyczne restore drills nie są zakwalifikowane. |
| D5 — NVM i checkpoint fabric | atlas/ha_checkpoint.py; atlas/authority_checkpoint.py; atlas/storage_snapshot.py; atlas/neuro_model.py | tests/test_ha_recovery.py; tests/test_authority_checkpoint.py; tests/test_storage_snapshot.py; tests/test_neuro_model.py | Checkpoint software istnieje; brak HZO/HZAO/OxRAM/FTJ memory backend, write-budget scheduler, endurance data i hardware brownout qualification. |
| E1 — wagi i provenance | atlas/super_brain.py; atlas/virtual_model.py; atlas/neuro_model.py; catalog/model_roles.json | tests/test_super_brain.py; tests/test_virtual_model_e18.py; tests/test_neuro_model.py | Architektura i pinned model hydration są źródłowe; lineage_verified=false w model catalog blokuje claim o realnych zweryfikowanych wagach Super-Brain. |
| E2 — OWF container | — | — | Roadmapa definiuje wymaganie; format OWF nie jest zaimplementowany ani kwalifikowany. |
| E3 — Weight Sharding Engine | atlas/server_ultra.py | tests/test_server_ultra.py | `weight_shards` jest plannerem/estymacją; brak deterministycznego fizycznego shardingu, signed tensor manifests i reassembly engine. |
| E4 — Dynamic Weight Loader i tiered cache | atlas/virtual_model.py; atlas/storage_cache.py; atlas/llama_job.py | tests/test_virtual_model_e18.py; tests/test_storage_cache.py; tests/test_fabric_cache_integration.py; tests/test_atlas_runner.py | Pinned hydration/cache nie jest dynamicznym OWF loaderem; brak lazy tensor load, VRAM/RAM/NVMe/SMBv tiering i weight eviction policy. |
| E5 — kompresja wag i optymalizacja | atlas/erasure_archive.py; atlas/reed_solomon.py; atlas/secure_fabric.py | tests/test_erasure_code.py; tests/test_erasure_archive.py; tests/test_erasure_bench.py; tests/test_secure_fabric.py | Erasure coding/encrypted archives są komponentami storage, nie autorskim weight-compression engine; brak quality/ratio benchmark dla wag. |
| E6 — wear-aware placement i plastyczność NVM | — | — | WriteBudgetScheduler/WearAwareMapper pozostają wymaganiami R&D; brak PDK/krzemu i pomiarów, status RESEARCH_ONLY/BLOCKED. |
| F1 — Tensor Engine i reference operators | atlas/super_brain.py; atlas/neuro_model.py; atlas/neuro_executor.py | tests/test_super_brain.py; tests/test_neuro_model.py; tests/test_gpu_fabric.py | Istnieją CPU/reference operators i neuro executor; nie jest to pełny Universal Tensor Engine ani runtime wag. |
| F2 — distributed tensor/pipeline runtime | — | — | Nie wykazano rzeczywistej rozproszonej inferencji na co najmniej dwóch urządzeniach. |
| F3 — KV cache i expert routing | atlas/super_brain.py | tests/test_super_brain.py | `route_topk` to referencyjne routowanie; brak Distributed KV Cache, cache consistency, expert execution i network load balancing. |
| F4 — fault recovery i quality evaluation | atlas/failover.py; atlas/recovery.py; atlas/ha_checkpoint.py; atlas/workload_opt.py | tests/test_failover.py; tests/test_recovery.py; tests/test_ha_recovery.py; tests/test_workload_opt.py | Istnieją ogólne mechanizmy recovery/benchmark; brak fault-qualified Super-Brain runtime i niezależnej eval jakości inference. |
| F5 — PyNN-X / NIR-HW neuromorphic compiler | atlas/neuro_model.py; atlas/neuro_executor.py | tests/test_neuro_model.py | Nie potwierdzono PyNN-X frontend ani NIR-HW compiler/backends; testy software model nie kwalifikują backendu PyNN/NIR lub CiM. |
| G1 — scientific sources i provenance | atlas/hcp_artifacts.py; atlas/hcp_connectome.py; atlas/hcp_spectral.py; atlas/modality_contracts.py | tests/test_hcp_artifacts.py; tests/test_hcp_connectome.py; tests/test_hcp_spectral.py; tests/test_modality_contracts.py | Pipeline i schema istnieją; wymagane źródłowe HCP artefacts pozostają NOT_STAGED, a wyniki nie są automatycznie zreprodukowane. |
| G2 — DINT calibration/routing | atlas/dint_calibration.py; atlas/dint_routing.py; catalog/dint_calibration_v2.schema.json | tests/test_dint_calibration.py; tests/test_dint_calibration_v2.py; tests/test_dint_routing.py | Implementacje walidacji/fit i routing są źródłowe; brak autorytatywnego datasetu, niezależnego held-out evidence i uruchomionej regresji aktualnego HEAD. |
| G3 — brain modalities/Universal Brain | atlas/modality_contracts.py; atlas/multimodal.py; atlas/neuro_model.py | tests/test_modality_contracts.py; tests/test_multimodal.py; tests/test_multimodal_integration.py; tests/test_neuro_model.py | Kontrakty modality i lokalny execution primitives są obecne; brak pełnego pipeline treningu i realnych wag, pełne dane wymagają provenance. |
| H1 — agent registry/runtime/tool broker | atlas/dispatch.py; atlas/dispatch_worker.py; atlas/execution.py; atlas/runtime_gate.py | tests/test_dispatch.py; tests/test_supervised_execution.py; tests/test_runtime_admission.py; tests/test_gate_execution.py | To prymitywy job/worker; brak Agent Registry, Permission Broker, delegacji agentów i sandboxu klasy agent runtime. |
| I1 — Omnitemporal Memory / Knowledge Fabric | — | — | Queues, CAS, cache i SQLite lease nie realizują bitemporal semantics, memory conflict resolution, retention i sync; NOT_IMPLEMENTED_SOURCE. |
| J1 — Android edge node | termux/omega_node.py; termux/device_model_probe.py; termux/resource_arbiter.py | tests/test_mobile.py; tests/test_device_model_probe.py; tests/test_mobile_readiness.py | Istnieją Termux/node/resource primitives; nie dowodzą kompletnego Mobile Agent Supreme. |
| J2 — mobile security/offline/offload | termux/offload.py; termux/node_guard.py; termux/mobile_backup.py; termux/mobile_smb.py; atlas/edge_enrollment.py | tests/test_offload.py; tests/test_node_guard.py; tests/test_mobile_backup.py; tests/test_edge_e17.py; tests/test_mobile_shared_supervisor.py | Offline/supervisor/enrollment primitives istnieją; brak pełnego policy broker i real multi-device agent E2E. |
| J3 — physical Android qualification | termux/mobile_qualify.py; termux/device_smoke.sh | tests/test_mobile_qualify.py; tests/test_mobile_full_profile_simulation.py | Testy fixture/symulacyjne nie są testem S24 Ultra; hardware E2E NOT_RUN. |
| K1 — game engine adapters | — | — | NOT_IMPLEMENTED_SOURCE w tym repo; wymaga rzeczywistych adapterów i pinned toolchain. |
| K2 — game build/test pipeline | — | — | NOT_IMPLEMENTED_SOURCE w tym repo; pipeline jest zależny od silników/licencji/toolchainów. |
| L1 — canonical repository registry | catalog/server_ultra_repositories.json | — | Metadata/HEAD registry nie oznacza integracji API, test run, read/write permission ani pinned acceptance. |
| L2 — repo-specific adapters and contracts | — | — | Wymagany owner/URL/branch/HEAD/license/API version/permissions/health/tests/rollback; metadata only is not integration. |
| M1 — APEX-TWIN/PHASESHIFT experiments | atlas/phaseshift.py; atlas/phaselease.py; atlas/phaseverify.py; atlas/workload_opt.py; atlas/quorum_simulation.py | tests/test_phaseshift.py; tests/test_phaselease.py; tests/test_phase_properties.py; tests/test_workload_opt.py; tests/test_quorum_simulation.py | Istnieją eksperymenty i symulacje poszczególnych mechanizmów; brak kompletnego APEX-TWIN v2 i niezależnej kwalifikacji systemowej. |
| M2 — RAMXEED-X / physical neuromorphic R&D | atlas/neuro_model.py; atlas/neuro_executor.py | tests/test_neuro_model.py | PyNN/NIR/Calix-X/wear budget/PQC/AlScN/SiC jako pełny system fizyczny pozostają RESEARCH_ONLY/BLOCKED bez PDK, prototypu i pomiarów. |
| N1 — zero-cost and provider governance | atlas/provider_registry.py; atlas/quota_ledger.py; atlas/egress_gate.py; atlas/export_policy.py; atlas/locality_advisor.py | tests/test_provider_registry.py; tests/test_quota_ledger.py; tests/test_egress_gate.py; tests/test_export_policy.py; tests/test_locality_e19.py | Istnieją admission/quota/egress primitives; brak gwarancji free provider, billing reconciliation oraz no-cost network/egress qualification. |

## 3.2. Bramy przekrojowe 4.1–4.7

Poniższe punkty z Roadmapy dotyczą wszystkich TOR-ów. Kod/test wskazuje obecność komponentu lub test module, a nie pełne spełnienie bramki.

| Wymaganie przekrojowe | Źródła istniejące w Server | Moduły testowe istniejące w tree | Luka / status dowodowy |
|---|---|---|---|
| 4.1 — Clean Architecture i kontrakty | atlas/modality_contracts.py; atlas/virtual_model.py; atlas/storage_fabric.py; atlas/dispatch.py; tools/repository_inventory.py | tests/test_modality_contracts.py; tests/test_virtual_model_e18.py; tests/test_storage_fabric.py; tests/test_static.py | Kontrakty i adapter primitives są obecne; automatyczna kontrola granic warstw, pełny import graph i backward-compatibility suite nie zostały uruchomione. |
| 4.2 — offline-first i niezawodność | atlas/replication_queue.py; atlas/replication_worker.py; atlas/phaselease.py; atlas/recovery.py; termux/mobile_backup.py | tests/test_replication_queue.py; tests/test_replication_worker.py; tests/test_phaselease.py; tests/test_recovery.py; tests/test_retry_policy.py; tests/test_mobile_backup.py | Lokalne kolejki/retry/recovery istnieją; SQLite lease pozostaje single-host, a multi-host fencing i conflict semantics nie są produkcyjnie zakwalifikowane. |
| 4.3 — Blue Team / security | atlas/secure_fabric.py; atlas/distributed_authority.py; atlas/mesh.py; atlas/export_policy.py; atlas/egress_gate.py; atlas/edge_enrollment.py | tests/test_security_invariants.py; tests/test_authority_tls.py; tests/test_mesh.py; tests/test_export_policy.py; tests/test_egress_gate.py; tests/test_edge_e17.py | Istnieją kontrole TLS/pinning, auth, egress i input validation; pełny code-to-threat review, aktualne testy, real secret rotation i multi-tenant isolation pozostają otwarte. |
| 4.4 — testy i dowody | tools/verify.py; tools/repository_inventory.py; tools/release_fingerprint.py; reports/verification.json | tests/test_verify_release_gate.py; tests/test_repository_inventory.py; tests/test_release_fingerprint.py | 23 testów skanera i pełny verifier NOT_RUN; raporty historyczne są przypięte do starszych commitów, nie są dowodem bieżącego HEAD. |
| 4.5 — observability i SLO | atlas/audit.py; tools/phasebench.py; reports/phaseshift_benchmark.json; docs/PERFORMANCE.md | tests/test_atlas_audit.py; tests/test_phasebench.py | Audit/benchmark primitives istnieją; brak wspólnej telemetry/tracing warstwy z end-to-end p50/p95/p99, queue lag, memory/energy/cost dla wszystkich TOR. |
| 4.6 — CI/CD i release | tools/package.py; tools/release_fingerprint.py; tools/atomic_publish.py; tools/verify.py | tests/test_package_release_pin.py; tests/test_release_fingerprint.py; tests/test_verify_release_gate.py | Lokalny release gate i package pin istnieją; brak .github/workflows w drzewie, a lokalny runner nie mógł wykonać clean checkout/verify; nie generować świeżego SHA256SUMS bez bramki. |
| 4.7 — wydajność i optymalizacja | atlas/workload_opt.py; atlas/gpu_fabric.py; tools/phasebench.py; tools/bench_erasure.py; docs/PERFORMANCE.md | tests/test_workload_opt.py; tests/test_gpu_fabric.py; tests/test_phasebench.py; tests/test_erasure_bench.py | Istnieją benchmarki komponentowe i symulacyjne; nie ma wspólnego aktualnego baseline per hardware/model profile ani kwalifikacji p50/p95/p99 na docelowych urządzeniach. |

## 4. Warunki interpretacji macierzy

- Nazwa testu w repo nie dowodzi, że test uruchomiono na bieżącym HEAD.
- Mapowanie przez ścieżki i importy nie jest pokryciem gałęzi, funkcji ani zachowania.
- Historyczny wynik PASS musi być przypięty do dokładnego SHA źródeł i środowiska; nie przenosi się go na późniejsze commity.
- Symulator, mock, fixture lub controlled subprocess nie zastępuje testu na rzeczywistym runtime/providerze/sprzęcie.
- Brak osobnego modułu jest obserwacją bieżącego drzewa Server, nie twierdzeniem, że implementacja nie istnieje w odrębnym repozytorium.
- Repozytoria zewnętrzne pozostają poza zakresem wykonania tego repo, dopóki nie ma zatwierdzonego i przetestowanego adaptera.

## 5. Status

M0 **OPEN — niezaliczone**. Macierz zawiera 42 granularne podobszary TOR A–N i 7 bram przekrojowych 4.1–4.7; wszystkie wskazane ścieżki źródłowe i testowe sprawdzono względem Git tree. Ręczny indeks obejmuje 100/100 pozatestowych modułów Python i zgodne SHA, ale jest ekstrakcją tekstową, nie pełnym AST ani testem zachowania. Rejestr kontraktów ma 87 wierszy danych i 86 unikalnych znormalizowanych ID; jedyne powtórzenie v2 zostało wyjaśnione. Wszystkie 14 śledzonych plików JSON przeszło parsowanie składniowe, ale nie uruchomiono walidatora JSON Schema. Pełny AST inventory, 23 testów skanera, schema-ID index dla całego checkoutu, clean checkout, `tools/verify.py`, pełna regresja, fresh fingerprint i kompletna weryfikacja zagrożeń pozostają NOT_RUN/BLOCKED. Nie rozpocząć M1/U1 przed przejściem wszystkich krytycznych bramek M0 dowodem.


## 6. M0 — aktualne zmiany źródłowe (2026-12-23)

Skaner inwentaryzacji został rozszerzony przed pełnym uruchomieniem:

- Statyczne deklaracje Click/Typer-compatible `command`, `group`, `callback`, `option` i `argument` są rejestrowane jako deklaracje CLI; wykrywane są tylko literalne nazwy i opcje.
- Ekstrakcja tras API obejmuje `api_route`, `websocket`, `websocket_route`, `options`, `head` i `trace`; dla literalnego `methods=[...]` zachowywana jest lista metod.
- Analiza ścieżek odrzuca ścieżki kwalifikowane dyskiem Windows, separatory backslash i kolizje po normalizacji POSIX.
- `tools/repository_inventory.py` publikuje pliki wyjściowe atomowo przez directory descriptors i `O_NOFOLLOW`; odrzuca symlink-parent, nie nadpisuje istniejących plików i odrzuca traversal w ścieżce wyjściowej. Zarówno odczyt źródeł, jak i zapis raportu fail-closed, jeśli platforma nie udostępnia `O_NOFOLLOW` lub `O_DIRECTORY`.
- Względne importy z `__init__.py` są rozwiązywane względem pakietu, a nie katalogu nadrzędnego modułu; pominięto self-edge pakietu. Dodano regresję dla importu `from . import core` i importu parent-package `from .. import core`. Dodano również regresję, że `analyze_files` odrzuca wartości plików spoza `str`/`bytes` zamiast je pomijać.
- Liczba metod testowych w `tests/test_repository_inventory.py` wynosi 19.

Jest to dowód istnienia kodu i definicji testów, nie wynik ich uruchomienia. Żaden z 23 testów aktualnego skanera nie został wykonany na najnowszym źródle w tej sesji. Pełny wynik skanera, `tools/verify.py`, pełna regresja i świeży fingerprint pozostają BLOCKED/NOT_RUN z powodu braku clean checkout i niedostępnego wykonawcy.

Statyczny AST nie dowodzi tras generowanych dynamicznie, rejestracji pluginów w runtime, refleksji, importów dynamicznych ani semantycznego pokrycia testami. Graf importów i mapowanie testów są wskazówką do śledzenia, nie dowodem pokrycia.

## 7. M0 — rozstrzygnięcie powtórzenia ID kontraktu

Rejestr kontraktów wykazuje dwa wiersze z `omega.dint_calibration_dataset.v2`. Odczytano i porównano trzy źródła:

- `atlas/dint_calibration.py`: jedna stała `DINT_CALIBRATION_V2_SCHEMA` z wartością tego ID oraz wspólny parser/walidator v2;
- `catalog/dint_calibration_v2.schema.json`: jedno pole `schema.const` z tą samą wartością;
- `tests/test_dint_calibration_v2.py`: jeden zestaw testów odnoszący się do tej samej definicji.

Oba wiersze wskazują zatem ten sam kontrakt, nie dwa schematy ani konflikt definicji. Wpis §1 rejestru jest kanoniczny; wiersz §1A został zachowany, ale jawnie oznaczony jako powtórzone odwołanie. Legacy `omega.dint_calibration_dataset.v1` pozostaje odrębnym kontraktem i nie jest scalany z v2.

Rozstrzygnięcie jest statyczne. Testy kontraktów, uruchomienie walidatora JSON Schema i generacja pełnego schema-ID index pozostają NOT_RUN.

## 8. Bieżący snapshot inwentaryzacji i spójność SHA (2026-12-23)

- main HEAD przy sprawdzeniu: 3bedc076afbbecf28bf095207540ccfbfeb58603; Git tree API zwróciło truncated=false.
- Drzewo zawiera 388 wpisów: 372 pliki i 16 katalogów; 228 plików Python, z czego 128 w tests/ i 100 poza tests/.
- reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md zawiera 100/100 pozatestowych modułów Python. Każdy zapisany blob SHA został porównany z drzewem main i dopasował się; brak brakujących, nadmiarowych lub zmienionych ścieżek w zakresie indeksu.
- Po korekcie stosu zakresów ekstrakcja tekstowa indeksu: 879 publicznych nazw deklaracji z kwalifikacją leksykalną, 1 131 bezpośrednich referencji importów, 61 plików ze wskaźnikami CLI, 0 wykrytych dekoratorów tras HTTP. Są to liczby deklaracji rozpoznanych metodą tekstową, nie metryki pokrycia, wywołań ani runtime readiness.
- Pełny AST inventory, 23 testów tests/test_repository_inventory.py, wygenerowany schema_id_index, pełna macierz wymagań/testów, tools/verify.py i świeży fingerprint nadal NOT_RUN/BLOCKED.
