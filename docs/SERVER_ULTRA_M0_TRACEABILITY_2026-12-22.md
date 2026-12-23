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
| Inwentaryzacja publicznych symboli, CLI, API i schema IDs | tools/repository_inventory.py; reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md (100 pozatestowych modułów, 100/100 blob SHA zgodnych z HEAD) | 19 test cases w tests/test_repository_inventory.py | PARTIAL_SOURCE / NOT_RUN; indeks tekstowy wyliczył 804 symbole, 1 131 import references i 61 plików z CLI signals; pełny AST index (w tym metody, dynamic imports, API/CLI declaration resolution i schema-ID line index) i 19 testów nadal NOT_RUN |
| Graf zależności i matrix requirement→code→test→evidence | Niniejsza macierz; 1 131 referencji importów w statycznym indeksie źródeł | tools/repository_inventory.py ma generować import edges i test-import map | PARTIAL; graf architektoniczny i surowy indeks importów istnieją; pełny AST import graph, test-import mapping i runtime call graph NOT_RUN |
| Kontrakty / formaty / wersje | docs/SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md; schema IDs w atlas i catalog | test suites przypisane w rejestrze | PARTIAL; statycznie potwierdzono powtórzenie `omega.dint_calibration_dataset.v2` jako tego samego kontraktu w §1/§1A (bez konfliktu; §1 kanoniczny); pełna walidacja JSON Schema NOT_RUN |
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


## 4. M0 — aktualne zmiany źródłowe (2026-12-23)

Skaner inwentaryzacji został rozszerzony przed pełnym uruchomieniem:

- Statyczne deklaracje Click/Typer-compatible `command`, `group`, `callback`, `option` i `argument` są rejestrowane jako deklaracje CLI; wykrywane są tylko literalne nazwy i opcje.
- Ekstrakcja tras API obejmuje `api_route`, `websocket`, `websocket_route`, `options`, `head` i `trace`; dla literalnego `methods=[...]` zachowywana jest lista metod.
- Analiza ścieżek odrzuca ścieżki kwalifikowane dyskiem Windows, separatory backslash i kolizje po normalizacji POSIX.
- Liczba metod testowych w `tests/test_repository_inventory.py` wynosi 19.

Jest to dowód istnienia kodu i definicji testów, nie wynik ich uruchomienia. Żaden z 19 testów aktualnego skanera nie został wykonany na najnowszym źródle w tej sesji. Pełny wynik skanera, `tools/verify.py`, pełna regresja i świeży fingerprint pozostają BLOCKED/NOT_RUN z powodu braku clean checkout i niedostępnego wykonawcy.

Statyczny AST nie dowodzi tras generowanych dynamicznie, rejestracji pluginów w runtime, refleksji, importów dynamicznych ani semantycznego pokrycia testami. Graf importów i mapowanie testów są wskazówką do śledzenia, nie dowodem pokrycia.

## 5. M0 — rozstrzygnięcie powtórzenia ID kontraktu

Rejestr kontraktów wykazuje dwa wiersze z `omega.dint_calibration_dataset.v2`. Odczytano i porównano trzy źródła:

- `atlas/dint_calibration.py`: jedna stała `DINT_CALIBRATION_V2_SCHEMA` z wartością tego ID oraz wspólny parser/walidator v2;
- `catalog/dint_calibration_v2.schema.json`: jedno pole `schema.const` z tą samą wartością;
- `tests/test_dint_calibration_v2.py`: jeden zestaw testów odnoszący się do tej samej definicji.

Oba wiersze wskazują zatem ten sam kontrakt, nie dwa schematy ani konflikt definicji. Wpis §1 rejestru jest kanoniczny; wiersz §1A został zachowany, ale jawnie oznaczony jako powtórzone odwołanie. Legacy `omega.dint_calibration_dataset.v1` pozostaje odrębnym kontraktem i nie jest scalany z v2.

Rozstrzygnięcie jest statyczne. Testy kontraktów, uruchomienie walidatora JSON Schema i generacja pełnego schema-ID index pozostają NOT_RUN.

## 6. Bieżący snapshot inwentaryzacji i spójność SHA (2026-12-23)

- main HEAD przy sprawdzeniu: 3bedc076afbbecf28bf095207540ccfbfeb58603; Git tree API zwróciło truncated=false.
- Drzewo zawiera 388 wpisów: 372 pliki i 16 katalogów; 228 plików Python, z czego 128 w tests/ i 100 poza tests/.
- reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md zawiera 100/100 pozatestowych modułów Python. Każdy zapisany blob SHA został porównany z drzewem main i dopasował się; brak brakujących, nadmiarowych lub zmienionych ścieżek w zakresie indeksu.
- Ekstrakcja tekstowa indeksu: 804 nazwy publicznych klas/funkcji/metod, 1 131 bezpośrednich referencji importów, 61 plików ze wskaźnikami CLI, 0 wykrytych dekoratorów tras HTTP. Są to liczby deklaracji rozpoznanych metodą tekstową, nie metryki pokrycia, wywołań ani runtime readiness.
- Pełny AST inventory, 19 testów tests/test_repository_inventory.py, wygenerowany schema_id_index, pełna macierz wymagań/testów, tools/verify.py i świeży fingerprint nadal NOT_RUN/BLOCKED.
