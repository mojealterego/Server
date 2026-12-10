# OMEGA MCP Server — implementation roadmap

**Date:** 2026-12-10  
**Repository:** `mojealterego/Server`  
**Branch policy:** `main` only; no branch creation; no deletion  
**Deployment target:** local/edge + Server/VPS (`both`)  
**Priority:** ecosystem integration, then acceleration  
**Status:** architecture baseline recorded; implementation NOT READY

## 1. Purpose and acceptance boundary

OMEGA MCP is the shared capability plane for the OMEGA ecosystem. It must expose explicitly registered, versioned and permission-scoped capabilities through MCP, while preserving the existing Server, OMEGA-X, NewGPT and OCAF contracts.

OMEGA MCP is not a replacement for:
- the existing OMEGA-X workload dispatcher, lease/fencing authority, CAS, replication, storage and recovery modules;
- the NewGPT Streamable HTTP MCP client/runtime;
- the NewGPT pinned HTTPS Replicated CAS Gateway contract;
- the separate OCAF TLS-bound RPC contract;
- the existing Termux node supervisor and Server/VPS services.

Adapters must call the existing typed interfaces. They must not infer endpoints, bypass gates, invoke arbitrary shell commands, or expose Rclone credentials and host storage paths.

The project is **not ready for device control** until the local Android USB/ADB bridge, the MCP tool surface, authentication, and device-level qualification have all passed their gates.

## 2. Device topology — phone to phone

The required topology is:

```text
ChatGPT / NewGPT client
        |
        | authenticated MCP / approved tool calls
        v
OMEGA MCP Router
        |
        +---- Server/VPS runtime
        |
        +---- local/edge runtime on Samsung Galaxy S24 Ultra
                    |
                    | Android UsbManager / USB Host
                    | ADB host protocol + user-approved RSA key
                    v
             USB-C / OTG cable
                    |
          +---------+----------+
          |                    |
     myPhone Fun 6 Lite    Android tablet 7.1
       managed device       managed device
```

The S24 Ultra is the controller. The myPhone Fun 6 Lite and the Android 7.1 tablet are managed devices. Additional devices may be enrolled later using the same device contract.

**Implementation boundary:** the USB host and ADB transport must be implemented in an Android component running on the S24 Ultra (inside NewGPT or a dedicated OMEGA Android companion). The Python Termux node is not a substitute for Android's USB Host API and must not be assumed to own the phone's USB host controller. The Android component must use the public USB Host API, obtain the platform USB permission, implement or embed a vetted ADB host transport, and perform the ADB RSA pairing/authorization flow. USB Host hardware support and the actual ADB USB interface must be probed on-device.

No root access is assumed. ADB authorization is not root. Bootloader unlock, flashing, partition writes, root operations and destructive user-data changes remain separate high-risk operations and are out of scope for the initial bridge.

## 3. System modules

### 3.1 MCP protocol server
- Official MCP SDK integration; one tool/resource/prompt registry.
- Streamable HTTP for network/Server/VPS connections.
- stdio for local process integration where a host launches the server.
- Compatibility tests for the modern MCP protocol and the legacy handshake era required by existing clients.
- Deterministic ordering of listed capabilities and stable tool schemas.
- Bounded request bodies, response sizes, concurrency and execution deadlines.

### 3.2 Capability and ecosystem registry
Every adapter has:
- stable capability ID and semantic version;
- provider and runtime location (local/edge/server);
- typed input/output schema;
- required scopes and risk class;
- idempotency and retry classification;
- deadline and payload limits;
- health state, provenance and supported contract versions.

Initial providers: Server, OMEGA-X, NewGPT CAS Gateway, OCAF, Knowledge & Projects, OmniCore and the S24 device bridge. A provider is visible only after a real adapter and its contract tests exist. No placeholder endpoint may be advertised as available.

### 3.3 Identity, authorization and audit
- TLS 1.3 for network transport; mTLS or a validated OAuth 2.1 bearer-token resource-server profile according to the owning integration contract.
- Distinct identities for user, client, edge node and managed device.
- Least-privilege scopes, per-tool authorization and device ownership binding.
- Explicit user approval for writes, app installation/removal, private data export and system changes.
- No arbitrary command execution exposed as a general MCP tool.
- Redaction of tokens, keys, payloads, personal data and file contents in logs.
- Revocation, replay protection, bounded request IDs and auditable approval decisions.

### 3.4 OMEGA Acceleration Engine
- bounded parallel reads and independent tool calls;
- batching and connection pooling;
- repository index keyed by commit/tree revision, invalidated on HEAD or diff change;
- cache keys include canonical arguments, authorization scope and source revision;
- no secrets in cache keys or telemetry;
- per-device serialization for state-changing operations;
- cancellation, deadlines, fairness and bounded queues;
- retries only for explicitly idempotent operations; never blindly retry an uncertain post-dispatch side effect;
- optional predictive prefetch is read-only and best-effort.

Acceleration is measured, not asserted. Record p50/p95/p99 latency, throughput, queue depth, CPU, RSS, cache hit rate, cancellation latency and error rate. No synthetic benchmark value may be reported as a physical measurement.

### 3.5 Local/edge and Server/VPS runtimes
- One versioned wire contract and adapter API.
- Local runtime owns USB and device sessions.
- Server/VPS runtime owns remote coordination, approved workloads and existing server services.
- Reconnect and offline queues are idempotent, bounded and scope-isolated.
- A disconnected device is marked unavailable; queued actions are not executed silently on reconnect.
- Device commands return explicit `SUCCESS`, `REJECTED`, `TIMEOUT`, `UNCERTAIN`, `DEVICE_OFFLINE` or `UNSUPPORTED` outcomes.

### 3.6 S24 USB/ADB Device Bridge
- USB enumeration and detach lifecycle through Android `UsbManager`.
- Device fingerprinting, product/vendor/interface checks and role validation.
- User-mediated Android USB permission and ADB RSA authorization.
- ADB transport handshake, bounded packet framing and timeouts.
- Multiple-device selection by stable device identity, never implicit first-device selection.
- Read-only inventory and diagnostics first.
- Allowlisted app lifecycle, file transfer and settings operations next.
- UI automation and sensitive operations only behind separate scopes and approvals.
- Per-command audit events, redaction and result verification.
- Disconnect recovery must not replay non-idempotent operations.

### 3.7 Android compatibility profiles
- S24 Ultra: controller profile; USB Host capability must be verified on the actual device.
- myPhone Fun 6 Lite: managed-device profile; discover Android version, build fingerprint, API level and supported ADB features rather than assuming them.
- Tablet Android 7.1: managed-device profile; API 25 compatibility, older platform behavior and missing APIs handled through capability negotiation.
- Future unknown tablet/device: generic discovery profile, no model-specific assumptions.

## 4. Preserved contracts and hard boundaries

| Existing component | Required treatment |
|---|---|
| NewGPT MCP client | Integrate through its existing Streamable HTTP client and current validation/approval path; verify exact supported protocol versions before enabling a feature. |
| NewGPT ↔ Server Replicated CAS Gateway | Preserve only the documented bounded `read` and `put-if-absent` operations for immutable CAS keys. No arbitrary Rclone, shell, list, delete or provider credential access. |
| OCAF TLS-bound RPC | Keep independent TLS 1.3, ALPN, mTLS, HMAC/signature, bounded TTL/JSON and uncertain-dispatch semantics. Do not tunnel arbitrary ADB operations through OCAF. |
| OMEGA-X workload contract | Preserve bounded IDs/scopes/payloads/deadlines/retries, stateful/stateless scope rules and idempotency epochs. Do not retry terminal or uncertain side effects automatically. |
| Existing Termux node | Reuse its supervisor, resource arbiter and health/readiness concepts. Do not claim that it provides USB Host/ADB merely because it runs on Android. |
| Server storage/replication | Keep existing authorities and policies; MCP is an adapter/control surface, not a second storage implementation. |

## 5. Ordered implementation gates

All gates below begin as **NOT_STARTED**. A documentation commit does not count as an implementation or test pass.

| Gate | Deliverable | Acceptance evidence | Initial status |
|---|---|---|---|
| OMC-00 | Source/contract audit and threat model | exact source SHAs, adapter map, non-regression list | AUDIT_BASELINE_RECORDED |
| OMC-01 | MCP protocol host | stdio + Streamable HTTP; modern and legacy interop tests | NOT_STARTED |
| OMC-02 | Registry and capability discovery | schema validation, deterministic listing, version negotiation | NOT_STARTED |
| OMC-03 | AuthN/AuthZ/audit | invalid token, revoked token, scope, replay, redaction tests | NOT_STARTED |
| OMC-04 | Server/Omega-X adapters | real existing contract calls, failure and idempotency tests | NOT_STARTED |
| OMC-05 | NewGPT CAS and OCAF adapters | contract-compatible integration tests; no boundary widening | NOT_STARTED |
| OMC-06 | Local/edge runtime | offline, reconnect, queue, cancellation and ownership simulations | NOT_STARTED |
| OMC-07 | S24 USB Host + ADB transport | real USB enumeration, RSA pairing, bounded protocol and detach tests | NOT_STARTED |
| OMC-08 | Device tools | per-command allowlists, approvals, rollback and verified outcomes | NOT_STARTED |
| OMC-09 | myPhone and tablet profiles | discovery and compatibility tests; Android 7.1 profile | NOT_STARTED |
| OMC-10 | Acceleration Engine | before/after benchmark with reproducible p50/p95/p99 and resource data | NOT_STARTED |
| OMC-11 | Ecosystem end-to-end | local+VPS, multi-device, security and fault-injection suite | NOT_STARTED |
| OMC-12 | Release qualification | clean install, upgrade/rollback, verified artifacts and evidence bundle | NOT_STARTED |

## 6. Required test matrix

- Protocol: initialize/discovery version negotiation, tools/resources/prompts listing, schema errors, malformed JSON-RPC, cancellation and oversized bodies.
- Security: missing/invalid/expired/revoked token, wrong audience, wrong scope, replay, path traversal, shell injection, log redaction and concurrent authorization changes.
- Registry: unknown provider, duplicate capability, incompatible version, unavailable adapter and stale health data.
- Workloads: bounded concurrency, deadline expiry, idempotent retry, non-idempotent no-retry, uncertain outcome, lease/fencing conflict and cancellation.
- Caching/indexing: revision invalidation, auth-scope separation, stale-result refusal, bounded eviction and no secret-bearing keys.
- Device bridge: USB detach during framing, permission denied, wrong device, unauthorized RSA key, malformed ADB packets, device offline, reboot, timeouts and multi-device ambiguity.
- Device safety: read-only discovery baseline; approval-required writes; backup/rollback checks; no command runs after disconnect or revoked approval.
- Performance: baseline and accelerated workload on the same fixtures, plus actual device measurements separately labelled DEVICE_RUN.
- Full regression: existing `bash tools/verify.sh` plus focused new tests. If the hosted environment cannot provide native USB/Android hardware, report SIM_PASS/LOCAL_PASS and leave DEVICE_NOT_RUN; never substitute a simulation for physical qualification.

## 7. Current audit snapshot

Inspected `main` at commit `7bc4b02c2b7d5a7c3eebd1f15515ec08b2f464de`.

Existing components include:
- `atlas/dispatch.py`, scheduler, workload optimization and fencing/authority modules;
- `atlas/replica_gateway.py` and the documented bounded NewGPT CAS gateway;
- `termux/omega_node.py`, node supervision, mobile transfer/qualification and diagnostics;
- VPS services and existing simulation/regression suites.

Not found in the repository tree or code search:
- an OMEGA MCP Server implementation;
- an MCP tool/resource/prompt registry;
- a phone-hosted USB/ADB bridge;
- an Android `UsbManager` controller module for the S24 Ultra.

Existing device scripts primarily operate inside Termux and support storage/diagnostic operations. They are not evidence of a phone-to-phone USB ADB host implementation.

## 8. Completion rule

OMEGA MCP Server is complete only when all required gates OMC-01 through OMC-12 have implementation evidence, focused tests and full regression evidence. Device control is not complete until OMC-07, OMC-08 and OMC-09 have real-device evidence. A successful documentation update, successful server process start, MCP Inspector listing, or simulated ADB peer alone is insufficient for release certification.

Do not create branches. Do not delete existing files. Do not report PASS without reproducible evidence.
