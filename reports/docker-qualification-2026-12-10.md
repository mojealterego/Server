# Docker qualification evidence — 2026-12-10

Repository: `mojealterego/Server`  
Branch: `main`  
Test-contract commit: `e7e3260a03c7f5c46f32d9b7e067011e1f616d6c`

## Results

| Gate | Result | Evidence |
| --- | --- | --- |
| Base Compose validation | PASS | Docker Compose 2.39.1, `docker compose -f vps/compose.yaml config --quiet` |
| Merged SMB profile validation | PASS | `docker compose -f vps/compose.yaml -f vps/compose.smb.yaml --profile smb config --quiet` |
| Media profile validation | PASS | `docker compose --profile media config --quiet` from `vps/` |
| Static Docker/Compose security contracts | PASS | `tests/test_docker_artifacts.py`, 15/15 tests |
| Docker daemon initialization | PASS | Docker Engine 20.10.24+dfsg1, VFS storage driver; `docker info` returned server metadata |
| Image build | BLOCKED | BuildKit could not mount its build context: `operation not permitted` |
| Container creation | BLOCKED | OCI runtime could not create `/sys/fs/cgroup/docker`: cgroup v2 is mounted read-only in the HF job container |
| FTPS/SFTP/SMB service startup and protocol probes | NOT_RUN | A container process could not be started in this runner |
| Production VPS deployment | NOT_RUN | No authorized VPS runtime was available in this task |

## Reproducible job evidence

- Compose and daemon probe: HF job `6b1a96ba27757469b9730198` (COMPLETED). All three Compose configuration checks passed; Docker daemon initialized. Image build stopped at the restricted BuildKit mount.
- Runtime smoke attempt: HF job `6b1a975527757469b97305f5` (COMPLETED). Docker pulled `debian:bookworm-slim`, then `docker run` failed at OCI cgroup setup because `/sys/fs/cgroup` is read-only.
- Contract tests: HF job `6b1a984027757469b9730d99` (COMPLETED), 15 tests, 0 failures, 0 errors, 0 skips.

The failure is an execution-environment restriction, not a successful runtime test and not proof of an application image defect. Do not weaken cgroup, mount, or container isolation to bypass it.

## Closeout decision

**Compose configuration and static Docker security-contract subgates: PASS. Docker image build and actual container-runtime gate: OPEN/BLOCKED.**

Close the remaining gate only on a Linux host or runner that provides a writable delegated cgroup hierarchy and the mount/namespace permissions required by the Docker daemon. On that host, build all configured images, launch the FTPS/SFTP services and the opt-in SMB profile with disposable lab credentials, run authenticated protocol read/write probes, inspect logs and container security settings, then stop and remove only the temporary test project. Do not mark the Docker stage or production deployment complete before those checks pass.


## Full repository regression after Docker test integration

- Ran `bash tools/verify.sh` on the updated `main` checkout with Docker Engine and Compose installed in the HF runner.
- Verifier output: `OMEGA-X v4.3 host verification: PASS; tests=943; mobile=NOT_RUN; Docker runtime=NOT_RUN`.
- This verifier's success condition includes a non-empty successful unittest suite with no failures/errors/skips/expected failures, shell syntax checks, Python compileall, both base and merged-SMB Compose config checks, and the 200-case synthetic PHASESHIFT benchmark.
- HF job: `6b1a988b521aa6716e07b678` reached the verifier's PASS output. The job was ultimately marked ERROR because a trailing, auxiliary JSON-printing snippet tried to serialize a Python `set`; that happened after `bash tools/verify.sh` had returned success and does not invalidate the verifier result. The exact output is retained by the HF job logs.

