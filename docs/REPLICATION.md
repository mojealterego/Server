# OMEGA-X v4.7 — replicated CAS

The operator can replicate local verified CAS artifacts to 1–8 configured Rclone
vault paths and restore from independent replicas. Existing ArtifactStore and
Merkle staging are reused. This is a content-addressed replication layer, not
distributed consensus, remote execution or a distributed lease.

## Protocol

- Fixed 4 MiB blocks (final block may be shorter), named blocks/<SHA256>.
- Artifact manifests use the existing omega.atlas.merkle.v1 schema, with the
  artifact digest as filename. Canonical JSON is published to
  manifests/<artifact SHA256>.json only after every referenced block is read
  back and verified on that replica. Identical blocks across artifacts are
  reused; checking their bytes still consumes download traffic.
- Push checks existing bytes; only Rclone not-found exit codes 3/4 allow
  upload. It uses --immutable and reads back each write. Rclone is not a
  transactional conditional-write primitive; require operator-controlled
  remotes with trusted writers and compatible exit codes. Do not delete or
  mutate referenced blocks.
- Pull requires both the expected artifact SHA256 and the expected manifest
  SHA256 from a trusted out-of-band receipt. Each block tries replicas in
  order until hash and length match. Corruption, unavailable sources, and
  hash mismatch never authorize publication.
- Local partial data persists across failed attempts and is rehashed before
  reuse. Merkle and full file digest are validated before atomic same-filesystem
  hardlink publication into the existing CAS. The staging directory is private;
  do not remove lock files while active. Corrupt preexisting local objects are
  rejected, not overwritten. The local bound is 16 GiB per artifact, 512 KiB
  per manifest and 4 MiB per remote read, plus bounded per-command timeout.
  There is no aggregate transfer deadline or storage quota.

## Usage

Configure actual independent Rclone remotes, preferably separately encrypted
crypt remotes (verify SSH host keys where applicable). Keep credentials out of
Git. CAS export is admitted from the exact PHASESHIFT workflow that produced
the artifact; an arbitrary hash, a partial task or a manually asserted privacy
label is not sufficient. The CLI requires explicit \`--allow-export\` and all
five workflow inputs before any remote write:

    python3 tools/replicactl.py --vault "$HOME/.omega-x/cas" \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      --workflow-tasks "$HOME/.omega-x/workflow/tasks.json" \
      --workflow-nodes "$HOME/.omega-x/workflow/nodes.json" \
      --workflow-catalog "$HOME/.omega-x/workflow/catalog.json" \
      --workflow-plan "$HOME/.omega-x/workflow/plan.json" \
      --workflow-db "$HOME/.omega-x/state/leases.sqlite" \
      push "$ARTIFACT_SHA" --allow-export

The exporter verifies the workflow certificate and resolves the artifact SHA
against completed lease records. If several completed tasks produced identical
bytes, the strictest effective privacy class wins. Missing provenance, a
retired plan or an artifact hash recorded under another plan blocks export.
\`local_only\` is never sent to any remote. \`any\` still requires the explicit
operator confirmation above. \`trusted_only\` additionally requires a private,
owner-only policy mapping every exact selected remote root to \`trusted\`:

    install -d -m 700 "$HOME/.omega-x/policy"
    cat > "$HOME/.omega-x/policy/replicas.json" <<'JSON'
    {"schema":"omega.atlas.replication-remote-policy.v1","remotes":{"crypt1:omega-cas":"trusted","crypt2:omega-cas":"trusted"}}
    JSON
    chmod 600 "$HOME/.omega-x/policy/replicas.json"

Place \`--remote-policy "$HOME/.omega-x/policy/replicas.json"\` before the
\`push\` subcommand in the command above. The policy must exactly match all
selected remote roots; missing entries, extra entries or any \`untrusted\`
destination fail closed. The trust file is an operator assertion about the
configured Rclone destinations, not an independent provider attestation.
Use owner-private directories and files. Retain the resulting
\`manifest_sha256\` independently of replicas.

Restore on another host (with configured remotes and an existing private vault
parent). A receipt plus an independently pinned public key is preferred:

    python3 tools/replicactl.py --vault "$HOME/.omega-x/cas" \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      pull "$ARTIFACT_SHA" --receipt "$RECEIPT" --public-key "$PUBLIC_KEY"

Older restore workflows may still use the independently trusted
\`--manifest-sha256\` pin.

Use casctl restore to materialize a new destination if needed. A failed push
may already have deposited blocks or a completed manifest on an earlier
replica; rerun the same command to verify and continue. The status
VERIFIED_READBACK is a point-in-time read verification, not a claim of future
availability, immutability, or physical separation. A manifest published in
an earlier successful transfer may remain visible if the remote later loses
blocks; pull still verifies every byte.

## Conservative repair of missing replica objects

The \`repair\` command fills only objects that are absent from a configured
replica. It requires the artifact SHA-256 and either an independently pinned
manifest SHA-256 or an Ed25519 receipt. With a receipt, the selected remote
roots must exactly match the signed replica set. The same PHASESHIFT workflow
privacy admission as \`push\` is required before any remote write:

    python3 tools/replicactl.py \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      --workflow-tasks "$HOME/.omega-x/workflow/tasks.json" \
      --workflow-nodes "$HOME/.omega-x/workflow/nodes.json" \
      --workflow-catalog "$HOME/.omega-x/workflow/catalog.json" \
      --workflow-plan "$HOME/.omega-x/workflow/plan.json" \
      --workflow-db "$HOME/.omega-x/state/leases.sqlite" \
      repair "$ARTIFACT_SHA" --receipt "$RECEIPT" \
      --public-key "$PUBLIC_KEY" --allow-export

For each missing block, repair fetches bytes from any configured replica,
checks exact length and SHA-256, writes only when the target reports a
compatible not-found response, and verifies read-back. A missing manifest is
published only after every block on that target verifies. The result is
\`VERIFIED\` only when every target is healthy after repair.

Existing corrupt blocks or manifests are deliberately not overwritten or
deleted. They are reported as \`BLOCKED\`, even when another replica has good
bytes. Provider-neutral Rclone does not promise a transactional conditional
replace or atomic rename across every backend; replacing a key in place could
destroy the only readable copy or race a concurrent client. An operator must
quiesce writers and perform backend-specific recovery outside this command,
then rerun verification. This command never deletes objects and is not remote
garbage collection.

## Read-only remote GC planning

\`gc-plan\` inventories immutable CAS keys and calculates candidate orphans
from a complete set of independently verified Ed25519 retention receipts. It
does not delete, move, overwrite or modify any remote object. A complete
receipt set is an explicit operator assertion: omitting a still-needed receipt
can classify its objects as candidates, so never confirm completeness unless
the retention catalogue has been reconciled.

    python3 tools/replicactl.py \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      gc-plan \
      --receipt "$HOME/.omega-x/receipts/$ARTIFACT_A.json" \
      --receipt "$HOME/.omega-x/receipts/$ARTIFACT_B.json" \
      --public-key "$PUBLIC_KEY" \
      --complete-retention-set

All receipts are verified against the same independently pinned Ed25519
public key before inventory. The selected remote roots must exactly match the
union of roots recorded in the supplied receipts. The planner fetches each
pinned manifest, confirms its artifact identity and size, then checks every
retained manifest and block on each remote that receipt names. Missing or
corrupt live data, an unavailable inventory, or an unknown key path blocks
candidate generation for that remote.

Inventory is read-only \`rclone lsf\` with bounded time, output bytes and entry
count. Candidate output is bounded and reports truncation. Results use
\`PLAN_ONLY\`; each remote reports \`delete_performed=false\` and the top-level
result reports \`apply_supported=false\`. There is deliberately no \`apply\`,
\`delete\` or \`force\` mode. Review candidates, reconcile the retention
catalogue and retain the evidence outside the remote. Actual deletion is not
part of this workflow and requires a separately authorized destructive
retention operation. This protects the repository's no-deletion policy and
avoids assuming that Rclone provides a portable transactional delete/rename.

## Ed25519-signed replication receipts

A successful \`push\` can emit a local receipt binding the artifact SHA-256,
canonical manifest SHA-256, byte size, issuance timestamp and the exact
configured replica roots whose objects passed read-back verification. The
receipt uses Ed25519 and a domain-separated canonical JSON payload. A
\`pull\` supplied with a receipt verifies its signature against an independently
pinned Ed25519 public key, checks the requested artifact SHA-256, and binds
the expected size before fetching or publishing any object.

Create a private key directory and generate the key exactly once:

    install -d -m 700 "$HOME/.omega-x/keys" "$HOME/.omega-x/receipts"
    umask 077
    python3 tools/replicactl.py keygen \
      --key "$HOME/.omega-x/keys/replication-ed25519.pem" \
      > "$HOME/.omega-x/keys/replication-public.json"

The private key is unencrypted PEM, mode 0600, in an owner-private directory.
Keep it offline or in a protected operator secret store. The public key is
base64 Ed25519 SPKI DER; distribute and pin it through a trusted channel that
is independent of the receipt. Do not trust a public key merely because it is
embedded in the receipt. Do not reuse the model-signing, TLS or worker keys.

Sign a completed push result and write a new receipt (the destination must not
already exist and its parent directory must be owner-private):

    python3 tools/replicactl.py --vault "$HOME/.omega-x/cas" \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      --workflow-tasks "$HOME/.omega-x/workflow/tasks.json" \
      --workflow-nodes "$HOME/.omega-x/workflow/nodes.json" \
      --workflow-catalog "$HOME/.omega-x/workflow/catalog.json" \
      --workflow-plan "$HOME/.omega-x/workflow/plan.json" \
      --workflow-db "$HOME/.omega-x/state/leases.sqlite" \
      push "$ARTIFACT_SHA" --allow-export \
      --receipt "$HOME/.omega-x/receipts/$ARTIFACT_SHA.json" \
      --signing-key "$HOME/.omega-x/keys/replication-ed25519.pem"

Verify that receipt before restore. Obtain the public-key pin from the
independent operator catalog or administrative channel:

    PUBLIC_KEY=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["public_key"])' \
      "$HOME/.omega-x/keys/replication-public.json")
    python3 tools/replicactl.py --vault "$HOME/.omega-x/cas" \
      --remote crypt1:omega-cas --remote crypt2:omega-cas \
      pull "$ARTIFACT_SHA" \
      --receipt "$HOME/.omega-x/receipts/$ARTIFACT_SHA.json" \
      --public-key "$PUBLIC_KEY"

Receipts and private keys require an owner-private parent directory (0700) and
owner-only regular files (0600); symlinks, hardlinks and group/world-accessible
files are rejected. Key generation and receipt publication never overwrite
an existing path. Receipts contain remote root names, so keep them private.
Older workflows may still use the explicit \`--manifest-sha256\` pull pin, but
that pin must itself be obtained through a trusted independent channel.

The signature authenticates the signed push observation; it is not a public
claim that the object will remain available, that configured remotes belong to
independent providers or failure domains, or that a cloud provider is durable.
It does not add receipt expiry or revocation, remote trust discovery or
destructive overwrite repair for corrupt existing objects. Read-only GC
planning, background replication and mTLS fencing are separate features
documented below. The repair command fills missing objects only. Workflow
privacy admission is enforced by replicactl before push/repair/enqueue; its
remote trust file remains an operator-managed assertion.
A lost signing key does not invalidate already issued receipts as long as the
corresponding public key remains trusted.

No encryption is implemented by the CAS module itself; remote encryption
depends on trusted Rclone configuration. Cross-replica deduplication may expose
equality to a party seeing plaintext names, and this does not authorize
cross-tenant sharing. Corrupt existing objects are never deleted or overwritten
by repair. GC is read-only planning only; destructive collection remains
outside this no-deletion workflow. The fencing authority described below is a
single active authority, not a quorum, multi-master consensus service or HA
cluster.

## Evidence

12 new tests passed in groups on Linux/Python 3.13 with real
ArtifactStore/Merkle source matched to upstream SHA-256 and Rclone emulated
by a subprocess. Round trip, interruption/resume, deduplication, corrupted
replica failover, oversized responses, manifest pin mismatch and fail-closed
publication were tested. A separate actual CLI invocation proved explicit
export authorization and push/pull round trip with the same emulator.
Python compilation passed. Full repository clone is blocked by DNS in this
runner; full regression, mobile, actual Rclone binary, real network/cloud and
VPS remain untested. Earlier verification reports are historical.


## Missing-object repair evidence (v4.7.3)

- `repair_missing` verifies a pinned canonical manifest, checks every target
  block, and fills only absent blocks from another replica after exact size and
  SHA-256 verification. A missing manifest is published only after all blocks
  on that replica verify.
- Existing corrupt blocks/manifests are never deleted or overwritten; the
  affected replica is returned as `BLOCKED`. Partial safe repairs may be
  reported alongside that blocked status. This avoids relying on Rclone
  conditional replacement or provider-specific atomic rename semantics.
- Seven deterministic in-process filesystem-adapter simulation tests passed:
  missing-block repair, manifest-last repair, corrupt block protection,
  corrupt manifest protection, no-valid-source fail-closed, manifest pin
  mismatch and receipt-size mismatch. Real Rclone/provider interoperability
  and the committed `tests/test_replication.py` module were not run here.

    python3 -m unittest discover -s tests -p test_replication.py -v


## mTLS fenced background replication authority (v4.7.6)

The queue worker can route every remote write through one operator-owned mTLS
authority instead of invoking Rclone directly. The authority is the only host
that needs Rclone credentials. Workers submit bounded framed JSON over mutual
TLS 1.3, authenticate the authority CA/SAN and an independently pinned server
leaf certificate, and are identified by an enrolled client-certificate
SHA-256 pin. A client certificate pin maps to one stable node ID.

The SQLite fence database stores a monotonically increasing epoch, owner ID,
hash of an unguessable lease token and expiry for each resource
`artifact:<sha256>`. It uses WAL, FULL synchronous commits, owner-only file
permissions and a persistent authority `flock`. The lock table is fixed-size.
Acquire, release and each remote put for the same artifact serialize on one
authority-side resource lock. The lock remains held until the immutable remote
put and read-back finish, so a newer epoch cannot be granted while an older
request is still in that critical section. Heartbeat renewal is deliberately
not blocked by the long I/O lock: it performs an atomic SQLite token+epoch
check and expiry update, allowing a valid worker to extend its lease while a
remote object is being read back. An expired or superseded token cannot renew.

The write API accepts only `blocks/<sha256>` and the matching
`manifests/<artifact-sha256>.json`. Block content must hash to its path.
Manifest content must be canonical, pass the existing Merkle validator and
identify the fenced artifact. Rclone is called only by the authority through
the existing `Replica.ensure` adapter, which enforces immutable create and
read-back. Reads are bounded and read-only. There is no delete, overwrite,
arbitrary path, shell or arbitrary Rclone-command endpoint.

### Provision the authority

First issue a private CA, one serverAuth certificate and a distinct clientAuth
certificate per worker. The server certificate SAN must contain the exact DNS
name or IP address used by the workers. The CA private key stays offline after
issuance; the worker keys must never be copied into the authority host. The
following OpenSSL example uses an EC P-256 lab CA:

```sh
install -d -m 700 /private/omega-mtls
cd /private/omega-mtls
umask 077

cat > ca.ext <<'EOF'
basicConstraints=critical,CA:TRUE,pathlen:0
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
EOF
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -days 365 -subj "/CN=OMEGA Replication CA" \
  -keyout ca.key -out ca.pem -extfile ca.ext
chmod 600 ca.key

openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -subj "/CN=replication.example.net" \
  -keyout authority.key -out authority.csr
cat > authority.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:replication.example.net,IP:192.0.2.10
EOF
openssl x509 -req -in authority.csr -CA ca.pem -CAkey ca.key \
  -CAcreateserial -days 90 -extfile authority.ext -out authority.pem
chmod 600 authority.key

openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -subj "/CN=s24-worker" -keyout s24-worker.key -out s24-worker.csr
cat > s24-worker.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
EOF
openssl x509 -req -in s24-worker.csr -CA ca.pem -CAkey ca.key \
  -CAcreateserial -days 90 -extfile s24-worker.ext -out s24-worker.pem
chmod 600 s24-worker.key

# SHA-256 over DER leaf certificates; copy the lowercase hex values exactly.
openssl x509 -in authority.pem -outform DER | sha256sum
openssl x509 -in s24-worker.pem -outform DER | sha256sum
```

Replace the example DNS/IP values with the authority's real address and issue
one independent client key/certificate per worker. The certificate pin map
enrolls each exact client leaf fingerprint as a worker node ID. Rotate pins
through an operator-controlled procedure; no automatic CRL/OCSP distribution
is implemented.

Create a private remotes file and a client certificate pin file. Replace the
example roots and fingerprints with operator-controlled values delivered
through a trusted channel:

```json
{"replicas":{"vaultA":"crypt1:omega-cas","vaultB":"crypt2:omega-cas"}}
```

```json
{"pins":{"<worker-leaf-certificate-sha256>":"s24-worker"}}
```

The two configuration files must be owner-only regular files (0600) beneath
owner-private directories (0700). Keep the Rclone configuration and all
provider credentials on the authority host. The server CA must issue a
serverAuth certificate with a SAN matching the exact host/IP used by clients;
each worker has a distinct clientAuth certificate. Keep all private keys
outside Git and do not reuse Ed25519 receipt-signing keys.

Start the authority on loopback first:

```sh
umask 077
python3 -m atlas.replication_mesh serve \
  --remotes /private/replica-remotes.json \
  --pins /private/replica-client-pins.json \
  --db /private/replication-fences.sqlite \
  --ca /private/ca.pem \
  --cert /private/authority.pem \
  --key /private/authority.key \
  --bind 127.0.0.1 --port 8447
```

For a remote worker, choose one explicit assigned IPv4 address and add
`--allow-network`; do not bind wildcard or multicast addresses. Enforce
firewall/VPN policy outside this module. The service accepts TLS 1.3 only,
requires client certificates, checks the enrolled client leaf pin and limits
active clients and frame deadlines. Certificate rotation requires updating
the exact pin map and restarting the authority. Automatic revocation
distribution and certificate issuance are not implemented.

### Configure a worker

Create an owner-only worker profile (0600), mapping every exact Rclone receipt
root in the queued job to one unique authority namespace:

```json
{
  "host":"replication.example.net",
  "port":8447,
  "ca_file":"/private/ca.pem",
  "cert_file":"/private/s24-worker.pem",
  "key_file":"/private/s24-worker.key",
  "server_pin":"<authority-leaf-certificate-sha256>",
  "namespaces":{
    "crypt1:omega-cas":"vaultA",
    "crypt2:omega-cas":"vaultB"
  },
  "timeout":240
}
```

The authority's `--timeout` is the per-Rclone-child timeout (1..60 seconds).
Its framed TLS request deadline is calculated to cover the worst-case
read + upload + read-back sequence (`max(15, 3 * --timeout + 5)`, capped at
240 seconds) and is advertised in the authenticated namespace response.
The worker profile's `timeout` must be at least that advertised deadline;
`fenced_push` rejects a shorter value before acquiring a lease. Set 240 in
the example profile to cover the full supported authority timeout range.

Run the existing bounded queue worker with the additional profile:

```sh
python3 tools/replicactl.py \
  --queue "$HOME/.omega-x/replication/queue.sqlite" \
  worker --worker-id s24-worker --max-jobs 1 \
  --mesh-config /private/s24-replication-mtls.json
```

The namespace map must exactly match the queued remote roots.
Before acquiring a lease, `fenced_push` also asks the authenticated authority
for its current namespace-to-root map and checks each exact Rclone root against
the queued receipt roots; a profile that points a namespace at the wrong
remote is rejected before any remote write. The worker still revalidates the
PHASESHIFT workflow provenance, plan identity, privacy class, artifact bytes
and remote trust policy immediately before calling `fenced_push`. Queue
heartbeats remain local SQLite fencing; the mTLS authority adds a separate
cross-host write fence. A lost authority connection
or expired/superseded lease fails the job and enters the existing bounded retry
policy. The receipt writer remains retry-idempotent.

### Fencing boundary and operational limitations

This design coordinates workers on different hosts through one active
authority. Its SQLite epochs survive authority process restart and the
authority's `flock` prevents two cooperating authority processes from using
the same database concurrently on one host. It is not a distributed database,
quorum, leader-election protocol, multi-active authority, automatic failover,
or proof of cross-region availability. Do not copy the live SQLite database
to another host or place it on SMB/NFS. Recovery to another host requires
operator fencing of the old authority and controlled transfer of the latest
database state. If the authority is unavailable, remote writes fail closed.

The resource lock serializes acquire/release with each immutable remote
operation; a token-checked heartbeat renewal can run concurrently with that I/O.
When a new authority acquires the singleton `flock`, it first invalidates all
prior lease tokens and expires their rows while preserving their epochs. This
also rejects stale lease tokens after a controlled database snapshot restore.
Graceful SIGTERM initiates server shutdown, drains active request-handler
threads before releasing the authority `flock`, so a second cooperating
authority cannot start while an accepted write is still in its critical
section. A forced SIGKILL still cannot guarantee termination of every
external Rclone child on every OS. Use a supervisor that kills the full service process
group and retain the remote immutable/hash checks. Because objects are
content-addressed and put-if-absent only, a late orphaned Rclone process cannot
overwrite a different object, but deployment process containment still
requires qualification. A direct legacy `replicactl push` or another process
holding usable Rclone credentials bypasses this authority; production topology
must keep those credentials on the authority host and route worker writes
through `--mesh-config`.

The enrollment pin list is the authorization boundary: each enrolled worker
certificate can read and acquire artifact write leases for the configured
namespaces. Use separate certificates for separate trust domains and do not
enroll untrusted clients. Per-namespace per-node ACLs, CAPCTL policy coupling,
automatic certificate revocation, and multi-authority consensus are not part
of this version. No remote deletion or destructive overwrite was added.

### Verification status

The focused verification runner `bash tools/verify_replication_v47.sh`
executes nine modules: export policy (17), receipt CLI (13), base replication
(21), GC plan (11), GC CLI (4), queue (19), worker (7), mTLS mesh (19), and
local Rclone fault injection (5). Total: 116 tests. On Linux/Python 3.12.16,
all 116 passed and compileall passed.

The full repository runner `bash tools/verify.sh` also passed on the same
source revision: 928 tests, zero failures, errors or skips; 11 shell files
passed syntax validation; Python compileall passed; and the 200-case
synthetic PHASESHIFT benchmark verified all 200 certificates. Docker compose
configuration is NOT_RUN because Docker is not installed in the CPU runner.
The local Rclone tests use a controlled subprocess double and verify immutable
CAS behavior under offline, partial-write, timeout and oversized-read faults;
they do not certify a real Rclone provider or cloud endpoint.

The v4.7 software verification gate is DONE. Real provider/cloud, VPS,
Android/Termux, physical throughput, independent provider failure domains and
production certification remain NOT_RUN. GC remains PLAN_ONLY; no delete or
apply endpoint exists.
