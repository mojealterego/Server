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

## Native CAS VPS profile — autorski zamiennik Rclone (2026-12-31)

Server now includes `atlas/native_cas_gateway.py`, an stdlib-only bounded CAS daemon that owns its local filesystem roots and does not invoke Rclone, a shell, or arbitrary paths. It preserves the Android gateway contract (`read`, `put-if-absent`) and adds an operator-only `/v1/replica/receipt` endpoint backed by the existing Ed25519 receipt schema.

Deployment assets:

- `deploy/native-cas.service` — hardened systemd unit for a VPS/Termux host;
- `deploy/native-cas.Dockerfile` and `deploy/native-cas-docker-compose.yml` — non-root, read-only container profile;
- `deploy/native-cas.env.example` — owner-provisioned paths and TLS/key locations;
- `tests/test_native_cas_gateway.py` — atomic create, idempotent retry, immutable conflict and signed receipt regression.

The daemon requires owner-only roots/configuration, explicit IPv4 binding, TLS 1.3, bounded request/object sizes, atomic `O_EXCL + fsync + link` publication and read-back verification. A production deployment must still provision its own certificate, token, receipt key, firewall policy and backup disks; source-level PASS is not a claim that a VPS has been deployed.


Provisioning is automated by `deploy/provision_native_cas_vps.sh`. It requires an already-mounted dedicated data filesystem, a separate backup filesystem, a DNS A/AAAA record, and an ACME email; it creates the service account, token, Ed25519 receipt key, ACME certificate, UFW policy, systemd unit and health-check. `deploy/backup_native_cas.sh` creates fsynced, SHA-256 verified rotating backups. The script refuses to run when data and backup roots are the same path.


### Dedicated data and backup disks

Before running provisioning, mount two existing filesystems without formatting them:

```bash
sudo OMEGA_CAS_DATA_DEVICE=/dev/disk/by-id/<data-partition> \
  OMEGA_CAS_BACKUP_DEVICE=/dev/disk/by-id/<backup-partition> \
  OMEGA_CAS_DATA_MOUNT=/srv/omega-cas-data \
  OMEGA_CAS_BACKUP_MOUNT=/srv/omega-cas-backup \
  deploy/mount_native_cas_volumes.sh
```

The mount helper requires existing filesystem UUIDs, writes only UUID-based `/etc/fstab` entries, and refuses identical devices or root. Provisioning then verifies both paths are mounted on different `MAJ:MIN` devices. The hourly `omega-native-cas-backup.timer` writes SHA-256 verified archives to the backup filesystem and retains the seven newest snapshots. No disk is formatted automatically.
