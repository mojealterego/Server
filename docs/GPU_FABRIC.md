# GPU Fabric — simulation-first admission

## Scope

`atlas/gpu_fabric.py` adds a read-only admission policy and `plan_with_gpu()` adapter to ATLAS resource placement. The adapter binds GPU admission to the exact compute node selected by `atlas.planner`; it blocks a GPU-required task when that node has no matching GPU, and does not silently send the task to another host. It validates observed GPU inventory, exact NVIDIA vGPU profile/mode compatibility, license activation/validity/seats, health, the full VRAM allocation required by the selected vGPU profile (not merely the job's minimum), and NUMA affinity. It returns a deterministic `READY` proposal or a fail-closed `BLOCKED` result. It never mutates devices, partitions GPUs, launches containers, changes drivers, contacts NVIDIA licensing, or provisions Hetzner infrastructure.

## NVIDIA profile source

The catalog is restricted to the NVIDIA RTX PRO 6000 Blackwell Server Edition profile family in the supplied *Virtual GPU Types Reference* (pp. 42–50):
- MIG Q profiles: `DC-4-96Q MIG`, `DC-2-48Q MIG`, `DC-4-48Q MIG`, `DC-4-32Q MIG`, `DC-1-24Q MIG`, `DC-2-24Q MIG`, `DC-4-24Q MIG`, `DC-2-16Q MIG`, `DC-1-12Q MIG`, `DC-2-12Q MIG`, `DC-1-8Q MIG`, `DC-1-6Q MIG`, `DC-1-4Q MIG`, `DC-1-3Q MIG`, `DC-1-2Q MIG`.
- Time-sliced Q profiles: `DC-96Q`, `DC-48Q`, `DC-32Q`, `DC-24Q`, `DC-16Q`, `DC-12Q`, `DC-8Q`, `DC-6Q`, `DC-4Q`, `DC-3Q`.
- Time-sliced B profiles: `DC-3B`, `DC-2B`; MIG B profiles: `DC-1-3B MIG`, `DC-1-2B MIG`.
- Q requires vWS. B requires vPC or vWS. The code does not infer a compatible host driver/hypervisor from a GPU model; the host tuple still needs separate NVIDIA release-matrix verification.

New inventory records may include the ATLAS node_id's unique per-node `cuda_device_index` matching the worker process's CUDA-visible enumeration. Legacy v1 records without that optional field remain admissible for existing planning consumers, but cannot authorize a CUDA model executor; the executor requires the explicit index. Each row represents one physical GPU resource with one selected homogeneous profile; for MIG, mig_profile identifies the NVIDIA instance layout. Mixed MIG profile layouts on one physical GPU are not modelled. MIG profiles require the exact matching MIG instance profile (for example `DC-4-96Q MIG` → `4g.96gb+gfx`). Time-sliced profiles cannot carry a MIG instance profile. A passthrough request is a separate mode and does not consume a vGPU license seat.


## NVIDIA RTX 6000 Ada profile family

The uploaded Virtual GPU Types Reference (pp. 72–76) separately documents the NVIDIA RTX 6000 Ada Q, B and A time-sliced profile families. They are **not** Blackwell MIG profiles:
- Q profiles (48Q down to 1Q) require vWS.
- B profiles (3B, 2B, 1B) require vPC or vWS.
- A profiles (48A down to 1A) require vApps.
- The profile table stores the **mixed-profile maximum vGPU count per physical GPU** as the conservative admission cap. This avoids applying the higher homogeneous-only limit to a mixed-profile workload.
- Ada's table is not inferred from Blackwell's MIG layout, and no Ada profile can claim a Blackwell MIG instance profile.

The Blackwell MIG entries separately record NVIDIA's documented maximum vGPU count per physical GPU for each profile. The inventory contract models one physical GPU with one homogeneous selected profile family at a time; it does not yet model mixed MIG profile layouts on a single physical GPU. active_vgpus is the current count for that selected profile on that physical GPU, not the number of vGPUs inside one MIG compute instance.

## License boundary

The uploaded NVIDIA entitlement certificate states RTX vWS Eval, quantity 128, 12 Dec 2026 through 12 Mar 2027. It proves entitlement, not activation. Inventory must report `state=ACTIVE` from an independently verified license-server observation before vGPU admission can return READY. PAKs, tokens, license-server secrets and customer identifiers are intentionally excluded from repository data and logs.

## NUMA and placement

GPU placement first binds to the ATLAS-selected `node_id`, then honors an explicit NUMA node requirement. This reflects NVIDIA's allocation guidance: keep VM CPU/memory locality aligned with the GPU's NUMA node and prefer the least-loaded eligible GPU. Current implementation validates operator/agent-supplied compatibility and topology observations; a SHA-256 pin is an integrity reference, not hardware attestation. It cannot independently prove PCIe topology, driver compatibility or hypervisor support.

## Hetzner and Coolify boundary

The uploaded Hetzner documentation describes data-center locations and networking, and the Coolify image as Ubuntu 24.04 with Docker/Coolify preinstalled. It does not establish that a standard Cloud VM has an NVIDIA GPU, supports PCI passthrough, or exposes NVIDIA vGPU/MIG. Therefore GPU capacity must be discovered from the actual host, not inferred from provider, server name, or Coolify presence. GPU-enabled Compose deployment remains disabled until a host capability probe, driver/runtime matrix and license activation are verified.

## Contract

Input schemas are strict and reject unknown keys, duplicate IDs or (when provided) duplicate CUDA-visible indices on one node, stale/future inventory, unverified host compatibility, unsupported GPU models, invalid driver version strings, mismatched mode/profile pairs, mismatched MIG instance profiles, per-physical-GPU vGPU caps, invalid license ranges and malformed resource counts. Candidate order is deterministic. The inventory digest binds the proposal to the exact observed input. The selected candidate returns the exact CUDA-visible device index so a local executor does not silently substitute `cuda:0`; the index is still an operator/agent observation, not PCIe hardware attestation. Passthrough is different: it checks only the job-declared VRAM floor because no vGPU profile allocation is created. The output is advisory admission only, not a reservation or attestation. `plan_with_gpu()` is not yet a runtime executor and does not reserve the GPU between planning and dispatch; the dispatch layer must revalidate before claim/start.

## Verification

Run:

```bash
python -m unittest discover -s tests -p test_gpu_fabric.py -v
python tools/verify.py
```

The tests use synthetic inventory and deterministic timestamps. Their status is LOCAL_PASS/SIM_PASS only; no physical GPU, hypervisor, license server, Hetzner server or Coolify deployment was contacted.


## NVIDIA vGPU software lifecycle and release support gate

The uploaded NVIDIA lifecycle documentation (updated 29 Oct 2026) defines FS, EFS, MS and EOSL:
- FS: full support, including features, bug fixes, security updates, performance improvements and new hypervisor/guest OS support.
- EFS: three years, with the same support scope as FS.
- MS: three years; maintenance fixes and security updates may continue, but no new features, no new major releases and no newly supported hypervisors/guest OS.
- EOSL: active software support ends.

GPU admission now requires separately verified lifecycle evidence: vGPU branch, lifecycle phase, lifecycle verification flag, hypervisor support state and SHA-256 reference to the source support matrix. `UNKNOWN`, unverified evidence, EOSL and withdrawn/unknown hypervisor support fail closed. MS can continue already-supported workloads, but requests explicitly requiring new features or new hypervisor support are blocked. Passthrough is not vGPU and does not consume this vGPU lifecycle gate.

The supplied *NVIDIA Virtual GPU Software What's New, Release 21.0-21.1* (dated 9 Dec 2026) records new hypervisor support in release 21.0 for Azure Local 12.2609.1003.7, Azure Local 12.2510 and OpenShift Virtualization 4.19–4.22; it also records withdrawal of Azure Local 12.2504 and OpenShift Virtualization 4.15–4.16. The withdrawn versions are also an explicit branch-scoped deny-list in the policy engine, so a contradictory externally supplied SUPPORTED flag cannot override those exact 21.0 withdrawals. Newly supported versions are recorded as release-note facts but are not automatically trusted as compatible for every GPU SKU. These are explicit release-note facts, not a complete compatibility matrix. The runtime must still obtain a verified matrix for the exact GPU SKU, host driver/vGPU Manager branch, hypervisor build and guest driver before setting `hypervisor_support=SUPPORTED`.

Evidence: *NVIDIA vGPU Software Lifecycle* (pp. 1–2), *Comparison of Software Support Phases* (p. 1), and *What's New, Release 21.0-21.1* (pp. 1–2).


## NVIDIA RTX 6000 Ada profile family

The supplied NVIDIA *Virtual GPU Types Reference* (pp. 72-76) defines a separate RTX 6000 Ada family with Q (virtual workstation), B (virtual desktop), and A (virtual applications) profiles. The product page (p. 7) specifies 48 GB GDDR6 ECC, 300 W, PCIe Gen 4 x16 and vGPU software support.

The catalog now includes:
- Q profiles: 48Q, 24Q, 16Q, 12Q, 8Q, 6Q, 4Q, 3Q, 2Q and 1Q; vWS required.
- B profiles: 3B, 2B and 1B; vPC or vWS required.
- A profiles: 48A, 24A, 16A, 12A, 8A, 6A, 4A, 3A, 2A and 1A; vApps required.

Ada profiles are time-sliced entries and cannot be paired with Blackwell MIG profile names. Capacity uses the lower of the homogeneous and mixed-profile maximum counts documented by NVIDIA, so the policy is conservative when profiles are mixed. Blackwell profile admission remains unchanged. This inventory policy does not prove that a particular Ada board, host driver or hypervisor is supported by a given vGPU branch; the exact tuple must still pass the existing lifecycle/support-matrix gate.

The SUMS category reference groups support into updates and enhancements, maintenance, and technical support. The phase catalogue additionally keeps knowledge-base self-help distinct: it remains available in MS and EOSL even when technical support and updates do not. SUPPORT_CAPABILITIES exposes this distinction for policy consumers.


## Universal Brain research preflight

See [Universal Brain integration boundary](UNIVERSAL_BRAIN.md). The preflight is local-only and does not execute inference, download weights or dispatch neural recordings. The model weights are CC BY-NC 4.0; commercial use is blocked. Ada Q/B/A profiles are catalogued separately from Blackwell MIG.
