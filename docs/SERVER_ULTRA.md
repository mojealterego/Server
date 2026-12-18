# Server Ultra — architektura docelowa

## Cel
Server Ultra jest wspólną płaszczyzną sterowania i danych dla repozytoriów, modeli, agentów, Super-Brain i zasobów obliczeniowych. Nie jest katalogiem linków. Każdy zintegrowany komponent ma mieć wersjonowany kontrakt, adapter, politykę bezpieczeństwa, test symulacyjny i mierzalny status gotowości.

## Warstwy
1. Repository Mesh — rejestr repozytoriów GitHub/GitLab, manifesty wersji, mapowanie zależności, polityki gałęzi i autoryzacji. Katalog początkowy jest seedem; przed synchronizacją trzeba potwierdzić URL i uprawnienia.
2. Model Mesh — wspólny kontrakt dla llama.cpp, Ollama, vLLM, Transformers, ONNX Runtime, OpenAI-compatible, Hugging Face Hub, MLX, ExecuTorch, Qualcomm QNN i Intel Lava. Obecny etap rejestruje adaptery jako kontrakty, nie deklaruje działającego połączenia z każdym dostawcą.
3. Compute Fabric — CPU/GPU/NPU/LLM, obserwowane wolne zasoby, pamięć, współbieżność, lokalność, prywatność i koszt. Planer jest deterministyczny i tylko proponuje rozmieszczenie.
4. Super-Brain — osobny tor badawczy: architektura, wagi, trening, walidacja, inferencja i dystrybucja shardów są osobnymi etapami. Specyfikacja nie oznacza istnienia wag.
5. SMBv (Server Multi-Backend Volume) — warstwa logiczna nad istniejącym SMB 3.1.1, CAS/Merkle i replikacją. W pierwszej wersji planuje pełne kopie w odrębnych domenach awarii; nie udaje RAID ani kodowania erasure.
6. APEX-TWIN — lokalne symulacje termiki, NVM, crossbar KCL, QPI/FeRAM, kwantyzacji MXFP4 i SpikySSM. Wyniki muszą być oznaczone jako symulowane.
7. Observability — p50/p95/p99 opóźnień, token/s, queue wait, pamięć szczytowa, wykorzystanie GPU/NPU, temperatury, integralność storage i koszt na token.

## Priorytety wdrożenia
| Etap | Zakres | Kryterium zamknięcia |
|---|---|---|
| U0 | Repozytoria i wspólne kontrakty | katalog, walidacja URL, status dostępu, polityki main-only |
| U1 | Model Mesh | adaptery, capability probing, timeouty, retry idempotentne, offline mode |
| U2 | Compute Fabric | planowanie CPU/GPU/NPU i lokalnych LLM na realnych pomiarach |
| U3 | SMBv | plan wolumenów, CAS, kopie w odrębnych domenach, read-back i fault injection |
| U4 | Super-Brain weights | formaty, shardowanie, manifest, sumy, pobieranie przyrostowe, pinowanie |
| U5 | Super-Brain runtime | pipeline treningowy/inferencyjny, rozproszenie, pamięć, benchmarki |
| U6 | APEX-TWIN v2 | VCMA, HZO-FeFET/ECRAM, Conformal-CBF, MXFP4, SpikySSM |
| U7 | integracja ekosystemu | kontrakty między repozytoriami, end-to-end, rollback, release gates |

## Darmowość i wydajność
„Darmowy” oznacza preferowanie lokalnych zasobów i dostawców z bezpłatnym limitem, bez gwarancji, że zewnętrzne API, chmura, licencje lub transfer będą zawsze bezpłatne. Planer nie wysyła danych do zewnętrznych usług. Prywatne zadania pozostają lokalne lub w jawnie zaufanej domenie.

Wydajność mierzymy, nie deklarujemy. Nie ma obietnicy przekroczenia limitu fizycznej pamięci, przepustowości magistrali, energii ani termiki. Efektywną pojemność można zwiększać przez shardowanie, kompresję, kwantyzację, cache, offload i równoległość — każda metoda wymaga pomiaru jakości i kosztu.

## Granice obecnego wdrożenia
- atlas.server_ultra udostępnia manifest architektury, deterministyczny planer zasobów, plan SMBv i kalkulator shardów wag.
- Planer jest tylko propozycją: nie uruchamia zadań, nie montuje SMB i nie pobiera modeli.
- Lista repozytoriów jest początkowym rejestrem opartym na kontekście projektu; kanoniczne URL-e i dostęp wymagają sprawdzenia.
- Lista runtime'ów jest kontraktem adapterów. Nie oznacza, że każdy runtime lub model jest już zainstalowany.
- Super-Brain nie ma w tym commicie wytrenowanych wag ani pełnego pipeline'u treningowego.
- Fizyczne parametry VCMA/FeFET/ECRAM, Loihi 2 i SM8650 pozostają do walidacji źródłowej i sprzętowej.

## CLI
    python -m atlas.cli server-ultra-spec
    python -m atlas.cli server-ultra-plan --workloads workloads.json --resources resources.json
    python -m unittest -v tests.test_server_ultra
