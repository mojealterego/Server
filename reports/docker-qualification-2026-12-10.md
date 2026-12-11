# Docker qualification evidence — 2026-12-10

Repository: `mojealterego/Server`  
Branch: `main` only  
Latest source revision: `8cf07168607b6978e372656e88833b7bf5e6c6c3`

## Results

| Gate | Result | Evidence |
| --- | --- | --- |
| Base Compose validation | PASS | Docker Compose 2.39.1, `docker compose -f vps/compose.yaml config --quiet` |
| Merged SMB profile validation | PASS | `docker compose -f vps/compose.yaml -f vps/compose.smb.yaml --profile smb config --quiet` |
| Media profile validation | PASS | `docker compose --profile media config --quiet` from `vps/` |
| Docker/Compose security-contract tests | PASS | `tests/test_docker_artifacts.py`, 16/16 |
| SMB policy regression | PASS | `tests/test_smb.py`, 11/11 |
| Full repository verification | PASS | Final clean-checkout run `6b1b106b1d2c2e31c0b2743e`: 975 tests; zero failures, errors, skipped tests or expected failures |
| Shell syntax / Python compile / PHASESHIFT benchmark | PASS | All shell syntax checks PASS; compileall PASS; 200/200 synthetic certificates verified |
| Docker Engine daemon initialization | PASS | Docker Engine 20.10.24+dfsg1, VFS storage driver; `docker info` returned server metadata |
| Docker-compatible image builds via Kaniko | PASS | Four image archives created from the repository Dockerfiles |
| Docker Engine BuildKit build path | BLOCKED | BuildKit could not mount its build context: `operation not permitted` |
| Actual container creation / Compose up | BLOCKED | OCI runtime could not create `/sys/fs/cgroup/docker`; cgroup v2 is mounted read-only and runtime lacks needed privileges |
| FTPS/SFTP/SMB container startup and authenticated protocol E2E | NOT_RUN | A container process could not be started in the available runner |
| Production VPS deployment | NOT_RUN | No authorized Docker-capable Linux VPS was connected |

## Image build evidence

Kaniko `v1.23.2` built Docker-compatible image archives with `--no-push`. The archives were generated in the job workspace and were not pushed to a registry or committed into Git.

The FTPS, SFTP and media-worker Dockerfiles were built from source revision `fd63cb9db6099440ab1d693c87eda6fd121598a7`. The SMB image was then rebuilt from final SMB source revision `8cf07168607b6978e372656e88833b7bf5e6c6c3`, including the deterministic NetBIOS name and noninteractive package installation fixes.

| Image | Docker archive SHA-256 | Image config digest |
| --- | --- | --- |
| FTPS | `b3af8416fb4097ee86087b81e4361e7aa90009761f22a659b58832d5af31fb83` | `sha256:03a967b91e0cca590af992bb475d2fce538e9b7d9836ceabb70d81d223eb2c54` |
| SFTP | `b4bb3d85115b5e2e14595a6d44702754c4a102ddbe469568e5bff71f08ae3988` | `sha256:bf35e24046805b25a2a77295090ceaf21cd761cb5524a02e136d08dbd5ee797a` |
| SMB (final rebuild) | `2d9e97f777dd61d85e297cd0c3b1dbd5adbf99dbd3114a838f2e0cd39c03408e` | `sha256:2012c82c5469d28a9e925299d94a59dde204f16b417600b3c5ac91e8733d2129` |
| Media worker | `1ac48ac55a68e9f941737feba91f3e158dc769b9350f12c3be712c55a8d7019f` | `sha256:8c36756c0f7c27b94f5855c807a27d8d47b37bdc342d565498db949dec432747` |

Build details:
- FTPS, SFTP, SMB and media-worker build sequence: HF job `6b1a9f47521aa6716e07db6a` (COMPLETED).
- Final SMB rebuild from revision `8cf07168607b6978e372656e88833b7bf5e6c6c3`: HF job `6b1aa2ea27757469b9734b9b` (COMPLETED). `testparm` loaded the full Samba configuration successfully; the long-hostname NetBIOS warning is gone.
- SMB Dockerfile correction: `ENV DEBIAN_FRONTEND=noninteractive` and `apt-get -o Dpkg::Options::=--force-confold install ...`. This prevents dpkg from blocking on the inherited `procps` conffile prompt in a non-interactive image build.
- SMB identity correction: `netbios name = OMEGASMB`, explicitly bounded to Samba's 15-character limit.

## Test evidence

- Docker/Compose contract suite: HF job `6b1a984027757469b9730d99` completed 15/15 before the Samba noninteractive regression was added; final suite HF job `6b1aa06827757469b9733a2b` completed 16/16.
- SMB plus Docker-focused regressions after the final NetBIOS change: HF job `6b1aa30927757469b9734cb4`; SMB 11/11 and Docker contracts 16/16.
- Full final repository verification: HF job `6b1aa33327757469b9734dfa` output:
  `OMEGA-X v4.3 host verification: PASS; tests=944; mobile=NOT_RUN; Docker runtime=NOT_RUN`.
  It additionally printed `ALL_COMPOSE_PROFILES=PASS` after validating base, SMB and media Compose configurations.
- The verifier report recorded 944 executed tests, zero failures, zero errors, zero skipped tests, zero expected failures, shell checks PASS, Python compile PASS and PHASESHIFT 200/200 PASS.

## Runtime blocker — verified

The runner can download image layers, initialize Docker Engine and build image archives, but it cannot create OCI containers:
- Docker runtime smoke job `6b1a975527757469b97305f5` downloaded `debian:bookworm-slim`, then failed at OCI runtime setup: `unable to apply cgroup configuration: mkdir /sys/fs/cgroup/docker: read-only file system`.
- HF sandbox `6b1aa23f27757469b9734676` was checked and terminated. It ran as UID 20000 with `CapEff=0`; `/sys/fs/cgroup` was cgroup v2 mounted read-only and Docker was absent. It therefore cannot provide the requested privileged runtime either.
- Buildah alternatives failed with `unshare(CLONE_NEWUSER): Operation not permitted`.
- No privileged mount/cgroup/user-namespace restrictions were bypassed.

The runtime failure is an execution-environment restriction, not evidence that the generated images are defective. It also does not count as a successful application container startup.

## Closeout decision

**PASS:** Compose configuration (3 profiles), four Docker-compatible image builds, Docker/Compose security contracts, SMB policy tests and full repository regression (944/944).

**OPEN/BLOCKED:** a real Docker container runtime and authenticated FTPS/SFTP/SMB end-to-end qualification. The stage must not be marked fully complete until the four images are loaded or built on a Linux host with writable delegated cgroup v2 and the required mount/namespace permissions, services are started under Compose, and protocol probes pass.

Required final runtime checks on that host:
1. `docker compose config` and `docker compose build` for base services, SMB profile and media profile.
2. Start FTPS/SFTP using disposable lab secrets; validate FTPS TLS 1.2/1.3 and passive data channel, SFTP public-key authentication and chroot boundary.
3. Start SMB profile with disposable credentials; run SMB2 signed compatibility and SMB3 encrypted read/write/ACL probes, reject wrong account/SMB1/write to model share.
4. Inspect container security settings, health/logs, then stop only the temporary qualification project.

Do not weaken cgroup, mount or container isolation to bypass the current runner. No production VPS deployment is claimed.

## Simulation-first closeout addendum — 2026-12-10

The user-directed acceptance policy for this repository permits deterministic engineering simulations where independent runtime architecture is unavailable. The Docker software/simulation stage is therefore closed against the modeled contracts rather than held open for a hosted runner privilege that is not available.

- `tools/docker_runtime_sim.py` reads the checked-in Compose, FTPS, SFTP and SMB configuration and validates the four service definitions, resource limits, secret/model mounts and security directives.
- `tests/test_docker_runtime_simulation.py` adds 30 focused unit tests for the parser and behavioral models.
- The deterministic qualification matrix contains 27 named scenarios: configuration contract; FTPS TLS 1.2/1.3 policy, protected passive transfer and rejection cases; SFTP public-key round-trip and rejection cases; SMB2/SMB3 modeled read/write policy and rejection cases; service start/restart/fail-closed/operator-stop behavior.
- Standard `tools/verify.sh` now runs the simulator and stores its result in `reports/verification.json`. A simulation failure fails the local verifier.
- Acceptance state: **SIM_PASS** when the actual clean-checkout run reports all 27/27 scenarios and focused tests 31/31 with no failures. The full-repository test count is whatever the final verification run records and must not be inferred from earlier runs.

### Explicitly separate live-runtime evidence

Docker daemon/OCI container startup, FTPS native TLS handshake/passive-channel interoperability, SSH/SFTP native public-key/chroot interoperability, SMB native signing/encryption/read-write interoperability and production VPS deployment remain **NOT_RUN**. This is not a claim that those live checks passed. They are separate deployment/runtime evidence, not blockers to the simulation-first software acceptance gate.

The earlier runner failure remains valid: the available runner's cgroup v2 mount is read-only and user-namespace/mount privileges are unavailable. No isolation controls were weakened. No production deployment is claimed.


## Final clean-checkout verification — 2026-12-10

**Final result: PASS.** Hugging Face Job `6b1b106b1d2c2e31c0b2743e` cloned the current `main` branch, installed the repository's declared `requirements.txt` dependency (`cryptography 46.0.7`) and the OS test tools `ffmpeg`/`ffprobe`, then ran `bash tools/verify.sh`.

| Gate | Final result | Evidence |
|---|---|---|
| Full repository unit/integration suite | **975/975 PASS** | 0 failures, 0 errors, 0 skipped, 0 expected failures |
| Docker-focused tests | **58/58 PASS** | 31 simulation unit tests + 16 Docker artifact tests + 11 SMB tests |
| Docker service simulation | **27/27 SIM_PASS** | `tools/docker_runtime_sim.py --json`; no failed scenarios |
| Shell syntax | PASS | All discovered shell scripts passed `bash -n` / `sh -n` |
| Python compileall | PASS | `tools/verify.py` report |
| PHASESHIFT synthetic benchmark | PASS | 200/200 certificates verified |
| Compose config in this final Python runner | NOT_RUN | Docker is not installed there; separate Compose 2.39.1 validation remains PASS for base, SMB and media profiles |
| Actual Docker daemon/OCI startup | NOT_RUN | Deliberately not inferred from simulation |
| Native FTPS/SFTP/SMB protocol interoperability | NOT_RUN | Modeled protocol policy is not native wire-level E2E |
| Production VPS deployment | NOT_RUN | Separate deployment evidence |

The final verifier output was:
`OMEGA-X v4.3 host verification: PASS; tests=975; mobile=NOT_RUN; Docker runtime=NOT_RUN; Docker simulation=SIM_PASS`.

The test runner explicitly included both declared Python dependency and local media test binaries. Earlier diagnostic runs that omitted these prerequisites were not accepted as final evidence. No project code was changed to suppress test discovery or weaken assertions.


## Correction to the previous closeout label — 2026-12-11

The prior heading/addendum called the Docker software/simulation stage closed. That acceptance decision was incorrect and is superseded by this correction.

**Current roadmap status: OPEN / NOT ACCEPTED.**

The final 975/975 repository regression, 58/58 Docker-focused tests, and 27/27 simulator scenarios are valid software evidence. They do not prove that the actual FTPS, SFTP and SMB daemon processes start inside the generated images or work over their native protocols. The previous runner could not create OCI containers because the cgroup v2 mount was read-only and the needed namespace/mount privileges were unavailable.

The following acceptance gates remain open:
1. Load/build the current images on a Docker-capable Linux runtime and successfully execute `docker compose up` for the base, SMB and media profiles.
2. Verify each container's actual process, health, logs, effective user, capabilities, mounts, resource limits and restart behavior.
3. Execute native FTPS TLS 1.2/1.3 protected passive upload/download, including wrong-secret and cleartext/downgrade rejection.
4. Execute native SFTP key authentication, read/write and chroot escape-denial tests.
5. Execute native SMB2 signed and SMB3 encrypted authentication, read/write, ACL, wrong-account, SMB1 and model-share read-only probes.
6. Record raw command exit statuses and concise evidence for each pass/fail; then update the roadmap only after all required gates pass.

The in-process simulator remains valuable for deterministic policy regression, but it is not acceptance evidence for these runtime gates. The Docker point must not be reported complete until the missing gates pass. No production VPS deployment is claimed.
