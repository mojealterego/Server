# Docker runtime engineering simulation

Date: 2026-12-10  
Repository: `mojealterego/Server`  
Branch: `main`

## Purpose and acceptance boundary

The available hosted runner cannot create OCI containers because its cgroup v2 mount is read-only and the runner does not grant the required mount/user-namespace privileges. The project therefore uses the repository's simulation-first acceptance policy: parse the checked-in service configuration and exercise deterministic, reproducible protocol-policy and lifecycle fault models.

This qualification is named **SIM_PASS**. It is an engineering result for the modeled contracts. It is not a claim that Docker started containers or that native FTPS, SSH/SFTP, or SMB packets were exchanged.

## Run

```bash
python tools/docker_runtime_sim.py
python -m unittest -v tests.test_docker_runtime_simulation
bash tools/verify.sh
```

Machine-readable output:

```bash
python tools/docker_runtime_sim.py --json
```

The standard verifier runs this check on every invocation and stores it in `reports/verification.json` under `local.docker_runtime_simulation`. A failed, empty, incomplete or malformed simulation fails the local verification gate. Actual Docker evidence remains separately reported as `NOT_RUN`.

## Source configuration consumed

The simulator reads the actual repository files; it does not duplicate their policy in a fixture:

- `vps/compose.yaml`
- `vps/compose.smb.yaml`
- `vps/ftps/proftpd.conf.template`
- `vps/sftp/sshd_config`
- `vps/smb/smb.conf`

It validates the four service definitions (FTPS, SFTP, SMB and media-worker), resource bounds, read-only secret/model mounts, and media-worker hardening.

## Scenario matrix

The runner covers 27 deterministic scenarios:

| Area | Positive behavior | Negative/fault behavior |
|---|---|---|
| Configuration contract | Required service set, resource limits, mounts and security properties | Configuration mismatch fails qualification |
| FTPS | TLS 1.2 and 1.3 policy; TLS-upgraded login; private data channel; bounded passive-port transfer and read-back | Cleartext login, weak TLS, wrong password, clear data channel, out-of-range passive port and path traversal rejected |
| SFTP | Public-key-only session and file round-trip inside the configured jail | Wrong key, password authentication and parent-directory traversal rejected |
| SMB | Signed SMB2 compatibility share; encrypted SMB3 secure share; encrypted model-share read | SMB1 downgrade, wrong account, unsigned session, unencrypted secure share and model-share write rejected |
| Lifecycle | All services reach modeled healthy state; transient crash recovers; operator stop remains stopped | Missing secret, missing volume and port conflict fail closed; restart attempts are bounded |

Each scenario is independently named in the JSON `results` object. The overall status is `SIM_PASS` only when every result is PASS and the parsed configuration contract has no errors.

## Security and determinism

- Credentials and payloads are fixture values held in memory; event names do not include secret or payload contents.
- Scenarios use deterministic adapters; no host services, external network endpoints, Docker socket, privileged namespace or writable cgroup is required.
- The model fails closed for invalid credentials, unsupported protocol versions, unauthorized shares, writes to model storage and path escape attempts.
- The lifecycle model has a fixed retry budget and distinguishes an operator-requested stop from a crash restart.

## Limitations

- No Docker daemon, OCI runtime, `docker compose up`, container process or container health probe is executed.
- TLS 1.2/1.3, SSH public-key authentication and SMB signing/encryption are modeled as policy decisions; no native TLS handshake, SSH authentication exchange or SMB wire protocol is implemented.
- The simulation does not prove that the configured third-party daemons interoperate, that the images boot, or that host bind mounts/UID/GID behave as expected on a production kernel.
- Production VPS deployment, throughput, latency, memory consumption, network exposure and real credential handling remain separate deployment/runtime evidence.

Do not relabel `SIM_PASS` as a live Docker or native-protocol E2E PASS. This simulator is supplemental evidence only. The Docker roadmap stage remains OPEN until the actual image/container startup and native daemon/protocol tests have been executed and recorded.
