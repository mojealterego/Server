# Server / Server Ultra — audyt techniczny ekosystemu
**Data przeglądu:** 2026-12-19  
**Zakres:** repozytorium `mojealterego/Server`, gałąź domyślna `main`, katalogi kodu, testów, dokumentacji, raportów, konfiguracji modeli i repozytoriów integracyjnych.

## 1. Werdykt

Repozytorium nie jest puste ani małe. Zawiera rozbudowane fundamenty OMEGA-X/ATLAS: kontrolę wykonania, CAS/Merkle, replikację, storage fabric, GPU Fabric, lokalny executor Universal Brain, symulacje SMB oraz referencyjną implementację operatorów Super-Brain.

Jednocześnie **Server Ultra nie jest jeszcze gotową, zunifikowaną infrastrukturą wykonawczą**. Obecny `atlas.server_ultra` jest warstwą manifestu i planowania. Nie uruchamia zadań, nie łączy automatycznie wszystkich runtime'ów modeli, nie wykonuje transferów SMBv i nie dostarcza pełnego runtime'u Super-Brain. Lista nazw dostawców jest jawnie oznaczona jako `ADAPTER_CONTRACT_ONLY`.

Nie wolno więc opisywać projektu jako gotowego „ultra-serwera”, produkcyjnej chmury modeli ani zweryfikowanego runtime'u Super-Brain. Prawidłowy status: **rozbudowana baza OMEGA-X + częściowo wdrożony Server Ultra U0; etapy U1–U7 wymagają dalszej implementacji i dowodów**.

## 2. Rozmiar i układ repozytorium

Migawka drzewa GitHub: **381 wpisów, 365 plików**. Najważniejsze grupy plików:

| Grupa | Pliki | Znaczenie |
|---|---:|---|
| `atlas/` | 63 | moduły domenowe, storage, dispatch, GPU, HCP, Super-Brain i Server Ultra |
| `tests/` | 127 | testy jednostkowe, integracyjne i symulacyjne |
| `docs/` | 70 | architektura, runbooki, threat model, roadmapy i weryfikacja |
| `reports/` | 27 | raporty testów i symulacji |
| `tools/` | 25 | CLI, preflight, pakowanie, weryfikacja i operacje CAS/SMB |
| `catalog/` | 7 | katalog modeli, dysków, repozytoriów i kontraktów |
| `termux/` | 14 | węzeł mobilny, inwentaryzacja modeli, offload i kwalifikacja |
| `vps/` | 16 | konfiguracje usług i środowisko VPS |

Liczba plików testowych nie jest równoznaczna z pokryciem logiki krytycznej. Potrzebna jest macierz: wymaganie → moduł → test → dowód → ograniczenie.

## 3. Ustalenia według etapów Server Ultra

### U0 — fundament planowania i architektury

**Istnieje:**
- `atlas/server_ultra.py`: kontrakt wejścia zasobów/zadań, deterministyczne propozycje rozmieszczenia, plan SMBv, obliczanie rozmiarów shardów wag i manifest architektury.
- CLI `server-ultra-spec` i `server-ultra-plan`.
- Katalog repozytoriów oraz jawne statusy adapterów.
- Reużywalne moduły ATLAS: `capacity_fabric`, `gpu_fabric`, `runtime_gate`, `dispatch`, `storage_fabric`, `replication_mesh`, `merkle` i `artifacts`.

**Luki i ograniczenia:**
- planer otrzymuje deklaracje zasobów z wejściowego JSON; nie jest jeszcze zunifikowanym kolektorem telemetrii CPU/GPU/NPU;
- wynik jest propozycją, a `execution_started=false` pozostaje niezmienne;
- integracja katalogu repozytoriów nie jest synchronizacją kodu ani testem kontraktów;
- testy pełnego checkoutu i pełna regresja pozostają niepotwierdzone.

**Poprawki bezpieczeństwa w tym audycie:**
1. `local_only` wymaga `trust_domain == "local"`; nie opiera już granicy prywatności na nazwie typu CPU/GPU/LLM.
2. `trusted_only` dopuszcza wyłącznie jawnie rozpoznane domeny `local` i `trusted`; nieznane etykiety są odrzucane.
3. `kind` i `privacy` muszą być łańcuchami tekstowymi, dzięki czemu błędne listy/obiekty kończą się kontrolowanym `UltraError`, a nie surowym `TypeError`.
4. `local_only` blokuje też typ `remote_llm`, nawet jeżeli wejściowy dokument omyłkowo deklaruje domenę `local`.
5. SMBv waliduje wszystkie rekordy wejściowe przed wyborem, pomija cele offline/niezgodne/zbyt małe i wybiera kopie wyłącznie z różnych domen awarii; raportuje powody pominięcia.
6. Dodano testy regresyjne tych granic, polityki offline/kosztu oraz doboru celów SMBv.

**Ograniczenie zaufania:** `trust_domain` w JSON nadal jest deklaracją wejściową, nie kryptograficznym poświadczeniem lokalizacji ani tożsamości węzła. Ponieważ planer nie uruchamia zadań, nie jest samodzielną bramą autoryzacji. Przed execution wymagane są podpisane/zweryfikowane inventory, pochodzenie telemetrii i ponowna decyzja istniejącego runtime gate.

**Weryfikacja:** uruchomiono lokalny, wyodrębniony zestaw 22 testów dla aktualnej logiki planera i odpowiadających im przypadków testowych: **22/22 PASS**. To nie jest pełna regresja repozytorium ani czysty checkout. Pełne `tools/verify.sh` nie zostało uruchomione, ponieważ środowisko audytu nie mogło rozwiązać hosta GitHub przy próbie pobrania checkoutu. U0 pozostaje otwarte do czasu pełnej weryfikacji.

### U1 — Model Mesh

**Stan: niewdrożony jako wspólna warstwa wykonawcza.**

Lista llama.cpp, Ollama, vLLM, Transformers, ONNX Runtime, OpenAI-compatible, Hugging Face Hub, MLX, ExecuTorch, QNN i Intel Lava występuje jako katalog kontraktów. Nie znaleziono w Server Ultra gotowych, zunifikowanych adapterów z pełnym capability probing, kontrolą zdrowia, timeoutami, idempotency key, retry i circuit breakerem.

W repo istnieją częściowe, odrębne możliwości:
- lokalny węzeł Termux i uruchamianie llama-server;
- klient zadania llama/chat;
- executor Universal Brain;
- rejestry dostawców pamięci masowej oparte na Rclone.

Nie należy mylić rejestru providerów storage z Model Mesh. Potrzebny jest osobny modelowy kontrakt adaptera, manifest modelu i symulatory endpointów. Dostawca nie może być oznaczony jako dostępny tylko dlatego, że istnieje nazwa w katalogu.

### U2 — Compute Fabric

**Stan: częściowe podsystemy istnieją, brak zunifikowanego Server Ultra runtime.**

W repo są `capacity_fabric`, `gpu_fabric`, `runtime_gate`, `workload_opt`, `scheduler` i dispatch. Nie dowodzi to jeszcze automatycznego planowania heterogenicznej floty przez Server Ultra.

Brakuje zamkniętego łańcucha:
- telemetria hosta i urządzenia z pochodzeniem pomiaru;
- jednolity opis CPU/RAM/GPU/NPU/VRAM/temperatur i limitów mocy;
- kolejka, rezerwacje, preemption, affinity/NUMA i backpressure;
- izolowane testy timeoutów, utraty węzła, przegrzania, braku pamięci i wyścigów rezerwacji;
- benchmarki p50/p95/p99, TTFT, token/s, tokens/J, cold/warm start i sustained throughput.

Wyniki symulatora muszą pozostać oznaczone jako symulowane; nie wolno przenosić ich do tabel pomiarów sprzętowych.

### U3 — SMBv i pamięć masowa

**Stan: istnieją mocne komponenty storage, ale Server Ultra SMBv jest na razie planerem.**

Repo zawiera CAS/Merkle, artefakty, migawki, storage fabric, replikację, receipts, recovery, symulator kanału SMB i narzędzia kwalifikacji. `plan_smbv_volume` wymaga SMB3.1.1, szyfrowania i różnych domen awarii, ale zwraca `PLAN_ONLY`; nie wykonuje negocjacji, zapisu ani odczytu.

Do zamknięcia U3 potrzebne są:
- manifest wolumenów z trwałymi identyfikatorami, wersją i failure-domain;
- adapter SMB 3.1.1 z rzeczywistym negotiate/sign/encrypt i read-back;
- warstwa transakcyjnego zapisu CAS, receipt i idempotencji;
- kontrola konfliktów, fencing, częściowych zapisów i utraty ACK;
- testy odłączenia, pełnego wolumenu, uszkodzenia bajtów, odtwarzania i niezależności domen awarii.

Pełne kopie replik nie są erasure coding ani RAID. Erasure coding może wejść dopiero jako osobny, osobno przetestowany profil.

### U4 — wagi Super-Brain

**Stan: kontrakt badawczy, kalkulacje i małe operatory referencyjne; brak modelu wag i pipeline'u treningowego.**

`atlas/super_brain.py` koduje warianty, szacowanie rozmiaru, tensor inventory i wybrane operatory CPU. Dokumentacja jasno wskazuje brak pełnej alokacji, treningu, checkpointu i reprodukcji wyników dla modelu 0.628B–240.236B.

Katalog `drive_inventory.json` zawiera 44 pozycje wyłącznie metadanych. Nie potwierdzono ich nagłówków binarnych, SHA-256, licencji, kompletności ani zgodności runtime. `model_roles.json` ma wpisy z `lineage_verified=false`. Nazwa pliku i rozmiar nie są dowodem poprawnej wagi.

Wymagany pipeline musi obejmować manifest pochodzenia, licencję i ograniczenia użycia, tokenizer, format, shard map, alignment, checksum/signature, checkpoint/resume, held-out eval, kalibrację kwantyzacji i reprodukowalność.

### U5 — runtime Super-Brain

**Stan: niezaimplementowany jako pełnowymiarowy runtime.**

Brak dowodu wykonania pełnych 48 warstw SB-Ultra, 60 ekspertów, tensor/expert/pipeline parallelism, KV-cache managera, multi-node inference, failover i długiego kontekstu. Obecne małe CPU reference operators nie są wagami ani gotowym modelem.

### U6 — APEX-TWIN v2

**Stan: roadmapa badawcza; brak wydzielonego, zweryfikowanego modułu wykonawczego w drzewie.**

VCMA/VGSOT, HZO-FeFET/ECRAM, solver KCL, Conformal-CBF, MXFP4 E2M1/E8M0 i SpikySSM/Sigma-Delta QAT muszą zostać rozdzielone na model analityczny, symulację numeryczną, emulator i pomiar krzemowy. Żaden wynik symulacyjny nie może być raportowany jako pomiar układu fizycznego.

### U7 — integracja repozytoriów i wydanie

**Stan: rejestr rozszerzony o snapshot metadanych; brak integracji kontraktowej całego ekosystemu.**

Katalog zawiera teraz 17 pozycji: 15 z potwierdzonymi metadanymi repozytorium i HEAD oraz 2 nierozstrzygnięte. Ten status nie oznacza, że repozytoria zostały zintegrowane, przetestowane ani że ich API jest kompatybilne.

- `Omega-X-Evolution` pod wskazanym adresem zwróciło 404. Istnieje odrębne `omega-x-neuromesh`; README opisuje je jako OMEGA-X/NeuroMesh dla automatyzacji Unreal, więc nie wolno utożsamiać tych projektów.
- `NewGPT` na GitLab nie został potwierdzony przez połączony konektor (lookup 404); wymaga poprawnego URL lub potwierdzenia uprawnień. Repo GitHub o podobnej nazwie nie jest substytutem.
- `ToolNeuron` ma domyślną gałąź `re-write`; katalog zachowuje tę informację i nie zakłada `main`.
- Wpisy z prywatną widocznością mogą być czytane przez bieżące połączenie, ale nie oznacza to, że runtime Server otrzymał dostęp do tych repozytoriów.

Następny poziom to kontrakt repozytorium: kanoniczny URL, branch, commit pin, wersja schematu, zależności, capability manifest, policy, health, test kontraktowy i status dostępu. Synchronizacja musi być jawna, z zakazem kasowania i bez automatycznego tworzenia gałęzi.

## 4. Modele, wagi i Universal Brain — korekta statusów

`catalog/neuro_model_registry.json` wcześniej łączył dwa różne statusy: top-level `PRECHECK_ONLY_NOT_EXECUTOR` oraz zagnieżdżony `executor_status=IMPLEMENTED_NOT_HARDWARE_QUALIFIED`. Rozdzielono je na:
- `runtime_status=LOCAL_EXECUTOR_IMPLEMENTED_NOT_HARDWARE_QUALIFIED`;
- `planner_status=ADVISORY_PRECHECK_ONLY`.

To rozróżnienie jest istotne: kod lokalnego executora istnieje, ale nie oznacza to kwalifikacji sprzętowej, automatycznego dispatchu, komercyjnej licencji ani zastosowania klinicznego.

## 5. Testy, raporty i wydanie

- W drzewie nie ma katalogu `.github/workflows`; API GitHub Actions zwróciło zero workflow runs.
- Repo ma własny hostowy runner `tools/verify.sh` / `tools/verify.py`; nie wymaga GitHub Actions do lokalnej weryfikacji.
- `reports/verification.json` podaje czas 2026-11-15 i 168 testów. `reports/unittest.txt` zawiera ten sam dawny wynik. Raport nie jest dowodem dla aktualnego drzewa po zmianach grudniowych.
- `SHA256SUMS` ma 264 wpisy i nie zawiera nowo dodanych ścieżek Server Ultra. `tools/package.py` generuje sumy według allowlisty po przejściu pełnej weryfikacji; do czasu świeżego uruchomienia raport, manifest sum i paczka nie powinny być traktowane jako aktualne.
- Pełny checkout i `tools/verify.sh` nie zostały uruchomione w ramach tej sesji z powodu niedostępności rozwiązywania DNS GitHub w środowisku roboczym. 19/19 lokalnych testów wyodrębnionego planera to węższy dowód, nie zamiennik pełnej regresji.

**Gate wydania:** najpierw świeży checkout i `python tools/verify.py`, potem przegląd `reports/verification.json`, kontrola `verified_sources`, odświeżenie `SHA256SUMS` oraz `python tools/package.py`. Żaden stary raport nie może automatycznie odblokować wydania.

## 6. Priorytety wdrożenia po audycie

1. **Zamknąć U0:** uruchomić pełną regresję na aktualnym `main`, naprawić wszystkie awarie, odświeżyć raport i fingerprint; sprawdzić, czy brakujący wpis w SHA256SUMS jest poprawnie regenerowany przez allowlistę.
2. **U1 Model Mesh:** osobny `atlas/model_mesh.py` z wersjonowanym kontraktem adaptera, model manifest, capability probe, timeout/retry/idempotency/circuit breaker i symulatory providerów; wdrażać po jednym runtime i z testami kontraktowymi.
3. **U2 Compute Fabric:** połączyć pomiary z istniejącymi modułami GPU/capacity/runtime gate; dodać NPU, kolejkę, rezerwacje, preemption, load shedding oraz p50/p95/p99.
4. **U3 SMBv:** połączyć planer z CAS/receipts/replication/recovery, a następnie rzeczywisty SMB E2E i fault injection.
5. **U4 Super-Brain weights:** ustalić zamrożony spec, źródła i prawa, wyprodukować pipeline manifest/shard/checkpoint/eval; nie wymyślać ani nie symulować wag.
6. **U5 runtime:** dopiero po uzyskaniu i zatwierdzeniu wag implementować rozproszone wykonanie, KV cache, tensor/expert/pipeline parallelism i failover.
7. **U6 APEX-TWIN:** oddzielne modele i symulatory z formalnymi założeniami oraz etykietą rodzaju dowodu.
8. **U7 ecosystem:** wersjonowane kontrakty, testy adapterów, SBOM, podpisy, audyt sekretów, rollback i release gates.

## 7. Niezmienniki

- Pracujemy na `main` danego repozytorium; nie tworzymy gałęzi i nie usuwamy plików.
- Nie oznaczamy adaptera jako działającego bez prawdziwego probe i testu kontraktowego.
- Nie oznaczamy symulacji jako pomiaru sprzętowego.
- Nie deklarujemy darmowej usługi bez jawnego źródła kosztu, limitów i warunków.
- Nie oznaczamy wag jako zweryfikowanych bez SHA, źródła, licencji i weryfikacji formatu.
- Prywatność i zaufanie są domyślnie deny; brak danych/poświadczeń oznacza `BLOCKED`.
- Pełne testy, raporty i release fingerprint muszą odpowiadać temu samemu commitowi.
