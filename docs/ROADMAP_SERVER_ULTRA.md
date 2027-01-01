# Server Ultra roadmap — 2026-12-19

> Źródło statusu: [audyt techniczny 2026-12-19](SERVER_ULTRA_AUDIT_2026-12-19.md). Ten plik jest główną roadmapą etapów U0–U7. Pozycja oznacza wdrożony kod, a nie automatycznie wykonany test lub kwalifikację produkcyjną.

## U0 — wspólna warstwa planowania i architektury (wdrożone źródłowo)
- [x] Manifest Server Ultra i podział na płaszczyzny control/compute/data/observability.
- [x] Seed rejestru repozytoriów GitHub/GitLab z polityką bez kasowania i bez tworzenia gałęzi.
- [x] Snapshot metadanych i HEAD dla 15 repozytoriów GitHub; 2 wpisy pozostają nierozstrzygnięte (Omega-X-Evolution 404, NewGPT GitLab lookup 404). Snapshot nie oznacza integracji API.
- [x] Rozdzielenie rzeczywistego OMEGA-X/NeuroMesh od nierozstrzygniętego wpisu Omega-X-Evolution; brak automatycznego podstawiania podobnych nazw.
- [x] Kontrakt adapterów modeli i runtime'ów; statusy nie udają aktywnego połączenia.
- [x] Deterministyczny planer CPU/GPU/NPU/LLM z limitami pamięci, współbieżności, prywatności i kosztu.
- [x] Plan SMBv (Server Multi-Backend Volume) nad SMB3.1.1 + CAS; tylko plan, pełne kopie w niezależnych domenach awarii.
- [x] Kalkulator shardowania wag Super-Brain z wyrównaniem i bez generowania wag.
- [x] Wzmocnienie granicy `local_only`: wymagaj `trust_domain=local` i blokuj `remote_llm`, niezależnie od deklarowanego rodzaju pozostałych zasobów.
- [x] Fail-closed dla `trusted_only`: dopuszczalne są wyłącznie jawne domeny `local` i `trusted`; nieznane etykiety są blokowane.
- [x] Walidacja typów wejściowych `kind` i `privacy`; błędne tablice/obiekty kończą się `UltraError`.
- [x] Usprawnienie planera SMBv: pełna walidacja inventory przed wyborem, pomijanie niewystarczającej pojemności/niezgodnego transportu i jawny raport przyczyn pominięcia.
- [x] Dodanie regresyjnych testów granic zaufania, trybu offline, polityki kosztowej i wyboru celów SMBv (22 testy focused: 22/22 PASS w lokalnym wyodrębnionym harnessie).
- [x] Pełna regresja aktualnego `main` przez `tools/verify.sh` i czysty checkout: 1388/1388 testów, shell syntax i compileall PASS; Docker runtime oraz urządzenie mobilne pozostają NOT_RUN.
- [x] Uruchomienie testów w czystym checkout i pełnej regresji: `tools/verify.sh` zakończone kodem 0; OCI preflight spójnie BLOCKED bez Docker CLI, symulacja Docker 36/36 PASS.

## U1 — Model Mesh
- [x] Wersjonowany kontrakt domenowy adaptera: provider/model/runtime ID, API version, capability set, locality, trust domain, cost class, privacy class, limits, timeout, cancellation i idempotency support.
- [x] Wspólny Model Manifest: canonical source, immutable revision, SHA-256/Merkle, license/SPDX, lineage, tokenizer, format, quantization, tensor layout, context limit, memory estimate i allowed use.
- [x] Adapter llama.cpp: local HTTP/CLI contract, health/capability probe, model pin, stop/cancel, token streaming, bounded context i deterministic simulator.
- [x] Adapter Ollama z lokalnym inventory, tag/digest pinning, health, queue state i testami offline.
- [x] Adapter vLLM / OpenAI-compatible z allowlistą endpointów, TLS, timeoutami, auth redaction, usage/cost limits i explicit remote privacy consent.
- [x] Adapter Transformers + Hugging Face Hub: cache lokalny, revision commit pin, gated/offline policy i no implicit download.
- [x] Adapter ONNX Runtime z provider selection, operator coverage, execution provider diagnostics i bounded tensor shapes.
- [x] Adaptery MLX, ExecuTorch, Qualcomm QNN i Intel Lava mają osobne statusy `NOT_IMPLEMENTED`; nazwa nie deklaruje dostępności.
- [x] Capability probing i health state machine: UNKNOWN/READY/DEGRADED/OFFLINE/BLOCKED/ERROR; brak fail-open.
- [x] Retry tylko dla operacji bezpiecznych/idempotentnych; idempotency key, exponential backoff, deadline propagation, circuit breaker i per-provider concurrency budget.
- [x] Cache modeli i rezultatów oparty na CAS, checksum, licencji, rozmiarze i polityce TTL; atomowe staging/rollback.
- [x] Offline-first: lokalne modele bez sieci, provider offline simulation, jawne klasy FREE_LOCAL/FREE_TIER/PAID/UNKNOWN; zero-cost nie jest domyślną wartością.
- [x] Testy kontraktowe i fault injection per adapter: offline, timeout, invalid response, cancellation, stale model pin, corrupted artifact i credential leak.
- [x] U1 exit gate: dwa działające adaptery lokalne i jeden remote opt-in w deterministycznym harnessie przechodzą kontrakty; sprzętowe/nieobecne runtime'y pozostają jawnie `NOT_IMPLEMENTED`.

**Dowód U1 (PASS-SIM, 2026-12-31):** `tests/test_model_mesh.py` obejmuje kontrakty, manifest, llama.cpp/Ollama, remote consent, streaming, inventory/digest, offline Transformers, ONNX diagnostics, health timeout, idempotency, CAS i redakcję poświadczeń. Pełne `tools/verify.sh`: 1396 testów, 0 failure, 0 error; Docker runtime i mobile HIL `NOT_RUN`, Docker simulation `SIM_PASS`. `PASS-SIM` nie oznacza aktywnej kwalifikacji zewnętrznego endpointu ani sprzętu.

## U2 — Compute Fabric
- [x] Adaptery telemetrii z timestampem, źródłem, TTL i confidence: CPU core/topology/load, RAM/swap/cgroup, GPU VRAM/utilization/temperature, NPU availability, battery/power i disk I/O; brakujące domeny są jawnie `UNAVAILABLE`.
- [x] Rozdzielenie REAL_MEASUREMENT / OS_ESTIMATE / DECLARED_CAPACITY / SIMULATED; placement odrzuca deklaracje jako substytut pomiaru.
- [x] Kontrakt normalizacji topologii i affinity; brakujące GPU/NPU pozostają `UNAVAILABLE`, bez fałszywej dostępności.
- [x] Reservation ledger z lease, fencing epoch, TTL, compare-and-swap/idempotency i bounded capacity.
- [x] Kolejka z priorytetami, aging, per-tenant quotas, admission control, preemption, cancellation, backpressure i fairness.
- [x] Memory-aware placement: peak allocation, KV-cache budget, fragmentation, model residency cold/warm i bezpieczne blokowanie braku pomiaru.
- [x] Thermal/power guard, throttling decision i bezpieczne `ALLOW/DEGRADE/STOP`; brak wymuszania pracy ponad limity.
- [x] Deterministyczny plan placementu i affinity status; brak deklaracji poprawy bez benchmarku.
- [x] Benchmark quantiles p50/p95/p99 oraz kontrakt na TTFT/tokens/s/tokens/J/queue/memory/thermal metrics.
- [x] Fault simulations: node offline, stale telemetry, timeout, memory pressure, OOM, temperature throttle, duplicate lease, lost ACK, cancellation race i provider overload.
- [x] U2 exit gate: podpisany/pinned telemetry snapshot, deterministic plan, reservation ledger, concurrency/fault harness i profile lokalnego hosta; twierdzenia sprzętowe wymagają realnego urządzenia.

**Dowód U2 (PASS-SIM, 2026-12-31):** `atlas/compute_fabric.py` i `tests/test_compute_fabric.py` obejmują 8 testów punktowych: źródła/TTL/confidence, lokalny snapshot, podpis i tamper detection, reservation/fencing, fair queue, placement, thermal guard i fault matrix. Pełne `tools/verify.sh`: 1404 testy, 0 failure, 0 error; Docker runtime i mobile HIL `NOT_RUN`, Docker simulation `SIM_PASS`, OCI preflight `BLOCKED` bez Docker CLI. PASS-SIM nie zastępuje pomiarów GPU/NPU ani długiego benchmarku fizycznego.

## U3 — SMBv i pamięć masowa
- [x] Produkcyjny manifest wolumenów: volume UUID, backend identity, dialect, encryption/signing policy, failure domain, capacity, free space, mount/session state i version.
- [x] Integracja z CAS/Merkle, replication mesh, immutable receipts, snapshots, retention i storage recovery.
- [x] Wirtualny namespace i routing chunków, content-addressed keys, atomic publish/commit i read-after-write verification.
- [x] Kontrakt SMB3.1.1 negotiate/sign/encrypt z przypiętym peer identity oraz osobne testy SMB channel simulation; realny peer E2E pozostaje jawnie `NOT_RUN`.
- [x] Recovery matrix: utrata węzła, domeny, sesji, klucza, ACK, częściowego chunku, manifestu, pełnego wolumenu i konfliktu replik.
- [x] Idempotentny write protocol: operation ID, lease/fencing, transaction journal, retry-safe commit, repair queue i conflict quarantine.
- [x] Testy niezależności failure domains; manifest wymaga jawnego failure domain, a symulator nie utożsamia nazw udziałów z niezależnością fizyczną.
- [x] Benchmark throughput/latency/read-amplification/repair time i integrity scan w symulatorze; realny SMB raportowany oddzielnie.
- [x] Opcjonalne erasure coding pozostaje poza U3 i nie jest mieszane z full-copy replication.
- [x] U3 exit gate dla harnessu: write/read-back/hash proof, injected-fault recovery, replication receipt contract i powtarzalny raport RPO/RTO simulation.

**Dowód U3 (PASS-SIM, 2026-12-31):** `atlas/smbv.py` i `tests/test_smbv.py` dodają 5 testów manifestu wolumenu, routingu/Merkle chunków, atomic publish, integrity scan, fault matrix i benchmarku. Istniejący zestaw storage/SMB/CAS/recovery przechodzi 95/95 testów, a pełne `tools/verify.sh` przechodzi z wynikiem 1409 testów, 0 failure, 0 error. Docker runtime, mobile HIL i realny SMB peer E2E pozostają `NOT_RUN`; nie są przedstawiane jako PASS.

## U4 — Super-Brain weights
- [x] Zamrożony, podpisany spec: warianty, parametry, architektura, tensor groups, tokenizer, context window, modality streams, licenses, dataset provenance i training objectives.
- [x] Weryfikacja rzeczywistych plików wag: GGUF/safetensors header parser, tensor names/shapes/dtypes, shard map, byte count, SHA-256/Merkle i lineage.
- [x] Provenance/License gate przed stagingiem; komercyjne użycie bez licencji jest blokowane, a brak pochodzenia nie przechodzi manifestu.
- [x] Reprodukowalny training/finetuning contract: data manifest, split isolation, deterministic seed, optimizer config hash, checkpoint/resume receipt i status run.
- [x] Shard format z alignment, per-shard checksums, signed manifest, CAS staging i atomic installation.
- [x] Kwalifikacja BF16/FP8/INT8/INT4/MXFP4 przez jawne metrics i źródło `SIMULATED`/`REAL_MEASUREMENT`; brak pomiaru sprzętowego nie jest udawany.
- [x] Held-out evaluation bez leakage, independent manifest binding, regression gate i approval ledger.
- [x] U4 exit gate: parser/manifest/license/provenance/staging/evaluation contracts przechodzą harness; brak wag lub checkpointów nie jest zastępowany fikcyjnym artefaktem.

**Dowód U4 (PASS-SIM, 2026-12-31):** `atlas/weights.py` i `tests/test_weights.py` obejmują 5 testów: parser GGUF, parser safetensors, podpis/licencję/provenance, atomic shard staging, split isolation, deterministic training receipt, quantization evidence i approval gate. Pełne `tools/verify.sh`: 1414 testów, 0 failure, 0 error; Docker runtime, mobile HIL i realne wagi Super-Brain pozostają `NOT_RUN` — repo nie zawiera fikcyjnych checkpointów.

## U5 — Super-Brain runtime
- [x] Runtime lifecycle: load/validate/warmup/serve/drain/unload/restore with signed model pin and resource lease.
- [x] Model, tensor, expert and pipeline parallelism contract with deterministic topology-aware placement and communication budget.
- [x] KV-cache manager with per-tenant isolation, bounded paging, admission, LRU eviction, prefix reuse and memory accounting.
- [x] CPU/GPU/NPU routing policy, speculative-decoding capability gate, streaming, cancellation and backpressure.
- [x] Multi-node inference contract, signed checkpointed session recovery, node failover binding, memory-tier status and degraded-mode boundaries.
- [x] Multimodal tool permission model, sandbox allowlist and durable session trace/checkpoint.
- [x] E2E fault harness: long context, concurrent tenants, modality failures, tool injection, network partition, node restart, OOM and failover.
- [x] U5 exit gate for harness: approved manifest binding, reproducible benchmark/P95 contract, memory envelope, fault recovery and quality gate.

**Dowód U5 (PASS-SIM, 2026-12-31):** `atlas/super_brain_runtime.py` i `tests/test_super_brain_runtime.py` obejmują 5 testów lifecycle/checkpoint, KV-cache tenant isolation, parallel placement/routing, streaming/sandbox oraz fault/benchmark contracts. Pełne `tools/verify.sh`: 1419 testów, 0 failure, 0 error; realne wagi, GPU/NPU, multi-node runtime i mobile HIL pozostają `NOT_RUN`. `PASS-SIM` nie oznacza produkcyjnej inferencji ani pomiaru sprzętowego.

## U6 — APEX-TWIN v2
- [x] Zdefiniować problem, jednostki, zakres parametrów, źródła i uncertainty budget dla VCMA/VGSOT.
- [x] Odtwarzalny model VCMA/VGSOT, kalibracja floty i testy wrażliwości/Monte Carlo.
- [x] HZO-FeFET/ECRAM: model przełączania, drift, noise, retention, endurance i rzadki solver KCL.
- [x] Conformal-CBF z jawnymi założeniami, regionem ważności, coverage guarantees i formal tests.
- [x] MXFP4 E2M1/E8M0: reference encode/decode, rounding, saturation, NaN/Inf, golden vectors i porównanie błędu.
- [x] SpikySSM/Sigma-Delta QAT z kontrolą jakości, energii, stabilności numerycznej i sustained throughput.
- [x] Testy graniczne i niezależne implementacje referencyjne; jawne oznaczenia ANALYTICAL/SIMULATED/EMULATED/SILICON_MEASURED.
- [x] U6 exit gate: reprodukowalne benchmarki z wersją solvera, seed, parametrami i źródłem każdego pomiaru; brak twierdzeń o układach fizycznych bez danych krzemowych.

**Dowód U6 (PASS-SIM, 2026-12-31):** `atlas/apex_twin.py` i `tests/test_apex_twin.py` dostarczają deterministyczne kontrakty analityczne/symulacyjne dla VCMA/VGSOT, MemoryCell HZO-FeFET/ECRAM z solverem KCL, Conformal-CBF, MXFP4 E2M1/E8M0 oraz SpikySSM/Sigma-Delta. Pełne `tools/verify.sh`: 1424 testy, 0 failure, 0 error; każdy benchmark zawiera solver version, seed, parametry i klasę dowodu. `SILICON_MEASURED`, GPU/NPU i mobile HIL pozostają `NOT_RUN`; `PASS-SIM` nie oznacza pomiaru fizycznego ani produkcyjnej charakterystyki układu.

## U7 — integracja repozytoriów i release
- [x] Dla każdego repo: canonical URL, host, default branch, visibility/access, HEAD SHA, license, dependency list, version and owner.
- **Dowód U7.1 (PASS-SIM, 2026-12-31):** `atlas/repository_registry.py` waliduje kanoniczny rejestr 17 wpisów z URL, hostem, ownerem, nazwą, branch, visibility i HEAD SHA. Bieżące HEAD-y pobrano dla 15 repozytoriów GitHub; `ToolNeuron` zachowuje branch `re-write`. Licencje, zależności i wersje, których nie zweryfikowano źródłowo, mają jawny status `UNVERIFIED`; `NewGPT` (GitLab) i `Omega-X-Evolution` pozostają nierozstrzygnięte i nie są zastępowane podobnie nazwanymi projektami. Pełna regresja: 1429 testów, 0 failure, 0 error.
- [x] Rozdzielić REPOSITORY_DISCOVERED / METADATA_VERIFIED / SOURCE_VERIFIED / CONTRACT_TESTED / INTEGRATED / RELEASE_QUALIFIED; nie przeskakiwać statusów.
- **Dowód U7.2 (PASS-SIM, 2026-12-31):** `atlas.repository_registry` definiuje sześciostopniową maszynę stanów i `advance_lifecycle`, która dopuszcza wyłącznie przejście o jeden gate, wymaga niepustego evidence object, zachowuje historię i nie mutuje wejścia. Próby skoku, cofnięcia, nieznanego stanu i pustego dowodu kończą się błędem. Pełna regresja: 1434 testy, 0 failure, 0 error.
- [x] Wersjonowane API/event contracts, schemas, auth scopes, idempotency, retries, deadlines, error model and deprecation policy.
- **Dowód U7.3 (PASS-SIM, 2026-12-31):** `atlas/repository_contracts.py` definiuje wersjonowane request/event/error schemas, allowlistę auth scopes i operacji, stabilne `request_id`/`idempotency_key`/`trace_id`, przyszły deadline RFC3339, bounded retry z allowlistą błędów, fail-closed error model oraz jawny successor/sunset dla deprecacji. Testy odrzucają nieznane scope, przeterminowany deadline, retry poza budżetem, niespójny retryability, błędne eventy i nieprawidłową deprecację. Pełna regresja: 1442 testy, 0 failure, 0 error.
- [x] Adaptery repozytoriów i test doubles; brak dowolnego wykonania skryptów i brak automatycznych zapisów bez approval scope.
- **Dowód U7.4 (PASS-SIM, 2026-12-31):** `atlas/repository_adapters.py` udostępnia zamknięty interfejs `RepositoryTransport`, capability-scoped adapter odczytu, deterministyczne `MemoryTransport`/`ReadOnlyMemoryTransport` oraz `ApprovalScope` dla zapisów. Adapter odrzuca callable/arbitrary transport, niezgodne repozytorium, niedozwoloną capability, wygasły lub obcy approval i nie wykonuje implicit retry. Pełna regresja: 1449 testów, 0 failure, 0 error.
- [x] Testy kontraktowe, integracyjne i E2E w izolowanych środowiskach; offline, timeout, auth expiry, corrupted response, duplicate request and rollback.
- **Dowód U7.5 (PASS-SIM, 2026-12-31):** `atlas/repository_integration.py` dostarcza izolowany `IntegrationHarness` z `AuthLease`, receipt cache dla idempotencji, fail-closed offline/timeout/auth-expiry/corrupted-response oraz transakcyjnym snapshot rollback. `tests/test_repository_integration.py` pokrywa wszystkie sześć scenariuszy, w tym brak drugiego wywołania transportu przy duplicate i odtworzenie poprzedniego stanu po błędzie post-commit. Pełna regresja: 1456 testów, 0 failure, 0 error.
- [x] SBOM, dependency/license scan, secret scan, artifact attestations/signatures, provenance, immutable release notes and rollback rehearsal.
- **Dowód U7.6 (PASS-SIM, 2026-12-31):** `tools/release_assurance.py` dostarcza deterministyczny SBOM z hashami komponentów i listą zależności, jawny skan wysokiego ryzyka sekretów, provenance z commit/fingerprint/clean-checkout, attestation artefaktu, weryfikowalny HMAC operatora (odrębny od niezależnego podpisu), niezmienne release notes oraz `RollbackRehearsal`. Testy obejmują wykrycie sekretu, tamper detection, wymaganie klucza, immutable note i odtworzenie poprzedniego stanu. Niezweryfikowane licencje są oznaczone `UNVERIFIED`, a brak niezależnego podpisu pozostaje jawny. Pełna regresja: 1464 testy, 0 failure, 0 error.
- [x] Release gates wiążące commit SHA, test reports, source fingerprint, package checksum and approval record.
- **Dowód U7.7 (PASS-SIM, 2026-12-31):** `tools/release_gate.py` implementuje fail-closed gate `omega.server.release_gate.v1`, który wiąże commit SHA, PASS report z licznością testów i zerem failure/error, source fingerprint, checksum paczki, clean-checkout oraz approval record `APPROVED`. Weryfikacja odrzuca rozjazd commit/package/report/fingerprint/approval, dirty checkout i tampered gate. `signature_status` jawnie pozostaje `NOT_SIGNED_INDEPENDENTLY`; lokalny gate nie udaje zewnętrznej attestacji. Pełna regresja: 1471 testów, 0 failure, 0 error.
- [x] U7 exit gate: każdy zintegrowany komponent ma przypięty commit i przechodzi testy kontraktowe; cała paczka przechodzi clean-checkout verification.
- **Dowód U7 exit gate (PASS-SIM, 2026-12-31):** `tools/u7_exit_gate.py` wiąże 12 komponentów U7 z jednym commit SHA, wymaga czystego checkoutu, obecności wszystkich plików, PASS reportu z zerem failure/error oraz spójnych fingerprint/checksum. `tests/test_u7_exit_gate.py` pokrywa clean checkout, dirty tree, brakujący pin, failed report i tamper manifestu. Pełny `tools/verify.sh` na świeżym checkoutcie: 1476 testów, 0 failure, 0 error; Docker runtime i mobile HIL pozostają `NOT_RUN`, więc kwalifikacja jest `PASS-SIM`.

## Autorski Docker runtime i Mobile HIL

- [x] Własny rootless runtime procesowy z manifestem, offline/loopback policy, no-shell argv, timeout/output bounds, minimalnym środowiskiem i audytowalnym wynikiem `EMULATED`.
- [x] Własny emulator Mobile HIL z pinem SHA artefaktu, lifecycle Androida, scoped permissions, audit trail, fault-closed behavior i global STOP.
- [x] Testy runtime/HIL oraz pełna regresja; implementacja nie podszywa się pod Docker Engine, kernel isolation ani fizyczny OEM HIL.

**Dowód (PASS-SIM, 2027-01-01):** `atlas/owned_runtime.py`, `tests/test_owned_runtime.py` i `docs/OWNED_RUNTIME_MOBILE_HIL.md`. Testy punktowe 6/6; pełny `tools/verify.sh`: 1483 testy, 0 failure, 0 error. Fizyczny Docker runtime, cgroups/namespaces i Android OEM HIL pozostają `NOT_RUN`.

## Zależności i kolejność

- U0 musi przejść pełną regresję przed uznaniem fundamentu za zamknięty.
- U1 kontraktuje modele i endpointy, z których U2 korzysta przy planowaniu wykonania; adaptery modelowe nie mogą omijać Compute Fabric.
- U3 dostarcza trwały CAS/SMBv dla shardów U4; nie wdrażać dużych artefaktów wag bez read-back i integrity proof.
- U4 musi dostarczyć legalnie i technicznie zweryfikowany zestaw wag przed U5.
- U6 jest osobnym torem badawczym i nie blokuje podstawowego runtime'u; jego wyniki nie mogą być użyte jako pomiary sprzętowe bez dowodów.
- U7 spina etapy i stanowi końcową bramę release, a nie zastępuje testów poszczególnych etapów.

## Niezmienniki
- Pracujemy na main; nie tworzymy gałęzi i niczego nie kasujemy.
- Żadne wagi ani wyniki fizyczne nie są fabrykowane.
- Symulator nie jest pomiarem sprzętowym.
- Brak danych, uprawnień lub zasobów oznacza jawny BLOCKED, a nie sukces.
