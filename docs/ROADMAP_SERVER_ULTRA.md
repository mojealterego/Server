# Server Ultra roadmap — 2026-12-18

## U0 — wspólna warstwa planowania i architektury (wdrożone źródłowo)
- [x] Manifest Server Ultra i podział na płaszczyzny control/compute/data/observability.
- [x] Seed rejestru repozytoriów GitHub/GitLab z polityką bez kasowania i bez tworzenia gałęzi.
- [x] Kontrakt adapterów modeli i runtime'ów; statusy nie udają aktywnego połączenia.
- [x] Deterministyczny planer CPU/GPU/NPU/LLM z limitami pamięci, współbieżności, prywatności i kosztu.
- [x] Plan SMBv (Server Multi-Backend Volume) nad SMB3.1.1 + CAS; tylko plan, pełne kopie w niezależnych domenach awarii.
- [x] Kalkulator shardowania wag Super-Brain z wyrównaniem i bez generowania wag.
- [x] Wzmocnienie granicy `local_only`: kwalifikacja wyłącznie zasobów w lokalnej domenie zaufania, niezależnie od deklarowanego rodzaju CPU/GPU/LLM.
- [x] Dodanie regresyjnych testów granic zaufania, trybu offline i polityki kosztowej.
- [ ] Uruchomienie testów w czystym checkout i pełnej regresji (testy dodane, wykonanie nadal niepotwierdzone).

## U1 — Model Mesh
- [ ] Adaptery wykonawcze dla llama.cpp, Ollama, vLLM, Transformers, ONNX Runtime, OpenAI-compatible, Hugging Face Hub, MLX, ExecuTorch, QNN i Lava.
- [ ] Capability probing, zdrowie endpointów, limity, retry z idempotency key, circuit breaker.
- [ ] Bezpieczny katalog modeli: SHA-256/Merkle, licencja, źródło, format, kwantyzacja, wymagania pamięci, zgodność runtime.
- [ ] Offline-first i jawne rozróżnienie darmowych, lokalnych, płatnych oraz nieznanych kosztów.

## U2 — Compute Fabric
- [ ] Rzeczywista telemetria CPU/RAM/GPU/NPU/temperatur i dostępnej pamięci.
- [ ] Scheduler z preemption, kolejką, affinity, NUMA, batching i memory pressure.
- [ ] Benchmarki p50/p95/p99, token/s, tokens/J, cold/warm start i stabilność sustained.
- [ ] Testy symulacyjne awarii, offline, timeout, przeciążenia i konfliktu rezerwacji.

## U3 — SMBv i pamięć masowa
- [ ] Produkcyjny manifest wolumenów i polityka failure-domain placement.
- [ ] Integracja z istniejącym CAS/Merkle, replication mesh, receipts i storage recovery.
- [ ] Rzeczywisty SMB3.1.1 negotiate/sign/encrypt E2E, read-back i integrity audit.
- [ ] Testy odłączenia, utraty ACK, częściowego zapisu, pełnego wolumenu i odtwarzania.
- [ ] Opcjonalne profile erasure coding dopiero po osobnej walidacji; nie mieszać z kopiami.

## U4 — Super-Brain weights
- [ ] Zamrożony spec modelu: parametry, architektura, tokenizer, konteksty, licencje i dane treningowe.
- [ ] Trening/finetuning pipeline z checkpointami, resume, deterministycznymi manifestami i eval.
- [ ] Format shardów, alignment, checksum, podpisy, delta-download i cache.
- [ ] Testy jakości po kwantyzacji BF16/FP8/INT8/INT4/MXFP4 i selektywnych aktywacjach.
- [ ] Brak automatycznej akceptacji wag bez held-out evaluation i niezależnej reprodukcji.

## U5 — Super-Brain runtime
- [ ] Model parallelism, tensor/expert/pipeline parallelism i KV-cache manager.
- [ ] CPU/GPU/NPU routing, speculative decoding i batch scheduler.
- [ ] Multi-node inference, failover i memory tiering.
- [ ] E2E dla długiego kontekstu, multimodalności, narzędzi i agentów.

## U6 — APEX-TWIN v2
- [ ] Odtwarzalny model VCMA/VGSOT i statystyczna kalibracja floty.
- [ ] HZO-FeFET/ECRAM + rzadki solver KCL i dryft.
- [ ] Conformal-CBF z formalnymi założeniami i sprawdzonymi granicami.
- [ ] MXFP4 E2M1/E8M0 zgodne z formatem i testami referencyjnymi.
- [ ] SpikySSM/Sigma-Delta QAT z benchmarkiem jakości/energii.
- [ ] Raporty oddzielające model analityczny, symulację, emulator i pomiar krzemowy.

## U7 — integracja repozytoriów i release
- [ ] Weryfikacja canonical URL, branch, access, commit pin i zależności każdego repozytorium.
- [ ] Kontrakty API/eventów i adaptery między repozytoriami.
- [ ] Testy kontraktowe, integracyjne i E2E; offline/fault injection.
- [ ] SBOM, podpisy artefaktów, skan sekretów, rollback i release gates.
- [ ] Wydanie tylko po pełnym clean-checkout verification.

## Niezmienniki
- Pracujemy na main; nie tworzymy gałęzi i niczego nie kasujemy.
- Żadne wagi ani wyniki fizyczne nie są fabrykowane.
- Symulator nie jest pomiarem sprzętowym.
- Brak danych, uprawnień lub zasobów oznacza jawny BLOCKED, a nie sukces.
