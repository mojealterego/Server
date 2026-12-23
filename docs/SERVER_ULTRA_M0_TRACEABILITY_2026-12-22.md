# Server Ultra — macierz śledzenia wymagań do kodu, testów i dowodów (M0)

**Data:** 2026-12-22  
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
| Inwentaryzacja plików i modułów | Git tree API; tools/repository_inventory.py | tests/test_repository_inventory.py; reports/SERVER_ULTRA_M0_INVENTORY_2026-12-22.md | PARTIAL_SOURCE; skaner/testy nieuruchomione; wygenerowany indeks AST NOT_RUN |
| Inwentaryzacja publicznych symboli, CLI, API i schema IDs | tools/repository_inventory.py (AST, argparse, Click/Typer-compatible command/option decorators, HTTP api_route/websocket routes, literal methods, normalized path validation, schema-ID index + plik/linia) | 19 test cases w tests/test_repository_inventory.py | IMPLEMENTED_SOURCE / NOT_RUN; rozszerzono statyczne rozpoznawanie CLI/API i walidację ścieżek; ręcznie sprawdzono 63 atlas + 23 tools + 10 Termux źródeł, lecz brak wygenerowanego pełnego raportu symboli i schema-ID index |
| Graf zależności i matrix requirement→code→test→evidence | Niniejsza macierz; statyczne import references | tools/repository_inventory.py ma generować import edges i test-import map | PARTIAL; graf architektoniczny istnieje, graf pełnych wywołań/importów NOT_RUN |
| Kontrakty / formaty / wersje | docs/SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md; schema IDs w atlas i catalog | test suites przypisane w rejestrze | PARTIAL; źródła i namespace odczytane; pełna walidacja JSON Schema NOT_RUN |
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

## 4. Warunki interpretacji macierzy

- Nazwa testu w repo nie dowodzi, że test uruchomiono na bieżącym HEAD.
- Mapowanie przez ścieżki i importy nie jest pokryciem gałęzi, funkcji ani zachowania.
- Historyczny wynik PASS musi być przypięty do dokładnego SHA źródeł i środowiska; nie przenosi się go na późniejsze commity.
- Symulator, mock, fixture lub controlled subprocess nie zastępuje testu na rzeczywistym runtime/providerze/sprzęcie.
- Brak osobnego modułu jest obserwacją bieżącego drzewa Server, nie twierdzeniem, że implementacja nie istnieje w odrębnym repozytorium.
- Repozytoria zewnętrzne pozostają poza zakresem wykonania tego repo, dopóki nie ma zatwierdzonego i przetestowanego adaptera.

## 5. Status

M0 **OPEN**. Macierz jest statycznym szkieletem traceability zidentyfikowanych modułów i testów. Pełny AST inventory, wykonanie testów, clean checkout, verifier, aktualny fingerprint i kompletna weryfikacja zagrożeń pozostają otwarte. M1/U1 nie rozpoczyna się przed zamknięciem krytycznych bramek M0.


## 4. M0 — latest source changes (2026-12-23)

The source inventory scanner has been hardened to improve the completeness of static CLI/API discovery before the full run:

- Click/Typer-compatible `command`, `group`, `callback`, `option` and `argument` decorators are now captured as declarations (literal command names/options only).
- API route extraction includes `api_route`, `websocket`, `websocket_route`, `options`, `head` and `trace`; literal `methods=[...]` is retained for route decorators.
- In-memory path analysis rejects drive-qualified/backslash paths and duplicate normalized paths.
- Regression definitions increased from 16 to 19 test methods.

This is source/test-definition evidence only. None of the 19 committed tests has been executed on the latest source in this session. The scanner output has not been generated on a clean current checkout; `tools/verify.py`, full regression and fresh fingerprint remain BLOCKED/NOT_RUN due the unavailable clean checkout and absent execution node.

Static limitations remain: dynamically generated command registrations/routes, runtime plugin discovery, reflection, dynamic imports and semantic test coverage cannot be proven by AST. An import edge is not a test coverage proof. These gaps must be represented in the generated inventory and risk register rather than inferred as complete.
