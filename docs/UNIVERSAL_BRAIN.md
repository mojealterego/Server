# Universal Brain Model integration boundary

## What the supplied project actually is

The official Meta FAIR repository in the uploaded archive is a research foundation model for **recorded human brain signals** across EEG, MEG, intracranial EEG (iEEG), fMRI and fNIRS. It uses modality-specific tokenizers/input projections and a shared transformer encoder. It is not a conversational language model, a general reasoning engine, or a software replacement for a human brain.

The supplied paper reports pretraining on 113.1k hours from 526 public studies and 38.1k subjects, and a NeuralBench expansion with 74 distinct tasks across 132 task-device pairs and 99 public datasets. The public model release lists four downloadable checkpoint sizes: xtiny (1.6M encoder parameters), tiny (5.3M), small (21M) and base (85M). The 308M large variant is described in the paper/repository but is not part of the released checkpoint set in the supplied code snapshot.

## Server module

`atlas/neuro_model.py` is an **offline admission and checkpoint-integrity preflight only**. It:
- admits only the five documented modalities and their declared sample rates/window lengths;
- admits the released xtiny/tiny/small/base checkpoint families, not the unreleased large checkpoint;
- requires a locally present `config.json` and `model.safetensors` bundle, pinned to a 40-character model revision and a SHA-256 manifest;
- requires an aggregate-only target validation report bound to model revision/modality/size, dataset fingerprint, split-manifest fingerprint, evaluation-code fingerprint, split unit/counts, pseudonymized per-unit SHA-256 values, held-out test set, verified non-overlapping splits and a metric value passing its threshold; the report itself is pinned by canonical SHA-256;
- verifies regular files, single hard-link count, no symlink path components using directory-FD traversal, bounded sizes and no group/world-writable checkpoint files;
- requires local-only processing, no automatic network fetch, no remote dispatch, no raw neural data export, no diagnostic output and a research/benchmark purpose;
- blocks commercial use of the supplied CC BY-NC 4.0 weights.

The model code is MIT-licensed; the published weights are CC BY-NC 4.0. That distinction is deliberate. The preflight does not silently treat an MIT code license as a commercial weight license. The checkpoint hash is an operator integrity pin, not a Meta signature or proof of provenance. Existing ATLAS model-catalog entries must also match the verified checkpoint byte count and SHA-256 before placement.

## Modality input contract

The values below come directly from the supplied official README's expected-input table and per-device tokenizer/processor configuration.

| Modality | Sampling | Window | Documented preprocessing |
|---|---:|---:|---|
| EEG | 200 Hz | 8 s | 0.1-75 Hz band-pass; 50/60 Hz notch; robust scaling clipped at ±20 |
| MEG | 200 Hz | 8 s | Same filters/scaling as EEG; MNI305 position/direction and magnetometer/gradiometer type |
| iEEG | 500 Hz | 8 s | 0.1-200 Hz band-pass; 50/60 Hz notch; robust scaling clipped at ±20; head-frame coordinates × 4.348 |
| fMRI | 1 Hz | 16 s | Detrended fs_LR 91k grayordinates; z-scored per grayordinate; 5 s after stimulus window |
| fNIRS | 5 Hz | 16 s | HbO/HbR consecutive channels; 0.01-0.5 Hz band-pass; robust scaling clipped at ±5; pairs closer than 15 mm dropped |

The preflight validates declared metadata and the aggregate validation report; it does not inspect or transform recordings. It does not estimate VRAM/RAM: those floors are operator-declared so this repository does not invent memory guarantees. It also requires a target-population/device/task validation report containing dataset/code fingerprints and pseudonymized split-unit digests, plus a SHA-256 pin of the operator validation record; that pin is evidence tracking, not third-party validation or remote attestation.

## Safety and execution boundary

No Universal Brain checkpoint weights are included in the uploaded source archive. The code package has broad Python 3.12+ neuroscience dependencies; this repository does not vendor them or install them automatically. The official loader may download Hugging Face weights on first use; Server deliberately does not call it from the preflight.

The `neuro-run` parent process binds relative input/output paths to the caller's current working directory before changing the child process working directory to the repository root. Absolute paths are preserved. It resolves and verifies the `unshare` binary before launch: the resolved file and its parent directory must be root/current-user owned and not group/world writable; the file must be regular, executable, single-link and have no special permission bits. Invalid or missing launchers fail closed. The child environment is allowlisted; cloud/Hugging Face tokens and proxy variables are not passed. Before model imports, HOME/TMPDIR/XDG_CACHE_HOME are redirected into the request's private scratch directory so raw files or derived cache data are not written into a shared user cache. PATH is reduced to absolute existing directories owned by root/current user and not group/world writable; unsafe components are discarded. LD_LIBRARY_PATH is stricter: any unsafe component blocks execution.

The ATLAS adapter proposes a local-only placement using the `universal-brain` capability and matching checkpoint model ID. CUDA placement additionally requires same-node NVIDIA GPU admission through GPU Fabric, including the CUDA-visible device index. The proposal is advisory and does not reserve RAM/VRAM. The runner compares node RAM/disk declarations with live `/proc`/cgroup RAM availability and output-volume free space, and checks current CUDA free memory, but it does not reserve those resources or impose a hard cgroup limit. The distributed dispatch contract continues to reject `local_only`; neural data never enters the remote worker. A separate local runner is now exposed as `python -m atlas.cli neuro-run`. It starts the worker under `unshare --net`, verifies that its network namespace differs from PID 1, forces Hugging Face offline mode, requires an ATLAS local placement plan, and for CUDA requires the same-node GPU Fabric inventory/request. It also checks live RAM and disk availability against the selected local node's declaration before creating the snapshot. It snapshots a private recording, calls the official `load_processor` and `load_encoder` against the local checkpoint, moves all tensor inputs to the exact selected `cuda:N` device before inference, and stores only mean token embeddings in a private, no-overwrite NPZ archive. If Linux network namespaces are unavailable, execution fails closed. This local runner has synthetic tests only until the model dependencies and a real checkpoint are available on a local host.

The paper reports 113.1k hours from 526 public studies and 38.1k subjects; NeuralBench covers 74 distinct tasks, 132 task-device pairs and 99 public datasets. This is a research benchmark corpus, not evidence that the model is validated for every target population or device. The model card explicitly excludes clinical diagnosis, clinical monitoring, decisions about individuals, inferring traits/mental states/health, and use without validation on the target population, device and task. Server therefore requires a pinned validation record and refuses clinical monitoring, individual decisions, sensitive inference and diagnostic-output requests. This does not turn a successful preflight into clinical validation.

## Source separation

The uploaded `universal-brain-main.zip` contains the official Meta FAIR code release and README. The separate `universal-brain-model-main.zip` contains third-party essays and a custom license, not the official Meta implementation or checkpoint code. Its resonance/consciousness terminology and proposed proprietary mechanisms are not treated as Meta model facts and are not imported into Server.

The uploaded *Algorithms and Numerical Methods | Research* PDF is a research-topic/index page listing diverse NVIDIA publications. It does not identify a single algorithm or provide an implementation contract for Server, so no unrelated algorithm was copied into this integration.

## Verification

Run the local-only placement path through the existing ATLAS CLI (all JSON inputs must be current-user-owned and mode 0600 or stricter; checkpoint files must be current-user-owned; checkpoint directory mode 0700). The validation report can be up to 32 MiB because it carries hashed unit identifiers:

```bash
python -m atlas.cli neuro-plan --job job.json --manifest checkpoint-manifest.json --checkpoint-dir ./checkpoint --validation-report target-validation.json --nodes nodes.json --model-catalog model-catalog.json
```

For CUDA, add `--gpu-inventory inventory.json --gpu-request request.json --now UNIX_TIMESTAMP`; all three are required together. The GPU request is bound to the ATLAS-selected local node. This still returns an advisory plan only; it does not reserve the GPU or run the encoder.

Run the complete repository verification on the target Linux host with `python tools/verify.py`. This performs unittest discovery across the repository, Python compile checks and the established deterministic simulation gates; it does not claim physical GPU/Android/VPS qualification.

Run a local embedding job in a fresh Linux network namespace:

```bash
python -m atlas.cli neuro-run --job job.json --manifest checkpoint-manifest.json --checkpoint-dir ./checkpoint --validation-report target-validation.json --execution execution.json --nodes nodes.json --model-catalog model-catalog.json --output-dir ./private-results --timeout 1800
```

All JSON request, manifest, report, node, catalog and execution files must have owner-only permissions (0600 or stricter); the runner refuses group/world-readable JSON. Create them with `umask 077` or explicitly `chmod 600`.

The `execution.json` schema is `omega.universal_brain.execution.v1` and contains exactly `request_id`, the selected local `node_id`, an absolute `recording_path`, and an ascending `window_starts_s` list whose length equals `num_windows`. `nodes.json` must advertise that same node as `trust=local`, capability `universal-brain`, and the matching `universal-brain-<size>` checkpoint alias; the model catalogue is extended in memory from the verified checkpoint. For CUDA, add `--gpu-inventory inventory.json --gpu-request request.json`; both are mandatory together and pass through GPU Fabric on the selected node. Supported single-file formats are EEG/MEG/iEEG `.fif`, `.edf`, `.bdf`; fMRI `.dtseries.nii`; fNIRS `.snirf`, `.csv`, `.txt`. The source recording must be owner-only mode 0600 (or stricter), single-link, regular and at most 4 GiB. The output directory must be owner-only and owner-writable/searchable (normally mode 0700). The runner also keeps a persistent hidden per-request lock file in that directory; `flock` prevents two live processes with the same request ID from running concurrently, and the lock is automatically released when the process exits. Results are not uploaded or added to the CAS. The official Meta processor also supports NIRx fNIRS `.hdr` input, but this runner deliberately rejects it for now: NIRx header files can reference companion data files, and the current snapshot implementation only copies one regular file. It will remain blocked until a sidecar manifest/copy contract and tests cover the complete NIRx file set. The command requires Linux `unshare --net`; it does not fall back to shared-network execution.

Install the official Python package in a dedicated Python 3.12+ environment before the offline run: `pip install -r requirements-universal-brain.txt`. Install the PyTorch CPU/CUDA build appropriate to the target separately; the optional requirements file pins the official Universal Brain package to version 0.1.1. The executor checks the installed distribution metadata and refuses any other version; the exact version is recorded in the embedding metadata. The runtime never downloads a model; both checkpoint files must already exist and pass the pinned manifest check.

Run the focused offline policy tests:

```bash
python -m unittest discover -s tests -p 'test_neuro_model.py' -v
python -m unittest discover -s tests -p 'test_gpu_fabric.py' -v
```

These 68 tests verify admission, aggregate validation report matching/leakage controls, malformed inputs, symlink rejection, manifest integrity, local-only placement proposals, fake-runtime executor behavior, output privacy, resource gates, CUDA device binding, namespace launcher validation, sanitized child environment and license/privacy gates using synthetic files. They are committed but NOT_RUN in this environment. They do not prove compatibility with installed PyTorch, MNE/NeuroSet, physical CUDA hardware or a real checkpoint. They are not model inference or hardware measurements.


## Research evidence and compute boundary

The paper's model card reports 113.1k hours, 526 studies and 38.1k subjects. NeuralBench comprises 74 distinct tasks, 132 task-device pairs and 99 public datasets. The paper also reports the evaluated model's large pretraining run at about 590 GPU-hours on 8 H100 GPUs. That figure describes pretraining compute, **not an inference minimum or a VRAM sizing recommendation**. The preflight deliberately leaves RAM/VRAM admission as explicit operator-declared bounds until the exact released checkpoint, input shapes, batch size and target hardware are benchmarked.

The paper's encoder output is one embedding per brain token, adapted to downstream research tasks by a probe/fine-tuning strategy. This is not a conversational response model.
