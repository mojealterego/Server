# Server Ultra — rejestr kontraktów, formatów i wersji (M0)

**Data przeglądu:** 2026-12-23  
**Repozytorium:** mojealterego/Server  
**Branch:** main  
**Zakres:** kontrakty i formaty wykryte w aktualnych źródłach Server; statyczny audyt źródeł, bez uruchomienia testów.

> Każda pozycja jest osobną przestrzenią nazw. Numer v1 w jednym kontrakcie nie jest sprzeczny z v2 innego kontraktu. Nie wolno zmieniać ani usuwać istniejących pól bez wersjonowanej migracji, testów kompatybilności i jawnej decyzji ADR.

## 1. Rejestr schematów i formatów

| ID / format | Właściciel implementacji | Źródło definicji / walidacji | Wersja | Testy / dowody | Ocena M0 |
|---|---|---|---|---|---|
| omega.atlas.merkle.v1 | ATLAS CAS / Merkle | atlas/merkle.py | v1 | tests/test_atlas_merkle.py, storage/replication tests | Wersjonowany manifest treści; SHA-256 i Merkle root. Integralność nie jest autentycznością autora. |
| omega.atlas.replication-receipt.v1 | replikacja | atlas/replication_receipt.py | v1 | tests/test_replication_receipts.py, tests/test_replicactl_receipts.py | Podpisywane receipts wiążą artefakt, manifest i replikę; status testów w tym snapshotcie nie został uruchomiony. |
| omega.atlas.replication-remote-policy.v1 | replikacja / export gate | docs/REPLICATION.md; parser w ścieżce CLI replikacji | v1 | replication/export policy tests | Mapa exact remote root → trust class jest deklaracją operatora, nie atestacją dostawcy. |
| omega.storage.fabric.v1 | Storage Fabric | atlas/storage_fabric.py | v1 | tests/test_storage_fabric.py | Pinned catalog modeli i recovery-set. Nie jest automatycznym montowaniem, transparentnym failover ani dowodem protokołu SMB. |
| omega.virtual-model.v1 | Virtual Model hydration | atlas/virtual_model.py | v1 | tests/test_virtual_model_e18.py | Referencja modelu wiąże URL, revision, digest, size i license; hydration jest ograniczona pinami. |
| omega.super_brain.modality_contracts.v1 | modality metadata | atlas/modality_contracts.py | v1 | tests/test_modality_contracts.py | Dziewięć grup logicznych / jedenaście strumieni; kontrola deskryptorów, nie walidacja surowych danych. |
| omega.super_brain.modality_stream.v1 | modality stream descriptor | atlas/modality_contracts.py | v1 | tests/test_modality_contracts.py | Wersjonowany opis osi, czasu, geometrii, provenance i payloadu. Nie oznacza gotowego multimodalnego treningu. |
| omega.super_brain.modality_validation.v1 | modality validation report | atlas/modality_contracts.py | v1 | modality contract tests | Wynik może mieć status METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED; nie wolno podnosić go do kwalifikacji danych. |
| omega.super_brain.architecture.v1 | Super-Brain architecture contract | atlas/super_brain.py | v1 | tests/test_super_brain.py | Specyfikacja i referencyjne operatory CPU; plik jawnie opisuje research-only. |
| omega.super_brain.simulation.v1 | Super-Brain reference simulation | atlas/super_brain.py | v1 | tests/test_super_brain.py | Symulacja numeryczna nie jest rzeczywistym runtime'em wag ani walidacją sprzętową. |
| omega.super_brain.dint_bias_layout.v1 | DINT bias layout | atlas/super_brain.py | v1 | DINT / Super-Brain tests | Layout ma własny fingerprint kontraktu cech; nie utożsamiać go z dataset schema v2. |
| omega.hcp_connectome.v1 | HCP connectome | atlas/super_brain.py, atlas/hcp_connectome.py | v1 | HCP connectome tests | Connectome contract; obecność schematu nie dowodzi rzeczywistej tractografii. |
| omega.universal_brain.request.v1 | Universal Brain request admission | atlas/neuro_model.py | v1 | tests/test_neuro_model.py, tests/test_gpu_fabric.py | Wąski, lokalny request contract; walidacja nie jest produkcyjnym API. |
| omega.universal_brain.checkpoint.v1 | Universal Brain checkpoint manifest | atlas/neuro_model.py | v1 | neuro-model tests | Manifest pinuje revision, model size, license i digesty wymaganych plików. |
| omega.universal_brain.validation.v1 | Universal Brain target validation | atlas/neuro_model.py, catalog/neuro_model_registry.json | v1 | neuro-model tests | Operator-attested report; Server sprawdza strukturę, digesty i rozdzielenie splitów, nie niezależną prawdziwość danych. |
| omega.universal_brain.atlas_plan.v1 | Universal Brain planner output | atlas/neuro_model.py | v1 | neuro-model / CLI tests | Planner status jest ADVISORY_PRECHECK_ONLY; placement nie autoryzuje zdalnego dispatchu. |
| omega.neuro.model_registry.v1 | model registry | catalog/neuro_model_registry.json | v1 | registry / model tests | Registry ogranicza use case do research/benchmark; local-only; commercial weights use false; hardware qualification not achieved. |
| omega.server_ultra.repositories.v1 | repo integration registry | catalog/server_ultra_repositories.json | v1 | brak testu potwierdzającego live adapters dla każdego wpisu | Metadata snapshot, nie rejestr działających integracji. Snapshot datowany 2026-12-19; dwa wpisy nierozstrzygnięte. |
| omega.dint_calibration_dataset.v2 | DINT calibration dataset | catalog/dint_calibration_v2.schema.json, atlas/dint_calibration.py | v2 | tests/test_dint_calibration_v2.py | 260 cech / 64 wyjścia, train/validation/heldout; split disjointness i bramki numeryczne są poza samym JSON Schema. |
| omega.oci_runtime_preflight.v1 | OCI preflight report | tools/oci_runtime_preflight.py, verifier | v1 | tests/test_oci_runtime_preflight.py | Read-only readiness; BLOCKED oznacza brak gotowości infrastruktury, a nie błąd samej symulacji. |
| omega.verification.v4.3 | host verification report | tools/verify.py | v4.3 | tests/test_verify_release_gate.py; całościowy gate NOT_RUN na tym runnerze | Raport agreguje host testy, syntax, compile, symulacje i readiness. Nie jest attestacją hardware/cloud. |
| OWF / OMEGA Weight Format | przyszły Super-Brain Weight Fabric | Roadmapa TOR E | brak implementacji potwierdzonej w drzewie | brak kwalifikacji OWF import/export/reassembly | NOT_IMPLEMENTED; wymaganie docelowe, nie format już ustanowiony. |
| SMBv virtual volume / namespace | docelowy rozproszony storage | Roadmapa TOR D; istnieją częściowe CAS/namespace/storage components | brak jednego wersjonowanego SMBv service contract potwierdzonego w audycie | brak pełnego multi-node service E2E | PARTIAL_SOURCE; nie oznaczać jako kompletnej usługi SMBv. |
| Model Mesh adapter contract | docelowy Model Mesh | Roadmapa TOR B; atlas/mesh.py, atlas/llama_job.py, atlas/virtual_model.py, registry | brak potwierdzonego wspólnego multi-runtime kontraktu w jednym pliku | brak dowodu dwóch realnych runtime round-trips | PARTIAL_SOURCE; nie utożsamiać mTLS admission mesh z Model Mesh. |

| omega.atlas.replication-job.v1 | replikacja background queue | atlas/replication_queue.py | v1 | tests/test_replication_queue.py | Idempotentny lokalny job queue; nie jest globalną kolejką ani consensus. |
| omega.atlas.replication-gc-plan.v1 | replikacja GC planning | atlas/replication.py | v1 | tests/test_replication.py, GC CLI tests | Plan/receipt-driven retention; nie usuwa automatycznie arbitralnych obiektów. |
| omega.edge.grant.v1 | edge enrollment | atlas/edge_enrollment.py | v1 | tests/test_edge_e17.py | Podpisany grant węzła; nie jest hardware attestation. |
| omega.secure-fabric.v1 | encrypted replica archive | atlas/secure_fabric.py | v1 | tests/test_secure_fabric.py | Authenticated encrypted archive manifest; źródło opisuje cross-provider availability, charges i failure domains jako wymagające real E2E. |
| omega.authority.v1 | distributed authority declaration | atlas/distributed_authority.py | v1 | tests/test_distributed_authority.py, tests/test_authority_tls.py | Ograniczony authority envelope; sam schemat nie oznacza quorum ani globalnego consensus. |
| omega.capacity.plan.v1 | capacity plan output | atlas/capacity_fabric.py | v1 | tests/test_capacity_fabric.py | Wynik planowania zasobów; capacity declarations/estimates nie są pomiarami hardware. |
| omega.atlas.drive_inventory.v1 | external model/data inventory | catalog/drive_inventory.json | v1 | brak walidacji binarnych artefaktów w tym katalogu | Katalog metadanych 44 elementów; sam plik mówi, że nagłówki, SHA-256, license i compatibility NOT verified. |
| omega.hcp_artifact_requirements.v1 | HCP artifact staging requirements | catalog/hcp_artifact_requirements.json | v1 | tests/test_hcp_artifacts.py | Cztery artefakty mają status NOT_STAGED; brak atlas/tractography bytes w repo. |
| omega.nvidia_vgpu.support-phases.v1 | NVIDIA vGPU lifecycle support matrix | catalog/nvidia_vgpu_lifecycle.json | v1 | no repository runtime test required; source-document transcription | Dane o fazach wsparcia, a nie aktywne entitlement ani potwierdzenie dostępności vGPU dla hosta. |
| server.repository_inventory.v1 | offline repository inventory output | tools/repository_inventory.py | v1 | tests/test_repository_inventory.py | Nowy lokalny raport statyczny; nie jest test report ani release attestation. |

## 1A. Uzupełnienie — pozostałe kontrakty wykryte w źródłach ATLAS

Poniższe identyfikatory dopisano po dodatkowym skanowaniu kodu i plików testowych. Status „implemented” odnosi się do walidacji/produkcji konkretnego envelope, nie do pełnej usługi rozproszonej ani jej kwalifikacji.

| ID / format | Właściciel | Definicja / walidacja | Dowód testowy | Granica |
|---|---|---|---|---|
| omega.dint_calibration_dataset.v1 | DINT calibration | atlas/dint_calibration.py | tests/test_dint_calibration.py | Dataset legacy v1; nie utożsamiać z v2. |
| omega.dint_calibration_dataset.v2 (powtórzone odwołanie; kanoniczny wpis w §1) | DINT calibration | atlas/dint_calibration.py; catalog/dint_calibration_v2.schema.json | tests/test_dint_calibration_v2.py | Ten sam kontrakt v2 co w §1; wpis w §1A jest powtórzeniem referencji, nie drugą definicją. JSON Schema nie zastępuje walidacji splitów i progów numerycznych. |
| omega.dint_calibration_result.v1 | DINT calibration | atlas/dint_calibration.py | tests/test_dint_calibration.py | Wynik fit legacy v1. |
| omega.dint_calibration_result.v2 | DINT calibration | atlas/dint_calibration.py | tests/test_dint_calibration_v2.py | Wynik v2; nie oznacza produkcyjnego doboru współczynników ani realnego datasetu. |
| omega.dint_feature_contract.v1 | DINT feature layout | atlas/dint_calibration.py | tests/test_dint_calibration.py, tests/test_dint_calibration_v2.py | Fingerprint feature layout; jego zmiana wymaga migracji datasetów. |
| omega.dint_bias_routing.v1 | DINT routing | atlas/dint_routing.py | tests/test_dint_routing.py | Policy routing; both_experimental pozostaje eksperymentalny. |
| omega.dint_spatial_bias.v1 | HCP/DINT spatial bias | atlas/hcp_connectome.py | tests/test_dint_routing.py, tests/test_hcp_connectome.py | Envelope współczynników; wymaga zgodności layout fingerprint i feature count. |
| omega.hcp_region_catalog.v1 | HCP artifact pipeline | atlas/hcp_artifacts.py | tests/test_hcp_pipeline_cli.py | Catalog metadanych regionów; nie potwierdza semantycznej zgodności etykiet źródłowych. |
| omega.hcp_artifact_set_request.v1 | HCP artifact pipeline | atlas/cli.py; docs/HCP_PIPELINE.md | tests/test_hcp_pipeline_cli.py | Request wskazuje lokalne pliki i piny; nie pobiera ani nie zatwierdza źródeł. |
| omega.hcp.harmonics.v1 | HCP spectral/connectome | atlas/hcp_connectome.py | tests/test_hcp_spectral.py | Harmonic data contract; nie jest dowodem rzeczywistej tractografii. |
| omega.coordinator.checkpoint.v1 | HA coordinator checkpoint | atlas/ha_checkpoint.py | tests/test_ha_recovery.py, tests/test_ha_authority.py | Quiesced local SQLite/CAS recovery checkpoint, nie cross-host consensus ani automatyczny failover. |
| omega.storage.model.v1 | model storage cache | atlas/storage_cache.py | tests/test_storage_cache.py, tests/test_fabric_cache_integration.py | Signed model manifest/cache; nie jest samodzielnym SMBv storage. |
| omega.smb.snapshot.v1 | SMB share snapshots | atlas/storage_snapshot.py | tests/test_storage_snapshot.py | Inventory share do restore; nie jest snapshotem spójności transakcyjnej usług zewnętrznych. |
| omega.smb.recovery-set.v1 | SMB recovery | atlas/storage_recovery.py | tests/test_storage_recovery.py, tests/test_ha_storage_hardening.py | Recovery-set 3 shares; status staging/restore trzeba odróżnić od realnego RPO/RTO. |
| omega.snapshot.v2 | general snapshot manifest | tools/snapshot_manifest.py | tests/test_snapshot.py | Snapshot manifest z własnym schema version; nie mieszać z omega.smb.snapshot.v1. |
| omega.workload.profile.v1 | workload optimization | atlas/workload_opt.py | tests/test_workload_opt.py | Profil pomiarów musi pochodzić z kwalifikowanych, aktualnych pomiarów; fixture nie jest telemetrią sprzętu. |
| omega.locality.v1 | locality advisor | atlas/locality_advisor.py | tests/test_locality_e19.py, tests/test_locality_cli_e19.py | Profil topologii/transferu; wartości operator-declared nie są gwarancją bezpłatnego transferu. |
| omega.egress.guard.v1 | egress gate | atlas/egress_gate.py | tests/test_egress_gate.py | Policy bound do profile digest i freshness; nie jest globalną zaporą sieciową systemu operacyjnego. |
| omega.capabilities.v1 | node capability declaration | tools/capctl.py | tests/test_capctl.py | Signed node declaration; podpis nie stanowi hardware attestation. |
| omega.server_ultra.resources.v1 | Server Ultra resource inventory | atlas/server_ultra.py | tests/test_server_ultra.py | Input inventory; musi być potwierdzony przez osobny pomiar, nie przez sam envelope. |
| omega.server_ultra.workloads.v1 | Server Ultra workload requests | atlas/server_ultra.py | tests/test_server_ultra.py | Request kontrakt; nie jest wykonaniem zadania. |
| omega.server_ultra.compute_plan.v1 | Server Ultra compute planner | atlas/server_ultra.py | tests/test_server_ultra.py | Plan/advisory output, nie runtime reservation. |
| omega.server_ultra.smbv_plan.v1 | SMBv planner | atlas/server_ultra.py | tests/test_server_ultra.py | Jawny status PLAN_ONLY; nie jest wdrożoną usługą SMBv. |
| omega.server_ultra.weight_shards.v1 | Weight shard estimator | atlas/server_ultra.py | tests/test_server_ultra.py | Jawny status ESTIMATE_ONLY; nie jest OWF ani rzeczywistym shard/reassembly. |
| omega.server_ultra.architecture.v1 | Server Ultra architecture manifest | atlas/server_ultra.py | tests/test_server_ultra.py | Architektura deklaratywna; nie oznacza kompletności całego ekosystemu. |
| omega.phaseshift.plan.v1 | PHASESHIFT planner | atlas/phaseshift.py | tests/test_phaseshift.py, tests/test_phase_properties.py | Deterministyczny plan certyfikowany w modelu; nie jest niezależnym quorum ani pomiarem realnej infrastruktury. |
| omega.provider-registry.v1 | provider registry | atlas/provider_registry.py | tests/test_provider_registry.py, tests/test_provider_enrollment_gate.py | Enrollment i read-only inspection; nie oznacza automatycznego zakupu/wywołania providerów. |
| omega.providers.inspection.v1 | provider registry inspection report | atlas/provider_registry.py | tests/test_provider_registry.py | Report statusów/limits; nie jest wykonaniem requestu ani billing reconciliation. |

Kontrakty opisane wyłącznie w benchmarkach/syntetycznych fixtures (np. omega.phaseshift.synthetic.v1) nie są katalogowane jako produkcyjne API. Wartości schema ID znalezione w testach są wiązane z modułem źródłowym; sam fixture nigdy nie ustanawia kontraktu.

## 1B. Uzupełnienie — kontrakty GPU, archiwów, kwalifikacji i runtime

| ID / format | Właściciel | Definicja / walidacja | Dowód testowy | Granica |
|---|---|---|---|---|
| omega.gpu.inventory.v1 | GPU Fabric | atlas/gpu_fabric.py | tests/test_gpu_fabric.py | Inventory jest ograniczony walidacją i świeżością; nie jest PCIe/hardware attestation ani rezerwacją urządzenia. |
| omega.gpu.request.v1 | GPU Fabric / Universal Brain | atlas/gpu_fabric.py | tests/test_gpu_fabric.py, tests/test_neuro_model.py | Request admission; nie rezerwuje GPU i nie dowodzi rzeczywistego dispatchu. |
| omega.doctor.v2 | host / Termux diagnostics | tools/doctor.py | tests/test_operational_cli.py, tests/test_mobile.py | Read-only diagnostyka środowiska; status narzędzi/portów nie jest kwalifikacją sprzętu ani bezpieczeństwa hosta. |
| omega.smb.e22a-measurement.v1 | SMB qualification | tools/smb_qualification.py | tests/test_smb_qualification.py | Raport OBSERVED_NOT_CERTIFIED; pomiar nie jest sam w sobie certyfikacją ani testem wszystkich klientów SMB. |
| omega.device-model-preflight.v1 | Android / Termux device probe | termux/device_model_probe.py | tests/test_device_model_probe.py | Read-only probe; nie daje roota ani pełnego dostępu do NPU/kernel. |
| omega.ransomware-recovery-permit.v1 | ransomware recovery | atlas/ransomware_recovery.py | tests/test_ransomware_recovery.py | Podpisany permit do ograniczonego restore; nie jest dowodem, że pełny disaster recovery został przećwiczony. |
| omega.erasure-archive.v1 | erasure-coded archive | atlas/erasure_archive.py | tests/test_erasure_archive.py, tests/test_erasure_code.py, tests/test_erasure_operational.py | Provider-backed archive ma osobne bramki quota, auth, domains i live remote E2E; symulacja nie dowodzi dostępności dostawców. |
| omega.pooled-archive.v1 | pooled storage archive | atlas/pooled_archive.py | tests/test_pooled_archive.py | Manifest shard/copy jest ograniczony polityką; nie jest produkcyjnym SMBv ani testem zewnętrznych providerów. |
| omega.hcp_harmonics_run.v1 | HCP CLI spectral result | atlas/cli.py, atlas/hcp_spectral.py | tests/test_hcp_pipeline_cli.py, tests/test_hcp_spectral.py | Wynik lokalnego reference solvera; brak artefaktu solvera lub source artifact nie jest zastępowany deklaracją PASS. |
| omega.hcp_spectral_runtime_fingerprint.v1 | HCP spectral runtime | atlas/hcp_spectral.py | tests/test_hcp_spectral.py | Fingerprint opisuje runtime/solver inputs; nie dowodzi sprzętowej powtarzalności między hostami. |
| omega.docker.runtime-simulation.v1 | Docker/OCI simulation | tools/docker_runtime_sim.py | tests/test_docker_runtime_simulation.py | Jawnie symulowany kontrakt; nie jest uruchomieniem Docker Engine ani OCI production E2E. |
| omega.authority-checkpoint.v1 | authority checkpoint chain | atlas/authority_checkpoint.py | tests/test_authority_checkpoint.py | Podpisany/łańcuchowany checkpoint authority; odrębny od coordinator checkpoint i nie jest cross-host consensus sam w sobie. |

Uwaga o dwóch checkpointach: omega.authority-checkpoint.v1 utrwala/sekwencjonuje authority state; omega.coordinator.checkpoint.v1 opisuje snapshot coordinator databases i CAS objects. Nie są zamienne i nie należy scalać ich pól ani numeracji.

## 1C. Uzupełnienie — execution, planning i recovery envelopes

| ID / format | Właściciel | Definicja / walidacja | Dowód testowy | Granica |
|---|---|---|---|---|
| omega.atlas.plan.v1 | ATLAS planner | atlas/planner.py | tests/test_atlas_planner.py, tests/test_atlas_cli.py | Deterministyczny plan zadań; nie jest sam w sobie rezerwacją zasobów ani dowodem wykonania. |
| omega.restart.v1 | restart/failover planner | atlas/failover.py | tests/test_failover.py | Restart proposal związanego z planem; nie dowodzi fizycznego fencing starego procesu ani HA multi-host. |
| omega.universal_brain.execution.v1 | Universal Brain executor | atlas/neuro_executor.py | tests/test_neuro_model.py | Execution result envelope; użycie referencyjnego executor nie dowodzi rozproszonej inferencji Super-Brain. |
| omega.universal_brain.embedding.v1 | Universal Brain embedding | atlas/neuro_executor.py | tests/test_neuro_model.py | Embedding result; nie kwalifikuje modelu, datasetu ani zgodności semantycznej. |

## 1D. Wyniki benchmarków i symulacji — nie kontrakty produkcyjnych usług

| ID / format | Producent | Dowód źródłowy | Klasyfikacja |
|---|---|---|---|
| omega.rs-bench.v1 | tools/bench_erasure.py | Synthetic in-memory Reed-Solomon benchmark output | BENCHMARK_ONLY; nie jest protokołem storage, wynikiem pomiaru zdalnego dysku ani potwierdzeniem produkcyjnej dostępności. |
| omega.phaseshift.synthetic.v1 | tools/phasebench.py; reports/phaseshift_benchmark.json | Deterministyczny syntetyczny workload i certyfikaty fixture | SIMULATED; nie jest raportem quorum, telemetrią hosta ani realną obserwacją failure domains. |

Identyfikatory znalezione w benchmarkach i symulacjach są zachowywane w inwentarzu, ale ich status jest jawnie odmienny od API/manifestów produkcyjnych. Nie wolno scalać statusów SIMULATED, OBSERVED_NOT_CERTIFIED, ADVISORY_ONLY, PLAN_ONLY lub ESTIMATE_ONLY z TESTED/RELEASE_QUALIFIED.

## 2. Zależności i wersje runtime

| Element | Obecna deklaracja | Uwagi kompatybilności |
|---|---|---|
| Core Python dependency | cryptography>=42.0.0,<47.0.0 w requirements.txt | Zakres ma górną granicę major; test pełnej instalacji zależności nie został wykonany. |
| HCP spectral optional dependencies | numpy>=1.26,<3, scipy>=1.12,<2 | Oddzielny requirements file; optional runtime. |
| Universal Brain optional dependency | universal-brain==0.1.1; Python 3.12+; PyTorch instalowany oddzielnie | Research-only; nie mieszać wymagań CPU/CUDA z core. |
| Historical test host | Linux / Python 3.13.5 w części wcześniejszych raportów | Historyczne wyniki należy wiązać z commit SHA i nazwą konkretnego testu; nie są bieżącym wynikiem tego audytu. |
| OCI / Docker | osobna read-only preflight i contract simulation | Symulacja nie zastępuje Docker daemon, Compose, host security ani image qualification. |
| Android / Termux | skrypty i supervisor w repo | Nie jest to manifest środowiska Android SDK; nie oznacza root ani kwalifikacji fizycznego telefonu. |

## 3. Konflikty, duplikaty i ryzyka wersjonowania

1. **Różne generacje dokumentacji.** docs/ARCHITECTURE.md i docs/SECURITY.md mają nagłówki OMEGA-X v2.0.0; docs/EXECUTION.md opisuje v4.2; docs/MTLS_MESH.md v4.8; roadmapa OMEGA MCP ma datę 2026-12-10; główna Roadmapa Server Ultra jest v2.1. Nie jest to automatycznie konflikt schematów — dokumenty opisują różne komponenty i punkty historii — ale potrzebują jasnych deklaracji zakresu i snapshotu commit, aby uniknąć wrażenia jednego wspólnego numeru wersji.
2. **Model catalog vs verified artifacts.** catalog/model_roles.json zawiera wpisy źródeł i rozmiarów, lecz wszystkie widoczne wpisy mają lineage_verified=false. Nie może być źródłem prawdy o załadowanych lub zweryfikowanych wagach.
3. **Universal Brain license gate.** catalog/neuro_model_registry.json zapisuje weights license CC-BY-NC-4.0, commercial_weights_use=false, automatic_download=false, local_only=true. Nie wolno zmieniać tego w adapterze ani łączyć z założeniem komercyjnego użycia.
4. **Repository registry staleness.** Rejestr ma snapshot 2026-12-19 i status metadata/HEAD, nie test integracyjny. GitLab NewGPT i Omega-X-Evolution pozostawały unresolved w tym snapshotcie; nie podmieniać ich podobnie nazwanymi repozytoriami.
5. **SMB vs SMBv naming.** docs/SMB_STORAGE.md opisuje prawdziwy serwer Samba SMB2/3 w VPS. SMBv w Roadmapie jest nazwą autorskiej warstwy rozproszonego storage. Te pojęcia nie są równoważne.
6. **mTLS mesh vs Model Mesh.** atlas/mesh.py / docs/MTLS_MESH.md implementują ograniczony capability admission gateway (jedna operacja, jeden request/reply), a nie katalog, lifecycle i routing wielu runtime'ów modeli.
7. **SQLite authority vs distributed consensus.** Lokalne lease/locks i same-host standby nie stanowią cross-host consensus ani fencing w storage na wielu niezależnych węzłach.
8. **OWF not yet a contract.** Specyfikacja docelowa w Roadmapie nie oznacza zatwierdzonego formatu binarnego ani istniejących wag Super-Brain.
9. **Fingerprint vs signature.** tools/release_fingerprint.py produkuje hash allowlisted source; dokumentacja wprost zastrzega, że lokalny hash nie jest niezależnym podpisem ani attestation.

### 3.1. Wynik audytu powtórzeń ID

- `omega.dint_calibration_dataset.v2` pojawia się jako dwa wiersze rejestru: w tabeli bazowej §1 oraz w tabeli uzupełniającej §1A.
- Obie referencje wskazują tę samą stałą `DINT_CALIBRATION_V2_SCHEMA` w `atlas/dint_calibration.py`, tę samą wartość `const` w `catalog/dint_calibration_v2.schema.json` i ten sam zestaw `tests/test_dint_calibration_v2.py`.
- Nie znaleziono dowodu na drugi, konkurencyjny schemat v2 ani na konflikt pól pomiędzy tymi dwoma wpisami. To powtórzenie dokumentacyjne; wpis §1 pozostaje kanonicznym rekordem, a §1A jest oznaczona jako odwołanie powtórzone.
- Nie scalać ani nie zmieniać legacy `omega.dint_calibration_dataset.v1`: wersje v1 i v2 są odrębnymi kontraktami.

## 4. Zasady zmiany kontraktów

- Każdy nowy kontrakt otrzymuje unikalny reverse-DNS-like schema ID, semver/major i owner module.
- Każda zmiana wymaganych pól, semantyki, kodowania, autoryzacji lub jednostek wymaga nowej major schema albo jawnej migracji wstecznej.
- Zmiana addytywna jest dopuszczalna tylko, gdy walidator jawnie określa zachowanie unknown/optional fields; nie wolno liczyć na domyślną tolerancję.
- Każdy adapter przechowuje obsługiwane wersje kontraktu i odmawia nieznanych wersji (fail closed).
- Testy contract suite obejmują valid/invalid fixtures, unknown fields, duplicates, canonicalization, round-trip, backward compatibility, tampering i failure cases.
- Manifesty modelu i danych muszą wiązać digest, revision, licencję, provenance, rozmiar i wymagania runtime.
- Nie usuwać starych kontraktów ani katalogów; migracje prowadzić wersjonowanym adapterem i zachować odtwarzanie starych artefaktów.



### 5.1. Audyt unikalności identyfikatorów w rejestrze (2026-12-23)

- Przeanalizowano wszystkie wiersze danych tabel kontraktów i formatów w tym dokumencie.
- Wynik: **87 wierszy danych**, **86 unikalnych znormalizowanych ID/kluczy**.
- Jedyny powtórzony klucz: `omega.dint_calibration_dataset.v2`, w §1 i §1A. Obie referencje opisują ten sam kontrakt; §1 pozostaje kanoniczny, a rekord §1A jest oznaczony jako powtórzony.
- Legacy `omega.dint_calibration_dataset.v1` jest osobnym kontraktem i nie jest duplikatem v2.
- To kontrola unikalności wpisów dokumentu, nie pełny dowód, że w całym repozytorium nie istnieją nieujęte schema IDs. Pełny `schema_id_index` wygenerowany z clean checkout nadal NOT_RUN.



### 5.2. Syntaktyczna kontrola plików JSON (snapshot main 2026-12-23)

Pobrano wszystkie 14 śledzonych plików `.json` z drzewa `main` i wykonano parsowanie JSON:

- Wynik: **14/14 poprawnych składniowo**, 0 błędów parsowania, 0 błędów pobrania.
- Zakres obejmował 7 plików `catalog/`, 5 `examples/` i 2 `reports/`.
- Występują wśród nich: `catalog/dint_calibration_v2.schema.json`, `catalog/drive_inventory.json`, `catalog/hcp_artifact_requirements.json`, `catalog/model_roles.json`, `catalog/neuro_model_registry.json`, `catalog/nvidia_vgpu_lifecycle.json`, `catalog/server_ultra_repositories.json`, przykłady pipeline/phase oraz raporty PHASESHIFT i host verification.
- Ta kontrola potwierdza tylko składnię JSON. **Nie uruchomiono walidatora JSON Schema** ani semantycznych contract tests, nie potwierdzono poprawności wszystkich pól, wartości, pochodzenia danych, licencji ani zgodności między modułami. Walidacja JSON Schema i contract suite pozostają `NOT_RUN`.
## 5. Stan dowodowy

- Statyczne odczyty źródeł i katalogów: wykonane dla wskazanych pozycji powyżej.
- JSON katalogi i schema documents: narzędzie GitHub zwróciło ich zawartość jako poprawne struktury JSON; pełna walidacja JSON Schema przez lokalny validator: NOT_RUN.
- `tools/repository_inventory.py` ma ekstraktor ID schematów `omega.*.vN` i `server.*.vN`, ze wskazaniem plik/linia oraz grupowaniem wystąpień wieloplikowych. Statyczny analizator rozszerzono również o deklaracje Click/Typer-compatible CLI, dodatkowe dekoratory HTTP, walidację znormalizowanych ścieżek, bezpieczną atomową publikację raportów przez `dir_fd`/`O_NOFOLLOW` z odmową symlink-parent i traversal oraz prawidłowe rozwiązywanie względnych importów z pakietowych `__init__.py` oraz jawne odrzucanie nietekstowych wartości plików w analizatorze. `tests/test_repository_inventory.py` zawiera obecnie 23 metody testowe; wszystkie pozostają NOT_RUN na najnowszym źródle. Pełny `schema_id_index` dla całego checkoutu nie został wygenerowany.
- Ręczny rejestr obejmuje identyfikatory potwierdzone w odczytanych modułach i wynikach code search. Powtórzenie `omega.dint_calibration_dataset.v2` pomiędzy §1 i §1A zostało rozstrzygnięte jako powtórzenie dokumentacyjne tego samego kontraktu: jedna stała w `atlas/dint_calibration.py`, jedna wartość `const` w `catalog/dint_calibration_v2.schema.json` i ten sam zestaw testów. Wpis §1 jest kanoniczny, a §1A jawnie oznaczono jako powtórzone odwołanie; legacy v1 pozostaje odrębny. Nie dowodzi to kompletności wszystkich schematów w drzewie — wymagany jest wygenerowany indeks i analiza semantyki każdego właściciela.
- Contract tests w tym środowisku: NOT_RUN.
- Full tools/verify.py: BLOCKED / NOT_RUN z powodu niemożności utworzenia clean checkout (DNS github.com).
- Zgodność całego ekosystemu międzyrepozytoryjnego: NOT_QUALIFIED.
