## 2026-12-18 — Server Ultra foundation U0

- Added atlas.server_ultra: strict resource/workload contracts, deterministic privacy- and cost-aware CPU/GPU/NPU/LLM placement proposals, SMBv full-copy volume planning over encrypted SMB3.1.1 failure domains, aligned Super-Brain weight-shard sizing, and architecture manifest.
- Added a seed repository mesh catalog for known GitHub/GitLab projects. Canonical URLs and access are unverified until probed; no sync is performed.
- Added provider/runtime adapter inventory as ADAPTER_CONTRACT_ONLY; no false claim of universal live connectivity.
- Added server-ultra-spec and server-ultra-plan CLI commands and focused tests.
- SMBv means Server Multi-Backend Volume in this repository. It is a logical planning layer over existing SMB3.1.1/CAS/replication, not a new wire protocol, RAID or erasure-code implementation.
- Super-Brain weight planning does not create weights or train a model. Full training/runtime, live telemetry, SMB I/O and APEX-TWIN physics validation remain roadmap gates.
- Verification: test source committed; execution status must be recorded from clean-checkout test run.

## 2026-12-18 — DINT calibration protocol v2 and explicit routing policy

- Added v2 calibration schema with a frozen 64×260 feature-contract digest, explicit target/preprocessing/evaluator/split provenance declarations, hashed sample/group identifiers and train/validation/held-out source-group separation.
- Added validation-only regularization selection, one refit on train+validation, one held-out evaluation and predeclared RMSE/MAE gates. Results remain non-production-accepted pending independent review.
- Retained legacy v1 compatibility; v2 rejects a legacy regularization override. CLI calibration and bias inputs now require private no-follow file access, owner-only permissions and duplicate-key-safe JSON.
- Added explicit DINT spatial-bias routes; default is disabled. Signal-only and differential-only are experimental; both-branch is an experimental comparator only. No branch selection evidence or target dataset is supplied.
- Added `catalog/dint_calibration_v2.schema.json`, `docs/DINT_CALIBRATION.md`, and v2/routing/CLI test suites.
- Verification status: **NOT_RUN** in this session; test source is not execution evidence. Production coefficients and branch selection remain open.

## 2026-12-18 — Super-Brain modality input contracts v1

- Added `atlas.modality_contracts` with nine logical modality groups and eleven versioned leaf stream descriptors, strict axes/rank/shape/dtype bounds, clock and provenance envelopes, and modality-specific checks for EEG, MEG, iEEG, fMRI, fNIRS/SCR, Neuropixels, two-photon calcium, sMRI, DTI and peripheral biosignals.
- Sampling/window values for the first five streams are shared from the existing Universal Brain contract; all other stream rates/dimensions remain operator-declared or non-temporal rather than guessed. Virtual short-channel regression is cryptographically and temporally bound to its fNIRS parent descriptor.
- Added `modality-contract` / `modality-validate` CLI and test source for direct and CLI validation.
- Added `docs/MODALITY_CONTRACTS.md`. Metadata-only validation does not read raw recordings or independently attest source hashes, consent or scientific quality.
- Verification status for this change: **NOT_RUN** in this session; clean-checkout test execution remains required.

## 2026-12-18 — HCP source staging, spectral solver and DINT calibration contracts

- Added an offline-first SHA-256 artifact verifier and manifest for the separate 360-region standard HCP-MMP1.0 core, optional 47-region custom cortical extension, 47-region subcortical extension and raw 454-node tractography source. No network downloads, fabricated hashes or synthetic atlas labels are introduced.
- Production connectomes now require the HCP core source digest. Artifact-set verification binds the core, extensions and tractography bytes to a separately pinned region index and the exact digest claims in the connectome.
- Added optional SciPy/ARPACK sparse symmetric eigensolver integration with selected runtime-module fingerprinting, deterministic initialization, fail-closed convergence and eigenpair/orthogonality residual validation. The fingerprint does not cover every dynamically linked BLAS/LAPACK dependency.
- Added deterministic supervised ridge calibration for the 64×260 Server-v1 spatial coefficient adapter, including source/evaluation pins, disjoint held-out IDs and train/held-out metrics. It does not train Transformer weights or imply production acceptance.
- Added HCP artifact-set, harmonic-generation and DINT calibration CLI commands plus dedicated tests. New and updated test sources remain **NOT_RUN** until a real local checkout is available.

## 2026-12-11 — Docker daemon defects found by native protocol E2E

- Native ProFTPD verification discovered an unsupported IdentLookups directive, a Docker log-symlink configuration issue and a TransferLog descriptor issue. Removed IdentLookups; configured AllowLogSymlinks for fixed /dev/stderr and moved both system/transfer logs to stderr. Kept TLS session reuse required; no insecure NoSessionReuseRequired override was introduced.
- Native OpenSSH verification discovered sshd could not read root-owned authorized_keys mode 0600. The entrypoint now installs the public key file root:root 0644; the private host key stays root:root 0600.
- Real host-level daemon E2E: FTPS TLS1.2/1.3 protected passive transfers plus cleartext/wrong-password rejection PASS; SFTP public-key transfer/chroot negative probes PASS; Samba SMB2 signing and SMB3 encryption read/write, models read-only, wrong-account/cross-share ACL and SMB1 rejection PASS. These tests run host processes, not Docker containers.
- Focused Docker/SMB suites 60/60 PASS; clean-checkout full regression 977/977 PASS; current Compose config 3/3 PASS; 11 shell checks, compileall and PHASESHIFT 200/200 PASS.
- Four current service images were rebuilt with Kaniko 1.23.2; archive hashes recorded in the Docker qualification report. No image was pushed to a registry.
- **Docker stage remains OPEN**: no OCI container creation or Compose up is certified in the current runner. Host daemon E2E is separate from in-container E2E; production VPS deployment remains NOT_RUN.

## v4.7.7 — verified software closeout and local Rclone fault injection

- Added `requirements.txt` for the AES-GCM `cryptography` dependency and fixed a pipefail/SIGPIPE edge in the snapshot remote-list check.
- Made the durable replication queue safe for concurrent callers sharing one SQLite connection; tightened privacy-any queue admission and corrected nanosecond-based lease/retry test clocks.
- Corrected mTLS test fixtures to use the configured remote-adapter map and aligned the worker heartbeat test's initial lease with the renewed lease.
- Added five local Rclone subprocess fault tests for immutable upload/read-back, offline failure, partial write, bounded reads and timeout termination.
- Focused verification: 116/116 PASS. Full repository verification: 928/928 PASS, zero failures/errors/skips; shell syntax, compileall and 200 synthetic certificates PASS.
- Docker config and real provider/cloud/VPS/Android deployment remain NOT_RUN. This is a software verification closeout, not production certification.

## v4.7.6 — mTLS fenced cross-host CAS workers

- Added `atlas.replication_mesh`: TLS 1.3 mutual authentication, CA/SAN and server leaf-pin validation, enrolled client certificate pins, bounded framed requests, and a private SQLite WAL/FULL fencing authority with durable monotonic per-artifact epochs. Every authority startup invalidates prior active tokens after taking its singleton lock.
- Added an authority-side serialized write boundary: acquire/release and immutable CAS writes serialize per artifact; token+epoch heartbeat renewal is atomic and may continue during long Rclone I/O. Blocks and canonical manifests are verified against content-addressed keys. Reads/writes are bounded; there is no delete/overwrite/command endpoint.
- Added `fenced_push`, worker `--mesh-config` integration, authenticated namespace-to-root verification, receipt-shape separation, an advertised whole-request deadline, graceful SIGTERM handler drain, and secure staging of validated TLS private-key bytes. The authority is single-active, not multi-master consensus, HA failover or quorum.
- Added `tools/verify_replication_v47.sh`, which runs eight focused modules (export policy 17, receipt CLI 13, base replication 21, GC plan 11, GC CLI 4, queue 19, worker 7, mesh 19) and then compileall — 111 test functions. The runner and all tests are committed but NOT_RUN in this continuation because the checkout runner could not resolve github.com and the GDP Desktop gateway was missing its session token. Full repository regression and real Rclone/cloud/VPS/Android remain NOT_RUN. No SIM_PASS or production certification is claimed.
- Rclone credentials must remain on the authority host. Direct legacy push or any other writer holding those credentials bypasses this fence; keep worker hosts credential-free and route their writes through the authority.

## v4.7.5 — bounded background CAS replication worker

- Added a durable owner-private SQLite queue with canonical payload validation, deterministic idempotency keys, bounded capacity/retry budget, exponential retry delay, lease token+epoch fencing, heartbeat renewal, and a singleton local worker lock.
- Added privacy-admitted enqueue and a bounded worker CLI. The worker re-reads workflow inputs and revalidates artifact provenance, privacy class, plan identity and exact remote trust policy immediately before push; it verifies the local CAS source before transfer.
- Added retry-idempotent Ed25519 receipt publication: an existing receipt is reused only when its signature, artifact, manifest, size and replica roots match the completed push.
- Implementation commits are recorded in reports/replication-worker-implementation-review.txt. The 6 worker tests and 19 queue tests exist but were NOT_RUN in this continuation. Full repository regression, real Rclone/cloud, VPS and Android remain NOT_RUN.
- Queue epoch fencing protects local SQLite transitions; it is not cross-host distributed fencing. mTLS control plane and cross-host fencing remain open. No remote delete/apply path was added.

## v4.7.4 — read-only receipt-pinned remote GC planning

- Added bounded recursive `rclone lsf` inventory with a CAS-key allowlist, finite byte/entry limits, timeout and fail-closed handling for unknown paths.
- Added mark/sweep planning from a complete, Ed25519-verified retention receipt set. Pinned manifests and all live blocks are checked on each receipt-declared remote before candidates are emitted.
- Output is always `PLAN_ONLY`; `delete_performed=false`, `apply_supported=false`. There is no delete/apply/force command. Missing/corrupt live data or incomplete inventory blocks candidate output for that remote.
- Eleven isolated local harness checks passed, including orphan classification without mutating remote bytes and the live-data failure cases. Committed GC tests/CLI contract tests and real Rclone/cloud were not run. Actual destructive GC remains unimplemented by design under the no-deletion constraint.

## v4.7.3 — conservative CAS missing-object repair

- Added `replicactl repair`: verifies a pinned canonical manifest and fills only absent blocks/manifests from another healthy replica after exact size/SHA-256 checks and read-back.
- Repair runs through the same PHASESHIFT workflow privacy gate as push. With a signed receipt, the requested remote roots must exactly match the receipt's replica set.
- Existing corrupt blocks/manifests are never deleted or overwritten; a replica with corruption is returned as `BLOCKED`. No provider-specific atomic replacement or delete semantics are assumed.
- Seven deterministic in-process filesystem-adapter simulation cases passed. Actual Rclone/provider interoperability and the committed replication test module were not run in this continuation. Remote GC remains open.

## v4.7.2 — PHASESHIFT workflow privacy admission for CAS export

- `LeaseStore.export_privacy()` resolves a CAS output SHA-256 to completed workflow lease rows from a verified PHASESHIFT plan; shared artifact bytes inherit the strictest privacy class across all matching task records.
- `replicactl push` now requires tasks, nodes, catalog, admitted plan and an existing lease database before the first remote operation. Unknown provenance, cross-workflow matches and retired plans fail closed.
- `local_only` is never remotely exported. `trusted_only` requires an owner-private remote policy mapping every exact selected Rclone root to `trusted`; `any` still requires explicit `--allow-export`.
- Workflow JSON duplicate fields, symlinks and oversized files are rejected; remote policy input enforces private parent/file permissions, no-follow, hardlink rejection, duplicate-field rejection, exact root matching and bounded size.
- Focused component harness: 29 checks passed (14 remote-policy cases, 7 SQLite provenance-method cases, 8 CLI flow/input cases). The repository's committed full test modules and full suite were not run because a fresh clone could not resolve github.com. No provider/Android/VPS certification.

## v4.7.1 — Ed25519 receipts dla replikacji CAS

- Dodano generowanie klucza Ed25519 bez nadpisywania, podpisywanie wyniku zakończonego `push` oraz weryfikację receipt przez niezależny pin klucza publicznego.
- Receipt wiąże artefakt SHA-256, hash kanonicznego manifestu, rozmiar, czas wystawienia i repliki z potwierdzonym read-back; restore sprawdza pin rozmiaru przed pobieraniem/publikacją.
- Klucze i receipts są ograniczone do prywatnych katalogów/plików; odrzucane są symlinki, hardlinki, duplikaty JSON, złe uprawnienia i podmiany podpisu.
- Granica: podpis potwierdza obserwację procesu push, nie przyszłą dostępność, niezależność providerów ani trwałość infrastruktury.

## v4.3.0 — PHASECHAT: lokalna inferencja pod fencing i CAS

- Dedykowane CLI `tools/phasechat.py` integruje sprawdzony plan i runtime-model binding z wywołaniem lokalnego llama-server, transakcyjną rezerwacją RAM, heartbeat i zatwierdzeniem odpowiedzi w CAS.
- `GET /health` obsługuje czasowe 503; POST nie jest ponawiany automatycznie. Model identity to jedynie `data[].id` zgłoszone przez serwer.
- Testy e2e lokalnego HTTP, subprocess, SQLite i CAS z atrapą serwera; realne wagi i hardware: NOT_RUN.

## v4.2.0 — deklaratywne rezerwacje RAM + nadzorowany wykonawca

- SQLite runtime admission sprawdza sumę aktywnych dzierżaw dla pojedynczego `node_id` w **wspólnym** DB. Wynik kompilacji slotów nie jest już traktowany jako autoryzacja do uruchomienia równoczesnego.
- Nowe pola `reserved_ram_mb`, `last_error`, tabela `node_registry`; automatyczna migracja bazy v4.1. Aktywne legacy lease bez kolumn rezerwacji blokują admission do wygaśnięcia. Zmiana statycznego kontraktu pojemności wymaga nowego pliku SQLite po wygaśnięciu aktywnych lease.
- `LeaseStore.fail()` sprawdza epoch/token i zapisuje trwały kod błędu, udostępniając zasób na retry.
- `SupervisedExecutor` uruchamia **rzeczywisty lokalny** proces bez powłoki, odnawia dzierżawę, ogranicza stdout do prywatnego logu, wymusza timeout i publikuje tylko zweryfikowany plik do CAS.
- CLI `tools/phaseexec.py` i test pełnego przebiegu. Brak automatycznej migracji węzłów, rzeczywistego cgroup, akceleracji GPU ani uruchamiania niezaufanych poleceń.
- Uporządkowany `tools/verify.py`: benchmark syntetyczny jest uruchamiany raz, a nie dwukrotnie.

## v4.1.0 — lokalne trwałe checkpointy
- Dodano SHA-256 CAS z atomową publikacją, fsync i odtwarzaniem bez nadpisywania.
- SQLite LeaseStore może wymuszać integralność zależnych wyników przed przydziałem.
- CLI i testy adversarial + współbieżność.
- Bez obietnicy HA, mobilnego E2E ani produkcyjnego GPU.

## v4.0.0 — PHASESHIFT (2026-11-15)

- Nowy solver counterfactual N−1 z bezpiecznym budżetem przeszukiwania, fail-closed i rezerwacjami.
- Weryfikator niezależny od algorytmu wyszukiwania i odporność na sfałszowane przypisania nawet po przeliczeniu SHA-256.
- Lokalny SQLite fencing lease, zależności, atomowy claim, renew, complete z SHA-256 pliku.
- CLI `phasectl.py`, benchmark syntetyczny, property-based style seeded 200 cases, testy współbieżności.
- Bez zmian w Google Drive i repozytoriach GitHub.

# Changelog

## v3.0.0 — ATLAS (eksperymentalna integracja technologiczna)

- Spis metadanych 44 plików z folderu Google Drive, 13 wybranych modeli w katalogu roboczym (wszystkie `lineage_verified=false`).
- Merkle model staging: strumieniowy manifest SHA-256, wznowienie po przerwaniu, naprawa uszkodzonych bloków, publikacja bez nadpisania.
- Rclone remote range staging: `rclone cat --offset --count`, tylko brakujące bloki; manifest z chmury bez lokalnego zapisu wag.
- Deterministyczny placement z DAG, prywatnością `local_only`, pamięcią, temperaturą, lokalnością modeli i jawnym `BLOCKED`.
- Lokalny łańcuch HMAC z kontrolą integralności wyników, haszowaniem promptów i opcjonalnym oczekiwanym hashem głowy.
- Klient lokalnego llama-server z walidacją model ID, blokadą SSRF/proxy/redirect, zapisem bez nadpisania i audytem.
- Badawcza specyfikacja hipotez, testy negatywne i dokumentacja CLI. Brak deklaracji pierwszeństwa światowego.

## v2.0.0 — poprawki bezpieczeństwa i odtwarzalności

- Safetensors: walidacja zakresów i dtype, w tym negatywnych wymiarów, overlap/hole, niezgodnych długości.
- `omega_node`: jawny `--allow-lan`, odmowa wildcard bind do sieci.
- Backup: snapshoty niezależnych kryptowanych miejsc, SHA-256, weryfikacja przez odczyt, lokalny HMAC-SHA256, commit-last.
- Restore: fail-closed przy braku HMAC, uszkodzonych wagach, podejrzanych ścieżkach, istniejącym katalogu docelowym; atomowy no-replace `renameat2` na Linuksie.
- Worker: wymóg `--mode vid_gen`, format AVI, staging wyjścia, `ffprobe` w profilu produkcyjnym, trwałe idempotency keys, limit kolejki, walidacja pól i wyłączenie silent completion.
- Offload: bezpieczna publikacja JSON w kolejce VPS przez Rclone SFTP z przypiętym host key; bez HTTP API publicznego.
- `doctor.py`: odczyt zasobów i braków z lokalnego systemu, bez roota ani fałszywych testów urządzenia.
- Bezpieczniejsze pakowanie: jawna allowlist plików, spis SHA-256, odrzucanie testów czerwonych/pominiętych.
- Nowe testy regresyjne, HMAC/corruption/path traversal/duplicate IDs/restore round-trip (symulacja granicy Rclone).

## v1.0.0 — baza

- Termux SFTP/WebDAV/LLM supervisor, parsy GGUF/Safetensors, kontroler RAM/temp, VPS FTPS/SFTP, podstawowa kolejka mediów, backup Rclone.

## Znane ograniczenia

- Brak niezależnej walidacji na rzeczywistym Galaxy S24 Ultra.
- Brak sprzętowej kompilacji/inferencji Snapdragon NPU i GPU.
- Brak kont chmurowych, hosta VPS, niezależnych nośników, wag dużych modeli i binariów `sd-cli`.
- `renameat2` dla bezpiecznej publikacji może być niedostępne w niektórych środowiskach, wtedy restore przerywa zamiast ryzykować overwrite.
- Współbieżna zmiana źródła po weryfikacji to ryzyko TOCTOU; dla spójnych backupów mutable danych wymagane migawki FS / zamrożenie zapisów.
