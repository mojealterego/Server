# HCP pipeline verification

The HCP artifact, spectral and DINT additions introduce source-level tests:

```bash
python -m unittest -v tests.test_hcp_artifacts
python -m unittest -v tests.test_hcp_spectral
python -m unittest -v tests.test_dint_calibration
python -m unittest -v tests.test_hcp_pipeline_cli
python -m unittest -v tests.test_hcp_connectome tests.test_hcp_connectome_cli
python tools/verify.py
```

Current execution status for these new suites: **NOT_RUN**. The GDP Desktop account is unavailable in this session (`account_link_required`); GitHub source writes do not execute Python tests. Do not copy source test counts into a PASS report.

The optional spectral runtime is installed separately using `requirements-hcp-spectral.txt`. Its runtime fingerprint covers selected Python/NumPy/SciPy modules, not every dynamic BLAS/LAPACK dependency. Keep the environment lock and wheel hashes.

The DINT command reports `COEFFICIENTS_FITTED_NOT_PRODUCTION_VALIDATED`; a real dataset, provenance-reviewed targets and a predeclared held-out acceptance threshold are still required.

---

## Testy nowego adaptera PHASECHAT

`PYTHONPATH=. python3 -m unittest -v tests.test_phasechat` sprawdza lokalną granicę HTTP, proces potomny oraz CAS. Odpowiedź HTTP pochodzi z `ThreadingHTTPServer` uruchomionego w teście, a nie z wag GGUF. Status `COMPLETED` dowodzi tylko poprawnego wykonania procesu i zatwierdzenia tekstu, nie jakości modelu czy wydajności urządzenia. Kontrakt: `docs/LLAMA_PHASECHAT.md`.

## PHASESHIFT v4 — nowe dowody

Testy `test_phaseshift.py`, `test_phase_properties.py`, `test_phaselease.py`, `test_phase_cli.py`, `test_phasebench.py` sprawdzają harmonogramy, kontrfaktyczne N−1, 200 losowych deterministycznych instancji, zasady prywatności, modyfikacje certyfikatów, lokalne SQLite fencing i prawdziwe hashowanie plików. Benchmark syntetyczny nie potwierdza przewagi wydajnościowej na urządzeniach. `reports/phaseshift_benchmark.json` powstaje podczas `verify.sh` i raportuje liczby z rzeczywistego uruchomienia symulacji.

# Zasady weryfikacji i status dowodowy

Po rozpakowaniu:

```bash
bash tools/verify.sh
python3 tools/package.py
```

Raport `reports/verification.json` zawiera REALNE wyniki lokalnych testów i kompilacji składniowej. `test_restore_integration.py` symuluje granicę `rclone` lokalnie, nie jest integracją prawdziwych dostawców. Testy workera używają atrap procesów `sd-cli`; `ffprobe` sprzętowo nie był testowany. `green-mobile.txt` **musi** pozostać `NOT_RUN_ON_S24_ULTRA` aż do niezależnego testu na telefonie, którego nie zastępują symulacje.

| Rodzaj dowodu | Stan po uruchomieniu verify.sh na hoście |
|---|---|
| Python unit / integration simulation | `PASS` tylko jeżeli faktyczny test runner zakończy z exit=0 i bez failures, errors i skipped |
| `bash -n`, Python compileall | `PASS` albo `FAIL` na hoście |
| Docker Compose config | `NOT_RUN` jeśli brak Dockera |
| Docker kontenery VPS | `NOT_RUN` bez prawdziwego runtime Docker |
| Galaxy S24 Ultra SFTP E2E | `NOT_RUN` do wykonania `termux/device_smoke.sh` |
| Lokalny GGUF i `mmproj` | `NOT_RUN` bez rzeczywistych modeli |
| GPU/NPU, Wan/LTX | `NOT_RUN` bez binariów, wag i sprzętu |
| Rclone w prawdziwej chmurze | `NOT_RUN` bez kont i uwierzytelnienia |

Nie uruchamiaj `tools/package.py --skip-verify` po zmianach kodu. Opcja służy wyłącznie do sprawdzania powtarzalności paczki z niezmienionego, zweryfikowanego drzewa. Ciąg SHA-256 artefaktu musi być publikowany razem z ZIP. Nie deklaruj wydajności bez pomiarów.

## Docker runtime simulation (simulation-first acceptance)

Run `python tools/docker_runtime_sim.py` or `python tools/docker_runtime_sim.py --json`. The standard `bash tools/verify.sh` invokes this simulation and fails closed unless all named scenarios pass. The JSON result is recorded at `local.docker_runtime_simulation`.

| Evidence | Status rule |
|---|---|
| Docker/FTPS/SFTP/SMB engineering simulation | `SIM_PASS` only when checked-in configuration is parsed and every deterministic scenario passes |
| Docker Compose configuration | `PASS` when each configuration command actually succeeds; otherwise `NOT_RUN` if Docker is unavailable |
| Docker daemon / OCI container startup | `NOT_RUN` unless a real daemon successfully starts the services |
| Native FTPS TLS, SSH/SFTP and SMB wire E2E | `NOT_RUN` unless the actual daemon/client interoperability probes run |

`SIM_PASS` does not mean Docker containers were started or native TLS/SSH/SMB interoperability was established. See `docs/DOCKER_RUNTIME_SIMULATION.md`.
