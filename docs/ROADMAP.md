# SERVER ULTRA — NADRZĘDNA ROADMAPA ROZWOJU CAŁEGO EKOSYSTEMU

**Wersja:** 2.2 — nadrzędny plan inżynieryjny  
**Data aktualizacji Roadmapy:** 2026-12-23  
**Repozytorium:** `mojealterego/Server`  
**Gałąź docelowa:** `main`  
**Status dokumentu:** ROADMAP / plan docelowy; wpis nie oznacza automatycznie implementacji ani zaliczenia testów.

> Ten dokument jest nadrzędnym planem rozwoju całego Server i Server Ultra. Nie ogranicza projektu do U0–U7, nie zastępuje OMEGA-X/ATLAS i nie oznacza rozpoczęcia od zera. Rozbudowujemy istniejący system, zachowując jego moduły, historię, kontrakty i kompatybilność. Szczegółowa [roadmapa etapów Server Ultra U0–U7](ROADMAP_SERVER_ULTRA.md) jest dokumentem podrzędnym i musi być zgodna z tym planem. [Audyt techniczny z 2026-12-19](SERVER_ULTRA_AUDIT_2026-12-19.md) opisuje stan rozpoznany w tamtym snapshotcie.

## 0. Misja i definicja Server Ultra

Server Ultra ma stać się centralną, uniwersalną, rozproszoną platformą obliczeniową, pamięciową, modelową i agentową całego ekosystemu. Ma koordynować własne repozytoria, aplikacje, modele LLM i multimodalne, urządzenia lokalne, serwery VPS, klastry GPU/NPU/CPU, pamięć masową oraz autonomiczne procesy inżynieryjne.

Nie jest to wyłącznie:
- serwer HTTP ani zestaw endpointów;
- katalog providerów i modeli;
- planer, który tylko zwraca rekomendacje;
- cienki wrapper na llama.cpp, Ollama, vLLM lub zewnętrzne API;
- magazyn plików bez spójności, replikacji i odzyskiwania;
- demonstrator Super-Brain bez wag i rzeczywistego runtime'u;
- zbiór niezależnych repozytoriów połączonych samymi linkami.

Docelowy Server Ultra ma łączyć **control plane, compute plane, model plane, data plane, storage plane, agent plane, memory plane, security plane i observability plane** w jeden spójny system. Warstwy mogą pracować na wielu urządzeniach i w wielu lokalizacjach, ale muszą korzystać z wersjonowanych kontraktów, wspólnej tożsamości zadań, wspólnej polityki bezpieczeństwa, spójnego rejestru zasobów oraz audytowalnych dowodów wykonania.

### 0.1. Cele nadrzędne

1. **Maksymalna wydajność:** minimalizacja opóźnienia, narzutu dispatchu, kopiowania danych, zimnego startu i niepotrzebnych transferów; pomiar p50/p95/p99, przepustowości, tokens/s, pamięci, energii i kosztu jednostkowego.
2. **Skalowanie poziome i pionowe:** od telefonu/Termux i pojedynczego komputera po VPS, wiele serwerów, GPU/NPU oraz rozproszony magazyn.
3. **Wykorzystanie całego dostępnego sprzętu:** CPU, RAM, GPU, VRAM, NPU, dyski, sieć i cache — tylko na podstawie rzeczywistych pomiarów albo jawnie oznaczonych deklaracji.
4. **Obsługa modeli:** lokalne i zdalne LLM, VLM, embedding, rerankery, ASR/TTS, generowanie obrazu/wideo, modele naukowe i modele własne; bez fałszywych deklaracji aktywnej integracji.
5. **Super-Brain:** infrastruktura dla bardzo dużych wag, ich pozyskiwania, walidacji, shardowania, przechowywania, aktualizacji, odtwarzania i rozproszonego wykonania.
6. **SMBv:** autorska warstwa wielodyskowego i wielowęzłowego magazynu, a nie tylko planer pojemności lub nowy protokół sieciowy.
7. **Odporność:** offline-first, idempotencja, retry z ograniczeniami, fencing, quorum tam, gdzie jest wymagane, replikacja, naprawa, snapshoty, backup i kontrolowany failover.
8. **Bezpieczeństwo:** zero-trust, najmniejsze uprawnienia, izolacja tenantów i zadań, poufność danych, kontrola egressu, podpisy, audyt i bezpieczne odzyskiwanie.
9. **Ekonomia:** priorytet dla open source, lokalnych zasobów i legalnie dostępnych bezpłatnych planów; twarde limity kosztów i brak domyślnego uruchamiania operacji płatnych.
10. **Integracja ekosystemu:** Server jako wspólna infrastruktura dla repozytoriów, bez przejmowania ich domenowej odpowiedzialności i bez kopiowania ich kodu.
11. **Autorskie technologie:** rozwój własnych rozwiązań ponad obecne ograniczenia wydajności i skali, ale wyłącznie z mierzalną przewagą, powtarzalnymi benchmarkami i uczciwym opisem ograniczeń.
12. **Samodoskonalenie pod kontrolą:** agenci mogą analizować, proponować, testować i przygotowywać zmiany; publikacja, migracje danych i operacje destrukcyjne pozostają objęte jawnymi bramkami.

### 0.2. Kryterium „absolutnego maksimum”

„Przekraczać granice” oznacza maksymalizować mierzalne właściwości systemu, a nie obiecywać niemożliwą wydajność, darmową infrastrukturę lub nieistniejące wagi. Każda autorska optymalizacja musi mieć:
- hipotezę i model kosztu;
- punkt odniesienia (baseline);
- implementację referencyjną;
- testy poprawności i bezpieczeństwa;
- benchmark na zdefiniowanym sprzęcie;
- analizę pamięci, CPU/GPU/NPU, transferu i energii;
- wynik p50/p95/p99 oraz throughput;
- regresję jakości i kompatybilności;
- możliwość wycofania zmiany.

Optymalizacja, która poprawia średnią, ale pogarsza ogon p99, bezpieczeństwo, trwałość danych lub poprawność, nie jest automatycznie ulepszeniem.

### 0.3. Pełna specyfikacja Server Ultra 2026–2032 — integracja zakresu U1–U7 i modułów 5–15

Ta sekcja włącza do nadrzędnej Roadmapy zakres specyfikacji „SERVER ULTRA — Kompleksowa specyfikacja architektury, modułów, etapów i planu rozwoju 2026–2032” przekazanej 2026-12-22. Nie tworzy nowego, równoległego TOR-u. Wymagania są przypisane do istniejących TOR A–N, przekrojowych bramek z rozdziału 4 i kamieni milowych z rozdziału 6. Szczegóły poniżej są wymaganiami docelowymi, a nie deklaracją implementacji.

#### 0.3.1. Docelowy układ platformy

Server Ultra obejmuje wspólnie zarządzane warstwy:
1. Ekosystem: Universal Brain, Universal Agent Infrastructure, Omnitemporal Memory, Mobile Agent Supreme i Game Mind Server.
2. Inteligencja: Super-Brain, Weight Fabric, Distributed Runtime, Universal Tensor Engine i APEX-TWIN v2.
3. Wykonanie: Model Mesh, Universal Compute Fabric, SMBv, OmegaResourceArbiter, Hybrid Dispatch i Autonomous Scheduler.
4. Infrastruktura: OMEGA-X, Docker/OCI Runtime, lokalne węzły, VPS, Hetzner, storage i networking.
5. Zaufanie: Distributed Authority, mTLS Gateway, kryptograficzny Root of Trust, Security Gates, HA i Failover.

Warstwy muszą współdzielić wersjonowane kontrakty, tożsamość zadań, polityki dostępu, telemetrię, audyt i procedury recovery. Obowiązują zasady hardware-agnostic, runtime-agnostic, distributed-by-design, local-first, hybrid execution, storage-independent, fail-safe, observable, low-cost i extensible. Lokalny węzeł musi zachować użyteczność bez VPS; płatne zasoby wymagają jawnego budżetu i autoryzacji.

#### 0.3.2. Główna ścieżka U1–U7

| Etap | Powiązanie z TOR | Wymagany rezultat i warunek zamknięcia |
|---|---|---|
| U1 — Model Mesh | B | Wspólny runtime/kontrakt modeli, rejestr, adaptery, capability discovery, lifecycle, routing, streaming, równoległość, fallback, telemetria, pinning wersji i obsługa lokalna/zdalna. Odbiór: co najmniej dwa różne runtime'y przez ten sam interfejs, testy awarii, izolacji i pomiary TTFT/tokens/s/pamięci. |
| U2 — Universal Compute Fabric | C | Wspólny inventory i sterowanie CPU/GPU/NPU/RAM/VRAM/storage/network oraz węzłami neuromorficznymi; scheduler, dynamic allocation, arbitration, telemetry, thermal/power/memory manager i distributed execution. Odbiór obejmuje konflikty, przeciążenia, utratę urządzenia i porównanie prognoz z pomiarem. |
| U3 — SMBv Distributed Storage | D oraz A | Działająca usługa z control plane i data plane, wielodyskowym namespace, wolumenami, wieloma backendami, CAS/Merkle, replikacją, naprawą, shardowaniem, cache, kompresją, deduplikacją, szyfrowaniem, failure domains i recovery. Planer pojemności nie spełnia U3. |
| U4 — Super-Brain: architektura i rzeczywiste wagi | E | Zdefiniowana topologia modelu, pipeline treningu/walidacji, rzeczywiste i pochodzące z audytowalnego procesu wagi, OWF, Weight Fabric, sharding, loader, tensor engine, kwantyzacja, checkpointy i historia ewolucji. Specyfikacja/operator referencyjny nie spełnia U4. |
| U5 — Super-Brain Distributed Runtime | F | Rzeczywista rozproszona inferencja: tensor/pipeline parallelism, Distributed KV Cache, Memory Tiering, Expert Routing, synchronizacja, recovery, checkpoint manager i cyfrowy fallback. |
| U6 — APEX-TWIN v2 | M oraz 4 | Środowisko eksperymentalne do symulacji infrastruktury, zasobów, obciążeń, storage, awarii, sieci, termiki i energii; kwalifikacja schedulerów, PHASESHIFT i APEX-HRL. Symulacja nie zastępuje testu fizycznego sprzętu. |
| U7 — Integracja ekosystemu i wydanie | H–L, A, 4 | Rzeczywiste kontrakty/API/runtime'y repozytoriów, integracja pamięci, modeli, storage, agentów i urządzeń; testy E2E, HA/failover, bezpieczeństwo, dokumentacja, release gates, podpisane artefakty i rollback. Sam katalog repozytoriów nie spełnia U7. |

U1→U2→U3→U4→U5 jest ciągiem zależności technicznych. U6 i badania R&D mogą rozwijać się równolegle, ale nie zastępują bramek bazowej platformy. U7 zamyka integrację dopiero po uzyskaniu dowodów dla rzeczywistych kontraktów i wykonania.

#### 0.3.3. Moduły 5–15 — przypisanie do istniejących TOR-ów

| Moduł | Zakres wymagany w Roadmapie | TOR |
|---|---|---|
| 5. Super-Brain Runtime | Weight Fabric, Weight Sharding Engine, Dynamic Weight Loader, Universal Tensor Engine, Distributed KV Cache, Memory Tiering, Expert Routing, Checkpoint Manager, Model Evolution Engine, tensor parallelism i fallback | E–F |
| 6. SMBv Distributed Storage | Wielodyskowy storage, CAS/Merkle, replikacja, shardowanie, namespace, wolumeny, kompresja/deduplikacja, integralność, szyfrowanie i failure domains | A, D |
| 7. Universal Compute Fabric | CPU/GPU/NPU, neuromorphic nodes, scheduler, resource arbiter, telemetry, dynamic allocation, energia, termika i distributed execution | C |
| 8. OmegaResourceArbiter i Hybrid Dispatch | Rozdzielone odpowiedzialności: Compute Fabric odkrywa/udostępnia zasoby; Arbiter wybiera; Scheduler planuje; Dispatch wykonuje. Routing lokalny CPU/GPU/NPU, lokalny runtime, VPS, klaster i opcjonalny backend neuromorficzny | A, C |
| 9. Universal Agent Infrastructure | Rejestr agentów, lifecycle, izolacja, uprawnienia, narzędzia, komunikacja, delegowanie, kontrola, obserwowalność i recovery | H |
| 10. Omnitemporal Memory Integration | Pamięć kontekstowa/epizodyczna/semantyczna, historia, czas, pochodzenie, indeksy, synchronizacja, konflikty, retencja i recovery; odrębny kontrakt od KV Cache | I |
| 11. Wszystkie repozytoria i runtime'y | Dla każdego repo: identyfikator, właściciel, wersja kontraktu, zależności, API/runtime, uruchomienie, konfiguracja, polityka, testy, health, telemetria, aktualizacja i rollback | L |
| 12. Mobile Agent Supreme | Android edge, wykrywanie urządzeń, zasoby CPU/GPU/NPU, zadania lokalne/zdalne, modele, synchronizacja, uprawnienia, audyt, offline queue i wznowienie | J, H |
| 13. Game Mind Server Integration | Unity/Unreal/Godot, pipeline produkcji, buildy, assety, testy, środowiska, agenci, LLM, CPU/GPU i SMBv | K, B, C, D, H |
| 14. APEX-TWIN i autorskie technologie | APEX-TWIN v2, APEX-HRL v1, PHASESHIFT, kompresja, routing, scheduler, neuromorfika, pamięci i PQC — z dowodami i benchmarkami | M, 4 |
| 15. HA, bezpieczeństwo, wydajność i kwalifikacja | HA/failover, Distributed Authority, mTLS, tożsamość, szyfrowanie, klucze, Security/Release Gates, monitoring, redakcja logów, testy obciążenia/awarii/współbieżności, rollback | A, 4 |

#### 0.3.4. SMBv — wymagania kompletnej usługi

SMBv jest autorską warstwą storage, nie synonimem udziałów SMB. Zachować i rozbudowywać istniejący fundament OMEGA-X: CAS, Merkle, podpisywane Ed25519 receipts, fencing, trwałą kolejkę SQLite, worker, retry/lease, repair missing-only oraz dostęp SMB2/3, SFTP, WebDAV i FTPS. Nie przepisywać istniejących mechanizmów bez audytu kontraktów i uzasadnienia.

Docelowy podział:
- Storage Control Plane, Storage Data Plane i Storage Registry;
- Virtual Namespace i Virtual Volume Manager;
- CAS Engine i Merkle Integrity Engine;
- Replication Manager, Repair Engine, Sharding Engine i Recovery Manager;
- Compression Engine, Deduplication Engine i Cache Manager;
- Encryption Manager, Failure Domain Manager i Checkpoint Storage.

Dynamiczne dołączanie Dysku 1, Dysku 2, kolejnych dysków, VPS i innych węzłów wymaga identyfikacji, pomiaru, health/latency/capacity, polityki placement, rebalance oraz bezpiecznego wycofania. Przepływ CAS obejmuje hash, chunking, manifest, Merkle root, zapis, receipt, weryfikację replik i naprawę. Integralność (hash/Merkle) jest odrębna od autentyczności (podpis).

Jawnie definiować quorum, RPO/RTO, minimalną liczbę replik, synchroniczność/asynchroniczność, okno niedostępności i zachowanie przy utracie domeny awarii. Kompresja ma być adaptacyjna dla wag, checkpointów, tensorów, historii, pamięci agentów, transportu i shardów; benchmark musi mierzyć ratio, czas, CPU/GPU, RAM, transfer i koszt odtworzenia. Rclone Crypt może być adapterem szyfrowania, Rclone Union — warstwą łączenia widoków; żaden nie zastępuje CAS, transakcyjności, replikacji ani recovery SMBv.

#### 0.3.5. Lokalny OMEGA-X i infrastruktura hybrydowa

Wspierać lokalny OMEGA-X, GGUF, mmap, llama-server pod adresem loopback `127.0.0.1:8082`, lokalny CPU/GPU/storage/cache i pracę offline. Adres loopback nie może być wystawiany bezpośrednio do sieci publicznej. Zdalna warstwa może wykorzystywać Hetzner/VPS, Docker Runtime, Coolify, Rclone Crypt/Union oraz kolejne dyski, ale obecność usługi lub nazwy dostawcy nie jest dowodem dostępności zasobów. OmegaResourceArbiter wybiera lokalne/zdalne wykonanie na podstawie pomiarów, prywatności, kosztu i dostępności.

#### 0.3.6. Super-Brain Weight Fabric i runtime

OWF (OMEGA Weight Format) musi definiować identyfikator i wersję modelu, architekturę, tensor descriptors, dtype, kwantyzację, layout i lokalizację shardów, indeksy, manifest, checksumy/Merkle, metadane sprzętu, wymagania runtime, kompatybilność, lineage i podpis artefaktów. Wspierać kontrolowaną konwersję do/z formatów referencyjnych.

Weight Sharding Engine ma dzielić i rozmieszczać wagi, uwzględniając pamięć, przepustowość, replikację, integralność, rebalance i utratę węzła. Dynamic Weight Loader ma pobierać tylko potrzebne shardy, wykorzystywać cache, kontrolować pamięć i integralność, wyładowywać nieużywane fragmenty oraz wznawiać przerwane transfery. Universal Tensor Engine obejmuje reprezentację tensorów, operatory, planowanie, fuzję, precyzje, kwantyzację, delegowanie CPU/GPU/NPU/neuromorficzne, profilowanie i fallback.

Distributed KV Cache ma jawne partycjonowanie, współdzielenie, eviction, wersjonowanie sesji, izolację i recovery; należy mierzyć, czy transfer cache nie kosztuje więcej niż ponowne obliczenie. Memory Tiering obejmuje L0 rejestry/pamięć akceleratora, L1 VRAM, L2 RAM, L3 NVMe/SSD, L4 lokalny SMBv i L5 zdalny SMBv/VPS. Expert Routing obejmuje rejestr, lokalizację, load balancing, cache, dostępność, ograniczanie transferu i fallback. Checkpoint Manager i Model Evolution Engine zapewniają odtwarzalne checkpointy, wznowienie, wersjonowanie, walidację, regresję i historię zmian.

Nie wolno deklarować istnienia wag Super-Brain bez rzeczywistych artefaktów, ich pochodzenia, walidacji i odtwarzalnego pipeline'u. Sama specyfikacja, shard planner lub operator referencyjny nie zamykają U4/U5.

#### 0.3.7. Neuromorficzne R&D — osadzenie w C/D/E/F/G/M

- **C / Compute Fabric:** Neuromorphic Compute Nodes jako zasoby widoczne dla schedulera, z opisem ograniczeń fizycznych, energii i temperatury.
- **D / SMBv:** NVM, trwałość danych, wear-aware storage, checkpointy i recovery; SMBv nie jest pamięcią neuronów o nanosekundowej latencji.
- **E / Weight Fabric:** szybkie ślady plastyczności i progowa konsolidacja; WriteBudgetScheduler, WearAwareMapper, RetentionManager i kontrola trwałości.
- **F / Distributed Runtime:** PyNN-X/NIR-HW, SNNRuntime, AERRouter, CiMPlanner, Calix-X oraz cyfrowy fallback.
- **G / Universal Brain/DINT:** DINTBridge i translacja reprezentacji, stanów, danych oraz kalibracji.
- **M / APEX-TWIN/R&D:** RAMXEED-X, HZO/HZAO, OxRAM/FTJ, AlScN/SiC, Dual-PUF, PQC i badania sprzętowe.

PyNN-X jest warstwą kompilacji, optymalizacji i mapowania modeli neuronowych; NIR jest kompatybilną reprezentacją pośrednią, nie gotowym runtime'em. Uwzględnić LIF, AdEx, Izhikevich, Hodgkin–Huxley, źródła spike'ów i geometrie, gdy są obsługiwane przez kontrakt. CiM wymaga osobnego raportowania dokładności, szumu, ADC/DAC, kalibracji, dryftu, energii, latencji i trwałości.

Zachować kierunek badawczy: HZO/HZAO — szybkie stany/ślady uczenia; OxRAM/FTJ — progowa konsolidacja wag. Nie traktować go jako potwierdzonej przewagi produkcyjnej bez porównawczych pomiarów urządzeń i macierzy. Calix-X odpowiada za kalibrację, pomiar charakterystyk, korekcję błędów, szumu i dryftu. WriteBudgetScheduler liczy i rozdziela zapisy, prognozuje zużycie, równoważy wear i chroni poprawność wag. WearAwareMapper mapuje wagi z uwzględnieniem stanu komórek.

Zero-Key Post-Quantum Root of Trust rozdziela role: Dual-PUF — fizycznie związana tożsamość urządzenia; ML-KEM — ustanawianie sekretu; ML-DSA — podpisy; Secure Boot — łańcuch uruchomienia; Weight Integrity — integralność wag; Key Management — cykl życia kluczy. PUF nie zastępuje kryptografii, a KEM nie zastępuje podpisu. Testować side-channel i fault injection.

Trzy domeny termiczne pozostają odrębne: analogowa; deterministyczna elektronika wysokotemperaturowa; eksperymentalna AlScN/SiC. Wartości temperatur i parametry materiałowe są celami badawczymi, dopóki nie ma pomiarów i kwalifikacji. AlScN/SiC nie utożsamiać z możliwością integracji ze standardową logiką CMOS. Energy Harvesting/Normally-Off AI musi oddzielać zachowanie danych nieulotnych od poprawnego wznowienia pełnego stanu obliczeń po brownout/power loss.

#### 0.3.8. Universal Brain, agenci, urządzenia i Game Mind

Universal Brain/DINT wykorzystuje Model Mesh, Universal Tensor Engine i Universal Agent Infrastructure; nie tworzy konkurencyjnych, dublujących je silników. Universal Agent Infrastructure dostarcza rejestr agentów, lifecycle, izolację, uprawnienia, narzędzia, delegowanie, kontrolę wykonania, obserwowalność i recovery. Omnitemporal Memory zachowuje odrębność od KV Cache i obejmuje pochodzenie, znaczniki czasu, konflikty, retencję oraz odzyskiwanie.

Mobile Agent Supreme jest częścią Universal Agent Infrastructure: wykrywa urządzenia Android, mierzy ich możliwości, wykonuje zadania lokalne/zdalne, synchronizuje modele i stan, działa offline z kolejką i wznowieniem, a każda operacja ma ograniczone uprawnienia i audyt. Game Mind Server integruje Unity, Unreal i Godot, build pipeline, assety, testy, środowiska, agentów i LLM, przydział CPU/GPU oraz SMBv dla dużych danych.

#### 0.3.9. APEX-TWIN v2, APEX-HRL v1, PHASESHIFT i kompresja

APEX-TWIN v2 ma modelować zasoby, sieć, storage, obciążenia, awarie, termikę i energię oraz służyć do testowania schedulerów, PHASESHIFT i wariantów architektury. Nie zastępuje testów na rzeczywistym sprzęcie. APEX-HRL v1 wymaga osobnej definicji celu, wejść, modelu, kontraktów, funkcji optymalizacji, adaptacji, ograniczeń i benchmarków; nie przypisywać mu nieudokumentowanych rezultatów. PHASESHIFT wymaga formalnego opisu stanów, warunków przejścia, synchronizacji, ograniczeń, awarii, rollbacku i dowodów poprawności.

Własne algorytmy kompresji obejmują wagi, checkpointy, tensory, dane historyczne, pamięć agentów, transport i shardy. Każdy porównywać na identycznych danych z baseline'em, mierząc czas, ratio, pamięć, CPU/GPU, transfer, poprawność rekonstrukcji i wpływ na p95/p99.

#### 0.3.10. Fazy docelowe 2026–2032

| Rok | Priorytet planistyczny |
|---|---|
| 2026 | U1, U2, lokalny OMEGA-X, llama-server/GGUF, pierwszy Hybrid Dispatch, fundament CAS/SMBv, Distributed Authority/mTLS, inwentaryzacja repozytoriów |
| 2027 | U3, U4, OWF, sharding, loader, pipeline treningu/walidacji, checkpointy i pierwsze rozproszone obciążenia |
| 2028 | U5, Universal Tensor Engine, tensor parallelism, Distributed KV Cache, Expert Routing, Memory Tiering, Universal Brain/DINT i Universal Agent Infrastructure |
| 2029 | Omnitemporal Memory, Mobile Agent Supreme, Game Mind Server, Unity/Unreal/Godot, integracja repozytoriów, APEX-TWIN v2 i APEX-HRL v1 |
| 2030 | PyNN-X, NIR-HW, SNNRuntime, CiM, Calix-X, WriteBudgetScheduler, WearAwareMapper i badania HZO/HZAO oraz OxRAM/FTJ |
| 2031 | Dual-PUF, Root of Trust, ML-KEM, ML-DSA, AlScN/SiC, Energy Harvesting, Normally-Off AI i kwalifikacja domen termicznych |
| 2032 | Pełna integracja, rozproszony Super-Brain, dojrzałe SMBv/Compute Fabric/Universal Brain, HA/failover, kwalifikacja i wydanie docelowe |

Daty są celami planistycznymi, nie obietnicą dostępności laboratoriów, PDK, foundry, prototypów ani fizycznego krzemu. R&D sprzętowe nie może blokować użytecznego cyfrowego wydania bazowego.

#### 0.3.11. Kryteria akceptacji i blokady

Każdy moduł przechodzi kolejno:
- L1 Specification — kompletna specyfikacja i kontrakty;
- L2 Implementation — działający kod;
- L3 Verification — testy jednostkowe i integracyjne;
- L4 Qualification — obciążenie, awarie, bezpieczeństwo i sprzęt, jeśli dotyczy;
- L5 Production — wdrożenie, monitoring, SLO i rollback.

Obowiązkowe scenariusze obejmują adaptery/streaming/fallback; dynamiczne zasoby i utratę urządzenia; integralność/replikację/awarie dysków i węzłów; walidację wag/tensorów/checkpointów; komunikację i utratę węzła runtime'u; izolację/uprawnienia/idempotencję agentów; oraz szum/kalibrację/wear/temperaturę/energię neuromorfiki. Mierzyć p50/p95/p99, TTFT, tokens/s, IOPS, MB/s, utilization, RAM/VRAM, KV hit ratio, RPO/RTO, recovery time, energię, throttling i memory overhead. Nie wpisywać progów ani wyników bez baseline'u i dowodu.

Symulacje muszą obejmować odłączenie dysku/VPS/sieci, restart kontenera, awarię schedulera/lidera, konflikt, niekompletny zapis, uszkodzony shard, OOM, przegrzanie, zanik zasilania i wznowienie. CI ma działać również lokalnie, niezależnie od GitHub Actions, z testami regresji, podpisywaniem artefaktów, kontrolą zależności, powtarzalnymi buildami, kontrolowanym deploymentem i rollbackiem.

#### 0.3.12. Rejestr decyzji architektonicznych

| ID | Decyzja |
|---|---|
| ADR-SU-01 | HZO/HZAO — szybkie stany i ślady uczenia; status badawczy do czasu pomiarów |
| ADR-SU-02 | OxRAM/FTJ — progowa konsolidacja wag; status badawczy do czasu pomiarów |
| ADR-SU-03 | PyNN-X — wspólna reprezentacja/kompilacja; NIR pozostaje IR, nie runtime'em |
| ADR-SU-04 | Super-Brain ma opcjonalny backend neuromorficzny i obowiązkowy cyfrowy fallback |
| ADR-SU-05 | SMBv przechowuje modele, wagi, shardy, checkpointy i historię, nie pamięć neuronów o nanosekundowej latencji |
| ADR-SU-06 | AlScN/SiC jest osobną domeną materiałowo-sprzętową, nie deklaracją integracji CMOS |
| ADR-SU-07 | Dual-PUF i PQC pełnią rozdzielone role w łańcuchu zaufania |
| ADR-SU-08 | OMEGA-X jest rozbudowywany, nie przepisywany od zera |
| ADR-SU-09 | Lokalny OMEGA-X współpracuje z VPS, zachowując local-first/offline |
| ADR-SU-10 | Wszystkie repozytoria integrują się przez wersjonowane kontrakty, nie przez kopiowanie kodu |
| ADR-SU-11 | Bazowy Server Ultra musi działać bez własnego sprzętu neuromorficznego |

#### 0.3.13. Otwarte rozstrzygnięcia

Do dalszego rozwoju pozostają: pełna lista runtime'ów/adapterów; kompletna specyfikacja OWF; architektura, skala wag, dane i pipeline Super-Brain; quorum/spójność/replikacja SMBv; tensor/pipeline partitioning; model spójności KV Cache; inventory urządzeń i sterowników; funkcja kosztu OmegaResourceArbiter; zakres modeli APEX-TWIN; definicja APEX-HRL i PHASESHIFT; kontrakt PyNN-X/NIR; model kalibracji Calix-X; dane i architektura RAMXEED-X; Dual-PUF i threat model; kwalifikacja AlScN/SiC; bilans Energy Harvesting; oraz rzeczywisty budżet infrastruktury. Każde rozstrzygnięcie ma otrzymać ADR, właściciela, zależności, test i dowód.

## 1. Stan bazowy i zasady interpretacji postępu

### 1.1. Potwierdzony snapshot drzewa

Snapshot bazowy inwentaryzacji M0 został pobrany z `main` przy commit `61933595d9e64aecab94c322970becb407596638` i obiekcie drzewa Git `23424accc42f60aaa9010183fbab0c9f6e8c1747` (`truncated=false`). W tym snapshotcie drzewo zawiera **387 wpisów: 371 plików i 16 katalogów**: 63 wpisy `atlas/`, 73 `docs/`, 128 `tests/`, 28 `reports/`, 26 `tools/`, 20 `vps/`, 14 `termux/`, 7 `catalog/`, 3 `cloud/`, 5 `examples/`, 1 `samples/`, 1 `scripts/` i 18 wpisów w katalogu głównym. Łącznie wykryto 228 plików Python: 63 w `atlas/`, 128 w `tests/`, 24 w `tools/`, 10 w `termux/`, 2 w `vps/` i 1 w `scripts/`. Są to liczby przypięte do historycznego snapshotu, nie liczniki pokrycia funkcjonalnego. Skaner `tools/repository_inventory.py` analizuje AST, importy, publiczne symbole, CLI/API, testy, pliki dokumentacji/konfiguracji oraz identyfikatory schematów z lokalizacjami plik/linia. W repo znajduje się 23 testy skanera; ich definicje są zapisane, ale nie zostały uruchomione na najnowszym źródle. Starszy harness 15/15 dotyczył wcześniejszego analizatora sprzed ekstrakcji schema IDs i późniejszych zmian CLI/API/path, więc nie jest dowodem dla aktualnej wersji. Pełny indeks nadal nie został wygenerowany na czystym checkoutcie. Powiązane artefakty: [rejestr kontraktów](SERVER_ULTRA_CONTRACT_REGISTER_2026-12-22.md), [macierz M0](SERVER_ULTRA_M0_TRACEABILITY_2026-12-22.md) i [raport inwentaryzacji](../reports/SERVER_ULTRA_M0_INVENTORY_2026-12-22.md). Pełny verifier i fingerprint pozostają BLOCKED/NOT_RUN. Threat model otrzymał uzupełnienie o granice modułów i ryzyka resztkowe. To snapshot bazowy audytu, a nie deklaracja ukończenia M0.

**Przypięty snapshot źródeł M0 zweryfikowany 2026-12-23:** commit `d4895bbd63da140684e1cb11bae134c9385e0b71`, `git tree truncated=false`, **388 wpisów: 372 pliki i 16 katalogów**; w tym 228 plików Python, 128 testowych, 100 pozatestowych modułów Python, 73 pliki w `docs/` i 29 w `reports/`. Ręczny [indeks symboli i importów](../reports/SERVER_ULTRA_M0_SYMBOL_INDEX_2026-12-23.md) obejmuje wszystkie 100 pozatestowych modułów; 100/100 zapisanych blob SHA porównano z drzewem tego snapshotu i nie stwierdzono rozbieżności. Indeks z poprawionym stosem zakresów wykrył 879 publicznych nazw deklaracji, 1 131 referencji importów, 61 plików z sygnałami CLI i 0 dekoratorów tras HTTP. Jest to ekstrakcja tekstowa, nie wynik AST i nie dowód pokrycia; dynamiczne deklaracje oraz importy pozostają poza tym indeksem. Liczniki folderów w pełnym drzewie: `atlas/` 63, `catalog/` 7, `cloud/` 3, `docs/` 73, `examples/` 5, `reports/` 29, `samples/` 1, `scripts/` 1, `termux/` 14, `tests/` 128, `tools/` 26, `vps/` 20 i 18 wpisów katalogu głównego.


Repozytorium zawiera już istotne moduły, w szczególności:
- OMEGA-X / ATLAS: `atlas/cli.py`, `planner.py`, `scheduler.py`, `dispatch.py`, `dispatch_worker.py`, `execution.py`, `runner.py`;
- bezpieczeństwo i autorytet: `distributed_authority.py`, `authority_checkpoint.py`, `edge_enrollment.py`, `egress_gate.py`, `export_policy.py`, `secure_fabric.py`, `runtime_gate.py`;
- zasoby i obliczenia: `capacity_fabric.py`, `gpu_fabric.py`, `workload_opt.py`, `locality_advisor.py`, `provider_registry.py`, `mesh.py`;
- dane: `merkle.py`, `replication.py`, `replication_mesh.py`, `replication_queue.py`, `replication_worker.py`, `replication_receipt.py`, `replica_gateway.py`, `storage_fabric.py`, `storage_cache.py`, `storage_recovery.py`, `storage_snapshot.py`, `global_namespace.py`, `erasure_archive.py`, `pooled_archive.py`, `reed_solomon.py`;
- modele i mózg: `super_brain.py`, `neuro_model.py`, `neuro_executor.py`, `dint_calibration.py`, `dint_routing.py`, `modality_contracts.py`, `multimodal.py`, `virtual_model.py`, `llama_job.py`, `hcp_connectome.py`, `hcp_spectral.py`, `hcp_artifacts.py`;
- operacje: `failover.py`, `ha_authority.py`, `ha_checkpoint.py`, `phaselease.py`, `phaseshift.py`, `recovery.py`, `ransomware_recovery.py`, `quota_ledger.py`.

To jest istniejąca baza do audytu i rozbudowy. Samo występowanie modułu nie dowodzi jego kompletności, gotowości produkcyjnej ani przejścia testów. Wszelkie historyczne wyniki należy wiązać z konkretnym commit SHA, poleceniem, środowiskiem i artefaktem raportu.

### 1.2. Jednoznaczne statusy

Każdy element roadmapy, moduł, adapter, wdrożenie i dowód musi używać następujących statusów:

| Status | Znaczenie |
|---|---|
| `IMPLEMENTED_SOURCE` | Kod znajduje się w repozytorium; nie przesądza o testach. |
| `TESTED_LOCAL` | Test wykonano lokalnie na wskazanym commicie i zapisano wynik. |
| `INTEGRATION_TESTED` | Potwierdzono współpracę co najmniej dwóch rzeczywistych modułów/adapterów. |
| `SIMULATED` | Przeszła symulacja; nie jest to dowód działania fizycznego runtime'u. |
| `HARDWARE_QUALIFIED` | Test na wskazanym, zidentyfikowanym urządzeniu i stosie sterowników. |
| `PRODUCTION_QUALIFIED` | Przeszły wszystkie bramki operacyjne, bezpieczeństwa, odtwarzania i obciążenia. |
| `RESEARCH_ONLY` | Koncepcja lub eksperymentalna implementacja bez kwalifikacji produkcyjnej. |
| `BLOCKED` | Brak danych, sprzętu, licencji, uprawnień, źródła, środowiska lub zależności. |
| `NOT_RUN` | Test lub procedura istnieje, ale nie została wykonana. |
| `DEPRECATED` | Element wycofany formalnie z planem migracji; nie oznacza usunięcia bez autoryzacji. |

Nie wolno zamieniać `SIMULATED` na `TESTED_LOCAL`, `TESTED_LOCAL` na `HARDWARE_QUALIFIED` ani deklaracji operatora na atestację. Każda zmiana statusu wymaga dowodu.

### 1.3. Niezmienne ograniczenia repozytorium

- Pracować na istniejącej gałęzi `main`; nie tworzyć nowych branchy.
- Nie wykonywać force-push, resetów, czyszczenia historii ani nieautoryzowanych merge.
- Nie usuwać istniejących plików, danych, historii, modułów ani kontraktów.
- Przed zmianą odczytać istniejący plik, sprawdzić SHA i zależności; zmiany aktualizować sekwencyjnie.
- Zachować zgodność wsteczną albo dostarczyć wersjonowany adapter i ścieżkę migracji.
- Nie wprowadzać APK do repozytorium Server. Budowanie APK należy do właściwych projektów aplikacyjnych.
- Nie kopiować całych implementacji z innych repozytoriów; używać stabilnych API, CLI, adapterów i przypiętych wersji.
- Nie podłączać zdalnego modelu ani nie wysyłać danych bez jawnej polityki prywatności, egressu i zgody.
- Nie uruchamiać płatnych zasobów lub transferów bez budżetu, limitu i potwierdzonej autoryzacji.
- Nie ogłaszać ukończenia na podstawie dokumentacji, liczby plików, testów samych w sobie lub pojedynczego benchmarku.

## 2. Docelowa architektura logiczna

### 2.1. Warstwy platformy

| Warstwa | Odpowiedzialność | Główne istniejące/planowane elementy |
|---|---|---|
| Control Plane | Tożsamość węzłów, rejestry, polityki, konfiguracja, wersje, tenanty i workflow | OMEGA-X, ATLAS, Distributed Authority |
| Compute Plane | CPU/GPU/NPU, zasoby, kolejki, rezerwacje i dispatch | GPU Fabric, Capacity Fabric, Scheduler, Hybrid Dispatch |
| Model Plane | Modele, wagi, runtime'y, API i manifesty | Model Mesh, Provider Registry, llama.cpp/Ollama/vLLM adapters |
| Weight Plane | Wielkie wagi, shardy, checkpointy, cache i rozmieszczenie tensorów | Super-Brain Weight Fabric |
| Data Plane | Zadania, strumienie, wyniki, DAG, kolejki i transfery | Dispatch, Workers, Multimodal, CAS |
| Storage Plane | Wolumeny, namespace, CAS, replikacja, cache, odzyskiwanie i backup | SMBv, Storage Fabric, OMEGA-X Storage |
| Agent Plane | Agenci, narzędzia, uprawnienia, sandbox, pamięć i orkiestracja | Agent Runtime, Tool Registry, Workflow Engine |
| Memory Plane | Pamięć konwersacyjna, epizodyczna, semantyczna i temporalna | Omnitemporal Memory adapter, CAS, indexes |
| Security Plane | mTLS, polityki, sekrety, podpisy, izolacja i audyt | Secure Fabric, Egress Gate, Export Policy, PHASESHIFT |
| Observability Plane | Metryki, logi, ślady, zdarzenia, alerty i SLO | Telemetry, Audit, Reports, Benchmark Harness |

Warstwy komunikują się przez wersjonowane kontrakty i zdarzenia. Każde zadanie ma stabilny `request_id`, `tenant_id`, `idempotency_key`, `trace_id`, klasę prywatności, budżet zasobów, deadline, wymagania lokalizacji, wymagania integralności i wersję kontraktu.

### 2.2. Płaszczyzna sterowania i orkiestracji

Docelowe komponenty:
- **Server Control API:** stabilne API do rejestracji, planowania, uruchamiania, anulowania, statusu i pobierania wyników.
- **Node Identity & Enrollment:** kryptograficzna tożsamość każdego hosta i urządzenia, rotacja certyfikatów, odwołanie i re-enrollment.
- **Resource Registry:** jedno źródło prawdy o zasobach, lokalizacji, wieku pomiaru, dostępności, ograniczeniach, licencji i domenie awarii.
- **Policy Engine:** reguły prywatności, zaufania, kosztu, retencji, priorytetów i dopuszczalnych modeli.
- **Workflow/DAG Engine:** zależności, checkpointy, wznowienie, anulowanie, kompensacja i ślad wykonania.
- **Queue Manager:** priorytety, tenant fairness, backpressure, dead-letter queue, retry i ograniczenia współbieżności.
- **Scheduler/Dispatcher:** wybór lokalnego lub zdalnego węzła, rezerwacja, lease, fencing i finalny receipt.
- **Configuration/Feature Registry:** wersjonowane konfiguracje, kill-switch, canary i rollback.
- **Audit Ledger:** podpisany rejestr decyzji polityk, operacji na danych i wyników zadań.

Planowanie i wykonanie muszą być rozdzielone typami oraz uprawnieniami. Plan jest propozycją, rezerwacja jest osobną operacją, uruchomienie wymaga admission gate, a wynik wymaga zweryfikowanego receipt.

## 3. Główne tory rozwoju i kolejność realizacji

Poniższe tory opisują cały Server. Etapów nie wolno przeskakiwać, jeśli istnieje zależność bezpieczeństwa, integralności danych lub poprawności. Równoległe prace są dopuszczalne wyłącznie dla niezależnych komponentów i nie mogą omijać bramek poprzedzających.

### TOR A — Zachowanie i pełna integracja istniejącego OMEGA-X / ATLAS

**Cel:** przekształcić istniejące, rozbudowane moduły w jedną kwalifikowaną platformę wykonawczą, bez przepisywania ich od zera.

Zakres:
- zinwentaryzować wszystkie moduły `atlas/`, CLI, konfiguracje, narzędzia, runbooki, raporty i testy;
- odtworzyć graf zależności: importy, publiczne API, CLI, storage, kolejki, formaty danych, kontrakty i wersje;
- utworzyć macierz wymaganie → moduł → kontrakt → test → dowód → ograniczenie;
- ujednolicić identyfikatory węzłów, zadania, artefaktu, manifestu, lease i receipt;
- spiąć planner, scheduler, dispatch, worker, runtime gate, authority, checkpoint i recovery;
- wprowadzić wspólny lifecycle zadania: `CREATED → VALIDATED → ADMITTED → RESERVED → RUNNING → CHECKPOINTED → SUCCEEDED/FAILED/CANCELLED`;
- dodać deterministyczne odzyskiwanie stanu po restarcie i ochronę przed podwójnym wykonaniem;
- zachować odrębne kontrakty OMEGA-X v4.7/v5.x, storage track, PHASESHIFT i istniejące interfejsy;
- uporządkować wersjonowanie API i deprecations bez kasowania kompatybilnych ścieżek;
- połączyć audyt, podpisy, metryki i tracing przez wszystkie ścieżki wykonania.

**Bramka A:** pełny graf zależności, kontrakty publiczne i macierz śledzenia wymagań; brak niekontrolowanego podwójnego wykonania; wszystkie dotychczasowe krytyczne scenariusze regresji przechodzą na czystym checkout; dowody zawierają commit SHA i środowisko.

### TOR B — Universal Model Mesh (U1)

**Cel:** jedna bezpieczna, rozszerzalna warstwa dla wszystkich modeli i runtime'ów, zamiast listy nazw providerów.

#### B1. Kontrakt adaptera i Model Manifest
- Wersjonowany kontrakt: provider/model/runtime ID, API version, capabilities, locality, trust domain, privacy class, cost class, limity, timeout, cancellation, streaming, idempotency i retry semantics.
- Kanoniczny Model Manifest: źródło, immutable revision, SHA-256/Merkle, license/SPDX, lineage, tokenizer, format, quantization, tensor layout, context limit, wymagania RAM/VRAM/dysku, backend i dozwolone zastosowanie.
- Weryfikacja integralności przed załadowaniem i po cache fill; pinowanie digestów zamiast ruchomych tagów.
- Rozdzielenie modelu, wag, tokenizerów, adapterów LoRA, processorów i runtime'u.
- Jawne klasy: `FREE_LOCAL`, `FREE_TIER`, `PAID`, `UNKNOWN`, `LICENSE_BLOCKED`.

#### B2. Adaptery runtime — kolejność
1. llama.cpp / llama-server: lokalny HTTP i CLI, mmap, model pin, capabilities, streaming tokenów, cancel, health, bounded context i symulator.
2. Ollama: inventory, digest/tag pinning, lifecycle modelu, kolejka, concurrency, health i offline testy.
3. vLLM / OpenAI-compatible: allowlista endpointów, TLS/mTLS, auth redaction, limity tokenów, usage/cost, timeout, retry i jawna zgoda na remote data.
4. Hugging Face Transformers/Hub: lokalny cache, revision commit pin, gated-license checks, offline mode, blokada niejawnego downloadu, weryfikacja model card.
5. ONNX Runtime: dobór Execution Provider, pokrycie operatorów, diagnostyka fallbacków i ograniczenia tensorów.
6. Dalsze pluginy sprzętowe: MLX, ExecuTorch, Qualcomm QNN/Hexagon, Intel OpenVINO/Lava i inne — każde jako niezależny adapter kwalifikowany na rzeczywistym sprzęcie.
7. Multimodalne runtime'y: VLM, image, video, ASR, TTS, embedding, reranking i modele naukowe jako jawnie typowane zadania.

#### B3. Niezawodność adapterów
- State machine: `UNKNOWN/PROBING/READY/DEGRADED/OFFLINE/BLOCKED/ERROR`.
- Deadline propagation, bounded retries, exponential backoff+jitter, circuit breaker, rate limit i bulkhead.
- Retry wyłącznie dla operacji bezpiecznych lub z kluczem idempotencji.
- Streaming z backpressure i poprawnym anulowaniem.
- Cache modeli i rezultatów w CAS z TTL/licencją/pinem; atomowe staging i rollback.
- Ochrona przed SSRF, DNS rebinding, nieautoryzowanymi endpointami i wyciekiem kluczy.
- Testy adaptera dla offline, timeout, 429/5xx, błędnej odpowiedzi, cancel, stale pin, uszkodzonego artefaktu, wycieku sekretu i limitów kontekstu.

**Bramka B:** co najmniej dwa działające adaptery lokalne i jeden adapter remote opt-in przechodzące wspólny contract suite; pozostałe jawnie `NOT_IMPLEMENTED`. Działanie adaptera musi być poparte rzeczywistym uruchomieniem, nie samym mockiem.

### TOR C — Universal Compute Fabric i autonomiczny scheduler (U2)

**Cel:** połączyć zasoby telefonów, stacji roboczych, serwerów i chmur w kontrolowaną, mierzoną pulę obliczeniową.

#### C1. Resource Inventory
- CPU: architektura, rdzenie/wątki, NUMA, governor, obciążenie i dostępne limity.
- RAM: MemAvailable, cgroup limit, presja pamięci, swap/zram i rezerwa systemowa.
- GPU: vendor, model, PCI/UUID, VRAM, compute capability, MIG/vGPU/passthrough, driver/runtime i aktywna licencja.
- NPU: Qualcomm Hexagon/QNN, Apple Neural Engine, Intel NPU i inne — tylko przez wykryte SDK/driver i pomiary.
- Storage: typ dysku, mount, free/usable bytes, IOPS, throughput, latency, wear/health gdzie dostępne.
- Network: RTT, jitter, throughput, packet loss, MTU, bandwidth budget i zaufanie.
- Każde pole ma źródło i klasę dowodu: `REAL_MEASUREMENT`, `OS_ESTIMATE`, `DECLARED_CAPACITY`, `SIMULATED`.

#### C2. Planowanie i wykonanie
- Scheduler świadomy pamięci, VRAM, NUMA, lokalności danych, licencji, temperatury, energii i kosztu.
- Rezerwacje z lease i fencing; plan nie może być traktowany jako rezerwacja.
- Przydziały per tenant, weighted fair queuing, priorytety i preemption z checkpointem.
- Deadline-aware scheduling, batching, dynamiczne limity concurrency, load shedding i backpressure.
- Rozdział CPU/GPU/NPU i możliwość fallbacku bez naruszania polityki prywatności.
- Topologia klastra i odległość NUMA/PCIe/NVLink/InfiniBand/Ethernet; transfer ma być kosztem planu.
- Job DAG: lokalne kroki, zdalne kroki, dane wejściowe/wyjściowe, retry, checkpoint i wznowienie.
- Resource Arbiter: centralne rozstrzyganie konfliktów między LLM, multimodalnym generowaniem, storage, backupem i agentami.

#### C3. Benchmarki i metryki
- p50/p95/p99 czasu kolejki, admission, cold start, time-to-first-token i end-to-end.
- tokens/s, requests/s, jobs/s, batch efficiency i utilization.
- RAM/VRAM peak, fragmentation, OOM, transfer bytes, disk IOPS/latency i network throughput.
- Energia/temperatura/throttling na urządzeniach, jeśli istnieją wiarygodne czujniki.
- Koszt na zadanie/token/GB, wraz z jawnie oznaczoną klasą kosztu.
- Porównanie planu z wykonaniem: predicted vs observed, błąd kalibracji oraz automatyczne odrzucanie niewiarygodnych inventory.

#### C4. Neuromorphic Compute Nodes i heterogeniczne domeny energii/temperatury
- Dodać neuromorphic/SNN/CiM jako osobny typ węzła Compute Fabric, z capability manifestem opisującym typ pamięci, modele neuronów, precision, AER, przepustowość, thermal envelope, power states, endurance i wersję kalibracji.
- Rozdzielić rzeczywisty sprzęt, emulację i symulację: `HARDWARE_MEASURED`, `EMULATED`, `SIMULATED`, `DECLARED`. Scheduler nie może traktować profilu symulowanego jak dostępnego urządzenia.
- Resource Arbiter ma uwzględniać energię per inference/update/checkpoint, brownout risk, temperaturę, throttling, wear budget, lokalność danych i koszt transferu.
- Wprowadzić trzy niezależne domeny termiczne: analog/ultra-low-power (orientacyjny target do +105°C), kwalifikowana domena cyfrowa (target +150/+175°C zależny od procesu) oraz odseparowany AlScN/SiC extreme vault (target do +600°C wyłącznie dla właściwego chipa i materiałów). Temperatury te są celami badawczymi, nie gwarancją pracy całego systemu.
- Obsłużyć energy harvesting (RF, piezo/TENG, termoelektryczny, PV) tylko wtedy, gdy źródło jest realnie dostępne i zmierzone dla urządzenia; przy niedoborze energii ograniczać QoS i bezpiecznie checkpointować.
- Utrata sensora temperatury/energii, przekroczenie limitu, wyczerpanie endurance lub brak wiarygodnej telemetrii muszą prowadzić do fail-safe/odrzucenia admission.
- Symulatory mają modelować PVT, Monte Carlo, szum, dryft, brownout, link faults, NoC congestion i awarie urządzeń; wynik pozostaje SIMULATED.


**Bramka C:** podpisany/pinned snapshot telemetry, poprawne rezerwacje, testy współbieżności, preemption, crash recovery i fault injection; profile urządzeń oparte na pomiarach. Samo wskazanie GPU/NPU w JSON nie kwalifikuje urządzenia.

### TOR D — SMBv Distributed Storage i OMEGA-X Storage (U3)

**Cel:** rozwinąć istniejące CAS/SMB/replication/storage moduły w rozproszony, wielodyskowy i wielowęzłowy system danych oraz wag.

#### D1. Warstwa logiczna SMBv
- Jedna globalna przestrzeń nazw, niezależna od fizycznych ścieżek i dostawców.
- Wirtualne wolumeny łączące SSD/HDD/NVMe/USB, dyski serwerów, lokalny storage i legalnie używane storage backends.
- Rejestr urządzeń, pojemności, failure domains, regionów, właściciela, szyfrowania i health.
- Automatyczne tiering: hot (VRAM/RAM/NVMe), warm (SSD), cold (HDD/archive), remote (autoryzowany provider).
- Placement i rebalancing z uwzględnieniem dostępnej pojemności, rezerwy, kosztów transferu, opóźnienia i ryzyka.
- Separacja przestrzeni użytkowników, projektów, tenantów, modeli i sekretów.

#### D2. Silnik danych
- CAS content-addressed, deduplikacja, chunking, manifesty i immutable objects.
- SHA-256/BLAKE3 tam, gdzie uzasadnione, Merkle tree, read-after-write verification.
- Replikacja synchroniczna/asynchroniczna w jawnie określonych trybach spójności.
- Ed25519 signed receipts, monotoniczne epoch, lease, fencing i anty-replay.
- Repair missing/corrupt replicas, scrub, anti-entropy i audyt integralności.
- Erasure coding (np. Reed–Solomon) tylko jako jawny profil z policzonym overheadem i testami rekonstrukcji.
- Snapshoty, wersjonowanie, retention, backup/restore drills i immutable recovery points.
- Katalog danych i lineage: skąd pochodzi obiekt, kto go zapisał, jak zweryfikowano i gdzie jest replika.

#### D3. Protokoły i dostęp
- Zachować istniejące SMB2/3, preferować SMB3.1.1 z szyfrowaniem dla danych wrażliwych.
- Zachować SFTP, FTPS, WebDAV i Rclone jako oddzielne adaptery/transporty, nie utożsamiać ich z CAS.
- SMB1, guest i słabe mechanizmy uwierzytelniania pozostają zablokowane.
- Wymuszać private/VPN bind; nie wystawiać publicznego TCP 445.
- Oddzielić współdzielone pliki od wewnętrznych CAS, DB i katalogów sekretów.
- ACL, quotas, per-tenant limits, audit i lifecycle credentialów.

#### D4. Spójność i awarie
- Testy utraty dysku/węzła, split brain, stale lease, duplikacji, przerwanego zapisu, pełnego wolumenu i utraty łączności.
- Weryfikacja RPO/RTO, quorum policy, zachowania read-only podczas degradacji i ochrony przed rollback.
- Konkurencyjne zapisy wymagają rezerwacji/ledger; sam planer pojemności nie zapobiega overbooking.
- Rozdzielić awarię storage od awarii scheduler/authority; procedury recovery muszą być idempotentne.
- GC pozostaje dry-run/read-only do czasu niezależnego audytu referencji i ochrony przed kasowaniem jedynych kopii.

#### D5. NVM, pamięć lokalna i checkpoint fabric
- Rozszerzyć model storage o typowane lokalne warstwy NVM: HZO/HZAO FeCAP, OxRAM, FTJ i opcjonalnie FeFET/IWO; nie przypisywać im identycznej semantyki odczytu, zapisu, retencji, endurance ani disturb.
- Szybkie ślady neuronowe i eligibility traces pozostają w lokalnej warstwie pamięci przy akceleratorze; SMBv/CAS przechowuje checkpointy, manifesty, kalibracje, telemetrię, logi i trwałe artefakty. SMBv nie jest synchroniczną pamięcią neuronów o latencji nanosekundowej.
- Dodać wear-aware placement, per-bank write accounting, ECC, scrubbing, remapping, bad-cell retirement, retention-aware migration i recovery po utracie zasilania.
- Checkpoint ma być atomowy, idempotentny, podpisany i powiązany z modelem, wersją IR, profilem sprzętowym, profilem kalibracji, sekwencją zdarzeń i digestem Merkle.
- Testować brownout w każdym punkcie zapisu, pełny wolumen, uszkodzony shard, przerwaną replikację, utratę węzła i odtworzenie z niezależnej kopii.


**Bramka D:** rzeczywisty zapis, read-back i hash proof; potwierdzona replikacja i signed receipts; test utraty domeny awarii; odtworzenie z niezależnej kopii; powtarzalny raport RPO/RTO. Symulacja nie zastępuje testu na rzeczywistym backendzie.

### TOR E — Super-Brain Weight Fabric (U4)

**Cel:** zbudować pełną infrastrukturę wielkich wag Super-Brain — od legalnego i zweryfikowanego źródła do shardów rozłożonych na storage i urządzeniach.

#### E1. Prawda o wagach i pochodzeniu
- Rozdzielić specyfikację architektury, parametry teoretyczne, tensor inventory, checkpoint, adaptery i rzeczywiste pliki wag.
- Wymagać źródła, licencji, revision, provenance, SHA-256/Merkle, konfiguracji modelu, tokenizerów i wersji preprocessingu.
- Nie generować fikcyjnych wag ani nie przedstawiać szacunków pamięci jako realnego checkpointu.
- Dla wag bez legalnego źródła lub nieznanej licencji status `BLOCKED`.
- Wagi eksperymentalne i komercyjne muszą być rozdzielone polityką licencji i użycia.

#### E2. Autorski format wag — projekt i implementacja
- Opracować wersjonowany kontener **OWF (Omega Weight Format)**, z nagłówkiem, manifestem, tabelą tensorów, indeksami shardów, typem danych, quantization metadata, alignment, endianness, digestami i podpisem.
- Format ma obsługiwać FP16/BF16/FP8/INT8/INT4 oraz przyszłe formaty niskiej precyzji wyłącznie po walidacji dokładności.
- Indeks tensorów musi mapować nazwę, kształt, dtype, layout, offset, shard, checksum, alignment i wymagane kernely.
- Każdy shard ma być niezależnie weryfikowalny; manifest główny wiąże wszystkie shardy i ich kolejność.
- Format musi wspierać losowy odczyt, streaming, mmap/zero-copy tam, gdzie backend pozwala, oraz odczyt częściowy bez pobierania całego modelu.
- Kompatybilność ma być jawna: major version dla niezgodnych zmian; migrator tylko z testem round-trip.
- Zewnętrzny format (GGUF, safetensors, ONNX itd.) jest źródłem/importem; nie wolno bez strat nazywać go OWF.

#### E3. Weight Sharding Engine
- Shardowanie po tensorach, warstwach, blokach, expertach i segmentach, z geometrycznymi granicami.
- Strategie tensor-parallel, pipeline-parallel, expert-parallel i storage-only placement.
- Dobór wielkości chunków do urządzeń, wielkości page, I/O i ograniczeń VRAM/RAM.
- Obsługa niepełnych ostatnich shardów, wyrównania, paddingu, kwantyzacji i skal.
- Manifest podpisany, checksum per tensor/shard, deterministic reassembly i kontrola kompletności.
- Dynamic re-sharding i rebalancing jako osobna, atomowa operacja z rollbackiem.
- Delta updates z pełnym pinem bazowego checkpointu i sprawdzeniem końcowego digestu.

#### E4. Loader i pamięć wag
- Dynamic Weight Loader z lazy loading, mmap, prefetch, bounded read-ahead i eviction.
- Cache hierarchiczny: VRAM → RAM → local NVMe → SSD/HDD → remote SMBv/CAS.
- Memory Tiering z polityką hot/warm/cold, priorytetem warstw i przewidywaniem następnych tensorów.
- Ochrona przed OOM przez admission, limit working set, eviction i cancel.
- Sprawdzanie sum przed mapowaniem tensorów; nie ładować częściowego lub niezweryfikowanego shardu.
- Obsługa rozłączenia storage i awarii węzła bez cichego użycia uszkodzonej pamięci.
- Checkpoint Manager dla wag, optimizer state, RNG, scheduler, progress i provenance.

#### E5. Kompresja i optymalizacja
- Kompresja blokowa, deduplikacja, delta encoding, quantization-aware packing i opcjonalne kodowanie redundancji.
- Pomiary ratio, throughput, CPU/GPU cost, latency i jakości modelu.
- Brak stosowania kompresji stratnej bez raportu jakości i porównania na ustalonym benchmarku.
- Szyfrowanie danych w spoczynku i transferze; klucze odseparowane od storage metadata.
- Umożliwić odtworzenie oryginalnego checkpointu albo jasno oznaczyć profil jako nieodwracalny.

#### E6. Wear-aware Weight Placement i dwuskalowa plastyczność
- Rozdzielić szybkie ślady/plastyczność od długoterminowej konsolidacji wag: HZO/HZAO FeCAP może być badanym nośnikiem krótkotrwałych stanów i eligibility traces; OxRAM/FTJ — badanym nośnikiem skonsolidowanych wag. Konkretne mapowanie zależy od pomiarów komórki i makra.
- Wprowadzić WriteBudgetScheduler z budżetem per komórka/bank/warstwa: W_remaining = W_qualified - W_observed - W_reserved. Uwzględniać temperaturę, duty cycle, write amplification, ECC/remap, rozrzut procesu i rezerwę bezpieczeństwa.
- EligibilityTraceEngine akumuluje STDP/e-prop; ConsolidationEngine grupuje i progowo zatwierdza zmiany; WearAwareMapper rozkłada obciążenie i wyklucza zużyte komórki; RetentionManager migruje dane zgodnie z retencją i temperaturą.
- Nie wykonywać każdej aktualizacji uczenia jako trwałego zapisu NVM. Wymagać atomowego commit, journal, rollback i recovery po brownout.
- Wartości endurance (w tym 10^14–10^15 cykli) i częstotliwości konsolidacji z dokumentu RAMXEED są hipotezami/targetami, dopóki nie zostaną potwierdzone dla konkretnej komórki, procesu, temperatury i profilu zapisu.


**Bramka E:** legalny checkpoint, odtwarzalny import i eksport, OWF spec + parser, pełna weryfikacja shardów, test przerwanego transferu, reassembly hash-identical i niezależnie sprawdzony manifest. Brak wag nie blokuje implementacji formatu na fixture; blokuje kwalifikację produkcyjnych wag Super-Brain.

### TOR F — Super-Brain Distributed Runtime (U5)

**Cel:** przejść od specyfikacji i małych operatorów referencyjnych do rzeczywistego inferencyjnego/treningowego runtime'u rozproszonego.

Komponenty:
- Universal Tensor Engine: jednolity opis tensorów, layoutów, urządzeń, streamów, dtype i transferów.
- Execution Graph Compiler: optymalizacja DAG, fusion, memory planning, kernel selection i fallback.
- Tensor Parallel Runtime: podział macierzy i komunikacja collectives.
- Pipeline Parallel Runtime: rozmieszczenie warstw, micro-batching i schedule.
- Expert Routing: dynamiczny routing expertów, load balancing, overflow policy i deterministyczne odtwarzanie.
- Distributed KV Cache: partycjonowanie po warstwach/heads/sequence, eviction, prefix reuse, cache pin i spójność.
- Memory Manager: VRAM/RAM/CPU offload, page cache, pinned memory, spill-to-disk i telemetry.
- Dynamic Weight Loader: ładowanie warstw/ekspertów na żądanie z OWF/SMBv.
- Batching i continuous batching z limitem fairness i backpressure.
- Token streaming, cancel, graceful shutdown, checkpoint/restart i migracja sesji.
- Mixed precision i quant kernels, z testami tolerancji numerycznej.
- Fault-aware runtime: utrata urządzenia, worker restart, brak sharda, timeout komunikacji i odtworzenie z checkpointu.
- Quality/Eval Engine: benchmarki zadaniowe, regresja odpowiedzi i porównanie precyzji.
- Runtime Adapter API do llama.cpp/vLLM/Transformers oraz docelowego runtime'u natywnego.

Kolejność:
1. Referencyjny CPU runtime na małym modelu fixture.
2. Pojedynczy rzeczywisty GPU i porównanie z referencją.
3. Dwa urządzenia z prostym tensor/pipeline parallel.
4. Distributed KV cache i dynamiczny loader.
5. Expert routing i większe modele.
6. Fault recovery, HA, benchmarki i kwalifikacja.
7. Dopiero potem deklarowanie obsługi skali odpowiadającej pełnemu Super-Brain.

#### F1. PyNN-X / NIR-HW Compiler i neuromorphic execution
- Dodać PyNN-X frontend zgodny z przypiętą wersją PyNN 0.14.x oraz kanoniczny, wersjonowany NIR-HW IR dla populacji, neuronów, synaps, geometrii, parametrów i dynamiki.
- Backendy rozwijać w kolejności: CPU reference, software SNN/emulator, NEURON/Arbor adapters, a dopiero później RAMXEED hardware backend po kwalifikacji.
- Lowering obejmuje LIF/IF_curr_exp/IF_cond_exp, AdEx, Izhikevich, Hodgkin–Huxley, SpikeSourceArray/Poisson/Gamma, geometrie Line/Grid2D/Grid3D/RandomStructure/Space; MultiCompartmentNeuron pozostaje eksperymentalny do zaliczenia testów semantycznych.
- NeuroML v2, LEMS, NineML i SONATA obsługiwać jako osobne adaptery importu/eksportu z testami round-trip.
- Każdy model ma jawne równania, jednostki, wersję parametrów, integrator, krok czasu, tolerancje, warunki brzegowe i unsupported-feature list. Sam parser nie oznacza obsługi modelu.
- SNNRuntime, AERRouter, SynapseArrayMapper i CiMPlanner odpowiadają za event scheduling, multicast, backpressure, utratę/duplikację impulsów, mapowanie macierzy, ADC/DAC overhead, noise-aware precision i fallback cyfrowy.
- Differential tests i golden traces porównują wyniki z CPU/reference oraz co najmniej jednym backendem naukowym. Raportować błąd numeryczny, timing jitter, throughput, spike loss i koszt całego toru, nie tylko szczytowe TOPS/W macierzy.
- Calix-X dostarcza wersjonowane profile kalibracji per die/tile/bank/neuron/synapse, kompensację mismatch/offset/drift/noise/hysteresis i PVT/Monte Carlo evidence; zmiana profilu wymaga audytu i rollbacku.


**Bramka F:** zatwierdzony checkpoint, rzeczywiste tokens/s i p95, memory/thermal envelope, fault recovery, deterministyczne odtwarzanie i brak regresji jakości względem zatwierdzonego baseline. Nie używać nazwy „pełny Super-Brain runtime” przed przejściem całej bramki.

### TOR G — Universal Brain, DINT i warstwa naukowa

**Cel:** zachować odrębność modeli badawczych, operatorów referencyjnych i uruchamialnych systemów; doprowadzić pipeline od walidacji źródła do reprodukowalnych eksperymentów.

Zakres:
- Utrzymać rozdzielenie Meta FAIR Universal Brain i autorskiego Super-Brain; nie mieszać wag, licencji ani checkpointów.
- Zachować lokalny, offline-only tryb dla wrażliwych danych mózgowych i zakaz nieautoryzowanego eksportu.
- Dokończyć wersjonowane kontrakty dziewięciu grup wejściowych i jedenastu strumieni; pozyskać autorytatywne kształty, timebase, geometry, channel layout i źródłowe digesty.
- HCP-MMP1.0 core 360 regionów oddzielić od dodatkowego custom cortical extension 47 i subcortical extension 47; nie przypisywać custom regionów standardowemu atlasowi.
- Dostarczyć surowe, autoryzowane i hash-pinned connectome/tractography; wygenerować 256 harmonicznych solverem o pinned wersji, z kontrolą residual/orthogonality.
- Zamrozić mapowanie 64×260 DINT Server-v1 jako odrębną konwencję, dopóki źródło nie dostarczy autorytatywnego mapowania; utrzymać default route `disabled` do zatwierdzenia ablation.
- Kalibracja DINT: train/validation/held-out na odrębnych grupach źródłowych; brak leakage; ocena held-out tylko raz; niezależna kontrola wyników.
- Dokończyć differentiable training integration i pełną topologię modelu dopiero po uzyskaniu danych i wag.
- Wersjonować eksperymenty, seed, solver, preprocessing, source digests, parametry, metryki i środowisko.
- Rozdzielić wyniki analityczne, symulowane, emulowane i zmierzone na krzemie.

#### G1. Integracja neuromorficzna z Universal Brain / DINT
- Wspólny adapter DINTBridge ma korzystać z istniejących neuro_model, neuro_executor, calibration/routing i kontraktów Universal Brain; nie tworzyć równoległej implementacji tych samych funkcji.
- Rozdzielić SNN software reference, emulację neuromorficzną i fizyczny CiM backend. Każdy wynik ma oznaczać poziom dowodu i wersję backendu.
- Kalibracja i trening noise-aware/quantization-aware muszą zachować odrębny holdout; nie wolno używać tych samych próbek do strojenia i oceny.
- Każdy eksperyment zapisuje seed, model/IR revision, źródła, hardware/calibration profile, solver, parametry, metryki i digesty.


**Bramka G:** autoryzowane źródła, niezależnie sprawdzone digesty, reprodukowalne solver outputs, prawidłowe rozdzielenie danych i niezależna ocena held-out. Żaden wynik źródłowego PDF nie jest automatycznie wynikiem zreprodukowanym przez Server.

### TOR H — Universal Agent Infrastructure

**Cel:** wspólna infrastruktura agentów, którzy mogą korzystać z narzędzi i modeli ekosystemu, ale nie mogą omijać polityk platformy.

Moduły:
- Agent Registry: identity, version, capability, tool scopes, model pin, owner, license i lifecycle.
- Agent Runtime: izolowane procesy/kontenery, limity CPU/RAM/GPU, deadline, cancel i watchdog.
- Task Planner: DAG, zależności, checkpoints, retries, human approval gates i provenance.
- Tool Registry: wersjonowane definicje narzędzi, schema validation, trust domain, side-effect class i audit.
- Permission Broker: krótkotrwałe capability tokens, least privilege, per-project scopes i revocation.
- Memory Adapter: pamięć krótkotrwała, epizodyczna, semantyczna i omnitemporal z kontrolą retencji.
- Agent Collaboration: delegowanie zadań, role, message contract, rate limits, conflict detection i wspólne wyniki.
- Evaluation: testy agentów, adversarial prompts, prompt injection, tool abuse, data exfiltration i policy adherence.
- HITL: zatwierdzenie publikacji, wydatków, usuwania danych, zmian uprawnień i działań nieodwracalnych.
- Agent observability: model/tool/version, latency, token usage, budget, outcome, retries i redacted trace.

Role docelowe obejmują agentów od badań, kodowania, testowania, bezpieczeństwa, danych, modeli, infrastruktury, produkcji multimediów, gier i utrzymania systemów. Role nie oznaczają niezależnego dostępu — każdy agent dostaje minimalny scope.

### TOR I — Omnitemporal Memory i Knowledge Fabric

**Cel:** dostarczyć spójną, wersjonowaną pamięć dla agentów i repozytoriów.

- Adapter do Omnitemporal Memory / OCTM / OTCM przez stabilny, wersjonowany kontrakt.
- Oddzielić zapis faktów, zdarzeń, źródeł, hipotez, podsumowań i embeddingów.
- Bitemporal/omnitemporal semantics: czas zdarzenia, czas poznania, wersja, źródło i korekta.
- CAS jako trwały magazyn źródłowych artefaktów; indeksy są odtwarzalne.
- Deduplication, conflict resolution, provenance, source ranking i stale knowledge invalidation.
- Retencja, prawo do usunięcia, izolacja tenantów i export policy.
- Offline outbox/inbox, idempotent sync, conflict ledger i reprocessing.
- Testy temporal ordering, clock skew, duplicate events, late arrivals, corrections, rollback i restore.

**Bramka I:** deterministyczna synchronizacja, identyfikowalność źródła każdego rekordu i brak utraty/duplikacji przy awariach.

### TOR J — Mobile Edge / Mobile Agent Supreme

**Cel:** uczynić urządzenia Android i inne urządzenia edge pełnoprawnymi, ale ograniczonymi węzłami OMEGA-X.

- Adapter Termux/Android z lokalnym inventory CPU/RAM/storage/GPU/NPU i baterii/temperatury tam, gdzie API pozwala.
- Bezpieczny kanał mTLS, enrollment, node identity i odwoływanie urządzenia.
- Lokalne llama.cpp/GGUF, mmap, cache i kontrolowane offload do VPS/serwera.
- OmegaResourceArbiter: kolizje modeli, mediów, background jobs i zasobów systemowych.
- Tryb offline i lokalne kolejki; synchronizacja po odzyskaniu sieci.
- Polityka `local_only` wymusza wykonanie lokalne i blokuje zdalny model niezależnie od innych deklaracji.
- Uprawnienia Android rozdzielone na zakresy; brak automatycznego rootowania, obchodzenia zabezpieczeń lub eskalacji bez świadomej zgody użytkownika i bezpiecznej, wspieranej procedury.
- Telemetria prywatna, redakcja ścieżek/sekretów, kontrola temperatury i baterii.
- Testy na emulatorze i realnych modelach urządzeń, oddzielone w raportach.

**Bramka J:** rzeczywisty test na urządzeniu, potwierdzona lokalność, limity termiczne/pamięciowe, bezpieczne odwołanie węzła i poprawne działanie offline. Nie budować APK w repozytorium Server.

### TOR K — Game Mind Server i infrastruktura produkcji gier

**Cel:** udostępnić projektem gier całą infrastrukturę Server bez duplikacji jej modułów.

- Integracja Unity Adapter, Game Mind Server, Synapse i pozostałych repozytoriów gier przez API/CLI i pinned commits.
- Rejestr engine/tool adapters: Unity, Unreal Engine, Godot oraz kolejne silniki, wersje, pluginy i wymagania sprzętowe.
- Orkiestracja agentów: game director, narrative designer, gameplay, level design, 2D/3D art, animation, audio, dubbing, localization, cinematic/cutscene, QA, build/release i security.
- Asset pipeline: wersjonowanie źródeł, DCC tools, modele, tekstury, dźwięk, animacje, sceny, import/export i asset validation.
- Pipeline buildów: desktop/mobile/console/web/VR tylko gdy licencje i toolchain pozwalają; dystrybucja artefaktów w CAS.
- E2E testy: input, gameplay state, save/load, network, performance, memory, crash i platform compliance.
- Serwer zarządza compute, storage, modele, agentów i repozytoria; nie zastępuje właściwych silników gier.
- Pliki instalacyjne i duże artefakty dzielić na partie do 100 MB, jeśli wymagany kanał dystrybucyjny ma taki limit.

**Bramka K:** co najmniej jeden pełny pipeline gry przechodzi od źródeł/specyfikacji do builda i E2E na wybranej platformie, a każdy użyty tool/engine jest przypięty i licencyjnie sprawdzony. To integracja z ekosystemem gier, nie APK Server.

### TOR L — Integracja wszystkich repozytoriów

**Cel:** zapewnić, by Server obsługiwał cały ekosystem bez zgadywania nazw, bez fałszywych rekordów i bez synchronizacji poza zakresem.

#### L1. Kandydaci integracji z dotychczasowych ustaleń

| Repozytorium / system | Oczekiwana relacja z Server |
|---|---|
| NewGPT (GitLab) | Model/tool orchestration, mobile agent, workspace i kontrolowane API |
| Digital-Life | Runtime platformy i integracja modułów, w tym ImandraX |
| ImandraX | Wersjonowane wykonanie formalne i dowody |
| Omnitemporal Memory | Pamięć i temporal event store |
| Omega X Evolution | OMEGA-X evolution / runtime adapter; tożsamość repo wymaga potwierdzenia |
| OCAF Runtime | Runtime i orchestration adapter |
| Knowledge & Projects | Knowledge ingestion, repo/agent/project registry |
| New Math Engine | Engine matematyczny przez kontrakt, CLI i model execution |
| Matematyka | Repozytorium materiału i obliczeń matematycznych |
| Problemy milenijne | Długie, reprodukowalne zadania obliczeniowe i eksperymenty |
| Synapse | Game/agent pipeline integration |
| Unity Adapter | Unity editor/build/test adapter |
| Game Mind Server | Zarządzanie produkcją gier i agentami |
| Nem-master / Newmaster | Integracja usług i automatyzacji projektu |
| Agent God Level Omega | Agent/runtime integration |
| Server / OMEGA-X | Wspólny control, compute, model, storage i security foundation |

Lista jest punktem startowym, nie zamkniętym katalogiem. Dalsze pozycje mają być dopisywane po zweryfikowaniu dokładnej nazwy, hostingu, repo URL, default branch, licencji, ownera i aktualnego HEAD. Podobne nazwy nie mogą być automatycznie utożsamiane.

#### L2. Kontrakt integracyjny każdego repo
- Stable repository ID, canonical URL, host, default branch i pinned commit.
- Owner/access state, license, permitted operations i trust domain.
- Adapter version, API/CLI schema, auth mode, timeout, retry i idempotency.
- Capabilities: read, search, build, test, execute, publish — osobno i niezależnie.
- Data classification, export boundary, retention i secrets boundary.
- Health state, last verified timestamp, HEAD drift i compatibility matrix.
- Contract tests, mock service i offline simulation.
- Audit receipt dla każdej mutacji.
- Brak automatycznego push/merge; publikacja jest osobną bramką.

**Bramka L:** każdy zintegrowany komponent ma przypięty commit, sprawdzoną licencję, kontrakt, testy, jawne uprawnienia i rollback. Metadata snapshot nie jest integracją.

### TOR M — APEX-TWIN v2 i autorskie technologie

**Cel:** prowadzić oddzielny tor R&D dla nowych koncepcji obliczeniowych i architektonicznych, nie zakłócając stabilnej platformy.

Zakres badawczy z dotychczasowych tematów:
- APEX-TWIN v2 i formalne modele współpracy obliczeń heterogenicznych.
- VCMA, HZO-FeFET, ECRAM i inne koncepcje pamięci nieulotnej/neuromorficznej.
- Conformal-CBF i bounded safety envelopes.
- MXFP4 i formaty niskiej precyzji.
- SpikySSM, SSM i architektury sekwencyjne.
- Dynamika pamięci i adaptacyjne algorytmy routingu.
- Autorskie kernel fusion, scheduling, compression, KV cache i storage layouts.
- Algorytmy predykcji lokalności i prefetching.

Każde badanie zawiera: formalne założenia, równania, implementację referencyjną, niezależny test, benchmark, analizę złożoności, failure modes, granice zastosowania i porównanie z baseline. Wynik musi być oznaczony jako `ANALYTICAL`, `SIMULATED`, `EMULATED` lub `SILICON_MEASURED`. Nie przypisywać fizycznej skuteczności układom bez pomiarów krzemowych.

#### M1. RAMXEED-X jako program badawczy, nie deklaracja gotowego krzemu
- Prowadzić osobne modele i eksperymenty dla HZO/HZAO FeCAP, OxRAM, FTJ, FeFET/IWO, 22 nm FD-SOI, TSV/3D-NoC, AlScN/SiC, Dual-PUF i energy harvesting.
- Każdy parametr klasyfikować jako PUBLISHED_MEASUREMENT, SILICON_MEASURED, SPICE_SIMULATED, SYSTEM_SIMULATED, ANALYTICAL_ESTIMATE, TARGET albo BLOCKED; zapisywać źródło pierwotne, warunki, próbkę, temperaturę, napięcie, cykle, metodę i ograniczenia.
- Oddzielać wyniki komórki, makra, układu, płytki i całego systemu. Nie utożsamiać retention z endurance ani peak TOPS/W z efektywnością aplikacji.
- Dual-PUF i post-quantum root of trust badać z uwzględnieniem min-entropy, BER, uniqueness, reliability, aging, replay, side-channel i fault injection. ML-KEM (FIPS 203) służy do uzgadniania klucza, ML-DSA (FIPS 204) do podpisu; PUF nie zastępuje kryptografii ani zarządzania tożsamością.
- Zero-Key oznacza docelową architekturę ograniczającą ekspozycję sekretów, a nie brak kluczy, tożsamości, revocation lub polityk. Obfuskacja wag nie zastępuje szyfrowania i podpisu.
- Fazy badawcze: software reference/symulatory; SPICE/RTL i emulacja; prototypy na legalnie dostępnym PDK/sprzęcie; dopiero potem 3D integration i kwalifikacja. Daty 2026–2032 z dokumentu traktować orientacyjnie, nie jako potwierdzony harmonogram foundry.
- Bez dostępu do PDK, prototypu i pomiarów hardware pozostaje RESEARCH_ONLY/BLOCKED; żaden target temperatury, endurance, energii lub gęstości nie może być prezentowany jako osiągnięty.


**Bramka M:** powtarzalne benchmarki z seed, parametrami, wersją solvera, źródłem danych i porównaniem niezależnym; eksperymentalne rozwiązania nie mogą domyślnie sterować produkcją.

### TOR N — Zero-Cost / Open Infrastructure

**Cel:** maksymalnie wykorzystywać legalnie dostępne zasoby, przy braku ukrytych kosztów i automatycznych zobowiązań.

- Preferować lokalny sprzęt, open-source runtime'y, self-hosted usługi i dane pozostające u właściciela.
- Katalogować darmowe plany i limity jako obserwacje z datą; dostępność i warunki mogą się zmieniać.
- Rozdzielić `FREE_LOCAL`, `FREE_TIER`, `PAID`, `UNKNOWN`; brak ceny nie oznacza darmowości.
- Budżetować storage, request quotas, egress, inference, GPU-hours i API.
- Twardy egress/cost gate przed transferem lub płatnym zadaniem.
- Brak obchodzenia limitów, scraping cookies, nadużywania kont, ukrywania billable usage lub niezgodnego użycia platform.
- Deduplikować artefakty i cache'ować modele z pinami/licencją; publiczne wagi nie zastępują trwałego storage prywatnych danych.
- Dla bezpłatnej chmury mierzyć rzeczywistą pojemność i eligibility; deklarowane limity nie są dostępnością konta.

**Bramka N:** brak operacji kosztowej bez jawnego budżetu, limitu, policy decision i receipt; każda usługa ma aktualną klasę kosztową.


## 4. Przekrojowe wymagania jakościowe dla wszystkich torów

### 4.0. Dowody i kwalifikacja heterogenicznego sprzętu
- Każda metryka sprzętowa/neuromorficzna ma klasę dowodu: PUBLISHED_MEASUREMENT, SILICON_MEASURED, SPICE_SIMULATED, SYSTEM_SIMULATED, ANALYTICAL_ESTIMATE, TARGET lub BLOCKED.
- Każdy pomiar zawiera jednostkę, zakres, warunki PVT, temperaturę, napięcie, metodę, próbkę, wersję sprzętu, źródło i surowy artefakt.
- Nie mieszać pomiarów komórki, makra, układu i całego systemu. Symulacja/emulacja nie jest pomiarem krzemowym.
- Nie kwalifikować sprzętu bez modelu niezawodności, wear/retention, thermal envelope, ECC/recovery, power-fail safety i testów bezpieczeństwa.
- Wyniki PyNN/NIR mają mieć golden traces, differential tests, seed, pinned backend i jawne unsupported features.


### 4.1. Clean Architecture i kontrakty
- Warstwa domeny nie może zależeć od GitHuba, chmury, konkretnego runtime'u ani SDK dostawcy.
- Porty/adapters dla storage, model runtime, compute provider, secrets, telemetry i repository clients.
- DTO/schema wersjonowane i walidowane na granicach.
- Brak dynamicznego wykonywania niezaufanych danych jako kodu.
- Każda migracja ma plan kompatybilności, dual-read/dual-write wyłącznie jeśli bezpieczny, rollback i wersję.
- Stabilne API nie może zmieniać semantyki bez major version.

### 4.2. Offline-first i niezawodność
- Lokalny cache i kolejka outbox; operacje są powtarzalne i idempotentne.
- Idempotency key z zakresem tenant/request/operation.
- Konflikty zapisu rozwiązywane przez jawny policy resolver, nie przez last-write-wins bez analizy.
- Lease + fencing epoch chronią przed starym workerem.
- Bounded retry, jitter, deadline, circuit breaker i dead-letter queue.
- Recovery po restarcie z durable journal; brak cichego utracenia joba.
- W trybie offline nie wykonywać niejawnych remote fallbacków.

### 4.3. Bezpieczeństwo / Blue Team
- TLS 1.3/mTLS, identity per node, rotacja i revocation certyfikatów.
- Zero trust i deny-by-default; jawne domeny local/trusted/untrusted.
- Secrets manager/short-lived credentials; redakcja tokenów, kluczy, ścieżek prywatnych i payloadów.
- Ochrona SSRF, DNS rebinding, path traversal, symlink/TOCTOU, command injection, prompt injection, deserialization i unsafe archive extraction.
- Izolacja procesów, kontenerów, tenantów, wolumenów i GPU.
- Limits: CPU, RAM, VRAM, storage, PID, file descriptors, network egress, timeouts i queue depth.
- SBOM, dependency pinning, vulnerability scanning, artifact signing, provenance i release attestations.
- Testy równoczesności, TOCTOU, replay, stale lease, race conditions, privilege escalation i data exfiltration.
- Bezpieczny tryb recovery i ochrona przed ransomware; backupy odizolowane od kont operatora.

### 4.4. Testy i dowody
Każdy moduł krytyczny musi mieć:
- unit tests logiki domenowej i granic;
- property-based/fuzz tests dla parserów, manifestów, API i polityk;
- integration tests z rzeczywistymi lokalnymi adapterami, gdy są dostępne;
- deterministyczne symulacje offline, awarii, latency, timeout, loss, corrupt data i restart;
- concurrency tests, idempotency tests i race tests;
- E2E dla pełnych ścieżek krytycznych;
- testy bezpieczeństwa wejść, sekretów, egressu i izolacji;
- testy migracji, restore i rollback;
- benchmarki i testy soak dla długiego obciążenia.

Cel: 100% śledzalności wymagań krytycznych do testów i dowodów; 100% krytycznych invariants musi być sprawdzonych pozytywnie i negatywnie. Nie deklarować 100% pokrycia całego kodu na podstawie samego line coverage. Raportować line/branch coverage osobno od pokrycia wymagań.

### 4.5. Observability i SLO
- Logi strukturalne z redakcją sekretów.
- Trace ID propagowany przez API, queue, model, storage i worker.
- Metryki p50/p95/p99, throughput, queue lag, retry, failure, cost, memory, disk, network i GPU/NPU utilization.
- SLO dla dostępności, opóźnień, trwałości, RPO/RTO i poprawności.
- Alerty na pogarszające się ogony p99, storage integrity, replikację, temperaturę, OOM i budżet.
- Raporty maszynowe z commit SHA, environment fingerprint, wersją zależności, seedem i raw result.
- Dane wrażliwe nie mogą być częścią domyślnych logów ani traces.

### 4.6. CI/CD i release
- Pierwszeństwo ma lokalny, samodzielny runner repo: `python tools/verify.py` / `tools/verify.sh`, rozszerzany o wszystkie nowe krytyczne suites.
- GitHub Actions jest opcjonalnym kanałem, nie jedynym źródłem prawdy ani warunkiem wykonania testów lokalnych.
- Pipeline: lint → type/static checks → unit → integration → simulation → security → build → package → SBOM/signature → release gate.
- Testy i release muszą działać z czystego checkoutu oraz bez dostępu do zewnętrznej sieci, poza jawnie wydzielonymi testami adapterów.
- Artefakty nie większe niż 100 MB na pojedynczą część dystrybucyjną; większe paczki dzielić na części z manifestem, checksum i instrukcją składania.
- Release manifest pinning, podpis, provenance, rollback i możliwość odtworzenia poprzedniej wersji.
- Nie aktualizować `SHA256SUMS` ręcznie na podstawie domysłów; generować go wyłącznie z oficjalnej allowlisty po przejściu verification gate.
- Każdy release ma changelog, migration notes, threat summary, test evidence i znane ograniczenia.

### 4.7. Wydajność i optymalizacja
- Microbenchmarks i end-to-end benchmarks oddzielnie.
- Baseline per hardware profile i per model revision.
- Pomiary warm/cold start, memory peak, throughput, tail latency, context size, batch size, transfer overhead i energy.
- Profilowanie bottlenecków przed optymalizacją.
- Canary i porównanie A/B; regresja krytyczna blokuje release.
- Optymalizacje CUDA/ROCm/Metal/QNN/NPU są warunkowe wobec obecności odpowiednich toolchainów i sprzętu.
- Brak ogólnych deklaracji „najszybszy”; wyniki muszą wskazywać sprzęt, wersję, dataset, parametry i benchmark.

## 5. Kolejność wdrażania — główny program Server Ultra

| Kolejność | Program | Główny rezultat | Zależność |
|---:|---|---|---|
| 0 | Audyt i konsolidacja fundamentu | kompletna macierz modułów/kontraktów/testów; zamknięcie krytycznych regresji | istniejący main |
| 1 | OMEGA-X/ATLAS control & execution | spójne API, lifecycle, queue, authority, dispatcher, receipts | 0 |
| 2 | Storage integrity + SMBv engine | trwały CAS/namespace, wolumeny, replikacja, recovery | 0–1 |
| 3 | Universal Model Mesh | rzeczywiste adaptery lokalne i remote opt-in | 0–1 |
| 4 | Universal Compute Fabric | telemetry, reservations, scheduler, resource arbiter | 1–3 |
| 5 | Super-Brain Weight Fabric / OWF | format wag, importer, sharder, loader, manifest | 2–4 |
| 6 | Super-Brain Distributed Runtime | tensor engine, KV cache, parallelism, fault recovery | 3–5 |
| 7 | Universal Agent + Memory Plane | runtime agentów, tool broker, Omnitemporal Memory | 1–6 |
| 8 | Mobile Edge i Game Mind Server | rzeczywiste adaptery urządzeń i pipeline gamedev | 1–7 |
| 9 | Wszystkie repozytoria ekosystemu | przypięte, przetestowane adaptery i umowy integracyjne | 1–8 |
| 10 | APEX-TWIN / autorskie R&D | eksperymentalne technologie z niezależnymi wynikami | osobny tor; stabilne API |
| 11 | Global qualification i release | full regression, security, HA, performance, restore, rollback | 0–10 |

To jest kolejność nadrzędna. Szczegółowa roadmapa U0–U7 rozwija część etapów 0, 3, 4, 2, 5, 6, 10 i 9; nie ogranicza wymagań dodatkowych torów A–N.

## 6. Kamienie milowe i warunki zamknięcia

### M0 — Baseline i architektura

**Postęp i nierozstrzygnięte bramki na 2026-12-23:**
- Zapisano źródłowy inventory ścieżek, ręczny indeks symboli dla 100/100 modułów Python poza `tests/` (879 rozpoznanych publicznych symboli, 1 131 referencji importów, sygnały CLI w 61 plikach; wszystkie blob SHA zgodne z przypiętym `main`), skaner AST/schema-ID z 23 testami, statyczną macierz traceability TOR A–N, rejestr kontraktów i uzupełnienie threat modelu. Skaner utwardzono też w zakresie atomowego zapisu raportów: katalogi są otwierane przez directory descriptors bez podążania za symlinkami, istniejące pliki nie są nadpisywane, traversal w ścieżce wyjściowej jest odrzucany, a platformy bez `O_NOFOLLOW`/`O_DIRECTORY` są blokowane zamiast używać słabszego fallbacku. Poprawiono również graf względnych importów z `__init__.py`, z testem pakietów zagnieżdżonych; dodano regresję odrzucania nie-tekstowych wartości wejściowych skanera. Indeks ręczny jest pomocniczy — pełny AST scanner i jego wynik nadal wymagają uruchomienia. To częściowe dowody M0, nie odbiór całego punktu.
- Izolowany harness 15/15 PASS dotyczył wcześniejszej wersji skanera bez ekstrakcji ID schematów i późniejszych zmian CLI/API/path. Najnowszy skaner i jego committed 21-testowy moduł nie zostały uruchomione; nie przypisuje się im statusu PASS.
- Próba clean clone na runnerze zakończyła się błędem DNS (Could not resolve host: github.com); aktualny tools/verify.py, pełna regresja, rzeczywisty wygenerowany inventory JSON/MD oraz świeży release fingerprint pozostają BLOCKED/NOT_RUN.
- Audyt rejestru znalazł jedno powtórzone odwołanie `omega.dint_calibration_dataset.v2`: oba wiersze wskazują tę samą stałą, JSON Schema i testy; §1 pozostaje wpisem kanonicznym, a §1A jawnie oznacza powtórzenie. Legacy `v1` jest odrębnym kontraktem. Nie stwierdzono konfliktu schematów w tej parze.
- Wymagania 1–3 i 6 są częściowo opracowane statycznie, ale nie są kompletne; wymagania 4–5 pozostają blokadą krytyczną. Wszystkie checkboxy M0 poniżej pozostają niezaznaczone.
- Nie rozpoczynać M1 ani U1 przed usunięciem blokady checkoutu, uruchomieniem pełnego skanera i verifiera oraz zamknięciem każdego kryterium M0 dowodem.

- [ ] Pełna inwentaryzacja plików, modułów, publicznych funkcji, CLI, API, testów i dokumentów.
- [ ] Graf zależności i macierz wymaganie → implementacja → test → dowód.
- [ ] Wykaz kontraktów, formatów i wersji; identyfikacja duplikatów i rozbieżności bez usuwania.
- [ ] Wykonanie aktualnego `tools/verify.py` na czystym checkout; wszystkie błędy sklasyfikowane i naprawione.
- [ ] Aktualny raport verification i świeży fingerprint zgodny z allowlistą.
- [ ] Threat model i risk register odzwierciedlają aktualny kod, nie historyczne deklaracje.

### M1 — Core Execution
- [ ] Jednolity lifecycle jobów, lease/fencing, idempotency i durable queue.
- [ ] Pełna ścieżka API/CLI → policy → planner → reservation → worker → result receipt.
- [ ] Crash/restart/duplicate/cancel/timeout i offline resume.
- [ ] Testy multi-process i concurrency.

### M2 — Data & Storage
- [ ] Global namespace i stabilne logical volumes.
- [ ] OWF-ready CAS chunk layer z integrity proof.
- [ ] Replikacja, receipts, anti-entropy, scrub i repair.
- [ ] Storage fault matrix i restore drills.
- [ ] SMB/SFTP/FTPS/WebDAV rzeczywiste E2E osobno od symulacji.

### M3 — Model Mesh
- [ ] Kontrakt i manifest modelu.
- [ ] llama.cpp lokalny adapter — rzeczywisty round-trip.
- [ ] Ollama lokalny adapter — rzeczywisty round-trip.
- [ ] vLLM/OpenAI-compatible remote adapter — opt-in, test TLS/auth, cost limits i egress.
- [ ] HF/Transformers offline import, license gate, revision + digest pin.
- [ ] ONNX i kolejne runtime'y jako niezależne pluginy.
- [ ] Wspólny contract suite i fault matrix.

### M4 — Compute Fabric
- [ ] Inventory mierzone i kwalifikowane.
- [ ] CPU/GPU/NPU scheduler i resource reservations.
- [ ] Topology-aware placement i data locality.
- [ ] Fairness, preemption, backpressure i load shedding.
- [ ] Benchmarki p50/p95/p99, memory, utilization, cost i energy.
- [ ] Hardware qualification dla każdego wspieranego profilu.

### M5 — Super-Brain Weight Fabric
- [ ] OWF specification i versioned schema.
- [ ] Importer z GGUF/safetensors/pozostałych uzgodnionych formatów.
- [ ] Manifest i podpisane shard digests.
- [ ] Weight Sharding Engine i deterministyczne reassembly.
- [ ] Tiered cache i Dynamic Weight Loader.
- [ ] Checkpoint manager i interrupted transfer recovery.
- [ ] Realny checkpoint z legalną provenance, jeśli został dostarczony/pozyskany.

### M6 — Super-Brain Runtime
- [ ] CPU reference runtime.
- [ ] Single GPU runtime.
- [ ] Tensor/pipeline parallel na co najmniej dwóch urządzeniach.
- [ ] KV cache i expert routing.
- [ ] Memory tiering i offload.
- [ ] Failover/checkpoint/restart.
- [ ] Niezależny benchmark jakości i wydajności.

### M7 — Agent & Memory
- [ ] Agent registry, identity, permission broker i sandbox.
- [ ] Versioned tool contracts, validation i audit.
- [ ] Task DAG, memory, retries i checkpoint.
- [ ] Omnitemporal adapter i conflict semantics.
- [ ] Adversarial tool/prompt-injection tests.

### M8 — Edge & Game
- [ ] Termux/Android local node adapter.
- [ ] Bezpieczny offload i local-only gate.
- [ ] Mobile resource arbitration i offline queue.
- [ ] Game Mind Server adapter do Unity/Unreal/Godot.
- [ ] Co najmniej jeden rzeczywisty pipeline projektu gier od źródeł do testowanego builda.

### M9 — Ecosystem
- [ ] Kanoniczny registry wszystkich repozytoriów.
- [ ] Zweryfikowany właściciel, URL, branch, HEAD i license.
- [ ] Wersjonowane API/CLI adapters dla repo.
- [ ] Contract tests i pinned integration commits.
- [ ] CI/test evidence i rollback dla każdego adaptera.
- [ ] Brak fałszywych statusów „integrated” opartych wyłącznie na metadata.

### M10 — R&D i global release
- [ ] APEX-TWIN i inne technologie mają formalny model, fixture, benchmark i independent reference.
- [ ] Pełna regresja clean checkout i soak/fault suites.
- [ ] Security review, SBOM, signatures i release provenance.
- [ ] RPO/RTO, HA/failover i odtworzenie danych.
- [ ] Benchmarki p50/p95/p99, memory, throughput, cost i quality.
- [ ] Canary, rollback i komplet dokumentacji operacyjnej.

Nie zamykać kolejnego kamienia milowego, gdy wcześniejszy ma otwarte krytyczne zależności. Brak sprzętu lub danych nie powoduje fikcyjnego sukcesu — etap pozostaje `BLOCKED` albo przechodzi wyłącznie w tryb badań/symulacji z takim oznaczeniem.

## 7. Macierz ryzyk i zabezpieczeń

| Ryzyko | Skutek | Kontrola |
|---|---|---|
| Planner przedstawiony jako executor | fałszywa gotowość systemu | odrębne typy i receipts |
| Deklarowana pojemność zamiast pomiaru | utrata danych/OOM | evidence class i re-probe |
| Split brain / stale worker | duplikaty lub konflikt zapisu | lease, fencing, epoch i quorum policy |
| Błędne lub nielegalne wagi | ryzyko prawne i awaria runtime | license gate, manifest, digest i provenance |
| Ciche remote fallback | wyciek danych | local-only deny, egress gate i testy |
| Overbooking darmowych zasobów | nieoczekiwany koszt | ledger, hard budget i free/paid state |
| Niezweryfikowane repozytorium | błędny kod/kontrakt | canonical URL, pinned commit, license check |
| Symulacja uznana za produkcję | fałszywa kwalifikacja | rozdzielone statusy evidence |
| Niepoprawny checksum release | uszkodzony artefakt | allowlist, clean verification, signature |
| OOM/thermal throttling | przerwane zadania i degradacja urządzenia | resource arbiter, limits, preemption |
| Agent prompt/tool injection | eskalacja/wyciek | scoped capability, sandbox, input validation |
| Uszkodzenie/wymazanie danych | utrata nieodwracalna | immutable backup, read-only GC i restore drill |
| Zbyt szeroki scope równoległych prac | niezgodność kontraktów | główna kolejność i macierz zależności |

## 8. Zasady raportowania postępu

Każdy etap raportować w stałym formacie:
1. **Zakres:** konkretny punkt roadmapy i wymagania.
2. **Stan przed zmianą:** commit, pliki, moduły, API i testy.
3. **Zmiany:** dokładna lista plików/kontraktów i uzasadnienie.
4. **Testy:** polecenia, liczby, środowisko, commit SHA, PASS/FAIL/NOT_RUN.
5. **Symulacje:** scenariusze i wyniki, wyraźnie oddzielone od testów rzeczywistych.
6. **Bezpieczeństwo:** Blue Team findings, poprawki i otwarte ryzyka.
7. **Wydajność:** baseline vs new result, p50/p95/p99, memory/throughput/cost.
8. **Status:** IMPLEMENTED_SOURCE / TESTED_LOCAL / SIMULATED / BLOCKED / NOT_RUN.
9. **Następny punkt:** dokładnie kolejny niezależny krok, bez omijania bramek.

Każda zmiana kodu musi mieć test regresyjny. Każdy nowy kontrakt — test zgodności. Każdy nowy storage path — test przerwanego zapisu, integralności i odzyskania. Każdy nowy adapter — test offline, auth, timeout, cancel, retry i redakcji sekretów.

## 9. Warunki końcowe: czym będzie ukończony Server Ultra

Server Ultra można uznać za gotowy dopiero wtedy, gdy:
- istniejący OMEGA-X/ATLAS działa jako wspólny control/execution plane;
- modele mają działające, kwalifikowane adaptery i wspólne manifesty;
- compute scheduler rzeczywiście rezerwuje i uruchamia zasoby, nie tylko je opisuje;
- SMBv jest działającym, odpornym magazynem, a nie planem pojemności;
- Super-Brain ma legalne i zweryfikowane wagi, format, sharding, loader i rzeczywisty rozproszony runtime;
- Universal Brain, DINT i pozostałe systemy naukowe mają jawne granice danych, licencji i reprodukowalności;
- agenci wykonują zadania poprzez kontrolowany runtime i uprawnienia;
- Mobile Edge oraz Game Mind Server są podłączone rzeczywistymi adapterami;
- repozytoria ekosystemu są zintegrowane kontraktowo i testowo;
- platforma przechodzi testy offline, integracyjne, E2E, fault, security, concurrency, restore i performance;
- istnieją aktualne SLO, raporty, SBOM, podpisane artefakty, procedura rollback i dowody kwalifikacji.

**Definicja sukcesu:** Server ma nie tylko znać zasoby i możliwości ekosystemu — ma je bezpiecznie, mierzalnie i powtarzalnie wykorzystywać, zachowując pełną kontrolę nad danymi, kosztami, integralnością i wykonaniem.

---

# HISTORIA I CHECKPOINTY WCZEŚNIEJSZYCH PRAC

Poniżej zachowano wcześniejsze wpisy, checkpointy i historię zmian. Są one dokumentacją historyczną, a nie automatycznym potwierdzeniem aktualnej gotowości.

> **Archiwum checkpointów 2026-12-19:** poniższe wpisy zachowują poprzednie etapy, wyniki i ograniczenia. Nadrzędny plan całego Server znajduje się na początku tego dokumentu; szczegółowa roadmapa U0–U7 w [ROADMAP_SERVER_ULTRA.md](ROADMAP_SERVER_ULTRA.md) jest jego uzupełnieniem. Audyt snapshotu: [SERVER_ULTRA_AUDIT_2026-12-19.md](SERVER_ULTRA_AUDIT_2026-12-19.md). Liczby i wyniki historyczne należy interpretować wyłącznie w kontekście wskazanego commita, środowiska i testów.

# Server Ultra — foundation U0 (2026-12-18)

- Added atlas/server_ultra.py: strict resource/workload contracts, deterministic privacy- and cost-aware CPU/GPU/NPU/LLM placement proposals, SMBv full-copy volume planning over encrypted SMB3.1.1 failure domains, aligned Super-Brain weight-shard sizing, and architecture manifest.
- Added catalog/server_ultra_repositories.json as an ecosystem inventory. As of 2026-12-19, 15 GitHub repository metadata/HEAD snapshots are verified, while Omega-X-Evolution and NewGPT on GitLab remain unresolved; metadata verification is not integration and no sync is performed.
- Added provider/runtime adapter inventory as ADAPTER_CONTRACT_ONLY; no false claim of universal live connectivity.
- Added server-ultra-spec and server-ultra-plan CLI commands and tests/test_server_ultra.py.
- SMBv means Server Multi-Backend Volume in this repository. It is a logical planning layer over existing SMB3.1.1/CAS/replication, not a new wire protocol, RAID or erasure-code implementation.
- Super-Brain weight planning does not create weights or train a model. Full training/runtime, live telemetry, SMB I/O and APEX-TWIN physics validation remain roadmap gates.
- Test source is committed but NOT_RUN in this session. A clean-checkout run and full regression are still required.

---
# DINT calibration and spatial-bias routing checkpoint — 2026-12-18 (main)

- Added calibration dataset v2 in `atlas/dint_calibration.py`: fixed 64×260 Server-v1 feature contract digest, `QUERY_KEY_PAIR` observation unit, explicit authorization-basis declaration, source/evaluator/preprocessing/split digest claims, hashed sample and source-group IDs, and three required disjoint source-unit splits (train, validation, held-out).
- V2 selects ridge regularization on validation only, refits once on train+validation, evaluates the held-out split once, and applies predeclared mean-RMSE / worst-head-RMSE / mean-MAE thresholds. Sample IDs must be globally unique; source-group hashes cannot overlap across splits; the total sample limit is 10,000. Numeric success yields `HELDOUT_THRESHOLDS_MET_REQUIRES_INDEPENDENT_REVIEW`, never automatic production acceptance.
- Kept legacy calibration v1 for compatibility; `--regularization` is now v1-only and is rejected for v2 rather than silently ignored. Calibration input is opened with no-follow file access and must be user-owned, single-link, regular and mode 0600 or stricter; duplicate JSON keys, non-finite constants, oversized or concurrently changed input are refused.
- Added `atlas/dint_routing.py`: explicit `disabled` default, `signal_only`, `differential_only` and `both_experimental` routes. It checks the HCP bias schema/layout, 260-column convention, connectome/basis digests, solver identity, dimensions and finite matrix values. Enabled routes remain experimental and never return `production_accepted=true`.
- Updated `atlas/cli.py` with `dint-routing-policy` and `dint-route-plan`; updated `super-brain-spec` to publish the calibration feature-contract digest and the unselected route state.
- Added `catalog/dint_calibration_v2.schema.json`, `docs/DINT_CALIBRATION.md`, `tests/test_dint_calibration_v2.py`, `tests/test_dint_routing.py`, and `tests/test_dint_calibration_cli.py`.
- Source boundary: the DINT paper defines signal/differential/integral attention, but the Super-Brain PDF does not say which attention branch consumes the extra HCP/Legendre prior. The routing default therefore stays disabled. No target data or trained coefficients were fabricated.
- Verification: the new source test inventory is 13 v2 calibrator + 8 routing + 5 CLI tests, with the legacy v1 regression suite retained. These tests are **NOT_RUN** in this session. A clean-checkout Python run is still required; no paid remote runner was started.
- Remaining gate: ingest authorized, hash-verified query/key-pair targets, freeze source mapping/preprocessing and independent source-unit splits, run v2, review held-out metrics independently, then conduct the branch ablation. No production route or Super-Brain weights are accepted here.

---

# Super-Brain modality input contract checkpoint — 2026-12-18 (main)

- Added `atlas/modality_contracts.py`: a versioned metadata-only contract for all nine logical input groups and eleven leaf streams. It freezes descriptor field sets, canonical axis order, shape/rank/element bounds, supported dtypes, provenance declaration fields and stream-specific geometry/clock constraints.
- Added exact sampling/window policies only for EEG, MEG, iEEG, fMRI and fNIRS by reusing the existing Universal Brain processor contract. These values apply to that adapter profile; they are not generalized as universal acquisition rates for all Super-Brain devices. Virtual short-channel regression must inherit its parent fNIRS timebase/rate/window and bind the same recording digest. Neuropixels remains event-clock based; two-photon and peripheral streams are operator-clock based; sMRI/DTI are spatial volumes without a temporal sampling rate.
- Added validation of MEG sensor direction/type, EEG/iEEG coordinate declarations, fs_LR grayordinate order/count, HbO/HbR fNIRS pairing and minimum source-detector distance, Neuropixels event metadata, two-photon timestamp digest, affine invertibility/positive voxel spacing, DTI b-value/b-vector geometry, peripheral clock synchronization and declared source authorization.
- Added CLI commands `modality-contract` and `modality-validate`; the latter validates descriptor metadata only and requires `--parent-fnirs` for the derived virtual short-channel stream.
- Connected the stream-contract schema/status/count/digest to `super-brain-spec`. Added `docs/MODALITY_CONTRACTS.md`, `tests/test_modality_contracts.py` and `tests/test_modality_contract_cli.py`.
- **Stage boundary:** canonical metadata envelopes, axis names and validation rules are now represented in source. Device-specific channel/ROI/probe counts, exact tensor dimensions, frame/sample clock drift, source-file checksums, conversion correctness and scientifically validated preprocessing remain open until authorized real acquisition/source material is staged. No arbitrary shapes/rates have been filled in.
- **Verification:** test source is committed but **NOT_RUN** in this session. GitHub source writes are not Python test execution. Run the two focused suites and `python tools/verify.py` on a clean checkout before treating the code as verified.
- Next ordered gate remains authoritative acquisition metadata and raw-source ingestion for all eleven streams; only after that should production DINT calibration and the real 454-node HCP spectral stage proceed. See [modality contracts](MODALITY_CONTRACTS.md).

---

# HCP production pipeline continuation checkpoint — 2026-12-18 (main)

- Added `atlas/hcp_artifacts.py` and `catalog/hcp_artifact_requirements.json`: an offline-first four-artifact staging contract for the standard 360-region HCP-MMP1.0 core, optional separate 47-region custom cortical extension, separate 47-region subcortical extension, and raw 454-node tractography source. Raw files and region-index sidecars are independently SHA-256 pinned; regular-file/no-follow reads, byte limits, duplicate-JSON-key rejection, region counts, ID continuity, hemisphere balance and the 360+47+47 source-group partition are checked. No source bytes or digest values are fabricated. Structural sidecar checks are not independent source-label attestations.
- Extended `atlas/hcp_connectome.py`: production 360/407 cortical profiles require an independently pinned `atlas_core_sha256` in addition to the pre-existing extension and tractography digest claims. Machine reports mark these claims as not independently verified until an artifact-set check is performed.
- Added `atlas/hcp_spectral.py`: optional SciPy/ARPACK `eigsh` adapter over the normalized-Laplacian `LinearOperator`, deterministic initial vector, smallest-algebraic eigenpair request, fail-closed ARPACK non-convergence, canonical eigenvector signs, solver/runtime module fingerprint, and post-solve checks for (U^TU) and (LU=U\Lambda). The fingerprint explicitly excludes some dynamic BLAS/LAPACK dependencies; package lock and wheel hashes remain required for a full supply-chain pin.
- Added `atlas/dint_calibration.py`: deterministic ridge fitting for the externally supervised 64×260 Server-v1 coefficient interface. Training/held-out sample IDs must be disjoint, at least 260 train rows are required, source/evaluation code hashes are required, and train/held-out MAE/RMSE plus dataset/model digests are produced. This is coefficient calibration only, not Transformer training or production acceptance.
- Added ATLAS commands: `hcp-artifact-requirements`, `hcp-artifact-set`, `hcp-harmonics` and `dint-calibrate`. `hcp-harmonics` requires the full four-artifact 454 profile and matching hashes in connectome provenance. `hcp-preflight` now defaults to the standard 360-cortical profile; request the custom 407-cortical profile explicitly.
- Added new test suites: `tests/test_hcp_artifacts.py`, `tests/test_hcp_spectral.py`, `tests/test_dint_calibration.py` and `tests/test_hcp_pipeline_cli.py`; updated the HCP parser fixtures for the production core pin. These are source tests only and remain **NOT_RUN** in this session. GDP Desktop returned `account_link_required`, so no local repository checkout or test runner was available.
- Added `docs/HCP_PIPELINE.md` and optional `requirements-hcp-spectral.txt`. The requirement pins are major/minor compatibility ranges, not wheel hashes; retain deployment-specific lockfiles and wheel hashes. Before eigensolving, the 454 connectome must match the pinned tractography index and all three region catalogs in exact label order and source-group partition.
- Current gate: no real atlas files, extension files, raw tractography, 454-node connectome, production 256-harmonic basis, or DINT calibration dataset are present. No training data or model weights were generated. No GPU/runtime/clinical claim is made. Full verification and hardware qualification remain open.
- Work target remains repository `mojealterego/Server`, branch `main`; no branches, deletions, APK or force-push.

---

# HCP connectome + DINT spatial bias checkpoint — 2026-12-17 (main)

- Atlas count source check: the original HCP-MMP1.0 has 180 cortical regions per hemisphere (360 total), as described by [Glasser et al., Nature 2016](https://www.nature.com/articles/nature18933) and the [HCP neuroimaging overview](https://pmc.ncbi.nlm.nih.gov/articles/PMC6172654/). The PDF's 407 figure is retained only as a custom extension profile, not attributed to the standard atlas.
- Added atlas/hcp_connectome.py: versioned connectome ingestion contract with the standard HCP-MMP1.0 core fixed at 360 cortical regions (180 per hemisphere). The PDF's 407-cortical + 47-subcortical = 454 profile is represented only as 360 standard HCP-MMP1.0 regions + 47 separately identified/hash-claimed custom cortical-extension nodes + 47 subcortical nodes. Production nodes require explicit source_group/index ranges: MMP 0–359, optional custom cortex 360–406, then subcortical nodes 360–406 or 407–453 respectively. It includes source provenance, canonical payload SHA-256, strict undirected edge validation, 454-node/102,831-edge bounds, isolated-node and overflow rejection, component report and normalized Laplacian \(L=I-D^{-1/2}WD^{-1/2}\).
- Added harmonic-basis validation for \(U^TU=I\) and \(LU=U\Lambda\), including eigenvalue range/order, orthogonality error, residual and basis digest. A standard-library cyclic Jacobi solver is limited to fixtures up to 64 nodes. Full 454-node production basis creation fails closed unless a solver callback, stable solver identifier and solver-artifact SHA-256 claim are supplied; the host must independently verify that digest against the solver artifact. No HCP eigenbasis is included in this repository.
- Added bounded delay history (max 454 nodes, 4096 frames, 18 ms) plus physical delay conversion \(\tau_{jk}=d_{jk}/v_{ax}\) with \(v_{ax}=8\,m/s\), long-range threshold \(>90\,mm\), 2–18 ms validation and distinct 2 ms local-gamma constant. Added bounded timestamped complex-state history with linear interpolation and fail-closed underflow/overflow.
- Added DINT spatial-bias adapter: 64 heads, 260 Server-v1 coefficients per head = 256 HCP graph-harmonic pair features + Legendre P1–P4 over normalized MNI direction cosine. P0 is omitted because a query-row constant cancels in row-wise softmax. **The PDF specifies shape (64,260), 256 harmonics and Lmax=4 but does not define the 260 coefficient packing. Server-v1 is an explicit engineering convention, not a recovered source mapping.** The adapter does not invent trained coefficients or auto-inject the bias into both DINT branches.
- Added ATLAS hcp-preflight CLI to validate a locally staged connectome JSON and write a machine-readable report. The report marks source_artifact_hash_verified=false, cortical_extension_hash_verified=false and subcortical_extension_hash_verified=false until the original tractography artifact is supplied and independently hashed.
- Integrated four small-fixture gates into super-brain-sim: connectome provenance/normalization, graph harmonic eigenpairs, HCP+Legendre bias layout and physical-delay history interpolation. These are tiny deterministic fixtures, not a real 454-node biological connectome.
- Added HCP tests: tests/test_hcp_connectome.py (41 methods) and tests/test_hcp_connectome_cli.py (2 integration methods). Combined with Super-Brain/DINT tests (tests/test_super_brain.py: 65; tests/test_super_brain_cli.py: 4) the current source inventory is **106 unit-test methods + 6 CLI integration methods = 112 total**. All committed methods remain **NOT_RUN against the GitHub checkout** in this session; the available GDP node is a seeded demo workspace and the execution host cannot resolve GitHub for a real clone.
- atlas/neuro_model.py and atlas/neuro_executor.py remain unchanged. No branches or deletions. No real HCP tractography artifact, 256-vector 454-node basis, trained DINT spatial coefficients, full oscillator network or 240B model weights were introduced. The standard atlas core remains 360 cortical regions; the 47 additional cortical nodes in the PDF's 407 count are a separate custom extension and are not part of standard Glasser HCP-MMP1.0.
- Next gate: stage and hash-pin the original HCP-MMP1.0 360-region core, the custom 47-region cortical extension and the 47-region subcortical extension as separately identified artifacts; choose and fingerprint a production symmetric eigensolver; generate 256 harmonics on the reconciled 454-node graph; verify all eigenpair/orthogonality gates; then calibrate and train the Server-v1 260 coefficient interface against the intended DINT signal/differential path. Keep the source PDF's undefined coefficient mapping explicit unless an authoritative mapping is provided.

---

# Super-Brain architecture integration checkpoint — 2026-12-17 (main)

> Historical checkpoint: this captured the earlier Super-Brain-only stage. Its test counts and HCP status are superseded by the current HCP connectome + DINT checkpoint at the top of this file.

- Source reviewed: 24-page PDF `Architektura wag, topologia synaptyczna i weryfikacja numeryczna systemu Super-Brain jako rozszerzenia AETHER-Neuro`. Its four variants, expert populations, SB-Ultra 12-group tensor inventory, precision split, neuromodulation, dendritic response, Dale E/I, Mamba-3, Kuramoto–Hopf, fast memory and NREM/REM policies were translated into a separate ATLAS research module.
- Added `atlas/super_brain.py`: immutable variant/spec manifest; rounded per-group vs exact summary counts; explicit theoretical storage arithmetic; CompleteP/μP and Muon/AdamW policy metadata; deterministic CPU reference operators for DA/NE/ACh/5-HT; the published causal multi-head DINT operator (signal attention minus λ-scaled differential attention plus λ-scaled prefix-integral importance), with the Super-Brain PDF's fixed λ_init=0.8 default and the DINT paper's depth-dependent initialization schedule exposed as an optional reference; batch/token L2/3 basal-apical dCaAP with a separate L5 BAC event path; SN top-k; Dale signed initialization; Mamba-3; one Kuramoto–Hopf step; Gated DeltaNet/Titans; Fisher/SHY/REM; and CompleteP/μP.
- Added ATLAS commands: `super-brain-spec` emits JSON architecture and storage metadata; `super-brain-sim` executes the small CPU reference scenario suite. SB-Ultra BioMix-4.7 storage mode is not exposed for the other variants.
- Added `tests/test_super_brain.py` (65 methods), `tests/test_super_brain_cli.py` (4), `tests/test_hcp_connectome.py` (35) and `tests/test_hcp_connectome_cli.py` (2). Aggregate inventory: 100 unit methods + 6 CLI integration methods = 106 total. All are source counts only and remain **NOT_RUN against the GitHub checkout** in this session. No prior scratch-prototype result qualifies the current committed source.
- Existing `atlas/neuro_model.py` and `atlas/neuro_executor.py` remain unchanged. They implement the licensed Meta FAIR Universal Brain admission/executor path; Super-Brain is a distinct architecture specification and must not be presented as a trained Universal Brain checkpoint.
- Full-model implementation remains **OPEN**: no 0.628B–240.236B weights, optimizer/training pipeline, real hash-pinned 454-node tractography or production harmonic basis, complete 48-layer graph/oscillator execution, differentiable training integration, tensor/expert-parallel scheduler, multi-GPU inference or actual Super-Brain checkpoint. The Server-v1 Legendre/HCP bias convention is implemented but has no trained coefficients and does not resolve the PDF's unspecified 260-column source packing. GPU Fabric single-device admission is not a distributed 240B model runtime.
- DINT implementation source: the architecture PDF's table did not give the full DINT equations. The implementation uses Cang et al., *DINT Transformer*, EMNLP 2025, DOI `10.18653/v1/2025.emnlp-main.495`, including causal prefix-integral importance and unified λ=γ row normalization.
- Source epistemic boundary: PDF's six numerical tests and reported PASS values are author-reported results; no executable source/raw fixtures were supplied. This integration does not claim to reproduce those six experiments. Dale's local spectral guard currently uses a deterministic real-vector power-iteration growth estimate, **not an exact eigensolver**.
- Source discrepancies remain explicit: PDF p. 9 reports 123.1 GiB for full INT4; 4 bits × 240,235,764,426 slow parameters plus separately counted fast weights yields approximately 111.87 GiB. No additional storage term explaining the difference is specified. The input registry now normalizes nine logical front-end groups by treating fNIRS+virtual-SCR and sMRI/DTI as composite groups while preserving their members. Raw channel layouts and device-specific tensor shapes remain open and must be frozen before real data ingestion.
- Next ordered implementation gates: (1) freeze canonical raw tensor shapes, channel layouts and per-device sampling contracts for the nine registered modality groups; (2) calibrate/train the Server-v1 HCP+Legendre coefficient interface and confirm which DINT branch consumes it; (3) ingest the real hash-pinned HCP tractography artifact and generate/validate 256 harmonics with a pinned production eigensolver on all 454 nodes; (4) reproduce all six source experiments with deterministic fixtures and an independent spectral solver; (5) define tensor/expert parallel layout, quantization kernel and multi-GPU scheduler; (6) only with licensed hash-pinned weights and sufficient hardware, implement and benchmark full training/inference.
- No branches or deletions. APK remains outside this Server stage.

---

# Docker runtime simulation hardening checkpoint — 2026-12-17 (main)

- Repository: `mojealterego/Server`; all edits are on `main`. No branches or deletions. APK remains outside this Server qualification point.
- Source review found authentication gaps in the simulation models: FTPS data-channel setup/transfers and SFTP reads/writes could be called without a successful login/key authentication. FTPS TLS renegotiation also retained modeled authentication state. These false-positive paths are now closed.
- FTPS now requires an authenticated TLS session plus private data-channel protection for upload/download. TLS renegotiation resets authentication and data-channel state; failed re-authentication clears the prior session. SFTP reads/writes require successful public-key authentication. Unknown SMB share reads return a controlled `ProtocolDenied`, not an uncaught `KeyError`.
- Lifecycle fault injection now covers secret permission denial, resource-limit admission rejection, readiness timeout, bounded retries, unknown fault-mode rejection, and clearing a previously ready service before restart. Unknown service stop requests fail without creating operator-stop state.
- FTPS negative scenarios now use independent sessions so that one failed login cannot contaminate the reason for later scenario outcomes.
- Current source inventory: `tests/test_docker_runtime_simulation.py` has 41 test methods; `tools/docker_runtime_sim.py` plus its JSON report path describe 36 deterministic scenarios. These are counts from source inspection only, **not execution results**.
- Verification status: **NOT_RUN** for the changed test modules and full suite. The available GDP target reports a seeded demo workspace rather than the Server checkout; direct checkout from the execution host failed DNS resolution. No test pass is claimed.
- Docker/OCI qualification remains **OPEN/BLOCKED**. This patch changes behavioral simulation only; it does not start Docker, launch an OCI container, execute in-container protocol probes, or certify resource/cgroup behavior.
- Next ordered gate: run the focused Docker test modules and full `python tools/verify.py` on a real, authorized local checkout; then run Compose startup, readiness, restart, mount/user/capability/resource inspection and native FTPS/SFTP/SMB probes inside actual containers on a host with delegated writable cgroup v2 and required namespace/mount permissions. Keep simulation and OCI evidence separate.

---

# Continuation checkpoint — 2026-12-16 (main)

- Repository: `mojealterego/Server`; work remains on `main`. No branches or deletions. APK packaging remains outside this repository stage.
- Latest inspected source commit: `f703a99479da3dd7631d5fd07d68ce6f0cbd7d2f` (CUDA tensor placement and private per-request cache/temp paths for Universal Brain).
- Current added scope: NVIDIA GPU Fabric Blackwell MIG + RTX 6000 Ada time-sliced profiles and SUMS lifecycle policy; Universal Brain research-only preflight and local network-isolated embedding executor; ATLAS `neuro-plan` / `neuro-run` integration.
- Static test inventory from the current source: `tests/test_gpu_fabric.py` contains 70 test methods and `tests/test_neuro_model.py` contains 78 test methods (148 combined). These counts are a source inventory only, **not an execution result**.
- Verification truth: the 148 focused test methods have **NOT_RUN** in the currently available session. The historical 928/928 baseline predates these additions and must not be presented as coverage of them. The repository's `python tools/verify.py` command remains the required complete local regression entrypoint; no GitHub Actions result substitutes for local execution.
- Universal Brain runtime remains unqualified: official model weights were not executed; the available sandbox denies `unshare --net` with `Operation not permitted`. No clinical capability, hardware reservation, CUDA execution, or production inference is certified.
- Docker/OCI runtime qualification remains **OPEN/BLOCKED**: source/unit tests, Compose configuration and host-native protocol tests do not establish actual OCI container startup, in-container FTPS/SFTP/SMB probes, container health/restart behavior, or VPS deployment. The OCI preflight is read-only and cannot close this gate.
- Next ordered work: continue the Docker runtime lifecycle qualification without weakening isolation—first extend deterministic fault-injection coverage for container lifecycle/readiness/restart/resource and secret boundaries, then run real OCI E2E only on a host with delegated writable cgroup v2 and the required namespace/mount permissions. Keep simulation and real-runtime evidence separate.

---

# OCI runtime preflight — 2026-12-11 (main)

- **Point 1: DONE — safe qualification mechanism prepared.** Added `tools/oci_runtime_preflight.py`, a read-only Docker/OCI readiness probe with machine-readable `READY` / `BLOCKED` output and bounded command timeouts.
- Checks: Docker CLI presence; daemon API and Linux OSType; cgroup version/driver; registered default OCI runtime; Docker Compose plugin; rootless/cgroup-v2 compatibility warning/failure.
- Safety: fixed argv only, no shell; no container/image create/remove/pull; no Compose startup; no cgroup writes, mounts, namespace entry, daemon reconfiguration or endpoint/credential output.
- Added 19 focused unit tests covering missing CLI/daemon, malformed/oversized metadata, non-Linux engine, unsupported cgroups, missing OCI runtime, rootless cgroups, Compose failure, timeout and endpoint/stderr redaction. Local focused run: **19/19 PASS**; Python compileall passed.
- Integrated the preflight machine report into `tools/verify.py`. An unavailable daemon is recorded as `readiness_status=BLOCKED` without falsely failing the local code suite; a broken preflight implementation fails verification.
- Execution-environment result during this work: **BLOCKED** because the current runner has no Docker CLI. This is an environment finding, not an OCI runtime qualification result.
- **Boundary:** `READY` means metadata and client preconditions only. It does not certify container creation or service execution. The next point remains the actual isolated OCI container-start and Compose runtime qualification.
- No APK work, branches or deletions. All repository changes were committed to `main`.

---

# Docker qualification checkpoint — 2026-12-11 (main)

- **Docker stage: OPEN / NOT ACCEPTED.** The previous claim of completion from simulation alone was incorrect. The user asked for a real engineering closeout; the remaining OCI/container startup gate must not be hidden behind SIM_PASS.
- Latest clean-checkout full regression: **977/977 PASS**, zero failures/errors/skips/expected failures; 11 shell syntax checks PASS; Python compileall PASS; PHASESHIFT synthetic benchmark 200/200 PASS. Job: 6b1b57207e960a4a6335e964.
- Focused Docker/SMB suites: **60/60 PASS** (18 Docker artifact contracts, 31 deterministic simulation tests, 11 SMB policy tests). The simulator passed 27/27 named scenarios; it remains supplemental and is not daemon/container evidence.
- Current Compose files: base, merged SMB profile and media profile **3/3 PASS** with Compose v2.39.1 in the clean runner; same verification job as above.
- Current runtime Dockerfiles rebuilt by Kaniko v1.23.2 from the current service-code snapshot on main; no push to a registry. Job: 6b1b56097e960a4a6335e406. Archive SHA-256 values are recorded in reports/docker-qualification-2026-12-10.md.
- Actual daemon/protocol tests outside containers now pass:
  - FTPS / ProFTPD native E2E, job 6b1b58d47e960a4a6335f0e8: TLS 1.2 and TLS 1.3; TLS session reuse; protected passive PUT/GET; cleartext login and wrong-password login rejected.
  - SFTP / OpenSSH native E2E, job 6b1b542e7e960a4a6335da0e: public-key authentication; PUT/GET read-back; unauthenticated login rejected; chroot traversal denied. authorized_keys is root:root 0644; host private key remains root:root 0600.
  - SMB / Samba native E2E, job 6b1b55387e960a4a6335df94: SMB2 signed PUT/GET; SMB3 encrypted PUT/GET; models share read-only; wrong account/cross-share ACL and SMB1 denied.
  These were host-level daemon tests against the repository entrypoints/configs, not Docker containers. Do not report them as container E2E.
- Defects found and fixed by the native tests:
  - Removed unsupported ProFTPD IdentLookups off (it caused ProFTPD config validation to fail).
  - Adjusted ProFTPD logging for Docker-managed /dev/stderr symlinks; both system and transfer logs use /dev/stderr.
  - Installed the public SFTP authorized_keys file as root-owned 0644 so sshd can read it; the private host key remains 0600.
  Regression assertions cover these changes.
- **Still open / not accepted:** actual docker compose up and OCI container creation; container health/readiness, process/user/capability/mount/resource inspection and logs; native protocol probes performed from inside the actual images; restart/failure behavior under Docker; production VPS deployment.
- Runner limitation remains: the hosted execution environment has a read-only cgroup v2 mount and lacks mount/user-namespace privileges required by OCI. Do not disable isolation or mislabel host-level daemon tests as Docker tests.
- Continue on main; no branches, no deletion. APK packaging is unrelated to the Server Docker gate.

---

# Continuation checkpoint — 2026-12-10 (main)

- Repository: `mojealterego/Server`. All work stayed on `main`; no branches were created and no files were deleted. APK/build packaging is separate from the Server Docker stage and is not a Docker acceptance condition.
- Verified source HEAD: `0de73938b263ba141f0cfad1b4222531eda547a5`. The closeout evidence is recorded in `reports/replication-mtls-fencing-implementation-review.txt`.
- v4.7 replicated CAS software scope is implemented: signed receipts and size binding; PHASESHIFT privacy admission; conservative repair; receipt-pinned read-only GC planning; durable bounded queue/worker; TLS 1.3 mTLS authority with monotonic per-artifact fencing, immutable CAS writes/read-back, authenticated namespace-root mapping, heartbeat renewal and graceful handler drain.
- Focused verification: `bash tools/verify_replication_v47.sh` PASS — 116/116 tests across nine modules, including five local Rclone subprocess fault-injection cases; compileall PASS.
- Full repository verification: `bash tools/verify.sh` PASS on the same source SHA — 928 tests, zero failures/errors/skips; 11 shell files pass syntax checks; Python compileall PASS; synthetic PHASESHIFT benchmark 200/200 certificates PASS. Docker compose configuration is NOT_RUN because Docker is absent in the CPU runner.
- v4.7 software verification gate: **DONE**. This does not certify real provider interoperability, cloud/VPS deployment, physical Android/Termux behavior, independent provider failure domains, production throughput or production release. Those remain explicitly NOT_RUN. GC remains PLAN_ONLY with no delete/apply path. The mTLS authority remains single-active, not multi-master HA/consensus.
- Docker Compose qualification: **PASS (3/3)** with Compose V2.39.1 — base, merged SMB profile and media profile. Docker daemon 20.10.24/VFS initialized in the HF runner.
- Docker images: **4/4 built** with Kaniko 1.23.2 from the repository Dockerfiles. FTPS, SFTP and media-worker built from `fd63cb9db6099440ab1d693c87eda6fd121598a7`; final SMB rebuilt from `8cf07168607b6978e372656e88833b7bf5e6c6c3`. OCI/Docker archive hashes and image config digests: `reports/docker-qualification-2026-12-10.md`. Archives were emitted as job artifacts only, not pushed to a registry.
- Fixed SMB image build: apt package configuration now uses noninteractive mode and `--force-confold`; deterministic NetBIOS identity `OMEGASMB` avoids dependence on the build host name.
- Verification after Docker changes: `tests/test_docker_artifacts.py` 16/16; `tests/test_smb.py` 11/11; latest `bash tools/verify.sh` **PASS — 944/944**, zero failures/errors/skips/expected failures; shell syntax, Python compile and PHASESHIFT 200/200 PASS. All Compose profiles revalidated.
- Docker runtime gate: **OPEN/BLOCKED**. BuildKit's mount-based build path is unavailable; Kaniko successfully built the images, but OCI container creation fails because `/sys/fs/cgroup` is read-only. HF sandbox also ran with UID 20000, no effective capabilities and a read-only cgroup v2 mount. Buildah's user namespace path was denied. No authenticated FTPS/SFTP/SMB container startup or Docker Compose `up` has been certified.
- Production VPS deployment and authenticated protocol E2E remain **NOT_RUN**. Do not mark the Docker stage complete until a Linux host with writable delegated cgroup v2 and required mount/namespace permissions runs Compose services and all protocol probes. Full evidence: `reports/docker-qualification-2026-12-10.md`.
- Next: continue the remaining Server roadmap in order. Keep real deployment/device qualification separate and build/package APK only at the final delivery gate.
---

# ENGINEERING ACCEPTANCE — simulation-first, final Android qualification (2026-12-02)

Operator decision: continue implementation and engineering acceptance without waiting for external infrastructure. When independent architecture is unavailable, exercise the actual software through controlled, reproducible fault-injection simulations. Record the boundary and evidence explicitly. A simulation may satisfy a modeled contract (SIM_PASS), not certify native protocol interoperability, physical infrastructure, or deployed performance. Android hardware qualification is deferred to the final delivery gate; it is not a blocker for intervening software work. Preserve all requirements and distinguish SIM_PASS, LOCAL_PASS, DEVICE_NOT_RUN and external deployment evidence. Full source regression is still required; an unavailable checkout is not a substitute for it.

## MOBILE-PROFILE-SIM — joint supervisor fault qualification

- Added `tests/test_mobile_full_profile_simulation.py` to exercise the actual supervisor, node guard and mobile backup adapter using four real local subprocesses and TCP fixture listeners. Simulated Samba/FTPS interfaces and authenticated transfer outcomes, real SSH identification/HTTP challenge readiness checks, real SIGTERM, real kernel flock, and a real offline backup-shell fixture. Covered graceful shutdown, SMB exit, FTPS exit, rejected authentication, and WebDAV without the mandatory auth challenge. Checks peer process cleanup, durable marker removal after clean shutdown, backup exclusion during runtime and acceptance afterward, and preservation of an existing local file.
- Evidence: source commit `9dce31f4aa5d968b2435d6f9aa064853d52fcfa6`; verified nine unchanged source/test Git blobs against its tree; new test blob `1d877b8ede19add56accfac97a96139bc03ff267`. Linux x86_64, Python 3.13.5. Final selected regression in six isolated unittest invocations: test_mobile_backup.py 10/10; test_backup_crash_guard.py 3/3; test_mobile_install_start.py 6/6; test_node_guard.py 12/12; test_node_guard_supervisor.py 8/8; test_mobile_full_profile_simulation.py 5/5. Total 44/44, zero final failures/errors/skips. Command for each: `python -m unittest discover -s tests -p <filename> -v`. Python compileall and Bash syntax exit 0. Combined final log SHA-256 `0dcc93dfa91bfdf5e383306ad3a189a042b03c41918151e65717168c07761a06`.
- Initial combined execution showed a failure and hit the runner timeout; a later run of the initial test version passed 44/44. Added bounded TCP readiness checks for the SMB/FTPS fixture processes. A single combined run of the final version hit the execution limit; all six final split runs completed successfully. Do not treat this as repeated proof of timing stability.
- Status: SIM_PASS for the five modeled lifecycle scenarios; LOCAL_PASS for 39 selected regressions. Real SMB, SFTP, WebDAV and FTPS wire operations, actual cloud replication, physical HA, full repository regression, and cross-protocol write synchronization are not established by these tests. Full checkout still fails DNS in the execution runner. No production certification.

---

# MOBILE-INSTALL-PROFILE — correct installer initialization (2026-12-02)

- Fixed install-termux.sh --start to initialize and run using the same parsed options via omega_node.py init-run. Previously --root and --without-webdav were ignored during initialization, causing a second unrelated state root or unnecessary credentials. Existing init and run commands retain their behavior. A failed initialization prevents startup.
- Evidence: base 57a23be9e8bef664d3bb22d0ba6b08aab05b51d8; original omega_node.py, install-termux.sh, node_guard.py and mobile_backup.py matched Git SHA. RED: 2 argparse errors (missing init-run); subsequent real Bash fixture reproduced wrong forwarding (1 failure). GREEN: 39/39, zero errors/failures/skips, 6.806 s, Python 3.13.5 Linux x86_64. Command python -m unittest discover -s tests -v in isolated mobile guard/backup/installer subset; bash -n termux/install-termux.sh and python -m compileall -q termux tests passed. Bash executed with only Android environment guard substituted and package/client binaries mocked; not a native Termux install.
- Tested blobs: omega_node.py 4b857ff200db3129f926c5df63fc0ed80f6a65ea; install-termux.sh ee30790014f08b251bbce6a0596ad721a8612d86; test_mobile_install_start.py 3b6a7a0c854372e7e16710223b77af6fb9de77e8. Log SHA256 c504f292cc584fb0ca4fbfb8d0000e1ce77984d34d8e57cac031a1f31de7ad16.
- Full regression remains NOT_RUN (fresh git ls-remote exit 128, DNS failure). Actual Android SMB/Rclone/FTPS, cloud, HA and cross-protocol write synchronization remain open. No production certification.

---

# MOBILE-CRASH-GUARD — fail-closed supervisor/backup recovery (2026-12-02)

- IMPLEMENTED / TESTED_LOCAL_FOCUSED: safe exclusive node lock (reject symlink, hardlink, unsafe owner/mode and changed inode); durable owner-private .node-active marker created and fsynced before launching managed services. The supervisor closes peer processes and managed SMB/FTPS resources before explicitly marking clean. Controlled failure after successful resource acquisition and cleanup permits restart. Abrupt termination, uncertain managed startup failure or cleanup failure retains the marker. Mobile backup checks it under the same .node.lock before executing the cloud script.
- Recovery policy: a valid changed kernel boot ID allows automatic removal of the old marker under lock. If the boot ID cannot be read, or the marker is damaged, recovery is manual: fully reboot the physical device, ensure no automatic or independently started OMEGA services are running, then have the operator inspect and clear only the stale marker under the exclusive node lock before starting the supervisor. Never remove .node.lock or .node-active to bypass a live process. This policy may intentionally deny service after uncertain startup. Android access to boot_id and filesystem fsync still require device verification.
- Scope: marker guards newly supervised sessions, not older already-orphaned processes, direct generic backup.sh or independently launched writers. It does not implement transactional cross-protocol writes, nor independently establish that native daemon descendants have all exited. Update from a stopped node (preferably after reboot).
- Evidence: tested base 707f8652bb02fabbe9940c33d24e294a890e0eee; reconstructed original omega_node.py (c70261d662033966b7a72f5af2372ae6ab497a2e), mobile_backup.py (ef1600b0c200576b9dd3ca4b67cb3dd905deb32c) and unchanged test_mobile_backup.py (ff5da6d5bbb5f4420223db77fbf9a2b06b20e8ca) with exact Git blob SHA. RED runs: missing module, 2 explicit-cleanup errors, 1 backup failure + 1 error, 3 supervisor failures, 2 unsafe-lock errors, 1 uncertain-startup failure. GREEN: 33/33 (23 new, 10 existing), 0 failures/errors/skips, 2.930 s; Linux x86_64, Python 3.13.5. Command `python -m unittest discover -s tests -v` in isolated three-module/four-test subset. Real local flock, files, abrupt os._exit(47), SIGTERM and real Python peer processes; controlled service/arbiter adapters and simulated boot ID changes. `python -m compileall -q termux tests` exit 0.
- Log SHA-256: 91cdc7cf7369422b484237a1f78f530757804984f4fdbc0027624abc71731285.
- Exact tested blobs: termux/node_guard.py 5e0ed09dc1c5990ae7e85acf645f89b897049828; termux/omega_node.py 8e4d51c95cc26237d6d2d96329e0600b925dbcea; termux/mobile_backup.py 3ca335f3bfab9b216b94ed2099a52bced2c6f725; tests/test_backup_crash_guard.py 02fcafc74c19174312ab8731a65015d193b43d04; tests/test_node_guard.py 7a8c6f3a59880cc467df87b30f4e07a55f393206; tests/test_node_guard_supervisor.py 4f3246a0b41542e1968aa6942a58beb49533df16.
- GATE-05/09 OPEN: full repository regression unavailable (git ls-remote DNS failure, 283 files/93 test modules at base); native Android Samba/Rclone/FTPS, cloud backup/restore and HA not run. No production certification.

---

# MOBILE-BACKUP — guarded offline cloud snapshots (2026-12-02)

- IMPLEMENTED / TESTED_LOCAL_FOCUSED: `python termux/mobile_backup.py crypt1:backup crypt2:backup` invokes existing cloud/backup.sh for the exact private node data directory. Use actual configured distinct rclone crypt aliases and paths. Stop the supervisor first; the adapter acquires its .node.lock nonblocking, returns 75 if busy, refuses unsafe lock and root/data paths, and retains the locked descriptor across the child process (above the existing shell's reserved fd 9). No files migrated, no provider activated. This is offline coordinated backup, not live snapshot isolation. Direct generic backup.sh and unmanaged writers are not protected by this node lock.
- Fixed backup.sh leaf-source symlink rejection before canonicalization (including trailing slashes) and removed --one-way from downloaded remote checks to require matching file sets before commit marker upload. An existing snapshot with extra metadata may now fail closed; use a fresh snapshot ID. Remote authenticity still depends on restore verification and operator-controlled configuration. Distinct aliases do not prove independent providers.
- Evidence: base b808db3a096e15783a247229939bd0b8772a72a8; original cloud/backup.sh, tests/test_backup.py and tools/snapshot_manifest.py matched Git SHA. RED missing new module, two failures in old backup contract, then one descriptor conflict failure. GREEN 15/15, 0 failures/errors/skips, 11.513 seconds, Python 3.13.5 Linux. Command `python -m unittest discover -s tests -v` in isolated backup subset. Actual flock, shell processes, file operations and snapshot manifest HMAC; controlled rclone boundary. `python -m compileall -q termux tests tools` and `bash -n cloud/backup.sh` exit 0. Log SHA256 182c341defba47bf7838a861ed6b396e0b4cb276a4e163e5c227fb4697d5ab22.
- Tested blob SHA: cloud/backup.sh 7b49598f90cd2549d74dfb8021165bfe850c7aa5; tests/test_backup.py 08099c6d5d273057af7c35c12daacc4f7a838038; termux/mobile_backup.py ef1600b0c200576b9dd3ca4b67cb3dd905deb32c; tests/test_mobile_backup.py ff5da6d5bbb5f4420223db77fbf9a2b06b20e8ca. Unchanged manifest fa5e7c40c46d8caa083002cac9e61db3ed5f64c3.
- GATE-05/09 OPEN: no real cloud transfer/restore, no physical S24 runtime, full repository regression unavailable (git DNS failure). Cross-protocol concurrent writes and HA remain unresolved. No release certification.

---

## Extended mobile storage regression — 2026-12-01

- Tested code commit: `ed10dac3e4db4bdee332f42e5a9c8c345122cecc`. Reconstructed four implementation modules and eight test files from exact Git blobs. Checked all 12 blob SHAs against the published tree; no edits to the tests for this run.
- Linux x86_64, Python 3.13.5, OpenSSL 3.5.5. Command `python -m unittest discover -s tests -v` in the isolated mobile storage subset: 69 executed, 0 failures, 0 errors, 0 skips, exit 0, 6.097 seconds. `python -m compileall -q termux tests`: exit 0. Real local HTTP/TCP fixture servers, real file operations, generated TLS certificate, and real Python peer subprocesses. Samba, OpenSSH, Rclone, actual pyftpdlib engine and Android were not executed.
- Log SHA-256: `f9d7d9bec52ed186da1433ce2025391757f03fddcde69264eda713af756a331a`.
- Exact Git blobs:

| File | Blob SHA |
| --- | --- |
| termux/mobile_ftps.py | 4f3441119e90d6ff904211bbec4ce059a82ca53a |
| termux/mobile_qualify.py | f0d3e9d4009cd50964bd873e98e0a5e64c51d5f6 |
| termux/mobile_smb.py | 11c017852ebc5be1ed9f16e3d4f969a909a44a05 |
| termux/omega_node.py | c70261d662033966b7a72f5af2372ae6ab497a2e |
| tests/test_mobile_ftps.py | a31699635de4ea06d7b05ceb425bf5eae3e8b2af |
| tests/test_mobile_qualify.py | d63e42db1dc65de5da96a777cfdc846e38c733dd |
| tests/test_mobile_readiness.py | 2ac52c0475a3dccee485e6af3bde74dc084e1460 |
| tests/test_mobile_shared_data.py | 3827f2e1e191573fcc2934172af0d645108da6bf |
| tests/test_mobile_shared_supervisor.py | cfa41e2a35f9b050d61de5279798e5d679ec87a8 |
| tests/test_mobile_smb.py | a6efe5d426a68044122c2c1ff0d9239e1ce93472 |
| tests/test_mobile_stack.py | aeb4e881f832a013463e59d1c812327a567419ff |
| tests/test_mobile_supervisor.py | 99b27ffce6f8012a42dc3fc3879d8a359a204d02 |

GATE-04: PASS for this isolated mobile storage regression only. Full repository regression, model/device tests, physical Android execution, cloud transfers and HA: NOT_RUN in this session. No release certification.

---

# MOBILE-SHARED-DATA — common encrypted SMB3 data namespace (2026-12-01)

- IMPLEMENTED / TESTED_LOCAL_FOCUSED: opt-in --share-data adds omega-data to the existing supervised SMB process, mapping the exact SFTP/WebDAV/FTPS data directory without migration. Requires an existing owner-private root and data directory, rejects symlinks and overlap with Samba state/model storage, preserves the existing three shares. Mandatory shared SMB3 readback checks actual local bytes and cleanup; SMB2 denial required. No cross-protocol concurrency or multi-tenant guarantee.
- Evidence: base 72f7f686722aca66900221a719467d0f257f5e3a; original omega_node and mobile_smb matched base Git SHA; existing test_mobile_smb and test_mobile_stack matched base Git SHA. Python 3.13.5. RED 12 errors (shared-data API missing), 3 errors (supervisor API missing). GREEN: 29/29 (15 new + 14 existing), no failures/errors/skips, `python -m unittest discover -s tests -v` in isolated two-source/four-test subset. Real local filesystem operations and four real Python child processes; Samba client and service/arbiter are controlled substitutes. `python -m compileall -q termux tests` exit 0. SHA-256: omega_node 1a97b1cae45d7b096bfc3c25182cd7fb9238da7852ff78a5728fed9ba27ac222; mobile_smb abbc892d939cb76307363cd974ab82a635e60065ab489073a5be35a70b980c1c; shared data tests df95e30b4f4dbf3ca33e8b3a0b240f9bfafd72e860f57d6eff548d11887e292f; supervisor tests 80c273b7c01e077015c89406b8d7a868d8acdc37f2723a2ede68f5e0c070c3e5.
- GATE-05/09 OPEN: complete repository checkout still unavailable (DNS failure on git ls-remote; codeload inaccessible); full repository regression NOT_RUN. Actual SMB3 wire, Android client, SFTP/WebDAV/FTPS interoperability, cloud and HA remain unverified. No deployment claim.

---

# MOBILE-QUALIFY — authenticated startup acceptance (2026-12-01)

- IMPLEMENTED / TESTED_LOCAL_FOCUSED: opt-in --qualify requires authenticated SFTP and WebDAV readback and cleanup before optional LLM launch. SFTP uses OpenSSH batch mode with pinned derived Ed25519 host key and private client key; disables password fallback and user SSH configuration. WebDAV uses direct loopback HTTP, interactive credential, bounded readback and cleanup after ambiguous upload acknowledgment. Supervisor tears down services if a probe fails.
- Evidence: base 18def64e7cad95d373d37bdb28fc5fab926b7c8e; Python 3.13.5; RED missing module and integration API; GREEN 45/45 focused local tests, real HTTP fixture transfers including wrong credentials, corruption, lost upload acknowledgment and cleanup; controlled OpenSSH adapter, real child-process cleanup. Commands: `python -m unittest discover -s tests -v`, `python -m compileall -q termux tests`, `bash -n termux/install-termux.sh` succeeded in isolated mobile subset. Source SHA256: mobile_qualify 0123c8095cafba5f1a23e642673105b794b69c988b33a95240c1078c79e89aca; omega_node 11c858ec5e3ba2f90bd65eaf344aa53a28284d4972b50d499ce4745f45c02434; tests b99ed97796bef59b975417e520235abc797c38a16860d3429fd8b2f723205d88, 591402bc7495653bbdd3e9a1c25eb3b9c168265252bac98a29dd964fd5c5c1a4.
- GATE-05/09 OPEN: actual S24/Termux/OpenSSH/Rclone/Samba/FTPS wire E2E and full repository regression NOT_RUN. Cloud and physical HA qualification remain open. No production certification.

---

# MOBILE-FTPS — opt-in supervised explicit FTPS (2026-12-01)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** loopback-only FTPS 2121, TLS >=1.2 required on control and data, passive mode, private stable certificate, no password in argv or persistent password file, existing SFTP/WebDAV data root. Supervisor checks control/passive port conflicts, stops all peers when FTPS exits, and qualifies through a local client probe before starting other peers. Installer opt-in pins pyftpdlib/PyOpenSSL artifacts; native dependencies from Termux; no default profile change.
- **Evidence:** base `070f00a84167fca89c71045c83d5d75acced13f2`; Python 3.13.5, OpenSSL 3.5.5. RED missing module and 2 integration errors (missing with_ftps parameter). GREEN 35/35 local focused tests, actual RSA certificate generation and SSLContext key-pair loading; mocked FTP engine/client and real Python peer processes. `python -m unittest discover -s tests -v`, `python -m compileall -q termux tests`, `bash -n termux/install-termux.sh` succeeded in isolated mobile subset. Source SHA256 `ffebaacf598df746a59d89b4b66a29ebad5f5a6bfa249b5b6f5802157d964093`; supervisor `8f93bfc8eda22ad0d4d370c76ea2dbe5828a1c46a29eaf5f789c461278ffc61a`; installer `4dc18f93e80970cfaf77b23deda104808e3eefb3439ff8380301d62136c22077`; tests `62c3c7afae529912a750795a222432049eda99d9c0db67e0b71c6b9976e2b392`, `34f312be9020a25e24aa55858c76b88d3c3ca75ecfb39d14e6ec169965dff2be`.
- **GATE-05/09 OPEN:** pyftpdlib unavailable in local runner; package installation and actual FTPS wire E2E NOT_RUN. Full repository clone/archives and physical device unavailable. Cloud providers and distributed services require existing operator configuration and real qualification. No production certification.

---

# MOBILE-READY — startup and transport readiness (2026-12-01)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** preflight rejects occupied service ports before SMB or peers start; SFTP requires SSH-2.0 identification; WebDAV requires an unauthenticated PROPFIND to return 401 with Basic challenge. Bounded retries on connection errors, child liveness checks, cancellation and shared cleanup on failed readiness. Peer restart also checks transport. This does not certify authenticated transfer or LLM readiness. Port preflight cannot eliminate a later bind race.
- **Evidence:** base `ca3a229f047eca350ca7341ee570c2b46306a4e0`; five prior source/test blobs matched base Git SHA. Python 3.13.5. RED `python -m unittest discover -s tests -p test_mobile_readiness.py -v`: 10 errors (missing APIs); GREEN `python -m unittest discover -s tests -v`: 23/23, 0 failures/errors/skips, isolated mobile source/test subset. Real local TCP fixture listeners and real Python peer processes; Samba and Rclone protocol implementations not executed. `python -m compileall -q termux tests` and `bash -n termux/install-termux.sh` succeeded. Source SHA-256 `39946ff59aa738eb07279dd15581dd26061ecc806d25f37e35e5d8ade410917b`; new tests `d2cf94a80d437f77038e8975a2e10fbb4f328595e2f5cf6210273058a5c701f7`; supervisor tests `8c38d590cd74a6e36e9ace8029e4daf3f72681ab89e09bf49a4a5498d029d29c`.
- **GATE-05/09 OPEN:** full repository suite unavailable: direct clone DNS failure, archive inaccessible. Android physical device and FTPS/cloud integration remain unverified. No deployment claim.

---

# MOBILE-SMB-02 — unified mobile supervisor (2026-12-01)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** existing `omega_node.py run` starts managed native SMB before SFTP/WebDAV and optional admitted GGUF. The SMB context is yielded only after mandatory wire probe; failed probe prevents peer launch; SMB exit stops the node; SIGINT/SIGTERM clean up the managed group and peer processes. Interactive credentials; no silent automatic restart after SMB failure. Existing separate share directories retained. `--without-smb` provides explicit compatibility opt-out. Installer includes Samba and optional `--start`; status includes SMB port and exact bind.
- **Evidence:** base `7a490d79b9ea6563b8b95958fe1ea3b1d7fc2702`; reconstructed three original files with matching Git blob SHA. Python 3.13.5, isolated source subset, new tests RED 5+7 errors on absent integration API; GREEN 12/12, 0 failures/errors/skips; real Python child processes in supervisor tests, mocked Samba/client and resource arbiter. `python -m unittest discover -s tests -v`, `python -m compileall -q termux tests`, `bash -n termux/install-termux.sh` passed. Source SHA-256: omega_node `ccdda01c1eb77c9393a1d6bfc39ed6aadbc3a03bd49cf9e896409ece5644ea18`; mobile_smb `76e782f8ea52da3d6b52bdb27a982566bb112048f4b4bee258674d0480aa2d17`; installer `6e4cf4ee5f93d8eefdc0805dcdd7e6c1a8844e83f5102b8e5082ab8c1b85891f`. Tests `d8b6f5274a77b4419136caf72a60a527211a27419a8c57013c664b53172d372d`, `6cc240a8216cfeb6b2ee698828c53806a27a95a444ff92a99fb8ce2ab144459d`.
- **GATE-05/09 OPEN:** full repo checkout unavailable (DNS failure; archive retrieval failed); full regression NOT_RUN. Actual Android Samba/Rclone and LLM coexistence NOT_RUN. FTPS and cloud/distributed services remain separate; no production claim.

---

# MOBILE-SMB-01 — native Android SMB startup (2026-11-30)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** native Termux Samba foreground launcher, unprivileged port 1445, explicit private network opt-in, authenticated SMB2/3 shares and read-only existing model directory; mandatory on-device client probes and fail-closed startup. Existing VPS path unchanged. Single Termux identity, no tenant isolation or combined supervisor integration.
- **Evidence:** base `4d926993198537d6bb1908be6bd40d2fbb2eb4bb`, Python 3.13.5, `python -m unittest discover -s tests -v` on isolated new module and tests: initial RED import failure; subsequent RED one failure and one error on additional path/readonly requirements; GREEN 9/9; `python -m compileall -q termux tests` PASS. Source SHA-256 `fad220b635cfa5c5f4498cf761cf45b9570a29e8224f7e4f4e748e9f7fd16190`; test SHA-256 `4ec76da05b5844b2123f59e400fc901fd0a3ffdb7af9706b6470457ea54b9007`. [Mobile runbook](MOBILE_SMB.md).
- **GATE-05/09 OPEN:** actual S24 Ultra execution, live Samba configuration/protocol verification, Android client interoperability and complete regression NOT_RUN. No runtime or production certification.

---

# RELEASE-03 — one-command SMB startup with mandatory live probe (2026-11-29)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** `sudo python3 tools/smb_start.py` runs preflight, existing preparation and deployment, bounded TCP readiness and the existing live authentication/read-write/ACL probe. Non-loopback requires a locally assigned private IPv4 and explicit network opt-in. Rootful Docker/Compose and smbclient required; firewall/VPN enrollment remains operator responsibility. Failure is nonzero and may leave a running service for inspection; no automatic rollback.
- **Evidence:** base `c14464a1fa222f62884052871244823d7b8d94ef`; Python 3.13.5; RED: import error before implementation; GREEN: 7/7 focused unit tests, compileall PASS. Source SHA-256 `9e94660ab90b1f3c91ed351ff2f8ddbb4f48924376a0257dfa14aadd0577b2a5`; test SHA-256 `e6cc49be2a446127b719981b81411d7ba8e95cb79c0b4efe675313f1b125618b`. [Tests](../tests/test_smb_start.py). Commands: `python -m unittest discover -s tests -v`, `python -m compileall -q tools tests` in isolated two-file subset. Mocked orchestration, not live Samba.
- **GATE-05/09 BLOCKED:** no authorized Linux VPS terminal, Docker/smbclient absent locally, full checkout and full regression NOT_RUN. No actual deployment or Android interoperability claim.

---

# RELEASE-02 — strict local verification and SMB Compose coverage (2026-11-29)

- **IMPLEMENTED / TESTED_LOCAL_FOCUSED:** Reject empty, skipped and expected-failure unittest suites; report expected-failure count. Validate base Compose and merged SMB profile with quiet config commands; aggregate failure blocks local verification. Missing Docker is explicitly NOT_RUN, not PASS for Compose. No runtime or configuration policy changes.
- **Evidence:** Base `a0b7474795d1dc6b19a1558320cf92bb3786c8d9`; original verifier Git blob `b5567f2e5d73a0b5abc7f7f094b9deefc69437a4` matched the locally reconstructed source. Python 3.13.5, isolated two-file source subset: `python -m unittest discover -s tests -v`: RED 7 errors (new functions absent), GREEN 7/7, 0 errors/failures/skips; `python -m compileall -q tools tests`: exit 0. Docker commands exercised via mocks, not real Docker. SHA-256: verifier `1bf9bfd126f79f1a39768070fbae178b54776fd16fc7e6669d58fef0fb475587`; regression tests `0ec1e49d041da7d73406d411386e5b94a3daa591683772f53b9b47639da0c686`. See [tests](../tests/test_verify_release_gate.py).
- **GATE-04:** focused tests PASS; full repository suite NOT_RUN (checkout network unavailable). **GATE-05/07/09:** BLOCKED; actual Docker Compose, Samba SMB2/3, etcd quorum, WORM, S24 Ultra and physical recovery remain unverified. No production certification or deployment.

---

# E22b — deterministyczny test awarii kanałów SMB (2026-11-23)

- **IMPLEMENTED / SIMULATION_VERIFIED:** kontrolowany model kontraktu aplikacyjnego nad SMB2/SMB3: dwa niezależne kanały logiczne, ACL udziałów, odmowa SMB1, odczyt SHA-256, idempotentne powtórzenie operacji po utracie ACK, awaria przed commit, brak nadpisywania, wymuszone uszkodzenia odczytu, tryb read-only `omega-models`. Nie implementuje właściwego protokołu SMB, negocjacji multichannel, uwierzytelniania ani szyfrowania na łączu.
- **Dowód:** 15/15 testów E22b, w tym 200 deterministycznych sekwencji usterek (seed 20261123). Zintegrowana lokalna regresja E20b+E21+E22a+E22b: **57/57 PASS × 3**; `compileall` PASS. [Kontrakt](E22_CHANNEL_SIMULATION.md) · [dowód](../reports/e22b-simulation-verification.txt).
- **GATE-04:** PASS_SIMULATION dla E22b; **GATE-09:** nadal OPEN globalnie. Testy syntetyczne nie potwierdzają rzeczywistych SMB3 multichannel, durable handles, TLS, fizycznego WAN, transferów TB, niezależnych fault domains lub wydajności sprzętowej.

---

# E20b — deterministyczna symulacja quorum i fencing (2026-11-23)

- **IMPLEMENTED / SIMULATION_VERIFIED:** model 3/5/7 węzłów dla kontraktu etcd v3 JSON, z majority gating, CAS, podziałami sieci, awariami hostów, zrywaniem ACK po commit, powrotem quorum, deterministycznym trace SHA-256 i testami współbieżności. Testy uruchamiają istniejące interfejsy `Authority`, `AuthorityGuard`, `GuardedCoordinator` poprzez kontrolowaną granicę RPC.
- **Testy:** E20b 13/13 PASS; 27 kombinacji stanów 3 węzłów wewnątrz testu wyczerpującego. Łącznie E20/E21/E22: **42/42 PASS × 3**, `compileall` PASS, na izolowanym podzbiorze źródeł. [Kontrakt](E20_QUORUM_SIMULATION.md) · [dowód](../reports/e20b-quorum-verification.txt).
- **GATE-04:** PASS_SIMULATION w zakresie E20b; GATE-05 SIMULATION_VERIFIED_PARTIAL; GATE-09 OPEN dla Servera. Fizyczny Raft/etcd, TLS/mTLS, trwałość zapisu węzłów, WORM, S24/VPS i sprzętowe E2E NIE zostały uruchomione. Symulator nie zastępuje realnego etcd.

---

# RELEASE-01 — source-pinned verification and package evidence (2026-11-23)

- **IMPLEMENTED / TESTED_LOCAL:** Source SHA-256 digest and file count now bind a verification report to its allowlisted code, docs and evidence. `package.py` rejects stale/missing pins even under `--skip-verify`, checking before/after ZIP creation. Recent E16–E22 evidence reports are explicitly allowlisted.
- **TDD:** Three previously failing package tests turn green; nine fingerprint tests and four package tests PASS, plus 29 existing E21/E22 regressions (42 selected cases). [Runbook](RELEASE_INTEGRITY.md) · [evidence](../reports/release-pin-verification.txt).
- **GATE-09 BLOCKED:** Full-repository suite, real etcd quorum, SMB physical interoperability, independent WORM, cloud, S24 Ultra, signed release attestation and physical recovery qualification remain unverified.

---

# E21b — signed E20 checkpoint tenant binding for SMB recovery (2026-11-23)

- **IMPLEMENTED / LOCALLY TESTED:** E20 verify returns the tenant from the signed chain; E21 authorizes restore only if this tenant matches its signed recovery permit. Absent or different tenant fails closed before nonce consumption and remote I/O. No tenant ACL or real quorum claim.
- **RED/GREEN:** 2 new E21 regression cases failed against previous code; after fix 15/15 E21 tests passed, and 14/14 E22 SMB subprocess regressions passed, with Python 3.13.5 compileall PASS. E20 real implementation regression and full repository tests are not run locally in this isolated source subset; test added in `tests/test_authority_checkpoint.py`. [Evidence](../reports/e21b-tenant-verification.txt).
- **GATE-09 BLOCKED:** real etcd quorum, physical SMB3, independently retained WORM backups, cross-host fencing, phone/VPS and storage-fault drills remain unverified.

---

# E22a — Bounded SMB2/SMB3 read-back and throughput observation (2026-11-22)

- **IMPLEMENTED / TESTED_LOCAL:** opt-in native `smbclient` bounded read/write benchmark for existing signed SMB2.1 `omega-compat` and encrypted SMB3.1.1 `omega-secure`. Mandatory exact protocol request, SHA-256 read-back, unique disposable names, fail-closed cleanup, owner-private credential handling and no-overwrite 0600 evidence report. No other Samba shares or runtime configuration changes.
- **Local evidence:** 14/14 deterministic tests PASS (controlled Bash subprocess client, **not** real SMB network); Python compile and CLI help PASS. [Runbook](E22_SMB_QUALIFICATION.md) · [test proof](../reports/e22a-verification.txt).
- **GATE-05/07/09 BLOCKED:** live Samba packet/dialect/encryption proof, actual throughput, multichannel and durable handles, TB loads, real independent fault domains, physical S24/Windows/Linux and competitor cost comparison have **NOT_RUN**. Real E22 is not complete; local subprocess timings are not SMB throughput measurements. E21a and all previous E20a/HA gaps remain unchanged.

---

# E21a — Signed offline ransomware recovery authorization (2026-11-22)

- **IMPLEMENTED / TESTED_LOCAL (13/13):** separate Ed25519-signed, strictly bounded single-use restore permit binding tenant, three-share SMB2/SMB3 pinned recovery set, independent E20a checkpoint tip, absolute new destination, nonce and expiration. Durable no-replay claim before remote access; uncertain restore consumes permit. Works with existing E20 verification and `storage_recovery.restore_set` stage through an opt-in offline CLI.
- **Evidence:** source and test SHA-256 pinned in [E21a verification](../reports/e21a-verification.txt); read [E21a runbook](E21_RANSOMWARE_RECOVERY.md). Cryptographic, file-safety and controlled-adapter tests passed locally. Full repository checkout and physical SMB/E20/cloud E2E **NOT_RUN**.
- **BLOCKED:** WORM/independent immutable generations, real cross-host etcd fencing, hardware trust, tenant ACL/quota/key lifecycle, full ransomware drill and measured RPO/RTO. GATE-05/07/09 BLOCKED; do not advertise full E21 completion. Next E20 quorum-backed metadata and E21 physical restore qualification; E22 SMB3 performance and independent fault domain comparison remain OPEN.

---

# E20a — signed namespace checkpoint chain (2026-11-21)

- **IMPLEMENTED, LOCALLY TESTED:** Ed25519-signed, SHA-256-chained immutable checkpoint receipts of E16 single-host SQLite namespace; externally supplied hash pin; independent signature and monotonic generation verifier; optional exact-current-state gate. Private files, no-overwrite and fsync, serialized writers.
- **Evidence:** 17/17 new focused tests, actual sqlite3 transaction, concurrent append, subprocess CLI; red-green fixes for over-reading whole SQLite file, resource leaks, acceptance of empty chain. [E20a contract](E20_AUTHORITY_CHECKPOINT.md) · [proof](../reports/e20a-verification.txt).
- **BLOCKED:** no real etcd quorum or cross-host fencing, no automatic transactional checkpoint on every mutation, no independent external pin retention device, no real Samba/cloud end-to-end. GATE-09 stays OPEN. Base `82410a84ea6ccbf6b3c18f6a82c49126b8d77e70`.

---

# E19b — Verified locality egress gate (2026-11-21)

- **IMPLEMENTED + LOCALLY TESTED:** independently recompute p95 and network transfer from a pinned E19 source profile, reject stale/tampered rankings, forbid explicitly billable links, validate JSON/directory inputs and bounded CLI. Existing PHASESHIFT certification and E13 quota ledger remain mandatory for any execution.
- **Evidence:** 15/15 focused local tests, including separate CLI process, source tampering and path safety. See [E19b contract](E19B_EGRESS_GATE.md) and [verification](../reports/e19b-verification.txt).
- **NOT a billing guarantee or transport ACL:** zero-cost links are operator assertions; no real provider, actual paid-transfer reconciliation, telemetry signing, multi-task capacity reservation, or activation. GATE-09 remains BLOCKED. Base `afb6c5d5c395f09aee70e3b3d4f0ad2a4abc9578`.

---

# Evolution E19a — verified-data locality advisor (offline, read-only)

Added E19a: bounded pinned profile of data digest availability, directional measured bandwidth/RTT and stage-level p95; deterministic policy-constrained ranking. Missing/expired routes and measurements fail closed. Output is ADVISORY_ONLY and cannot authorize migration, create workloads or bypass existing PHASESHIFT certified schedules. 11 new local cases (10 unit + 1 subprocess CLI), combined E16–E19 scope 44/44 PASS in repeated runs, Python compileall PASS. No live WAN or provider measurements. See [E19 locality](E19_LOCALITY.md) and [verification](../reports/e19-verification.txt). Base 73e200d783d30c4dc7d331e7aeb2a5679028d225.

E19b real signed measurements and certified candidate integration OPEN. E20 etcd/quorum, E21 ransomware recovery and E22 physical SMB market qualification OPEN. GATE-09 remains BLOCKED.

---

# Evolution E16a-E18a — transactional metadata, signed edge admission, pinned model hydration

Local integration milestone on main. E16a: single-host SQLite transactional namespace for pinned E14/E15 archives; atomic rename/CAS/replay/tombstones, six-writer concurrency; no Samba VFS or distributed byte locks. E17a: Ed25519 operator grant and node proof, one-use challenge, persistent revocation; no actual device attestation or mesh data transfer. E18a: bounded HTTPS-only, pinned public model reference hydrator, full SHA-256 and immutable-style atomic private cache publication; no live Hugging Face download tested.

Evidence: 33/33 new local tests PASS on three repeated runs (12 E16 + 11 E17 + 8 E18 + 2 subprocess CLI); Python compileall PASS. See [E16](E16_NAMESPACE.md), [E17](E17_EDGE_ENROLLMENT.md), [E18](E18_VIRTUAL_MODELS.md), [verification](../reports/e16-e18-verification.txt). Base `3bc0a4ce86d6b994b97c430a44e651d5bfc83c15`.

Production E16, E17 and E18 remain OPEN/BLOCKED pending real SMB2/3 E2E, distributed authority, independent devices, authenticated network paths and source-provider evidence. Existing E12–E15 implementation and all GATE-09 requirements remain unchanged. Next E19: verified compute/storage locality; E20: real etcd authority; E21: immutable ransomware recovery; E22: physical market benchmark.

---

# Storage E15: encrypted Reed-Solomon erasure archive (2026-11-21)

- Base main: `3ce3c4cb2778b4c347f0e8aa8ce096612dd6e8ea`. E14 encrypted CAS, E13 local quota fencing and E12 provider enrollment are retained.
- Implemented offline systematic GF(256) Cauchy Reed-Solomon 4+2 and 8+3, exact k-of-(k+m) recovery, deterministic profile selection by declared failure-domain count, SHA-256 validation of every fragment, AES-256-GCM decryption and HMAC-pinned E15 manifests.
- Implemented streaming local archive ingest/restore/repair on E14 private CAS using E13 budget reservations and fail-closed no-overwrite publication. Supports recovery from 2 lost fragments in 4+2 or 3 in 8+3 (not corruption without authenticated per-fragment hashes).
- Evidence: 70/70 selected local unit/regression/CLI/process/fault tests passed; Python compileall PASS. Includes all 53 E12-E14 recovered-subset tests and 17 E15 tests. [E15 runbook](E15_ERASURE.md), [actual test and benchmark output](E15_VERIFICATION.md).
- Actual local 1 MiB seeded codec benchmark: raw stored 1.5x for 4+2, 1.375x for 8+3, compared to 2.0x mirrored data; 25% and 31.25% fewer shard bytes than two full copies before crypto/metadata/request overhead. CPU timings are not Android, storage or WAN benchmarks.
- Status: E15 IMPLEMENTED / TESTED_LOCAL / CODE_INTEGRATED, GATE-05 external integration BLOCKED, GATE-06 PARTIAL, GATE-07 real physical recovery BLOCKED, GATE-09 BLOCKED. No cloud deployment, actual separate fault domains, TB loads, SMB namespace or assured free provider API.
- Next: E16 transactional virtual namespace and SMB2/SMB3 adapter; separate E12-E15 real-provider cost, data-plane and physical-fault qualification. Do not alter these gates without evidence.

---

# Storage E14 / Omega Hyper CAS (2026-11-21)

- Base: `7454e43bd085257824767d48c5c3dee6bb8f4b26` (main only). E12 provider registry and E13 single-host quota ledger remain intact.
- Added AES-256-GCM chunk storage with authenticated HMAC/SHA-256 pinned manifests, private local CAS, opt-in Rclone adapter and quota reservations, bounded remote readback and replicated restore with failover.
- Hardened manifest type validation and no-follow/nonblocking private regular-file input. Actual RED failures for malformed fields and symlink manifest preceded the fix.
- Local acceptance: 53/53 selected tests (including 7 current E12 main regressions, E13 upstream suite, and E14 crypto, CLI, Rclone subprocess fixture and tamper tests); Python compileall PASS. Exact source blobs recorded in [E14 evidence](E14_VERIFICATION.md) and [E14 runbook](E14_STORAGE.md).
- Gate status: E14 IMPLEMENTED / TESTED_LOCAL / INTEGRATED_CODE. GATE-05 external cloud and multi-host E2E BLOCKED; GATE-06 PARTIAL (local attacks only), GATE-07 physical recovery BLOCKED; GATE-09 BLOCKED. No real vendor credentials, zero-charge guarantees, independent devices or production deployment.
- Next: E15 Reed-Solomon erasure code with bounded recovery tests, then E16 global namespace SMBv2/SMBv3; separately qualify E12-E14 against real authorized provider accounts and external gates.

---

# E13 / STORAGE-07c — durable local quota reservations (local increment)

- Added `atlas/quota_ledger.py` and `tests/test_quota_ledger.py`: ten focused E13 cases passed, including concurrent reservations; 17/17 selected E12+E13 tests passed on a local runner.
- Enforces private local SQLite WAL, atomic multi-counter budget checks, TTL, idempotency, monotonic time, epoch fencing and UNCERTAIN quarantine after ambiguous side effects. Explicit reconciliation is mandatory.
- E13 distributed authority, real provider billing reconciliation and cross-host fencing remain OPEN. E14 is still a separate patch, not merged. No real etcd/SMB/cloud claim; GATE-09 OPEN. See [E13 gate](E13_QUOTA_GATE.md).

---
# E12 / STORAGE-07b — read-only provider enrollment (local increment)

- Added `atlas/provider_registry.py` and `tests/test_provider_enrollment_gate.py`: 7/7 local test cases passed (real local Rclone subprocess fixture; no live cloud).
- Pin operator registry digest; check unique account/quota identity, expected backend, Cloudflare R2 HTTPS endpoint, bounded quota probe, no environment overrides, reject unsupported TeraBox writes. Outputs are advisory read-only.
- External E12 OAuth, live account, rates, cost guarantee and integration with E13/E14 remain OPEN. E13/E14 code remains in local patch and is not marked merged. See [E12 gate](E12_PROVIDER_GATE.md).
- No mobile, Docker, etcd or SMB qualification from these tests. GATE-09 remains OPEN. Base: `aacf69533553cd8a3e2a21556325372275fd0ec6`.

---
# Mobile evidence-gated preflight (2026-11-21)

- Source: `termux/device_model_probe.py` provides read-only first-page mmap evidence, optional full SHA-256, observed file count, model-header classification through the existing parser and current-process CPU affinity. It refuses symlinks, malformed input and detected concurrent mutation. Does not copy model weights or overwrite Rclone configurations.
- Verification: 13/13 isolated deterministic fixture tests PASS on x86_64 Linux, `compileall` PASS, CLI `--help` PASS; exact Git blobs match tested code. No full-repo regression, real S24 Ultra hardware check, inference, mmproj lineage, thermal/performance result or real cloud transfer. `reports/green-mobile.txt` remains NOT_RUN. See [report audit](MOBILE_REPORT_AUDIT.md).
- Previous E12–E14 implementation is still a standalone ZIP patch pending integration; this increment does not certify it. Existing production/HA/SMB GATE-09 remains OPEN. Parent: `aec4640b476fc097738639d2d5dba5fb019f2799`.

---

# Evolution batch E01-E11 (2026-11-20)

Compute v5.5b + STORAGE-07a: 11 engineering scopes implemented and locally accepted, not 11 full production releases. 47/47 selected tests (34 new, 13 upstream), 200 seeded schedule cases, CLI archive round trip 1,250,000 bytes. See [E01-E22](EVOLUTION_11.md), [zero-cost capacity](ZERO_COST_FABRIC.md), [workload optimizer](WORKLOAD_OPT.md), and [verification](../reports/evolution-11-verification.txt).

Next E12-E22: authorized free-provider registry, quota ledger, encrypted cross-provider chunks, erasure coding, SMB namespace, edge federation, virtual artifacts, locality optimization, real distributed quorum, ransomware recovery, physical/market qualification. All OPEN; prior gates remain unchanged. Base 9b732af3763416c3a02798b2e88d08f94559f8ba.

---

# Compute v5.5a + STORAGE-06 — adaptive polling and verified replica preference

- Compute: opt-in bounded adaptive idle polling (`--max-poll-interval`, base..30 s), reset on state progress and execution, preserve certified assignment order, privacy, retry budgets and existing RPC-error backoff. Fixed default retained. Deterministic one-task idle fixture: 21 status calls reduced to 6 in the same 20 simulated seconds; no energy/throughput or physical hardware claim. 5 new cases and 12 existing scheduler cases passed. Worker CLI compiles; its full remote execution path was not run.
- Storage: serial per-staging preference for the last SHA-256-verified replica, all enrolled alternatives remain available on failure; no integrity or version fallback relaxation. 3 new cache cases, 8 existing cache cases (one assertion updated for the new expected read count), and 2 real Fabric/cache/Merkle integration cases with controlled Rclone subprocess passed. Actual signed manifests, private file staging and atomic publication; no real Samba/SMB network negotiation or cloud replication.
- Evidence: 30/30 local focused tests passed (10 new and 20 existing), Python compilation and storage CLI help passed. Source subset verified against pinned Git blobs; dispatch error contract, capctl and artifact helper functions were extracted because full clone fails DNS. Full-repo regression, real HA/etcd quorum, live SMB, recovery-generation integration and final GATE-09 remain open. Base: `a12e2e29e544df7b3e37e18ec8a559fd50ed8fcc`. [Verification](../reports/adaptive-polling-storage-verification.txt).
- Next: v5.5b measured workload-policy optimization with independently verified plans; continue STORAGE-06 recovery/real transport qualification and all previously recorded HA gates. No automatic reallocation or production certification.

# Compute v5.4b + STORAGE-06 — admission and SMB routing hardening

- Compute: reject inconsistent etcd range responses; permanently revoke the current process after an observed missing or changed grant; concurrent stale observations cannot clear revocation. Transient transport failure remains fail-closed for that request and does not by itself revoke an unchanged grant.
- Storage: lazily validate each used SMB replica via bounded redacted Rclone config read; reject other backends, ambiguous config and remote type environment overrides; do not query Rclone on verified cache hit. A rejected alias stays excluded for the staging invocation. No hardware or dialect claim.
- Evidence: 34/34 recovered-subset tests passed (11 new; 23 previous), Python compilation and both CLI help commands passed. Six real local mTLS tests use an emulated etcd backend. Local subprocess tests use an emulated Rclone executable, not real SMB. Prior unresolved qualification gates retained; GATE-09 remains open. Base `b5b40dfdbf6f8aeac7254ed4e7e3a849e3bf2034`. [Verification](../reports/ha-storage-hardening-verification.txt).
- Next: full integration with real etcd quorum and upstream cache/recovery adapters; physical storage and failover qualification before production acceptance. Compute v5.5 remains pending.

# Compute v5.4b + STORAGE-06 — pinned authority and storage routing (increment)

- Compute: implemented a non-expiring etcd v3 CAS registry, explicit operator-fenced transfer with pinned checkpoint and monotonic modification revision, TLS gateway, cluster pin and optional dispatch admission guard. 15 focused tests passed (including six real local mTLS cases with an emulated etcd RPC contract). No automatic failover or physical fencing; full dispatch wiring integration, real etcd quorum, cross-host SQLite state continuity and zero-RPO remain open. See [DISTRIBUTED_AUTHORITY.md](DISTRIBUTED_AUTHORITY.md).
- Storage: implemented a SHA-256-pinned logical catalog routing model IDs to signed cache manifests and enrolled SMB replicas, and recovery to exactly one pinned three-share generation using existing snapshot/CAS crypt replicas. 8 local routing cases passed with controlled adapter doubles. Real upstream adapter end-to-end integration, Samba/SMB2/SMB3 negotiation, mounted drives, transparent failover, quotas/ACL/retention and physical qualification remain open. See [STORAGE_FABRIC.md](STORAGE_FABRIC.md).
- Verification: 23 new tests passed on the recovered source subset; Python compilation and both CLI help commands passed. Full checkout blocked by DNS. Exact tested new source and test blobs checked; dispatch CLI wiring is source-inspected only. Full-repo verification and final GATE-09 not claimed. Evidence: [verification log](../reports/compute-v5.4b-storage06-verification.txt). Base: `69f7797aabbe25b62af3528a6da457b8027d56e0`.
- Next: qualify these two increments with real etcd and upstream storage adapters; preserve all existing open physical gates before v5.5.

# Compute v5.4a + STORAGE-05 — standby authority and pinned SMB recovery

- Compute: same-host private authority lock with bounded standby wait in dispatch CLI, capture exclusion, quiesced SQLite WAL-aware checkpoint of lease and replay databases plus completed CAS outputs, explicit fencing/latest-state confirmation, atomic offline restore preserving retry and replay state. 12 focused cases passed. Full dispatch integration regression, cross-host quorum/physical fencing and zero-RPO HA remain open.
- Storage: coherent operator-quiesced recovery receipt for all three SMB shares, pinned snapshot identities, encrypted remote export using existing CAS, no silent fallback to an older generation, all-or-nothing local offline publication. 9 focused cases passed, including real upstream snapshot/CAS and subprocess emulated replicas. Automatic live share promotion, ACL metadata, transparent SMB failover and physical tests remain open.
- Verification: 21 focused tests passed on Linux (4.105 s), Python compilation for recovered sources, CLI help for both new modules. Full source checkout blocked by DNS; no full-repo regression or real multi-host deployment claimed. Next compute v5.4b distributed authority, then v5.5 self-optimization; next STORAGE-06 unified storage fabric, retaining outstanding STORAGE-05 qualification gates.

# Compute v5.3 + STORAGE-04 — parallel CAS and SMB access/capacity

- Compute: bounded 1..8 parallel block operations, verified Merkle resume, in-object duplicate suppression, manifest-last publication, compatible remote layout and replicactl --workers. 5 new and 12 existing replication tests passed. Actual throughput/RSS, global bandwidth arbitration and high-speed mTLS dispatch remain open.
- Storage: independent model-only SMB3 identity, native Samba full_audit/auth logging, opt-in dedicated ext4/XFS volume-capacity checks on host and container startup, persisted policy, expanded live probe. 6 new and 11 existing SMB cases passed. Per-user quota, arbitrary ACL/user lifecycle, audit retention and real SMB/mount/SMB3 multichannel qualification remain open.
- Snapshot/cache regression: 9 + 8 passed. 51 local cases in total, split runs, no physical or full-repository certification. Next compute: v5.4 HA authority preparation. Next storage: STORAGE-05 storage failover; outstanding qualification gates retained.

# Compute v5.2b + STORAGE-03 — retry ceilings, failover watch and versioned SMB snapshots

- Compute: persisted administrator attempt ceiling across workflow lineage, coordinator and direct claim enforcement, scheduler budget status, bounded expired-lease candidate detection, transactional expiry-gated cutover. 9 new cases passed. Physical fencing and automatic successor deployment remain open; v5.2 is not a transparent failover release.
- Storage: versioned quiesced share-content snapshots in separate CAS, empty directories, file deduplication, explicit export to configured crypt remotes, pinned snapshot/object manifests, replica recovery, atomic no-overwrite directory restore. 9 new cases passed. Metadata/ACL restoration, online snapshots, GC/retention and real provider/SMB tests remain open.
- Regression: 42 existing scheduler, dispatch, failover and recovery cases passed; source subset only. Next compute: bulk CAS transport and HA preparation alongside remaining physical failover gates. Next storage: ACL, quotas, audit and retention; no claim of live SMB snapshot semantics.

# Compute v5.2a + STORAGE-02 — fenced restart and verified SMB cache

- Compute: operator-confirmed adaptive full restart with fresh signed survivor telemetry, conservative replanning, verified successor certificate, atomic durable predecessor retirement, no live-lease takeover and explicit completed-job restart authorization. 9 new tests passed; automatic detection/migration and completed artifact reuse are still open.
- Storage: per-model Ed25519 manifests and independent SHA pin, 4 MiB verified range staging from up to eight named model-share replicas, resume, cache-hit revalidation, bounded subprocess and private cache disk admission. 8 new tests passed; actual SMB/Rclone/S24/Windows negotiation and device integration remain open. Existing SMB2/SMB3 service retained.
- Regression: 13 dispatch + 11 scheduler + 9 recovery cases passed; full repo regression and real hardware deployment not performed. Next: remaining adaptive failover automation/global retry policy and STORAGE-03 snapshots/verified replication.

# Compute v5.1 — autonomous node scheduler

- Implemented: node-local polling of admitted assigned stages, dependency readiness over mTLS, deterministic planned-slot ordering, privacy exclusion, bounded idle/RPC/preclaim failures, opt-in retry with coordinator-side requested epoch budget, recovery through persisted lease status and local duplicate scheduler exclusion.
- Verified: 11 new unit tests and 13 dispatch tests (2 new, 11 regression) including concurrent schedulers with real mTLS, CAS and process execution against synthetic LLM endpoints. CLI help and compilation passed. Full repository and device qualification remain open.
- Open: policy-owned global retry ceilings, adaptive priority/reassignment, service-wide job intake, high availability and physical inference. STORAGE-02 mobile verified cache and STORAGE-03 backup/replication are the next parallel storage increments.

# Parallel roadmap — OMEGA-X compute + OMEGA STORAGE

Storage is a permanent companion workstream, not a replacement for compute. STORAGE-01 implemented: native Samba SMB2/SMB3 service, separate signed compatibility and encrypted shares, read-only models, private IPv4 bind guard, idempotent credentials, acceptance probe. 11 focused local tests passed (SMB client simulated); Docker/Samba and physical client gate NOT_RUN. STORAGE-02 mobile network drives and verified cache; STORAGE-03 CAS/Rclone snapshots and replication; STORAGE-04 ACLs/quotas/audit/SMB3 performance; STORAGE-05 independent storage failover. See docs/SMB_STORAGE.md.

Compute v5.1 autonomous scheduler is still open; no compute completion claim in this storage increment.

# v5.0 development — AUTHENTICATED HYBRID EXECUTION

- Implemented: single central PHASESHIFT lease authority, pinned mutual TLS task dispatch, fresh signed CAPCTL telemetry per claim/renewal, effective privacy enforcement, bounded resumable dependency and result transfers, typed output verification before fenced completion, automatic execution of a named stage with guardian and renewal in a worker process.
- Verified: 11 new tests and 68 selected regression tests on Linux; real TLS, SQLite, CAS, managed subprocesses and controlled model endpoints/telemetry. Full repository regression and physical AI inference remain open.
- Open: autonomous polling/scheduling, cross-host hardware tests, coordinator HA/consensus, automatic failover reassignment, integrated privacy-aware bulk replication, quota/GC and model qualification. No final production v5.0 release claimed.

# v4.9 development — MULTIMODAL ORCHESTRATOR

- Implemented: typed recipe DAG, strict modality dependencies, operator-enrolled model bundle validation and streaming media weight SHA-256, local supervised engine execution, output signature/dimensions/frame count/FPS/decode verification, CAS checkpoint reuse and explicit failure retry, optional per-stage runtime gate.
- Verified: 24 new unit/integration cases in groups and 35 selected existing regression cases. Actual upstream planner/lease/guardian/CAS and FFmpeg, synthetic engine endpoints; no actual AI inference claim. Full regression and hardware test remain open.
- Open: physical model/backend qualification, Qwen loaded-weight attestation, audio validation, cross-node dispatch over mTLS, privacy-aware automatic replication, global fencing, automatic admission renewal. v5.0 is not closed.

# v4.8 development — SECURE mTLS CAPABILITY GATEWAY

- Implemented: bounded TLS 1.3 gateway and client; mutual certificate authentication, dual leaf certificate pinning, SAN verification, node-ID binding, CAPCTL signature/policy/replay reuse, strict bounded framed JSON, timeout/connection controls, and explicit private network opt-in.
- Verified: 16 new local mTLS tests + 10 CAPCTL tests in a single 26/26 passing run with real TLS and separate CLI processes. Full repository and physical-device regression remains open.
- Open: certificate lifecycle automation and revocation, discovery, independently signed receipts, distributed membership/lease, network telemetry, authenticated dispatch, durable audit and real mobile/VPS deployment. This is an admission transport, not a full peer-to-peer mesh.

# v4.7.4 — READ-ONLY RECEIPT-PINNED GC PLANNING

- Implemented: bounded recursive read-only remote inventory via `rclone lsf`, key allowlist, timeout, output-byte and entry limits, duplicate-path rejection and fail-closed handling for unknown remote paths.
- Implemented: `plan_gc` verifies every supplied receipt payload against the external signer pin in the CLI, requires explicit confirmation that the retention receipt set is complete, checks that selected roots exactly match signed receipt roots, fetches each manifest under its SHA-256 pin, then checks every live block and manifest on the remote before proposing candidates.
- Safety: output is always `PLAN_ONLY`; `delete_performed=false`, `apply_supported=false`. There is no apply/delete/force path. Missing/corrupt live data or incomplete inventory blocks candidate output for that target. The operator's complete-retention-set assertion remains a trust boundary.
- Verified: 11 local harness checks passed (planner logic copied from the committed implementation, local filesystem remotes and a fake lsf subprocess): orphan listing without byte changes, root-set exactness, missing/corrupt live objects, unknown paths, candidate truncation, duplicate/conflicting receipt rejection and inventory bounds. This is not a real Rclone test or full repository regression.
- NOT_RUN: committed GC planner/CLI tests, full suite, real Rclone lsf, cloud/VPS/Android. Destructive GC is not implemented and remains prohibited in this continuation; no object was deleted.

# v4.7.2 — PHASESHIFT WORKFLOW PRIVACY ADMISSION

- Implemented: `LeaseStore.export_privacy()` resolves artifact SHA-256 to completed rows from the exact verified workflow lease database; shared bytes inherit the strictest effective privacy across all matching task outputs. Cross-plan matches, missing provenance, invalid hashes and retired workflows deny export.
- Implemented: `replicactl push` requires task, node, catalog, plan and existing lease DB inputs before any remote write. `local_only` is always blocked; `trusted_only` requires an owner-private exact-root map marking every selected Rclone destination `trusted`; `any` still requires explicit `--allow-export`.
- Hardened workflow/remote-policy JSON loading: duplicate fields, symlinks, oversized input and unsafe remote-policy parent/file permissions are rejected. The exact remote set must match the policy, with no missing or extra entries.
- Verified: 29 focused component-harness checks (14 remote-policy, 7 SQLite-backed isolated provenance method, 8 CLI flow/input). Python 3.13.5, Linux x86_64. This is component LOCAL_PASS, not a run of the committed full test modules.
- NOT_RUN: committed `tests/test_export_policy.py`, `tests/test_replicactl_receipts.py`, `tests/test_replication.py`, full `tools/verify.sh` and whole-repository suite; direct Git clone failed DNS. Real Rclone/cloud provider, VPS, Android and cross-host testing remain NOT_RUN. The remote trust map is operator configuration, not provider attestation.

# v4.7.3 — CONSERVATIVE MISSING-OBJECT CAS REPAIR

- Implemented: `repair_missing` verifies an independently pinned canonical manifest and fills only absent blocks from another replica after exact size/SHA-256 checks and read-back. A missing manifest is published only after every block on that target verifies.
- Safety rule: existing corrupt blocks/manifests are never overwritten or deleted. The affected replica remains `BLOCKED` with issue codes; provider-specific destructive replacement remains an operator-managed recovery. The `replicactl repair` CLI requires PHASESHIFT privacy admission, explicit `--allow-export`, and, for signed receipts, exact target roots matching the signed replica set.
- Verified: 7 deterministic in-process filesystem-adapter simulations (missing block, manifest-last, corrupt block/manifest protection, no-valid-source fail-closed, manifest pin mismatch and receipt-size mismatch). This is focused LOCAL_PASS only; tests used no real Rclone process.
- NOT_RUN: committed replication/CLI tests, full suite, Rclone binary/provider, VPS, Android and cross-host restoration. Remote GC, background replication, mTLS and distributed fencing remain incomplete.

# v4.7.1 — ED25519 REPLICATION RECEIPTS

- Implemented: owner-private Ed25519 key generation; canonical, domain-separated receipt signing for a completed CAS push; receipt binds artifact SHA-256, manifest SHA-256, byte size, issuance timestamp and up to eight replica read-back results. Restore verifies against an independently pinned public key and checks artifact hash and expected size before staging.
- Verified: 22 focused tests passed in an isolated minimal harness (Python 3.13.5, OpenSSL 3.5.5): 16 receipt-module tests with real Ed25519/filesystem operations plus 6 CLI-control tests with mocked storage/replica adapters. Coverage includes wrong key pin, payload/signature tamper, duplicate JSON fields, symlink/hardlink, unsafe mode, size bounds, no-overwrite, receipt-before-pull and restore size propagation. This is focused LOCAL_PASS, not full repository regression.
- Open: conservative missing-object repair is tracked in v4.7.3 and read-only GC planning in v4.7.4; actual destructive GC, background replication, mTLS control plane and distributed fencing remain incomplete. Full repository suite, receipt CLI integration within the full import graph, Rclone binary/provider, VPS, Android and cloud restore remain NOT_RUN here. Ed25519 proves signer authenticity, not future availability or physical failure-domain independence.

# v4.7 development — REPLICATED CAS

- Implemented: explicit push/pull via Rclone, fixed 4 MiB deduplicated blocks, upload/read-back verification, manifest-last publication, pinned manifest and artifact SHA-256, replica failover, resumable Merkle staging and atomic local CAS publication without duplicating the artifact.
- Verified: 12 focused tests run in groups, plus explicit CLI authorization and round trip; real upstream ArtifactStore/Merkle code with controlled Rclone subprocess. Full repository regression, real Rclone/provider/VPS/mobile validation remain open.
- Open: see v4.7.1–v4.7.4 records above; receipts, workflow privacy admission, conservative missing-object repair and read-only GC planning are implemented. Destructive GC, background replication, mTLS control plane and distributed fencing remain incomplete. Separate configured remotes do not prove independent failure domains.

# v4.6 development — LOCAL RECOVERY

- Implemented: mandatory per-node flock in SupervisedExecutor, guardian with parent-lifetime pipe, process-group kill on supervisor death, inherited lock for cooperative foreground child, recovery status CLI, bounded log drain before publication, and RUNTIME_GUARD failure persisted in the lease state machine.
- Verified: 35 focused local tests, including 8 new recovery/exclusion tests, one SQLite failure-state regression and 26 existing focused tests. Real processes and SIGKILL; controlled lease/CAS doubles in supervisor tests, extracted exact fail/transaction logic with an ownership double in SQLite regression. Full repository suite unavailable in test runner because Git clone fails DNS. Earlier reports are historical.
- Open: reconciling durable lease epochs on restart using the full stack, actual device tests, distributed lock and CAS, safe cancellation of remote llama-server, arbitrary daemon/descendant tracking and checkpoint-based process reattachment. Recovery is retry-oriented, not process memory restoration.

# v4.5 development — LIVE RUNTIME GATE

- Implemented: automatic signed collection of local memory, filesystem and configured thermal telemetry; optional cgroup-v2 ceiling; fresh CAPCTL admission at execution; runtime checks before claim, before process spawn, once per second and before result publication; ties gate to task and node.
- Verified: 26 focused host tests (10 CAPCTL, 12 runtime gate, 4 subprocess tests with controlled lease/CAS doubles). Full integration and hardware evidence remain open. Optional CLI flags wired into phaseexec and phasechat; not exercised end-to-end in the test container.
- Open: automatic attestation renewal, mandatory enforcement across every runtime entry point, cgroup ancestor discovery and kernel-level enforcement, authenticated physical telemetry, actual S24/VPS tests, remote server cancellation and process recovery.

# v4.4 development — CAPCTL

- Implemented: signed node declarations, operator trust and capacity policy, freshness and atomic persistent replay rejection. Optional verified-node JSON input for PHASESHIFT; 10 focused tests passed on Linux/OpenSSL 3.5.5.
- Open: full repository regression, automatic telemetry collection and runtime enforcement of attestation freshness, distributed replay registry, mTLS transport, key rotation procedure, device-backed attestation and actual hardware inference. Signature authenticates a declaration, not its physical truth.

## P0 — po v4.3: uruchomienie prawdziwych modeli

- PHASECHAT obsługuje uruchomienie **zapytania** na gotowym lokalnym llama-server, nie uruchamia automatycznie samych modeli. Wykonać prawdziwy test Qwen GGUF + mmproj na S24 Ultra: memory, temperatura, model_id, poprawność, opóźnienie oraz retry po awarii.
- Potwierdzić hash wag GGUF w Google Drive vs lokalny plik; weryfikacja lineage Qwen/mmproj bez założenia zgodności.
- FLUX/Wan/LTX to osobne rodziny o innych API; nie wolno stosować adaptera llama jako substytutu generowania wideo lub obrazów.
- Prawdziwa kontrola RAM/cgroups i przenoszenie checkpointów pomiędzy hostami pozostaje otwarte.

# v4.2 — stan i następne bramki

**Zaimplementowane i poddane testom hosta:** transakcyjne admission deklarowanego RAM pomiędzy zadaniami i planami w jednej bazie SQLite; fenced `fail`; nadzorowany lokalny subprocess z heartbeat, timeout, ograniczonym logiem i CAS. Nie jest to sprzętowe wymuszanie przydziału RAM ani rozproszony lease.

**Następne P0:** test S24 Ultra/Termux dla rzeczywistego `llama-cli` i `llama-server`, profilowanie temperatury i RAM; adaptery stdout dla faktycznych silników; test przerwania zasilania; stany reattach przy restarcie procesu; podpisane capabilities węzłów; ograniczenia procesów przez sandbox/cgroups tam, gdzie platforma wspiera; prywatne mTLS pomiędzy węzłami; test na prawdziwym VPS/GPU.

# OMEGA-X v4.1 checkpointy CAS — status

**Zaimplementowane lokalnie:** prywatny, adresowany SHA-256 magazyn artefaktów,
atomowa publikacja, weryfikacja przed restore, integracja z SQLite LeaseStore.
**Otwarte:** replika drugi host; niezawodne reattach po restarcie workerów;
zweryfikowana rzeczywista inferencja S24 Ultra/GPU; test przerwania zasilania,
retencja/GC; podpisane capabilities, bezpieczne klucze i zasady polityk.

# OMEGA-X v4 PHASESHIFT — stan potwierdzony

**Lokalnie zaimplementowane:** kompilator DAG z rezerwacją RAM per slot i trwałą rezerwacją dysku, N−1 kontrfaktyczne plany od początku, niezależny weryfikator wykonalności, polityka prywatności dziedziczona po zależnościach, SQLite lease z epoch fencing, hash rzeczywistego pliku, CLI, deterministyczny benchmark syntetyczny.

**P0 nadal otwarte:** rzeczywista inferencja na S24 i VPS GPU; integracja runtime z lease i telemetryką; podpisane aktualne capability; kompletność modeli; bezpieczny transfer danych między węzłami; centralny rozproszony magazyn fencing; testy awarii realnych hostów.

**P1 badawcze:** porównanie z MILP/CP-SAT i współczesnymi schedulerami, pomiar kosztu N−1, energii, opóźnienia i przewagi na realnym sprzęcie, analiza patentowa. Symulacja jest dowodem logiki, nie substytutem dowodu działania fizycznego GPU.

---

# Roadmap OMEGA-X — status dowodowy

## v3.0.0 ATLAS — zaimplementowane w kodzie

- Katalog metadanych Google Drive (44 pliki) i roboczy rejestr 13 modeli; bez weryfikacji ich wag.
- Merkle + Rclone range staging (lokalne i symulowane zdalne), automatyczna naprawa brakujących/uszkodzonych bloków.
- Deterministyczny placement DAG z politykami prywatności, RAM, temperatury i lokalności wag.
- HMAC łańcucha audytu i klient lokalnego OpenAI-compatible llama-server z kontrolą model ID.
- CLI `tools/atlasctl.py`, testy i reprodukowalny ZIP.

## P0 — wymagane do rzeczywistej usługi

- Zgodność i kompletność modeli Wan, FLUX, LTX, Qwen oraz ich encoderów/VAE.
- Połączenie planera z telemetrią runtime i faktycznym uruchamianiem całego pipeline (obecnie plan i wykonanie to osobne komponenty).
- Testy Rclone Google Drive na rzeczywistym koncie, w tym API rate limit, autoryzacja i koszt transferu.
- Prawdziwy S24 Ultra: Termux, inferencja GGUF, model mmproj, test temperatury i pamięci.
- Prawdziwy VPS GPU: ComfyUI/FLUX/LTX/Wan z kompletami modeli i pomiarem kosztów.
- Publiczne podpisy i C2PA: obecny HMAC jest tylko dowodem integralności lokalnej deklaracji.

## P1 — eksperymenty badawcze

- Porównanie transferu ATLAS vs `rclone copyto` w co najmniej 30 przebiegach, różne awarie.
- Adaptacyjny policy engine i kosztowa optymalizacja po pomiarach sprzętowych, nie arbitralnych liczbach.
- Kontrola i podpisanie capabilities, odporność na fałszywą telemetrię, zdalne anchoring głowy audytu.

---

# Roadmap OMEGA-X — stan rzeczywisty

## Wykonane lokalnie w kodzie v2

- Parser GGUF/Safetensors, macierz klasyfikacji z jawnie niezweryfikowanym lineage mmproj.
- SFTP i WebDAV Termux, procesy pod nadzorem i bezpieczną ekspozycją LAN.
- Katalog modeli `1.GGUF-UNCENSORED` używany bez automatycznego kopiowania/zmiany nazwy.
- VPS FTPS i SFTP z odseparowanymi procesami Docker Compose (bez dowodu uruchomienia).
- Worker `sd-cli` z walidacją, stagingiem, idempotencją i realnym wynikiem binarium przed COMPLETE.
- Offload JSON przez Rclone SFTP, auth pin requirement.
- Kopie Rclone Crypt do dwóch celów, HMAC/SHA256 i restore fail-closed.
- Testy lokalne, symulacyjne, negatywne i deterministyczny mechanizm pakowania.

## P0 — nadal otwarte (brak dowodów docelowej infrastruktury)

- Test Termux SFTP (logowanie kluczem), WebDAV, uruchomienie małego GGUF i test temperatury/RAM na rzeczywistym S24.
- Weryfikacja pełnych nagłówków sześciu konkretnych plików i pochodzenia projektora mmproj.
- Docker Compose `config` i rzeczywiste kontenery, FTPS TLS handshake, SFTP chroot, własny VPS.
- Worker `sd-cli` z *kompletnymi* modelami Wan/LTX oraz ffprobe realnego wyniku AVI.
- Prawdziwe 2 niezależne kryptowane chmury, upload, restore na drugim urządzeniu i utrzymanie klucza HMAC.

## P1 — możliwe rozszerzenia po testach sprzętowych

- Akceleracja CPU/GPU po profilowaniu i pinowaniu wersji źródeł, bez arbitralnych deklaracji o OpenCL/NPU.
- API offload z kontrolą uprawnień, mTLS/VPN, trwalszy workflow engine z lease i retry idempotency.
- Monitoring Prometheus i opt-in alerting, rotacja sekretów, regularny restore drill.
- Zaprojektowanie HA storage/skalowania L4 dopiero po wyborze łącza, zasobów i SLA.


---

# GPU Fabric integration — 2026-12-13 (main)

- Added `atlas/gpu_fabric.py`: read-only, fail-closed admission policy for NVIDIA RTX PRO 6000 Blackwell Server Edition.
- Added exact profile separation for NVIDIA MIG and time-sliced Q/B profiles; MIG instance-profile matching is mandatory.
- Admission requires fresh inventory, healthy GPU, free VRAM, optional NUMA affinity, compatible license edition, ACTIVE license state, validity window and remaining seat capacity.
- NVIDIA RTX vWS Eval entitlement (128 seats; 2026-12-12 through 2027-03-12) is recorded only as ENTITLED until an independently verified license-server observation reports ACTIVE. No PAK or secret is stored.
- Passthrough is separate from vGPU and does not consume vGPU license seats.
- GPU placement is advisory only. No driver installation, MIG reconfiguration, Docker GPU runtime, license-server call, VPS provisioning or production deployment is claimed.
- Hetzner/Coolify docs do not prove GPU capability on a generic Cloud VM. GPU availability must be established from actual host inventory.
- Acceptance: synthetic policy tests only; physical GPU, host driver/hypervisor compatibility and license activation remain NOT_RUN until a real eligible host is connected.


- **Verification boundary addendum:** GPU admission tests were added to the repository's existing `unittest discover -s tests -p test_*.py` gate. They have **NOT_RUN in this session**: the execution container cannot resolve github.com, so a clean checkout and local execution were unavailable. No passing test count is claimed. Re-run the focused suite and `python tools/verify.py` from a clean main checkout before accepting this point.
- GPU READY additionally requires explicit `host_compatibility.status=VERIFIED` plus a SHA-256 reference to the checked NVIDIA host driver/hypervisor matrix. This is still an operator-supplied assertion, not remote attestation.


- **ATLAS connection:** `plan_with_gpu()` wraps the existing deterministic `atlas.planner.plan()` and binds GPU admission to the exact selected ATLAS node ID. GPU-required jobs without a request or with no same-node eligible GPU become `BLOCKED_GPU`; no cross-host GPU substitution is permitted. This remains a placement proposal, not a resource reservation.
- Added synthetic tests for same-node binding, missing GPU, absent request and non-GPU task compatibility. **NOT_RUN** in this session due unavailable GitHub DNS in the execution container; no test result is asserted.





- **NVIDIA lifecycle gate added:** GPU vGPU admission now requires a verified support phase (FS/EFS/MS/EOSL), exact vGPU branch, hypervisor support state and SHA-256 support-matrix evidence. Unknown/unverified and EOSL fail closed; withdrawn hypervisor versions are rejected; MS allows already-supported workload continuity but blocks requests for new features or newly supported hypervisors.
- **Release 21.0 facts recorded:** Azure Local 12.2609.1003.7/12.2510 and OpenShift Virtualization 4.19–4.22 were newly supported; Azure Local 12.2504 and OpenShift Virtualization 4.15–4.16 were withdrawn. This is not a full matrix; exact GPU/host-driver/hypervisor/guest tuple remains required.
- Synthetic lifecycle tests added. **NOT_RUN** here; local checkout/test execution has not been performed.


- The release 21.0 withdrawals are enforced as a branch-scoped deny-list in code (Azure Local 12.2504; OpenShift Virtualization 4.15/4.16). This prevents an incorrect external `SUPPORTED` assertion from overriding a documented withdrawal. The newly supported release list remains informational only and is not treated as a complete compatibility matrix.


- **NVIDIA RTX 6000 Ada added to GPU Fabric:** added its official time-sliced Q (vWS), B (vPC/vWS) and A (vApps) profile family from the uploaded NVIDIA profile reference pp. 72-76. Ada profiles reject Blackwell MIG configurations. Mixed-profile capacity is conservatively capped at the lower NVIDIA maximum count.
- **SUMS support capabilities:** exposed phase-by-phase flags for enhancements, major releases, new hypervisors/guest OS, maintenance fixes, security updates, technical support and KB self-help. MS/EOSL self-help is not confused with active technical support.
- Added Ada and SUMS policy tests. **NOT_RUN** until local test execution from a clean checkout is available.


- **Universal Brain preflight added:** local-only, pinned-checkpoint, non-commercial research admission for EEG, MEG, iEEG, fMRI and fNIRS. No automatic download, remote dispatch, raw-data export, clinical decision output or model inference is implemented by this preflight.


- **Universal Brain model-card controls tightened:** admission now requires a target population/device/task validation record hash and explicitly refuses clinical monitoring, decisions about individuals, sensitive trait/mental-state/health inference and diagnostic outputs. The validation SHA is operator-provided evidence tracking, not external attestation.
- Universal Brain research note records corpus and benchmark scope (113.1k hours, 526 studies, 38.1k subjects; 74 tasks, 132 task-device pairs, 99 datasets). Published 590 GPU-hours on 8 H100 GPUs is recorded as pretraining compute, not inference capacity.


- **Universal Brain validation evidence hardened:** request now requires a canonical SHA-256 pin of an aggregate-only report bound to model revision, modality/size, target population/device/task, dataset version, split unit/counts, held-out test set, zero split-unit overlap and an acceptance-threshold-passing metric. Operator declaration is explicitly not third-party validation.
- **ATLAS placement adapter added:** `universal-brain` is a typed planner engine; requests require a local-trust node, explicit capability and staged checkpoint model ID. CUDA placement additionally invokes the existing same-node GPU Fabric admission. Output remains `PRECHECK_PASS_NOT_EXECUTED`, never an execution receipt.
- **Official processor contract aligned:** modality metadata now records channel positions, token patch lengths, fMRI/fNIRS 5-second stimulus offset, HbO/HbR layout and 15 mm fNIRS pair filter from the uploaded Meta README and tokenizer configs.


- **NVIDIA profile capacity correction:** Blackwell MIG profile catalogue now stores the documented per-physical-GPU vGPU count (including 2× for DC-4-48Q MIG, 3× DC-4-32Q MIG, and up to 12× DC-1-2Q/DC-1-2B MIG). The inventory semantics are clarified as one physical GPU with one homogeneous selected profile; mixed MIG layouts remain explicitly unsupported.
- **Ada family documented and regression-covered:** RTX 6000 Ada Q/B/A remain time-sliced, with vWS/vPC-or-vWS/vApps licensing and conservative mixed-profile caps taken from the supplied NVIDIA reference.
- Added complete profile-cap table tests for all 17 Blackwell MIG and 23 Ada Q/B/A entries, plus a MIG capacity-boundary test. **NOT_RUN**: no local execution node is linked in this session; no CI result is substituted.


- **Universal Brain filesystem hardening:** replaced path-check-then-open sequences with directory-FD traversal and relative open calls using O_NOFOLLOW; checkpoint and JSON parent-directory symlink swaps are blocked at the opened-directory boundary. Existing ATLAS catalogue entries must match the verified checkpoint SHA-256 as well as size/format/role.
- Added a CLI regression case for a symlinked parent directory. **NOT_RUN**: local runtime execution remains unavailable; code and test definitions are committed, not claimed as passed.


- **ATLAS CLI integration:** added `python -m atlas.cli neuro-plan` with strict local job, manifest, validation report, node inventory and model-catalog inputs. Optional CUDA mode requires the full GPU inventory/request/timestamp tuple and uses same-node GPU Fabric admission. Exit codes distinguish preflight pass (0), policy block (2) and malformed/unsafe input (1). No executor or inference is implied.
- Added a subprocess regression test for the public ATLAS CLI path. **NOT_RUN** pending local runtime execution.


- **CLI and verification documentation:** documented the `atlas.cli neuro-plan` entrypoint and the full local `python tools/verify.py` verification path. The historical 928-test PASS in README is explicitly labelled as a prior baseline; the 105 newly added GPU/Neuro tests are NOT_RUN until a local execution environment is available.


- **Validation leakage checks strengthened:** target validation reports now bind dataset, split manifest and evaluation code hashes, and include pseudonymized per-unit digests for train/validation/test. Server verifies split counts, duplicate IDs and all cross-split intersections rather than trusting a single `no_unit_overlap=true` declaration. Reports are capped at 32 MiB.
- Added regression cases for participant leakage, duplicate IDs, count/hash mismatches and invalid dataset fingerprint. This is still operator-supplied evidence, not independent proof that the dataset was represented truthfully.


- **Local Universal Brain executor added:** new `atlas.neuro_executor` calls the official Meta `load_processor`/`load_encoder` against a verified local checkpoint, under a fresh Linux network namespace. A private, stable recording snapshot is processed; only mean token embeddings are persisted to a private no-overwrite NPZ file. HF offline mode is forced and distributed dispatch remains prohibited for `local_only` brain data.
- **CLI:** `python -m atlas.cli neuro-run` launches the executor using argv (no shell), `unshare --net`, a bounded wall-clock timeout, and fail-closed behavior when network namespaces are unsupported.
- Added synthetic executor tests for local output permissions, no-network gate, file permissions, supported formats and no-overwrite behavior. These are **NOT_RUN** here; no real checkpoint/model inference is claimed.


- **Executor admission chain closed:** local execution now calls `plan_with_neuro_model` before loading the processor/encoder and requires the selected node ID to match the execution request. CUDA execution cannot start without the existing GPU Fabric inventory + request admission, bound to that same node. The GPU profile/license/lifecycle gate is therefore not bypassed by the executor.
- Fixed output archive descriptor from write-only to read/write before hashing; archive publication remains atomic and no-overwrite.
- **New executor limitation:** local ATLAS placement is advisory, not a reservation. The executor also checks observed free CUDA memory immediately before loading, but this is not a hardware reservation or device attestation.


- **Runtime resource checks:** executor now validates selected-node RAM/headroom against live `MemAvailable` and cgroup limits, and disk free space against snapshot + bounded embedding output. It refuses inventories that overstate current local RAM/disk.
- **CUDA bypass closed:** the execution path requires the GPU Fabric inventory/request tuple and checks the live CUDA free-memory floor before loading the encoder. Added negative tests for insufficient RAM and missing GPU Fabric request.
- **Modality timing:** fMRI/fNIRS window starts earlier than the documented 5-second stimulus offset are rejected.


- **Disk TOCTOU reduction:** live free-space check now uses `fstatvfs` on the already-open output directory descriptor, not a second path lookup. Duplicate output detection runs before input-file probing and refuses overwrite deterministically.
- **Environment simulation result:** the available host has `unshare`, but `unshare --net` returns `Operation not permitted`; this runner therefore cannot execute Universal Brain locally and the default fail-closed behavior is confirmed at the OS boundary.


- **CUDA device binding:** GPU Fabric inventory now requires a unique per-node `cuda_device_index`; the selected candidate returns that index. Universal Brain uses the exact admitted `cuda:N`, verifies that device is visible, selects it explicitly and checks its free memory. It no longer assumes the admitted GPU is `cuda:0`.
- Added GPU Fabric tests for duplicate/boolean indices and a Universal Brain test proving the runner uses the selected CUDA index. **NOT_RUN**: no local execution runtime is available.

- **Test inventory / execution docs updated:** 66 GPU Fabric tests + 54 Universal Brain tests = 120 new cases, all explicitly **NOT_RUN** in this environment. The historical 928-test PASS remains a separate baseline.
- **Official local loader wired:** `neuro-run` calls the upstream Python 3.12+ `load_processor` and `load_encoder` only with a local checkpoint directory; online Hub fetch is disabled. Local embeddings are written to a private, no-overwrite NPZ. No neural recording is routed through distributed dispatch.
- **Device binding / constraints documented:** CUDA uses the selected GPU Fabric candidate `cuda_device_index`; local RAM and disk checks are live observations, not reservations. Network namespace creation is unavailable in this container (`unshare --net` returns `Operation not permitted`), so no local inference was launched.


- **Runtime version guard:** Universal Brain execution now refuses Python below 3.12, matching the official Meta project metadata. The optional package pin is kept separate from Server base requirements; PyTorch CPU/CUDA wheel selection remains explicit for the deployment target.
- **Documentation cleanup:** README now describes both `neuro-plan` and the network-isolated `neuro-run`, the optional environment, and the 120 new tests that remain **NOT_RUN**.


- **Blue Team subprocess environment:** executor child receives a minimal allowlist preserving only runtime necessities (CUDA_VISIBLE_DEVICES, LD_LIBRARY_PATH, local PATH/HOME/TMPDIR and locale). Tokens, cloud credentials, HTTP/SOCKS proxy variables and user-site package injection are dropped. Added a redaction regression test.
- **Test inventory corrected:** 68 GPU Fabric + 56 Universal Brain = 124 new tests; all remain **NOT_RUN** until local runtime becomes available.


- **Legacy inventory execution fence:** the backward-compatible v1 GPU admission path accepts old records without `cuda_device_index`, but CUDA model execution now has a dedicated regression test proving that such a candidate is refused instead of guessing a CUDA device. New total: 68 GPU Fabric + 57 Universal Brain = 125 new tests, still **NOT_RUN**.


- **Network launcher trust gate:** `neuro-run` now validates the resolved `unshare` binary before executing it: regular file, executable, single-link, root/current-user owned, no group/world write, no setuid/setgid/sticky bits. Added three tests for private, writable and non-executable launchers.
- **Test inventory:** 68 GPU Fabric + 60 Universal Brain = 128 new cases. All remain **NOT_RUN**; this change adds test coverage definitions, not an execution result.


- **Launcher error handling fixed:** unsafe/missing/symlink-loop `unshare` paths now return a stable `UNSAFE_NETWORK_NAMESPACE_TOOL` code; no unbound exception symbol remains. Added two edge-case tests for missing binary and symlink loop.


- **Test inventory corrected after launcher edge cases:** 68 GPU Fabric + 62 Universal Brain = 130 new tests. The README and registry both state that none have run in this execution environment; prior full-suite counts remain historical.


- **CLI working-directory binding:** `neuro-run` now converts every user-provided job, manifest, checkpoint, validation, execution, node, model-catalog, GPU inventory/request and output path to an absolute path using the caller's current directory before launching from the repository root. Added relative/absolute path regression cases.


- **CLI error-state test:** `neuro-run` now catches the executor's network-isolation error and returns a controlled CLI failure, rather than an uncaught traceback. Added a mocked failure-path test.
- **Test inventory:** 68 GPU Fabric + 65 Universal Brain = 133 new regression cases; all still **NOT_RUN** pending a permitted local network namespace/runtime.


- **Upstream package pin enforced at runtime:** executor checks installed distribution metadata and refuses any version other than 0.1.1; the package version is recorded with each embedding result. Added positive/negative version regression tests.
- **Test inventory:** 68 GPU Fabric + 67 Universal Brain = 135 new cases. All remain **NOT_RUN** in this environment.


- **Launcher parent-directory hardening:** `unshare` is now opened relative to a no-follow directory descriptor; its parent directory must be root/current-user owned and not group/world writable. Added a public-directory rejection regression case.
- **Test inventory:** 68 GPU Fabric + 68 Universal Brain = 136 new cases. All remain **NOT_RUN**; actual `unshare --net` is denied by this host's kernel.


- **NIRx fNIRS safety boundary:** official Meta's processor accepts NIRx `.hdr`, but Server's single-file snapshot cannot guarantee all referenced companion files. The executor now has an explicit negative test and documentation that this format remains blocked until multi-file sidecar handling exists. It does not silently process incomplete recordings.


- **Dynamic loader/search-path hardening:** `PATH` and `LD_LIBRARY_PATH` entries are now required to be absolute, existing directories owned by root/current user and not group/world writable; empty/relative components fail closed. Added negative tests for public writeable PATH and relative library paths.
- **Test inventory:** 68 GPU Fabric + 70 Universal Brain = 138 new cases, all **NOT_RUN**.


- **Search-path policy refined against the real host:** unsafe PATH components are filtered while secure system entries remain; any unsafe or relative LD_LIBRARY_PATH component is a hard block. This avoids rejecting a usable host solely because its PATH also contains a writeable convenience directory, while still protecting native library loading.
- **Test inventory:** 68 GPU Fabric + 73 Universal Brain = 141 new cases, all **NOT_RUN**.


- **Private JSON inputs enforced:** the Universal Brain loader now requires mode 0600 (or stricter), current-user ownership and a single regular-file link for job, manifest, validation report, execution, node and catalog JSON. Added a negative group/world-read regression case and updated CLI fixtures/docs.


- **Output directory state validation:** the output path must be a current-user-owned private directory with owner write and execute/search permissions; private read-only directories are refused before snapshot creation. Added a negative regression case.


- **Same-request concurrency fence:** added a private per-request lock file acquired with non-blocking `flock`. A second process with the same request ID is refused as `REQUEST_ALREADY_RUNNING`; lock ownership is process-scoped and released automatically on process exit. Insecure pre-existing lock files fail closed. Added two concurrency/permission tests.


- **GPU profile memory gate corrected:** a vGPU candidate must expose at least the full memory allocation of its selected profile, not only the workload's lower minimum VRAM request. Passthrough continues to use the job floor because it does not allocate a vGPU profile. Added positive/negative boundary tests.


- **CUDA tensor placement:** the official processor returns CPU tensors independently of the encoder module device. Executor now transfers every tensor-valued input field (not arbitrary metadata) to the exact GPU Fabric-selected `cuda:N`, then runs under `torch.inference_mode()`. Added a fake-runtime regression test for `x` and `channel_positions`.
- **Private temporary/cache directories:** HOME, TMPDIR and XDG_CACHE_HOME are redirected to the per-request private scratch directory before importing the optional runtime, preventing model/processor caches or temporary data from using shared user directories.
