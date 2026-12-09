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
It does not add receipt expiry or revocation, remote trust discovery,
destructive overwrite repair for corrupt existing objects, garbage collection,
background replication, mTLS or distributed fencing. The repair command fills
missing objects only. Workflow privacy admission is enforced by replicactl
before push/repair; its remote trust file remains an operator-managed assertion.
A lost signing key does not invalidate already issued receipts as long as the
corresponding public key remains trusted.

No encryption is implemented by the replication module itself; encryption
depends on trusted Rclone configuration. Cross-replica deduplication may expose
equality to a party seeing plaintext names, and this does not authorize
cross-tenant sharing. There is no destructive overwrite repair for corrupt
objects, remote garbage collection, background replication, quorum protocol
or distributed fencing.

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
