# GPU Fabric — simulation-first admission

## Scope

`atlas/gpu_fabric.py` adds a read-only admission policy and `plan_with_gpu()` adapter to ATLAS resource placement. The adapter binds GPU admission to the exact compute node selected by `atlas.planner`; it blocks a GPU-required task when that node has no matching GPU, and does not silently send the task to another host. It validates observed GPU inventory, exact NVIDIA vGPU profile/mode compatibility, license activation/validity/seats, health, free VRAM and NUMA affinity. It returns a deterministic `READY` proposal or a fail-closed `BLOCKED` result. It never mutates devices, partitions GPUs, launches containers, changes drivers, contacts NVIDIA licensing, or provisions Hetzner infrastructure.

## NVIDIA profile source

The catalog is restricted to the NVIDIA RTX PRO 6000 Blackwell Server Edition profile family in the supplied *Virtual GPU Types Reference* (pp. 42–50):
- MIG Q profiles: `DC-4-96Q MIG`, `DC-2-48Q MIG`, `DC-4-48Q MIG`, `DC-4-32Q MIG`, `DC-1-24Q MIG`, `DC-2-24Q MIG`, `DC-4-24Q MIG`, `DC-2-16Q MIG`, `DC-1-12Q MIG`, `DC-2-12Q MIG`, `DC-1-8Q MIG`, `DC-1-6Q MIG`, `DC-1-4Q MIG`, `DC-1-3Q MIG`, `DC-1-2Q MIG`.
- Time-sliced Q profiles: `DC-96Q`, `DC-48Q`, `DC-32Q`, `DC-24Q`, `DC-16Q`, `DC-12Q`, `DC-8Q`, `DC-6Q`, `DC-4Q`, `DC-3Q`.
- Time-sliced B profiles: `DC-3B`, `DC-2B`; MIG B profiles: `DC-1-3B MIG`, `DC-1-2B MIG`.
- Q requires vWS. B requires vPC or vWS. The code does not infer a compatible host driver/hypervisor from a GPU model; the host tuple still needs separate NVIDIA release-matrix verification.

Each inventory row includes the ATLAS `node_id` and represents one schedulable GPU resource; in MIG mode it represents one MIG instance, not the entire physical GPU. MIG profiles require the exact matching MIG instance profile (for example `DC-4-96Q MIG` → `4g.96gb+gfx`). Time-sliced profiles cannot carry a MIG instance profile. A passthrough request is a separate mode and does not consume a vGPU license seat.

## License boundary

The uploaded NVIDIA entitlement certificate states RTX vWS Eval, quantity 128, 12 Dec 2026 through 12 Mar 2027. It proves entitlement, not activation. Inventory must report `state=ACTIVE` from an independently verified license-server observation before vGPU admission can return READY. PAKs, tokens, license-server secrets and customer identifiers are intentionally excluded from repository data and logs.

## NUMA and placement

GPU placement first binds to the ATLAS-selected `node_id`, then honors an explicit NUMA node requirement. This reflects NVIDIA's allocation guidance: keep VM CPU/memory locality aligned with the GPU's NUMA node and prefer the least-loaded eligible GPU. Current implementation validates operator/agent-supplied compatibility and topology observations; a SHA-256 pin is an integrity reference, not hardware attestation. It cannot independently prove PCIe topology, driver compatibility or hypervisor support.

## Hetzner and Coolify boundary

The uploaded Hetzner documentation describes data-center locations and networking, and the Coolify image as Ubuntu 24.04 with Docker/Coolify preinstalled. It does not establish that a standard Cloud VM has an NVIDIA GPU, supports PCI passthrough, or exposes NVIDIA vGPU/MIG. Therefore GPU capacity must be discovered from the actual host, not inferred from provider, server name, or Coolify presence. GPU-enabled Compose deployment remains disabled until a host capability probe, driver/runtime matrix and license activation are verified.

## Contract

Input schemas are strict and reject unknown keys, duplicate IDs, stale/future inventory, unverified host compatibility, unsupported GPU models, invalid driver version strings, mismatched mode/profile pairs, mismatched MIG instance profiles, invalid license ranges and malformed resource counts. Candidate order is deterministic. The inventory digest binds the proposal to the exact observed input. The output is advisory admission only, not a reservation or attestation. `plan_with_gpu()` is not yet a runtime executor and does not reserve the GPU between planning and dispatch; the dispatch layer must revalidate before claim/start. `plan_with_gpu()` is not yet a runtime executor and does not reserve the GPU between planning and dispatch; the dispatch layer must revalidate before claim/start.

## Verification

Run:

```bash
python -m unittest discover -s tests -p test_gpu_fabric.py -v
python tools/verify.py
```

The tests use synthetic inventory and deterministic timestamps. Their status is LOCAL_PASS/SIM_PASS only; no physical GPU, hypervisor, license server, Hetzner server or Coolify deployment was contacted.
