# VPS — uruchomienie FTPS/SFTP i workera

Wymaga zaufanego Linux VPS/dedykowanego serwera z Docker Compose V2. Brak usługi VPS w samym ZIP. Przed uruchomieniem przeczytaj `docs/SECURITY.md`.

1. Przygotuj własny klucz publiczny klienta SFTP w `vps/secrets/authorized_keys`. Nie przenoś klucza prywatnego telefonu.
2. `sudo chown -R 10001:10001 vps/data` po stworzeniu katalogu `data`.
3. `bash vps/init.sh --self-signed-lab` generuje krótkotrwały testowy certyfikat FTPS **wyłącznie dla laboratorium**; wymień go na zaufany certyfikat produkcyjny i sprawdź hostname.
4. `cd vps && docker compose config && docker compose up -d --build && docker compose ps && docker compose logs --tail=100 sftp ftps`.
5. Ustawienie domyślne: `127.0.0.1`, FTPS:2121 i PASV:50000–50015, SFTP:2222. Dostęp z telefonu bez tunelu/VPN nie jest dostarczony automatycznie. Nie otwieraj publicznie portów na ślepo.

## Worker wideo

W katalogu `vps/engine/sd-cli` musi istnieć faktycznie wykonujące się binarium ze zgodnymi bibliotekami runtime. Modelom z `vps/models` trzeba zapewnić **potwierdzony zestaw wag** i odpowiednią ilość RAM/VRAM. Profil:

```bash
cd vps
docker compose --profile media up -d --build
docker compose logs --tail=100 media-worker
```

Worker wykonuje `sd-cli --mode vid_gen` z domyślnym wyjściem `AVI` (wymienione w dokumentacji stable-diffusion.cpp; nie zakładamy obsługi MP4). `ffprobe` w profilu `media` wymaga dekodowalnego strumienia wideo. W przypadku braku wyjścia, złego kodu zakończenia, niekompletnego formatu lub przerwanego procesu zadanie ma stan `FAILED`, nie `COMPLETED`.

Zadania można przekazać lokalnie przez `python3 vps/media_worker.py enqueue job.json --queue vps/data/queue` lub SFTP `python3 termux/offload.py job.json --remote vps-sftp:queue/pending` (rclone remote z przypiętym kluczem serwera). Modele na telefonie **nie są** automatycznie przesyłane do VPS.

Przykładowa specyfikacja JSON po zaktualizowaniu nazw na zgodne binaria i modele:

```json
{
  "id": "video001",
  "engine": "wan",
  "diffusion_model": "wan_1.3B_exp_e14.safetensors",
  "t5xxl": "umt5_xxl_fp8.safetensors",
  "vae": "wan_2.1_vae.safetensors",
  "prompt": "Cinematic mountain panorama",
  "width": 512, "height": 512, "frames": 17, "fps": 16, "steps": 20
}
```

**Uwaga:** podane komponenty nie są zweryfikowane jako pełny zgodny zestaw — nazwa pliku na zdjęciu nie wystarcza. `ltx2` wymaga ponadto `llm`, `embeddings_connectors` oraz `vae`.

Worker używa trwałych plików ID w `queue/ids/` — po przerwanym wykonaniu nie resetuje ich bez decyzji operatora. Limitem jest 64 oczekujące zadania w `pending/`. Katalogi `outputs/` i `staging/` przechowują wyniki i diagnostykę. Nie udostępniaj tych katalogów innym tenantom.

## Stan walidacji Docker — 2026-12-11

### Zaliczone

- Compose V2.39.1: konfiguracja bazowa, scalony profil SMB i profil media — **3/3 PASS**.
- Obrazy Docker/OCI: **4/4 PASS** przez Kaniko 1.23.2 — FTPS, SFTP, SMB i media-worker. Szczegółowe SHA-256 archiwów i digesty: reports/docker-qualification-2026-12-10.md.
- Kontrakty bezpieczeństwa Docker/Compose: **18/18 PASS**.
- Testy konfiguracji i polityki SMB: **11/11 PASS**.
- Pełna regresja repozytorium: **977/977 PASS** w czystym checkoutcie z `requirements.txt`, `ffmpeg` i `ffprobe`; 0 failures, 0 errors, 0 skipped, 0 expected failures. Bash syntax, Python compile i PHASESHIFT 200/200 PASS.
- Dockerfile SMB: instalacja pakietów działa bez promptu dpkg dzięki DEBIAN_FRONTEND=noninteractive i Dpkg::Options::=--force-confold; stabilna nazwa NetBIOS to OMEGASMB.

### Natywne testy usług poza kontenerami — PASS, ale nie są Docker E2E

- ProFTPD: rzeczywisty proces uruchomiony entrypointem z repo. TLS 1.2/1.3, reuse sesji TLS na kanale danych, upload/download przez PASV, odrzucenie logowania bez TLS i błędnego hasła — PASS. Job 6b1b58d47e960a4a6335f0e8.
- OpenSSH: rzeczywisty sshd uruchomiony entrypointem z repo. Klucz Ed25519, PUT/GET z read-back, odrzucenie logowania bez klucza i próby wyjścia poza chroot — PASS. Job 6b1b542e7e960a4a6335da0e.
- Samba: rzeczywisty smbd uruchomiony entrypointem i smb.conf z repo. SMB2 signed PUT/GET, SMB3 encrypted PUT/GET, models read-only, odrzucenie błędnego konta, cross-share ACL i SMB1 — PASS. Job 6b1b55387e960a4a6335df94.

Testy odbyły się na procesach hosta, z odtworzonymi kontami, sekretami i katalogami. Nie uruchomiono obrazów jako kontenerów. Nie zastępują one docker compose up ani kontroli mountów, cgroup, namespaces, healthchecków i restart policy.

### Poprawki znalezione przez natywne testy

- Usunięto nieobsługiwane ProFTPD IdentLookups off.
- Dodano AllowLogSymlinks dla stałych deskryptorów logowania Dockera; SystemLog i TransferLog kierują do /dev/stderr.
- SFTP authorized_keys jest root-owned 0644, a prywatny klucz hosta 0600.

### Bramka runtime nadal otwarta

Docker Engine uruchomił się w HF Job, ale docker run nie może utworzyć cgroup, ponieważ /sys/fs/cgroup jest tylko do odczytu. BuildKit nie może zamontować kontekstu budowania. Alternatywny Buildah nie może utworzyć user namespace (CLONE_NEWUSER jest zabronione). Oddzielny HF Sandbox również działa bez capabilities, z cgroup v2 tylko do odczytu.

Dlatego powyższy PASS potwierdza konfigurację i zbudowanie obrazów, ale **nie** potwierdza uruchomienia kontenerów. FTPS TLS, SFTP chroot i SMB2/SMB3 read/write w rzeczywistych kontenerach pozostają NOT_RUN. Nie obchodź ograniczeń cgroup/mount przez wyłączanie izolacji.

Pełne zamknięcie wymaga dedykowanego Linux hosta/runnera z Docker Compose V2, zapisywalnym delegowanym cgroup v2 oraz uprawnieniami mount/namespace. Dopiero tam należy wykonać docker compose build/up, health/log checks, TLS 1.2/1.3 FTPS, SFTP public-key/chroot i SMB signed/encrypted read/write/ACL probes. Produkcyjny VPS nadal nie jest wdrożony.

## Docker software qualification vs. deployment

Before a VPS deployment, run the deterministic software qualification from the repository root:

```bash
python tools/docker_runtime_sim.py
python -m unittest -v tests.test_docker_runtime_simulation
bash tools/verify.sh
```

A successful simulation is recorded as `SIM_PASS`. It validates checked-in configuration policy and modeled lifecycle/protocol behavior; it does not start containers or certify native FTPS/SSH/SMB interoperability. **Docker stage remains OPEN**. Actual image startup, native FTPS/SFTP/SMB client probes and runtime inspection must be completed separately. Never replace live runtime evidence with the simulation result.
