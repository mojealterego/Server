# Server OMEGA-X Replicated CAS Gateway

The Android NewGPT client does not execute Rclone or shell commands. This small
HTTPS service exposes only the two object operations required by the v4.7
Replicated CAS protocol. It maps operator-owned namespace IDs to configured
Rclone roots and keeps the Rclone configuration and cloud credentials on the
Server host.

## Wire contract

- TLS 1.3 only; the client pins the server leaf certificate SHA-256.
- HTTPS bearer authentication. Use a random high-entropy token, keep it in an
  owner-only file and store the matching token only in NewGPT encrypted settings.
- `POST /v1/replica/read`: `{"op":"read","namespace":"vaultA","key":"blocks/<sha256>"}`.
  Returns `FOUND` with base64 bytes or `NOT_FOUND`.
- `POST /v1/replica/put-if-absent`: same namespace/key and base64 data.
  Returns `CREATED` or `ALREADY_EXISTS`; different existing bytes return
  `409 CONFLICT`.
- Only `blocks/<64 lowercase hex>` and
  `manifests/<64 lowercase hex>.json` keys are accepted. Blocks are capped
  at 4 MiB; manifests at 512 KiB; requests at 6 MiB.
- No arbitrary command, path, Rclone arguments, directory listing or delete
  operation is exposed. Authentication and payloads are not written to logs.
  Request headers/body have bounded framing, transfer/content encodings are
  rejected unless identity-only, and each accepted connection has a 15-second
  socket read timeout to bound slow request bodies.
- Rclone is called with an argument array, no shell, bounded read sizes and
  operation timeout. Only Rclone not-found exit codes 3/4 permit a create.
  Every created object is read back and byte-compared. Put operations use a
  fixed 64-stripe lock pool, so untrusted unique object keys cannot grow an
  unbounded lock map; same-key writes always share a stripe. The remotes map
  and bearer token files must be owner-only regular files, opened with
  no-follow semantics and bounded to 64 KiB / 513 bytes respectively.

## Configure

Create a private remote map, for example:

```json
{"replicas":{"vaultA":"crypt1:omega-cas","vaultB":"crypt2:omega-cas"}}
```

The two remote names must be actual configured Rclone remotes. Different names
do not establish physical independence; validate provider/account/region and
failure domains yourself. Keep `rclone.conf`, token, TLS private key and
remote credentials outside Git. Set owner-only permissions (0600) on secrets.

Generate a random token and TLS server certificate using your normal operator
PKI, record the certificate SHA-256 fingerprint through a trusted channel, then
start on loopback for local testing:

```sh
umask 077
openssl rand -hex 32 > /private/replica-gateway.token
python3 -m atlas.replica_gateway \
  --remotes /private/replica-remotes.json \
  --token-file /private/replica-gateway.token \
  --cert /private/server.pem --key /private/server.key \
  --bind 127.0.0.1 --port 8446
```

For a remote NewGPT phone, use a dedicated public IPv4 listener with
`--allow-network`, firewall it to expected client networks, require HTTPS and
pin the exact server certificate in NewGPT. Do not bind a wildcard address.
A bearer token without TLS pinning is not sufficient.

## Limits

Rclone's `--immutable` is not a transactional conditional-write operation.
The gateway serializes same-key operations within one process, verifies
existing data and verifies read-back, but this is not a distributed lock across
multiple gateway processes or hosts. Run one active gateway per namespace/root.
It is an operator-controlled Rclone bridge, not consensus, not an HA cluster,
and not evidence that configured remotes are physically independent.
No Rclone provider/cloud service is activated by installing this module.
