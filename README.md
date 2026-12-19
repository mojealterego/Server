## Server Ultra foundation U0 — audyt 2026-12-19

Server Ultra introduces the shared control/compute/data architecture, a deterministic privacy- and cost-aware placement planner, an SMBv (Server Multi-Backend Volume) planning contract, and aligned Super-Brain weight-shard sizing. Planner output is a proposal only: it does not execute workloads, write SMB volumes or create model weights.

The repository catalog now contains 17 records: 15 GitHub repository metadata/HEAD snapshots verified on 2026-12-19 and 2 unresolved targets (Omega-X-Evolution and NewGPT on GitLab). Metadata verification does not mean API integration or runtime access. Provider names remain adapter contracts, not proof of live connectivity.

The scheduler privacy boundary now enforces local trust for `local_only`, fail-closed trusted domains for `trusted_only`, and strict string validation for policy inputs. The focused Server Ultra suite has 22 tests; 22/22 passed in a local isolated harness reconstructed from current GitHub source blobs. Full clean-checkout regression remains NOT_RUN and U0 is not closed.

Full findings: [Server Ultra audit 2026-12-19](docs/SERVER_ULTRA_AUDIT_2026-12-19.md). The stage-by-stage implementation and exit criteria are in [Server Ultra roadmap](docs/ROADMAP_SERVER_ULTRA.md).

```bash
python -m atlas.cli server-ultra-spec
python -m atlas.cli server-ultra-plan --workloads /secure/workloads.json --resources /secure/resources.json
python -m unittest -v tests.test_server_ultra
```

See [Server Ultra architecture](docs/SERVER_ULTRA.md), [Server Ultra roadmap](docs/ROADMAP_SERVER_ULTRA.md), [technical audit](docs/SERVER_ULTRA_AUDIT_2026-12-19.md), and [verified repository inventory](catalog/server_ultra_repositories.json). The 22-test focused planner suite passed in isolation; full repository verification and a clean checkout remain NOT_RUN.

# Super-Brain integration and HCP production pipeline — 2026-12-18

## Latest continuation: DINT calibration v2 and explicit routing

The DINT spatial-coefficient path now supports a strict v2 dataset with train/validation/held-out source-group separation, validation-only regularization selection and one held-out evaluation. The HCP/Legendre spatial prior remains **disabled by default** because the Super-Brain source does not identify which DINT branch consumes it.

```bash
python -m atlas.cli dint-routing-policy
python -m atlas.cli dint-calibrate --dataset /secure/staging/dint-calibration-v2.json --output /secure/staging/dint-result.json
python -m atlas.cli dint-route-plan --route disabled
python -m unittest -v tests.test_dint_calibration tests.test_dint_calibration_v2 tests.test_dint_routing tests.test_dint_calibration_cli
```

See [`docs/DINT_CALIBRATION.md`](docs/DINT_CALIBRATION.md) and [the v2 JSON Schema](catalog/dint_calibration_v2.schema.json). V2 results cannot self-approve production coefficients; authorized target data and independent held-out review are required. The new test files are committed source and remain **NOT_RUN** until executed on a clean checkout.


## Latest continuation: nine-group Super-Brain input contracts

The repository now exposes a versioned metadata contract for nine logical groups / eleven streams, plus strict shape, axis, geometry, clock and provenance validation. It deliberately fixes only the five sampling profiles already published in the Universal Brain processor configuration; other acquisition rates and device dimensions remain operator-declared instead of fabricated.

```bash
python -m atlas.cli modality-contract
python -m atlas.cli modality-validate --descriptor /secure/staging/stream.json
python -m unittest -v tests.test_modality_contracts tests.test_modality_contract_cli
```

See [`docs/MODALITY_CONTRACTS.md`](docs/MODALITY_CONTRACTS.md). The CLI validates descriptor metadata, not raw recording bytes; the new tests are committed but **NOT_RUN** in this session. Run `python tools/verify.py` on a clean checkout before accepting the change.


Added a separate research-only Super-Brain architecture contract beside the existing Meta FAIR Universal Brain adapter. The new `atlas.super_brain` module records the four model variants, the SB-Ultra 12-group tensor inventory, the 3:1 SSM:DINT schedule, the Rich-Club and routed expert topology, precision/storage assumptions and source constants. It provides CPU reference operators for DA/NE/ACh/5-HT gates, causal multi-head DINT attention, batch/token dendritic/BAC computation, HCP-MMP1.0 connectome ingestion and provenance checks, normalized graph Laplacian, harmonic-basis validation, a versioned HCP+Legendre DINT bias adapter, physical axonal-delay validation and complex-state history bounded to 454 nodes, 4096 frames and 18 ms.

ATLAS exposes:
```bash
python -m atlas.cli super-brain-spec --variant sb-ultra --storage-mode all
python -m atlas.cli super-brain-spec --variant sb-base --storage-mode all
python -m atlas.cli super-brain-sim
python -m atlas.cli hcp-preflight --connectome /path/to/hcp-connectome.json --cortical-nodes 360 --subcortical-nodes 47 --output /path/to/hcp-report.json
python -m atlas.cli hcp-artifact-requirements
python -m atlas.cli hcp-artifact-set --manifest /secure/staging/hcp-artifact-set.json --output /path/to/artifact-set-report.json
python -m atlas.cli hcp-harmonics --connectome /secure/staging/connectome-454.json --artifact-manifest /secure/staging/hcp-artifact-set-454.json --cortical-nodes 407 --subcortical-nodes 47 --harmonics 256 --output /path/to/hcp-harmonics.json
python -m atlas.cli dint-calibrate --dataset /secure/staging/dint-calibration.json --output /path/to/dint-coefficients.json
python -m unittest discover -s tests -p 'test_super_brain*.py' -v
python -m unittest discover -s tests -p 'test_hcp_connectome*.py' -v
python tools/verify.py
```

**Verification boundary:** the earlier Super-Brain/HCP source inventory was 112 methods (65+4 Super-Brain/DINT and 41+2 HCP connectome). Four additional HCP artifact/spectral/DINT/CLI test suites have since been added; the current full inventory and results must be taken from a local `python tools/verify.py` run. These additions remain **NOT_RUN against the repository checkout** in this session because the GDP account is not linked. GitHub source access is not a test execution result.

**Architecture status:** `ARCHITECTURE_CONTRACT_ONLY` plus small CPU reference operators. No full-size weights, training loop or model checkpoint are supplied. The DINT causal attention sub-layer preserves the Super-Brain PDF's fixed λ_init=0.8; the DINT paper's depth-dependent schedule is exposed as an optional reference. A batch/token dendritic/BAC reference, HCP connectome contract and Server-v1 HCP+Legendre bias adapter are implemented. Real 454-node tractography and the production 256-vector harmonic basis are not present; they require a hash-pinned source artifact and pinned symmetric eigensolver. Coefficient packing for the PDF's (64,260) shape is not defined by the source, so the 256+4 adapter is explicitly a Server convention, not a recovered author mapping. Differentiable training integration, complete 48-layer execution, tensor/expert parallel scheduling and multi-GPU inference remain open. PDF-reported numerical results remain source claims until reproduced from deterministic fixtures and independent verification. The nine top-level logical input groups are normalized in the registry; canonical raw tensor shapes and device-specific sub-stream contracts remain open.

**DINT equation source:** the PDF's table did not give the complete DINT equations. The implementation uses the published Cang et al. DINT Transformer definition (EMNLP 2025, DOI 10.18653/v1/2025.emnlp-main.495) with causal prefix averaging to prevent future-token leakage. The Server-v1 adapter constructs per-head pairwise bias from 256 validated HCP graph harmonics plus P1-P4 spherical Legendre terms; its coefficient packing is a documented engineering convention because the PDF does not define the 260-column mapping.

**HCP atlas-count correction:** standard HCP-MMP1.0 contains 360 cortical areas (180 per hemisphere), not 407 ([Glasser et al., Nature 2016](https://www.nature.com/articles/nature18933); [HCP overview](https://pmc.ncbi.nlm.nih.gov/articles/PMC6172654/)). The PDF's 407+47 profile is therefore represented as 360 standard HCP-MMP1.0 regions + 47 custom cortical-extension nodes + 47 subcortical nodes = 454. The 47 extra cortical nodes are not assigned to the standard Glasser atlas; the loader requires distinct cortical- and subcortical-extension IDs and SHA-256 claims plus per-node `source_group`/index mapping. Neither extension nor the tractography artifact is present or independently hash-verified.

**HCP pipeline status:** artifact staging, raw SHA-256 verification, sidecar-index validation, production SciPy/ARPACK solver integration and supervised 64×260 coefficient calibration are now implemented as separate CLI modules. The pipeline is documented in [`docs/HCP_PIPELINE.md`](docs/HCP_PIPELINE.md). No atlas bytes, extension files, raw tractography or calibration dataset are bundled; `catalog/hcp_artifact_requirements.json` remains `NOT_STAGED`. The production harmonic command fails closed until four independently pinned source bundles are supplied and the connectome provenance pins and region labels match those source catalogs. Solver code is present, but no production 454-node basis has been generated or independently reproduced. New test files are still `NOT_RUN` until local verification on a real checkout.

**Numerical discrepancy recorded:** PDF page 9 states 123.1 GiB for full INT4. Applying exactly 4 bits to 240,235,764,426 slow parameters and separately accounting for the fast weights yields approximately 111.87 GiB, so the calculated figure is retained and the unexplained difference is flagged in `docs/SUPER_BRAIN.md`. This is a theoretical weight-storage estimate, not required VRAM.

---

# Docker runtime simulation hardening — 2026-12-17

The Docker simulation was hardened after a source review found false-positive session behavior: FTPS data operations and SFTP file operations were not consistently gated by authentication, and TLS renegotiation did not invalidate prior FTPS session state. The simulator now requires authenticated sessions, clears FTPS authentication/data-channel state after TLS renegotiation, and returns a controlled protocol denial for unknown SMB shares.

The lifecycle model now includes fail-closed fault classes for secret-permission denial and resource-limit admission, bounded readiness timeouts/restarts, removal from the ready set before restart, operator-stop fencing, and rejection of unknown fault modes. FTPS negative scenarios use independent sessions to avoid state contamination.

**Source inventory only:** 36 deterministic simulation scenarios and 41 methods in `tests/test_docker_runtime_simulation.py`. These counts are not execution evidence. Tests for this change are **NOT_RUN** in the current hosted session: the available GDP target is a demo workspace, and the execution host could not resolve GitHub for a checkout. No test result is inferred from source inspection.

**Acceptance boundary:** Docker/OCI remains **OPEN/BLOCKED**. No container was started and no in-container FTPS/SFTP/SMB protocol probe was performed. SIM_PASS, when executed locally, remains simulation evidence only.

Run on the actual repository checkout:

```bash
python -m unittest -v tests.test_docker_runtime_simulation
python -m unittest -v tests.test_docker_artifacts
python tools/docker_runtime_sim.py --json
python tools/verify.py
```

---

# Kontynuacja 2026-12-16 — NVIDIA GPU Fabric + Universal Brain

The current continuation adds NVIDIA RTX 6000 Ada time-sliced profiles, corrected per-physical-GPU Blackwell MIG capacity limits, NVIDIA SUMS lifecycle gates, a Meta FAIR Universal Brain preflight and local network-isolated embedding executor, and the ATLAS commands `neuro-plan` and `neuro-run`.

**Verification boundary:** this continuation adds 70 GPU Fabric test cases and 78 Universal Brain test cases (148 total). They are committed but **NOT_RUN** in this environment. The earlier 928/928 full-suite result documented below is a historical baseline and does not include these 148 new test cases. No GitHub Actions run is substituted for local simulation. The GDP execution-node connector reports that its account must be linked; this runtime also refuses `unshare --net` with `Operation not permitted`. Local test execution and hardware qualification remain open.

Run the full local verification on the repository host:

```bash
python tools/verify.py
```

The runner discovers the full test suite, compiles Python modules, checks shell syntax, and executes the repository's existing offline simulations. Focused new tests:

```bash
python -m unittest discover -s tests -p 'test_gpu_fabric.py' -v
python -m unittest discover -s tests -p 'test_neuro_model.py' -v
```

Universal Brain `neuro-plan` returns only an advisory preflight. `neuro-run` loads the upstream encoder and processor in an isolated Linux network namespace. Install the optional dependencies with `pip install -r requirements-universal-brain.txt` in Python 3.12+ after choosing the correct PyTorch CPU/CUDA wheel. The runner requires `unshare --net`, a same-node ATLAS plan, private recording/output files and (for CUDA) exact GPU Fabric admission plus the CUDA-visible device index. The executor has synthetic tests only; it has not been run with official model weights here. It does not reserve RAM/VRAM or provide clinical capability.

---

# OMEGA-X v5.4a + STORAGE-05 development

Same-host authority lock and quiesced coordinator checkpoints with verified lease/replay and completed CAS recovery; pinned three-share SMB recovery sets with verified replica failover and atomic offline publication. See [HA recovery](docs/HA_CONTROL_PLANE.md) and [storage recovery](docs/STORAGE_FAILOVER.md). 21 focused cases passed. Cross-host HA, automatic SMB failover and full-repository/physical qualification remain open.

# OMEGA-X v5.3 + STORAGE-04 development

Bounded parallel CAS replication with compatible manifests, model-only SMB3 identity, Samba VFS audit configuration and persisted dedicated-filesystem capacity checks. See [parallel CAS](docs/BULK_CAS.md) and [SMB access and capacity](docs/SMB_ACCESS_CAPACITY.md). 11 new and 40 selected regression cases passed in split local runs. Physical throughput, live SMB and volume qualification remain open.

# OMEGA-X v5.2b + STORAGE-03 development

Persistent administrator retry ceilings across failover generations, bounded lease-expiry watcher, and content-addressed versioned SMB share snapshots with explicit encrypted-replica export and atomic restore. See [retry policy](docs/RETRY_POLICY.md) and [SMB snapshots](docs/SMB_SNAPSHOTS.md). 18 new and 42 selected regression tests passed; physical failover, actual SMB/Rclone/provider tests and full repository regression remain open.

# OMEGA-X v5.2a + STORAGE-02 development

Fenced operator-confirmed PHASESHIFT restart after node failure and signed per-model SMB cache with Merkle resume and verified replica failover. See [failover](docs/FAILOVER.md) and [storage cache](docs/STORAGE_CACHE.md). 17 new tests and 33 selected regression tests passed. Automatic migration, real SMB/mobile qualification and full repository validation remain open.

# OMEGA-X v5.1 development — autonomous node scheduler

Certified network stages can now run via `atlas.dispatch_worker --schedule`, with readiness polling, bounded retry, backoff and remote epoch budget checks. See [scheduler runbook](docs/SCHEDULER.md). 11 new unit tests plus 13 dispatch tests passed, including two new integration tests. The parallel SMB2/SMB3 storage track remains active.

# OMEGA-X / OMEGA STORAGE — dual-track development

SMB2/SMB3 native Samba service added as an opt-in VPS profile. Three isolated shares, separate credentials, encrypted SMB3 storage and read-only models. [SMB runbook](docs/SMB_STORAGE.md). 11 focused local tests passed; actual Samba/Docker and device qualification remain open. Autonomous scheduler v5.1 remains open.

# OMEGA-X v5.0 development — AUTHENTICATED HYBRID EXECUTION

Central fenced dispatcher, authenticated remote typed-stage worker, live lease renewal, and resumable mTLS dependency/output transfers into CAS. See [hybrid runbook](docs/HYBRID_DISPATCH.md). 11 new and 68 selected regression tests passed locally; a physical S24/VPS deployment, automatic scheduler polling and coordinator HA remain open.

# OMEGA-X v4.9 development — MULTIMODAL ORCHESTRATOR

Typed local DAG execution for Qwen text, FLUX.1 PNG, Wan T2V/I2V and LTX-2 AVI, with fenced execution, verified CAS dependencies and explicit retry. See [multimodal runbook](docs/MULTIMODAL.md). 24 new cases and 35 selected regressions passed locally with synthetic engines; physical inference and distributed dispatch remain open.

# OMEGA-X v4.8 development — mTLS CAPABILITY GATEWAY

Private TLS 1.3 admission transport with mutual certificate verification, certificate pinning tied to CAPCTL node identity, Ed25519 policy checks and durable anti-replay state. See [mTLS runbook](docs/MTLS_MESH.md). 26 focused tests passed, including real local TLS and separate CLI processes. Full peer-to-peer mesh and real Android/VPS deployment remain open.

# OMEGA-X v4.7.6 development — mTLS DISTRIBUTED CAS FENCING

Added a TLS 1.3 mutual-authenticated replication authority. Multiple hosts can run queue workers while the single owner-controlled authority serializes per-artifact fencing epochs with immutable CAS puts and Rclone read-back. The authority owns Rclone credentials; workers use an owner-private `--mesh-config`. Before lease acquisition, the worker verifies the authority's authenticated namespace-to-Rclone-root map against the exact receipt roots. Heartbeat can renew during long remote I/O; new authority startup invalidates previous tokens. Graceful SIGTERM stays installed while accepted writes drain. Worker request deadlines are checked against the authority’s advertised worst-case request bound, and TLS key bytes are loaded from a validated private copy. Fencing metadata remains outside the Ed25519 CAS receipt schema. See [replication and fencing runbook](docs/REPLICATION.md). No multi-master consensus, HA authority failover, remote delete or overwrite is implemented. The committed focused runner (`bash tools/verify_replication_v47.sh`) passes 116/116 cases across nine modules on Python 3.12. Full repository verification passes 928/928 tests with zero failures, errors or skips; 11 shell files pass syntax checks, Python compileall passes, and the 200-case synthetic PHASESHIFT benchmark verifies all 200 certificates. Docker config is NOT_RUN (Docker is absent); real Rclone providers/cloud, VPS, Android/Termux and production certification remain separate and unclaimed.

# OMEGA-X v4.7.5 development — BOUNDED BACKGROUND CAS REPLICATION

Durable owner-private SQLite replication queue, deterministic idempotent enqueue, bounded retries/backoff, lease token+epoch and heartbeat renewal, singleton local worker lock, and bounded worker CLI. Export provenance, privacy and exact remote trust are revalidated immediately before every push; optional Ed25519 receipt publication is retry-idempotent. See [background replication implementation review](reports/replication-worker-implementation-review.txt). The 6 worker and 19 queue tests are present but NOT_RUN in this continuation; full regression and real Rclone/cloud/VPS/Android qualification remain open. Local queue fencing is not cross-host distributed fencing; mTLS remains open.

# OMEGA-X v4.7.4 development — REPLICATED CAS + read-only GC planning

Content-addressed block replication, Ed25519 receipts, PHASESHIFT workflow privacy admission before push/repair, conservative missing-object repair, and receipt-pinned read-only remote GC planning. GC produces only bounded `PLAN_ONLY` candidates; no apply/delete/force path exists and no remote objects are removed. Live-data loss or an incomplete inventory blocks candidate output. See [replication runbook](docs/REPLICATION.md). Component harnesses passed 47 focused checks (29 privacy/CLI, 7 repair and 11 GC-plan simulations); committed complete test modules, full repository regression, real Rclone/cloud, VPS and Android qualification were not run in this continuation.

**NewGPT Android client bridge:** `atlas.replica_gateway` exposes only bounded TLS 1.3 read and put-if-absent operations for immutable CAS keys; Rclone remotes and provider credentials remain on the Server host. See [Replica Gateway runbook](docs/REPLICA_GATEWAY.md). The gateway tests use an isolated fake Rclone process and local TLS certificate; they verify the service contract, not a live cloud provider or physical HA deployment. 12 gateway tests pass.
# OMEGA-X v4.6 development — LOCAL RECOVERY

Mandatory local per-node execution exclusion for SupervisedExecutor, a guardian monitoring supervisor death, inherited kernel locks, and an immediate RUNTIME_GUARD lease failure fix. See [RECOVERY runbook](docs/RECOVERY.md). 35 focused tests passed with real crash injection; full repository and hardware regression remain pending.

# OMEGA-X v4.5 development — LIVE RUNTIME GATE

Optional signed live telemetry admission and continuous local supervision for phaseexec/phasechat. See [runtime gate runbook](docs/RUNTIME_GATE.md). 26 focused local tests passed (including v4.4 tests); no full regression or hardware inference claimed.

# OMEGA-X v4.4 development — CAPCTL

New optional admission gate for PHASESHIFT: Ed25519 signed node declarations, pinned per-node keys, operator capacity limits and durable SQLite replay rejection. See [CAPCTL runbook](docs/CAPCTL.md). Ten focused host tests passed; full repository regression and mobile hardware validation remain pending. Existing v4.3 reports are historical, not results for v4.4.

# OMEGA-X v4.3.0 — PHASESHIFT / ATLAS / FENCED EXECUTION


## v4.3: PHASECHAT — wykonanie zapytań lokalnego llama-server w obrębie planu

- `atlas/llama_job.py`: ograniczony do `http://127.0.0.1:PORT` klient health/model/chat, bez proxy, przekierowań i automatycznych powtórzeń POST.
- `tools/llama_job.py` i `tools/phasechat.py`: jedno uruchomienie modelu lokalnego (jeżeli server **już działa**) pod rzeczywistą dzierżawą `SupervisedExecutor`; wynik tekstowy jest sprawdzany, zatwierdzany w CAS SHA-256 i powiązany ze stanem SQLite.
- Jawna mapa `runtime_model_ids` w zadaniu, z certyfikatem planu; model ID serwera nie potwierdza kryptograficznie wag.
- Testy integracyjne uruchamiają rzeczywisty HTTP loopback + subprocess + CAS, ale **serwer odpowiada fikcyjnym tekstem**; nie jest to test prawdziwego modelu ani sprzętu.
- Szczegóły `docs/LLAMA_PHASECHAT.md`.

## v4.2: runtime RAM admission + supervised, fenced execution

- `atlas/phaselease.py`: transakcyjne, międzyworkflowowe przydziały deklarowanego RAM dla węzła w **jednym** pliku SQLite; wersjonowanie schematu z fail-closed dla starych, aktywnych wpisów bez rezerwacji; `fail()` zwalnia pamięć logiczną bez czekania na wygaśnięcie.
- `atlas/execution.py`: rzeczywisty proces lokalny z `shell=False`, kontrolą deadline, heartbeat w osobnym połączeniu SQLite, odcięciem niepowodzeń, ograniczeniem rozmiaru logu i publikacją SHA-256 do trwałego CAS **tylko po kodzie wyjścia 0 i weryfikacji wyniku**.
- `tools/phaseexec.py`: CLI operatora, łączący plan, rezerwację, proces i wynik. Szczegóły w `docs/EXECUTION.md`. Proponowane komendy są jawne i zaufane; **nie wykonuj poleceń generowanych przez modele**.
- Testy regresyjne obejmują równoczesne claim, blokadę przekroczenia RAM, dwa osobne plany, timeout, realny subprocess, CAS, wznowienie i heartbeat.

**Ważne:** jest to warstwa wykonania lokalnego na Linux/Termux, **nie** potwierdzona inferencja na Snapdragonie/GPU, rozproszony system lease ani bezpieczny sandbox. Przydział RAM dotyczy deklarowanych zasobów i nie wymusza limitu fizycznie (cgroups). Zmiennych możliwości urządzenia nie należy mylić z twardymi gwarancjami.

Zgodnie z bieżącym trybem projektu źródła trafiają też do repozytorium `mojealterego/Server` na gałęzi `main`; nie są przenoszone modele ani sekrety.

---

**Nowa warstwa v4:** kontrfaktyczne planowanie N−1, weryfikowalne certyfikaty ograniczeń, propagacja prywatności w DAG, transakcyjne lease SQLite z fencing i sprawdzaniem SHA-256 rzeczywistego pliku wynikowego. Wszystkie komponenty działają lokalnie na Python stdlib, bez API płatnych usług.

- `atlas/phaseshift.py`: ograniczony solver harmonogramu i planów N−1.
- `atlas/phaseverify.py`: niezależna weryfikacja RAM/dysk/DAG/prywatność/scenariusze.
- `atlas/phaselease.py`: lokalne, trwałe tokeny fencing (nie rozproszony lock).
- `tools/phasectl.py`: compile / verify / claim / renew / complete / status.
- `tools/phasebench.py`: powtarzalny benchmark **syntetyczny**, nie sprzętowy.
- `docs/PHASESHIFT_RESEARCH.md` oraz `docs/PHASESHIFT_RUNBOOK.md`: teoria, falsyfikacja i komendy.

```bash
python3 tools/phasectl.py --help
python3 tools/phasebench.py --cases 200
bash tools/verify.sh
```

**Status:** działająca, testowana lokalnie warstwa planowania i lokalnego admission; bez dowodu inferencji S24/VPS, bez automatycznej migracji GPU, bez sprzętowego testu modeli z Drive. Nie ma potwierdzenia pierwszeństwa światowego ani przełomu rynkowego. Starsze funkcje v3 pozostają w paczce.

---

# OMEGA-X v3.0.0 — ATLAS: Adaptive Tensor Logistics & Autonomous Scheduling

**Rozszerzenie v2.0.0 o rzeczywistą warstwę zarządzania modelami, zasobami i dowodami.** Archiwum package-only, bez modyfikacji GitHub i bez kopiowania wag z Google Drive.

## Nowe komponenty v3.0.0

- `atlas/merkle.py` + `atlas/remote.py` — strumieniowe hashowanie, blokowy staging, wznowienie pobierania brakujących fragmentów z Rclone oraz atomowa publikacja bez nadpisania.
- `atlas/planner.py` — deterministyczny placement z ochroną prywatności, RAM, temperaturą, lokalnością modeli i zależnościami DAG.
- `atlas/audit.py` — łańcuch rekordów HMAC-SHA256, integralność wyniku, haszowanie prywatnego promptu i kontrola zewnętrznego zakotwiczenia głowy logu.
- `atlas/runner.py` — rzeczywisty klient lokalnego llama-server: wyłącznie loopback, bez przekierowań i proxy, z audytem wyniku.
- `tools/atlasctl.py` — działające CLI; `catalog/` — 44 metadane Google Drive i 13 modeli priorytetowych.
- `docs/ATLAS_RUNBOOK.md` — konkretne komendy; `docs/ATLAS_RESEARCH.md` — hipoteza, kryteria falsyfikacji i ograniczenia.

**Uruchomienie i weryfikacja:**

```bash
python3 tools/atlasctl.py --help
python3 tools/atlasctl.py plan --tasks examples/pipeline.json --nodes examples/nodes.json
bash tools/verify.sh
python3 tools/package.py
```

**Ważne:** `READY` w plannerze nie oznacza wykonanej inferencji. Nie twierdzimy, że technologia jest pierwsza na świecie, że istnieje zdalne mmap ani że Snapdragon NPU został uruchomiony. Połączone funkcje to zweryfikowana lokalnie implementacja badawcza, nie gotowy produkt rynkowy.

## Dotychczasowy stos v2.0.0 (zachowany)

### Secure Mobile Storage & AI Fabric

**Wersja źródłowa, package-only.** Dwa serwery (Samsung Galaxy S24 Ultra / Linux VPS), dwa poziomy pamięci masowej (telefon i niezależne szyfrowane magazyny), lokalna inferencja GGUF i opcjonalny worker Wan/LTX. Wszystkie polecenia dotyczą **własnej** infrastruktury. Bez zmian w repozytoriach GitHub. W paczce nie ma modeli, kont chmurowych, sekretów, binariów GPU ani APK.

## Nowości v2.0.0 wobec v1.0.0

1. **Prawdziwa integralność backupów**: streaming SHA-256 każdego pliku, dwie niezależne kopie na rclone crypt (jeżeli skonfigurowane), HMAC-SHA256 manifestu z lokalnym kluczem, znacznik zatwierdzenia publikowany jako ostatni, odtwarzanie do nowego katalogu przez atomowe `renameat2(RENAME_NOREPLACE)` na Linuksie.
2. **Bezpieczny parser Safetensors**: walidacja dtype, kształtów, rozmiarów, nakładania się i dziur w zakresach tensorów; GGUF v2/v3 czytany bez ładowania wag; projektor `mmproj` nadal wymaga weryfikacji pochodzenia.
3. **Naprawiony worker wideo**: `sd-cli --mode vid_gen`, wynik `.avi` zamiast nieobsługiwanego z założenia `.mp4`, staging i publikacja dopiero po weryfikacji; stan `COMPLETED` w profilu `media` wymaga pozytywnego `ffprobe`. Idempotencja poprzez trwały plik rezerwujący ID oraz limit 64 oczekujących zadań.
4. **Bezpieczny transport zleceń**: `termux/offload.py` przesyła JSON do kolejek VPS przez Rclone SFTP z wymaganym przypiętym kluczem hosta. Nie przenosi automatycznie wag modeli.
5. **Audyt runtime**: `tools/doctor.py` raportuje brakujące binaria, katalog modeli, miejsce, CPU affinity, RAM i porty bez twierdzenia, że testuje połączenia E2E.
6. **Pakowanie allowlist**: tylko zatwierdzone ścieżki źródeł i raportów, bez kluczy i magazynów danych. `SHA256SUMS` i weryfikacja ZIP.

## I. Termux na Samsungu Galaxy S24 Ultra (bez roota)

1. Pobierz ZIP i skopiuj do systemowego Android `Download`.
2. W Termuksie:

```bash
pkg update && pkg upgrade -y
pkg install -y python unzip
termux-setup-storage
cp "$HOME/storage/downloads/OMEGA_STORAGE_AI_v2.0.0.zip" "$HOME/"
cd "$HOME"
unzip -o OMEGA_STORAGE_AI_v2.0.0.zip
cd OMEGA_STORAGE_AI_v2.0.0
bash termux/install-termux.sh
```

3. Uruchom **diagnostykę bez zmian systemowych** i inwentaryzację modeli:

```bash
export OMEGA_MODEL_DIR="$HOME/storage/shared/1.GGUF-UNCENSORED"
python3 tools/doctor.py --model-dir "$OMEGA_MODEL_DIR" --json-out "$HOME/.omega-x/doctor.json"
python3 termux/model_inventory.py --dir "$OMEGA_MODEL_DIR" --json-out "$HOME/.omega-x/models.json"
# UWAGA: następne polecenie odczyta wszystkie wagi, może trwać długo
python3 termux/model_inventory.py --dir "$OMEGA_MODEL_DIR" --sha256 --write-manifest "$HOME/omega-models.sha256"
```

4. Uruchom bezpieczne serwery plików na loopback:

```bash
python3 termux/omega_node.py run
```

W nowej sesji: `python3 termux/omega_node.py status`. Port SFTP `127.0.0.1:2022`, WebDAV `127.0.0.1:8081`. **Nawiązanie TCP nie jest testem uwierzytelnienia.** Opcjonalnie wystaw SFTP tylko na dokładny prywatny IPv4: `python3 termux/omega_node.py run --sftp-bind 192.168.1.50 --allow-lan` (zastąp własnym adresem, chroń firewallem/VPN). Bind `0.0.0.0` jest odrzucany.

5. Opcjonalny model językowy (nie LTX/Wan):

```bash
bash termux/build_llama.sh
# Po weryfikacji nagłówka i wersji konkretnego modelu:
MODEL='/pełna/ścieżka/do/Huihui-Qwen*.gguf'  # ZASTĄP dosłowną, poprawną ścieżką (bez gwiazdki)
python3 termux/omega_node.py run --model "$MODEL" --threads 4 --context 2048
```

Uruchamiaj **jednego** supervisora naraz. `--mmproj` tylko po potwierdzeniu zgodności pochodzenia. Mapowanie pamięci (`mmap`) przez Android Scoped Storage może różnić się od natywnego UFS; nie zakładaj gwarantowanego „zero-copy”.

Pełny przewodnik: `docs/ANDROID_RUNBOOK.md`.

## II. VPS (Linux / Docker Compose)

```bash
cd OMEGA_STORAGE_AI_v2.0.0
mkdir -p vps/secrets vps/data
cp ~/.ssh/id_ed25519.pub vps/secrets/authorized_keys
sudo chown -R 10001:10001 vps/data
bash vps/init.sh --self-signed-lab   # WYŁĄCZNIE lab lokalny
cd vps
docker compose config
docker compose up -d --build
docker compose ps
```

Domyślnie FTPS `127.0.0.1:2121`, SFTP `127.0.0.1:2222`, PASV `50000–50015`. Nie istnieje gotowy „darmowy VPS GPU” do LTX/Wan: potrzebna jest faktyczna zgodna maszyna, wagi i `sd-cli`. Worker profilu `media` pozostaje wyłączony do jawnego włączenia i konfiguracji. `docs/VPS_RUNBOOK.md`.

## III. Dwa zaszyfrowane magazyny, kopia, odtwarzanie

Skonfiguruj w `rclone config` **minimum dwa faktycznie niezależne** remotes `crypt` (np. `crypt1:` i `crypt2:`), gdzie każdy `crypt` ma osobny dostawcę lub niezależny obszar awarii. Następnie:

```bash
# Opcjonalny łączny widok (to nie jest proof backupu)
bash cloud/make_union.sh omega-mirror crypt1:models crypt2:models

# Migawki bez nadpisywania, weryfikacja pobranych bajtów i HMAC
bash cloud/backup.sh "$HOME/storage/shared/1.GGUF-UNCENSORED" crypt1:snapshots crypt2:snapshots

# Odtwarzanie wymaga klucza $HOME/.omega-x/manifest-hmac.key,
# nowej, NIEISTNIEJĄCEJ ścieżki i identyfikatora wypisanego przez backup.
bash cloud/restore.sh crypt1:snapshots/IDENTYFIKATOR_MIGAWKI "$HOME/omega-restore"
```

**Krytyczne**: `manifest-hmac.key` przechowuj w bezpiecznej kopii **poza magazynami**, które podpisuje, i nigdy nie umieszczaj go w repozytorium/ZIP. Bez niego odtworzenie z uwierzytelnieniem zostanie odrzucone. Nie traktuj dwóch nazw Rclone jako dowodu niezależności dostawców. `docs/CLOUD_RUNBOOK.md`.

## IV. Kolejka generacji wideo na VPS

Lokalny JSON zadania (patrz `docs/VPS_RUNBOOK.md`) wyślij z Termuksa do **przypiętego SSH**:

```bash
python3 termux/offload.py job.json --remote vps-sftp:queue/pending
```

`vps-sftp` to **Twoja** ręcznie skonfigurowana nazwa w `rclone config` z `host_keys` lub `known_hosts_file`. Serwer VPS musi już posiadać właściwe binaria i **zgodne z silnikiem** wagi w `vps/models`. Worker odrzuca zlecenia niezgodne ze schematem, utrwala historię identyfikatorów i zapisuje statusy w `data/queue/outputs/*.status.json`. Nie twierdzimy, że modele z fotografii są już kompletnym pakietem zgodnym z Wan/LTX.

## V. Dowody i status

```bash
bash tools/verify.sh
python3 tools/package.py
# po tym: archiwum obok katalogu projektu
```

`reports/verification.json` dokumentuje testy wykonane na hoście (w tym testy symulowanego Rclone i `sd-cli`) i osobne `NOT_RUN` dla S24 Ultra, Docker, GPU/NPU, rzeczywistego Wan/LTX i transferu do chmur. `reports/green-mobile.txt` pozostaje świadomie **NOT_RUN_ON_S24_ULTRA**. Brak fikcyjnego TTFT, GB/s, 8K lub gwarancji 24/7. Testy sprzętowe `termux/device_smoke.sh` wykonaj osobiście na telefonie, dopiero po uruchomieniu serwera i zaakceptowaniu odcisku SSH.

**Dokumenty:** `docs/ARCHITECTURE.md`, `docs/THREAT_MODEL.md`, `docs/PERFORMANCE.md`, `docs/SECURITY.md`, `docs/CHANGELOG.md`, `docs/ROADMAP.md`, `docs/VERIFICATION.md`.


## v4.1: checkpointy CAS

Nowy magazyn `atlas/artifacts.py` zapisuje wyniki pod SHA-256 i sprawdza
ich integralność przed uruchomieniem zależnych etapów.
`tools/casctl.py` zapewnia `put`, `verify`, `restore` bez nadpisania danych.
Szczegóły: `docs/RELIABLE_CHECKPOINTS.md`; nie jest to rozproszony CAS.
