# Threat model v2.0.0

| Granica | Zagrożenie | Mechanizm | Pozostałe ryzyko |
|---|---|---|---|
| Android → lokalna usługa | niezaufana sieć, przypadkowa ekspozycja | loopback domyślnie, `--allow-lan` i tylko prywatny IPv4 | VPN/firewall wymagane poza LAN |
| Android → VPS | MITM / podmiana klucza hosta | Rclone SFTP `known_hosts_file`/`host_keys` obowiązkowe dla offloadu | bezpieczeństwo prywatnego klucza operatora |
| Model files | uszkodzone złośliwe nagłówki | ograniczony parser GGUF i Safetensors, walidacja offsetów, symlink odmowa | parser nie wykonuje weryfikacji semantyki tensorów ani pełnej walidacji runtime |
| Jobs JSON | polecenia powłoki/path traversal, kolizje ID | allowlist pól, lista nazw modeli, brak shell, trwałe idempotency keys, staging | user posiadający zapis do współdzielonego wolumenu może manipulować kolejką; jeden tenant |
| Worker → media file | pozorny sukces, fałszywy plik wideo | `sd-cli` exit 0, rozmiar >0, `ffprobe` w profilu media, SHA-256 wyniku | ffprobe nie dowodzi jakości/semantyki wygenerowanego klipu |
| Sync → cloud | niepełny zapis, utrata części kopii | osobna weryfikacja każdego crypt, commit-last, kod częściowej awarii | brak transakcji pomiędzy niezależnymi dostawcami |
| Cloud → restore | podmieniony manifest lub skasowane pliki | HMAC z lokalnym kluczem, SHA-256 każdego pliku, zakaz overwrite | przejęty klucz HMAC może sfałszować potwierdzenie |
| Packaging → użytkownik | przypadkowy wyciek danych w ZIP | sztywna allowlist ścieżek, odrzucenie `.key`, brak wag, sumy SHA-256 | log testowy może zawierać dane operacyjne, przed udostępnieniem zewnętrznym przeglądaj raporty |
| RAM/termika | OOM, throttle, ubijanie procesów Androida | supervisor, współdzielony `flock`, arbitraż RAM i histereza temperatury | brak uprawnień do kernel tuning i brak gwarancji 24/7 |

Nie wykorzystuj identycznego klucza HMAC do długowiecznego publicznego udostępniania. Klucze powinny mieć osobne kopie offline i rotację z zachowaniem poprzednich kluczy wymaganych przez stare backupy. Rclone `obscure` nie jest równoważne kryptograficznemu magazynowi sekretów; chroń `rclone.conf`.


## PHASESHIFT v4 — dodatkowe zagrożenia

- Złośliwy node może zawyżyć RAM, temperaturę lub zadeklarować model, którego nie ma. Rozwiązanie produkcyjne wymaga podpisanej telemetrii z TTL, manifestów Merkle i preflight przed lease.
- Hash certyfikatu SHA-256 nie uwierzytelnia autora. Niezależny weryfikator sprawdza ograniczenia, ale nie potwierdza źródła danych wejściowych.
- SQLite lease na dwóch niezależnych urządzeniach nie zapewnia wzajemnego wykluczenia. Nie replikować pliku SQLite jako mechanizmu HA.
- Expired lease nie zatrzymuje procesu. Stary worker może mieć side effect poza ledgerem. Publikacja wymaga fencing w magazynie wynikowym.
- Zmiana zegara systemowego może zmienić TTL. W produkcji wymagana synchronizacja i kontrola źródła czasu.
- Przejście danych między węzłami nie jest zaimplementowane w v4. Samo przypisanie planu nie autoryzuje transferu.


## Server Ultra — M0 aktualizacja granic zaufania (2026-12-22)

### Uzupełnienie 2026-12-23 — skaner inwentaryzacji źródeł

Skaner `tools/repository_inventory.py` pracuje na liście ścieżek zwróconych przez Git, ale nie importuje ani nie uruchamia analizowanych plików. Chroni odczyt przed symlinkami i hardlinkami, ogranicza rozmiar, sprawdza metadane pliku przed/po odczycie i odrzuca traversal oraz niejednoznaczne ścieżki. Jego wyniki nadal nie potwierdzają dynamicznie generowanych tras/komend ani semantycznego pokrycia testami. Najnowszy scanner i 19 testów pozostają NOT_RUN; nie używać inventory jako release attestation.

Poniższe uzupełnienie wiąże ryzyka z aktualnymi komponentami źródłowymi i nie podnosi ich statusu do kwalifikacji produkcyjnej.

| Granica / komponent | Zagrożenie | Obecna kontrola potwierdzona w źródłach | Ryzyko resztkowe / bramka |
|---|---|---|---|
| Model Mesh / provider registry | Fałszywa tożsamość modelu/runtime, zdalny egress, nieautoryzowana zmiana endpointu lub wersji | Pinned model references, revision/digest check w virtual model hydration; loopback-only llama adapter; ograniczony mTLS capability admission | Nie istnieje potwierdzony wspólny runtime wszystkich providerów. mTLS mesh nie wykonuje model routing. Każdy remote runtime wymaga osobnego egress gate, operator authorization, cost ceiling i prawdziwego round-trip. |
| Model artifact supply chain | Złośliwy lub podmieniony checkpoint, nieznane pochodzenie, niezgodna licencja | SHA-256, revision pin, ograniczony parser, manifest/checkpoint validation, model registry z polami licencji | SHA-256 nie dowodzi autora ani licencji. Wpisy model_roles mają lineage_verified=false. Universal Brain weights mają CC-BY-NC-4.0, local_only=true, automatic_download=false i commercial_weights_use=false; nie wolno omijać tych ograniczeń. |
| Super-Brain weights / OWF | Placeholder manifest albo deklaracja shardów przedstawiona jako rzeczywiste wagi | Super-Brain architecture contract i referencyjne operatory oznaczone research-only; Roadmapa wymaga rzeczywistych wag i provenance | Brak potwierdzonego OWF, rzeczywistych wag Super-Brain i rozproszonego runtime'u. Nie udostępniać jako gotowego modelu; U4/U5 pozostają otwarte. |
| Execution / worker | Niezaufane argumenty prowadzące do niezamierzonych efektów ubocznych | SupervisedExecutor używa Popen z shell=False, lease, deadline, staging i CAS; pola jobów są ograniczane | shell=False nie jest sandboxem. Proces zachowuje uprawnienia lokalnego UID i może mieć efekty uboczne poza CAS. Nie wolno podawać komend/argumentów z modeli, zdalnych wiadomości lub niezaufanych plików. |
| Local SQLite leases / HA | Jednoczesne wykonanie na oddzielnych hostach, odnowienie lease przez starego workera, split-brain | Lokalne transakcje SQLite, flock, lease epochs i same-host active/standby | Nie jest to distributed consensus ani cross-host fencing. Expired lease nie zabija procesu; skutki uboczne mogą zostać wykonane więcej niż raz. Real quorum i fizyczne odgrodzenie starego authority pozostają osobną bramką. |
| Distributed Authority / CAPCTL / mTLS | Przejęty endpoint, fałszywa deklaracja zasobów, zalanie połączeń, błędna rotacja certyfikatów | Podpisy Ed25519, przypięcie leaf cert SHA-256 do node ID, TLS 1.3, limity ramek i workerów, anty-replay SQLite | Brak hardware attestation, automatycznej dystrybucji revocation, cluster membership consensus i persistent audit sink w ograniczonym gateway. Podpisana deklaracja nadal pochodzi od endpointu, który może być skompromitowany. |
| Compute inventory / telemetry | Złośliwy node zawyża RAM/VRAM, temperaturę, GPU lub dostępność modelu | Jawne klasy dowodów REAL_MEASUREMENT / OS_ESTIMATE / DECLARED_CAPACITY / SIMULATED w architekturze; GPU admission i signed capability paths | Brak kwalifikacji wszystkich urządzeń i podpisanej, świeżej telemetrii z niezależnym źródłem. DECLARED/SIMULATED nie mogą być używane jako pomiary. |
| Storage / Rclone remotes | Złośliwy lub błędnie skonfigurowany remote, uszkodzone bloki, alias podmieniony po weryfikacji, brak niezależnych domen awarii | CAS SHA-256/Merkle, receipts Ed25519, read-back, pinned digests, missing-only repair i export policy | Rclone alias i policy to konfiguracja operatora, nie atestacja dostawcy. Rclone nie zapewnia transakcyjnego conditional write. Niepotwierdzone fizyczne failure domains nie mogą być liczone jako niezależne repliki. |
| SMB2/3 public exposure | Kradzież poświadczeń, niezaszyfrowany transport kompatybilnego udziału, przypadkowe wystawienie TCP 445 | SMB1/guest wyłączone, secure share wymaga SMB3 encryption, wrapper blokuje public bind, domyślnie loopback | Kompatybilny udział SMB2 ma signing, ale nie poufność. Nie forwardować TCP 445 do Internetu. Testy kontrolowane nie dowodzą rzeczywistej negocjacji klienta ani szyfrowania pakietów. |
| Android / Termux | Przejęcie usługi LAN, lokalne wyczerpanie RAM/termika, błędna ocena możliwości sprzętu | Loopback domyślnie, opt-in private IPv4, supervisor, lokalny resource arbiter i bounded process handling | Aplikacja Termux nie ma automatycznie roota ani pełnego dostępu do NPU/kernel. Fizyczny S24 Ultra i inne urządzenia nie są zakwalifikowane przez source tests. |
| Multimodal data / scientific inputs | Błędne jednostki, osie, synchronizacja, provenance lub nieuprawnione dane biologiczne | Wersjonowane modality descriptors, digest fields, authorization envelope i ścisła walidacja metadanych | Status METADATA_CONTRACT_VALIDATED_NOT_RAW_DATA_VALIDATED nie potwierdza surowych danych, ich naukowej poprawności, zgody ani przydatności klinicznej. Nie używać do diagnozy ani decyzji o osobie. |
| Release / packaging | Zmiana source wraz ze sfałszowanym raportem, wyciek danych/sekretów do ZIP | Allowlist pakowania, bounded no-follow fingerprint, before/after source pin, odmowa nieznanych plików | Lokalny fingerprint nie jest niezależnym podpisem; osoba mogąca zmienić kod i raport może przygotować spójny fałszywy pin. Wymagany niezależny signer/build i pochodzenie artefaktu. |
| Repository inventory scanner | Złośliwy tracked path, symlink/hardlink, oversized file, zmiana treści podczas odczytu, fałszywy obraz publicznego API/CLI lub schema ID | `git ls-files -z`; stałe limity pliku/całości; `openat`/dirfd z `O_NOFOLLOW`; odrzucanie hardlinków; kontrola `fstat` przed/po odczycie; SHA-256 per plik; AST bez importowania/wykonywania analizowanego kodu; odrzucanie traversal, drive-qualified i zduplikowanych znormalizowanych ścieżek | Wymaga zaufanego checkoutu Git i poprawnego indeksu; AST nie widzi dynamic imports, runtime plugin registration, generated routes ani reflection. Lista importów/testów nie dowodzi reachability ani pokrycia. Wynik skanera jest statycznym inventory, nie attestation ani proof testów; generacja na najnowszym checkout i testy 19 metod nadal NOT_RUN. |
| Repo integration registry | Złośliwy lub niezgodny upstream, nieaktualny HEAD, podszywanie się pod podobnie nazwane repo | Jawne host/path/default branch/HEAD snapshot i policy no-delete/no-branch | Snapshot metadata nie potwierdza API compatibility ani testów adapterów. Dwa repozytoria pozostają unresolved; nie utożsamiać nazw podobnych projektów. |
| OMEGA MCP / device control | Tool injection, nieuprawnione komendy, nieautoryzowana zmiana na urządzeniu | Roadmapa wymaga typed registry, scopes, per-tool authorization, approvals, request bounds, redaction | OMEGA MCP pozostaje planem / NOT READY dla device control; nie wystawiać placeholder capability ani ogólnej komendy shell. |

### Aktualne blokady bezpieczeństwa M0

1. Nie udostępniać zewnętrznego Model Mesh, zdalnego dispatchu, Device Control ani SMBv jako gotowej usługi bez osobnych kontraktów, testów awarii, egress policy i kwalifikacji infrastruktury.
2. Nie traktować deklarowanej pojemności węzła, lokalnego receipt, hashy, metadanych katalogu ani symulacji jako hardware attestation.
3. Nie eksportować local_only ani danych biologicznych/neurologicznych przez remote provider. Walidacja deskryptora nie jest walidacją rekordu.
4. Nie oznaczać HA jako multi-host HA, dopóki SQLite/flock i fizyczne fencing nie zostaną zastąpione lub uzupełnione rzeczywistą, kwalifikowaną authority service.
5. Każdy nowy adapter musi przejść contract tests, prompt/tool-injection tests, secret redaction, path/symlink tests, concurrency tests i failure injection przed włączeniem do registry jako READY.

**Stan dowodowy tej aktualizacji:** statyczny przegląd wskazanych źródeł i dokumentów. Testy, pełny verifier, testy fizyczne oraz deployment E2E nie zostały uruchomione w ramach tej aktualizacji.
