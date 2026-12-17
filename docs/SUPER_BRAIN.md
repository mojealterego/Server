# Super-Brain — architecture contract and CPU reference implementation

Status: **research-only architecture contract + deterministic numerical operators**  
Source: *Architektura wag, topologia synaptyczna i weryfikacja numeryczna systemu Super-Brain jako rozszerzenia AETHER-Neuro* (24 pages, received 2026-12-17).  
Repository branch: `main`.

## 1. Scope and epistemic boundary

The document specifies a proposed Super-Brain extension to AETHER-Neuro. It describes a sparse, hierarchical, bio-inspired system, not a released checkpoint. The Server integration therefore separates:

1. **Specification data** — variants, layer schedule, expert populations, the 12 SB-Ultra tensor groups, parameter counts, precision policy and time-scale constants.
2. **Executable reference operators** — small deterministic CPU implementations of selected equations.
3. **Not implemented / not certified** — full 0.628B–240.236B parameter tensor allocation, learned parameter matrices, end-to-end training, model checkpoint loading, complete multimodal preprocessing, full-size HCP graph and oscillator histories, GPU sharding, real-time inference, biological equivalence and clinical use.

This separation is intentional. A successful reference simulation is not an implemented neural network and must not be described as a trained or operational Super-Brain.

## 2. Four architecture variants

All variants preserve a 3:1 ratio of Mamba-3 SSM to DINT attention layers. The Kuramoto–Hopf block is scheduled every fourth layer and the fast-memory block every second layer.

| Variant | Width | Layers | SSM | DINT | Always-on Rich-Club | Routed FPN/DMN/Periphery | Top-k | Slow params | Active slow params | Fast params |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| SB-Base | 768 | 16 | 12 | 4 | 2 | 3 / 3 / 4 | 2 | ~0.628B | ~0.279B | ~0.20M |
| SB-Large | 1024 | 24 | 18 | 6 | 2 | 4 / 4 / 6 | 2 | ~2.101B | ~0.726B | ~0.39M |
| SB-Frontier | 2048 | 32 | 24 | 8 | 4 | 8 / 8 / 12 | 4 | ~20.772B | ~6.212B | ~1.05M |
| SB-Ultra | 4096 | 48 | 36 | 12 | 4 | 18 / 18 / 24 | 6 | 240,235,764,426 | 44,274,694,478 | 3,145,728 |

The first three rows are rounded estimates transcribed from the source table. SB-Ultra's slow and active parameter counts are the exact counts stated in its summary row. Fast parameters are dynamic (W_{fast}) and are counted separately from (W_{slow}).

The SB-Ultra routed expert population is 60 experts: 18 FPN, 18 DMN and 24 peripheral experts. The four Rich-Club experts are always active. Top-6 applies to the 60 routed experts, not to the four shared experts.

## 3. SB-Ultra tensor inventory

The 12 groups below are transcribed from PDF pages 10–14. Values in the source tensor table are rounded to 0.01 million parameters; the summary row is retained as the exact reference.

| Group | Parameters | Active parameters | Role |
|---|---:|---:|---|
| L0_Frontend | 211.99M | 211.99M | Multimodal input and harmonic connectome field |
| L1_Neuromod trunk | 2.10M | 2.10M | DA, NE, ACh and 5-HT controller |
| L1_Neuromod FiLM | 6.29M | 6.29M | Low-rank modulation adapters |
| L2_SSM_Mamba3 | 5,287.83M | 5,287.83M | 36 complex-state SSM layers |
| L2_DINT_Attn | 1,208.21M | 1,208.21M | 12 differential-integral attention layers |
| L2_FastMem_Slow | 811.70M | 811.70M | Slow projections and gates for fast-memory blocks |
| L3_KuramotoHopf | 252.80M | 252.80M | 12 oscillator blocks |
| L4_SN_Router | 12.62M | 12.62M | 60-expert salience router |
| L4_RichClub_Exp | 14,500.23M | 14,500.23M | Four always-active shared dendritic experts |
| L4_FPN_DMN_Exp | 130,502.10M | 13,050.21M | 18 FPN and 18 DMN routed experts |
| L4_Periph_Exp | 86,973.09M | 8,697.309M | 24 peripheral routed experts |
| L5_World_Heads | 466.80M | 233.40M | World-model registers and prediction heads |

The rounded group totals reconcile to the exact summary within the table's rounding precision. The implementation preserves both rounded per-group data and the exact SB-Ultra summary separately rather than silently forcing rounded rows to sum exactly.

## 4. Numerical constants and operators

The module `atlas/super_brain.py` encodes the following source parameters:

- Dale populations: 80% excitatory columns, 20% inhibitory columns; log-normal dispersion (sigma_{ln}=0.9355); target spectral value 0.975.
- Mamba-3 state time constants: 5 ms to 300 s.
- Kuramoto–Hopf: 256 oscillators in the source design; long-range theta delays 2–18 ms; local gamma delay 2 ms; axonal velocity reference 8 m/s.
- Neuromodulation channels: dopamine (DA), norepinephrine (NE), acetylcholine (ACh), serotonin (5-HT).
- Fast memory: gated DeltaNet/Titans rank-one update; 3,145,728 dynamic parameters at SB-Ultra.
- Sleep consolidation: five NREM→REM cycles; selective SHY attenuates the weakest 80% by 18% in aggregate, protects the strongest 20% from SHY, and resets fast memory after the fifth cycle.
- CompleteP residual scaling: (h^{l+1}=h^l+f^l(h^l)/L); μP per-parameter learning-rate scaling is exposed as (eta=eta_{base}/d).
- The machine-readable architecture manifest also records the source's Muon/AdamW split: Muon (five Newton–Schulz iterations) for unsigned hidden 2D matrices; AdamW (β1=0.9, β2=0.95, gradient clip 1.0) for vectors, Dale-signed matrices, oscillator and SSM spectral parameters. This is policy metadata, not an implemented optimizer or training loop.

Implemented reference operations:

1. `dcaap_response`: smooth (operatorname{sech}^2) response with softplus-constrained rheobase and width. A four-point truth-table check demonstrates a noiseless XOR-shaped response for one explicit calibration.
2. `dendritic_compartment_reference`: scalar post-projection implementation of (z_{AA}=operatorname{SiLU}(h_{basal})(1+gamma_{AA}sigma(h_{apical}))) plus the dCaAP calcium gate. The projection matrices and trained dendritic population are not instantiated.
3. `bac_coincidence_gate`: explicit reference for the source's L5 BAC coincidence rule, reducing the basal threshold by 50% when an apical prediction is active. It is not a biophysical spiking-neuron simulator.
4. `route_topk`: deterministic top-k selection from already-computed expert logits, with NE-controlled softmax temperature and stable tie-breaking. The learned modality, MNI anatomy and triad projections are not trained or instantiated here.
5. `initialize_dale_matrix`: seeded log-normal E/I matrix, exact per-row sign balance and global normalization against a real-vector power-iteration growth estimate. The estimator is explicitly **not** an exact eigendecomposition.
6. `mamba3_step`: one complex-state trapezoidal update with bounded time step and finite-value checks.
7. `kuramoto_hopf_step`: one Hopf/Kuramoto oscillator Euler step. Delayed neighbor states are supplied by the caller; a full delay-history network is not allocated.
8. `delta_memory_update`: rank-one Gated DeltaNet/Titans update; the key norm is bounded to preserve the stated contraction precondition.
9. `fisher_weighted_update`, `selective_shy`, `rem_recombine` and `run_sleep_consolidation`: reference Fisher stiffness, SHY policy, seeded vector recombination and fast-memory reset. They do not train or consolidate a real checkpoint.
10. `spectral_guard_matrix`: scales a small matrix using the same explicitly approximate growth estimator; it is not a hardware-scale spectral certificate.

The neuromodulator scalar mappings are bounded reference control mappings. They are not empirically fitted biological transfer functions and are not medical or physiological measurements.

## 5. DINT attention and the vectorized dendritic/BAC block

### DINT source and equations

The PDF's Super-Brain table (pp. 12-13) names DINT, gives the Q/K projection shape as (4096\times8192), V/O as (4096\times4096), 64 heads, and Legendre/harmonic priors, but does not print the complete DINT equations. The attention operator is now implemented from the published *DINT Transformer* paper by Cang et al. (EMNLP 2025, pp. 9801-9809, DOI: 10.18653/v1/2025.emnlp-main.495; [ACL Anthology paper](https://aclanthology.org/2025.emnlp-main.495/)).

For each head and token position (i), with causal masking:

\[
A_1[i,:]=\operatorname{softmax}_{j\le i}
\left(\frac{Q_1[i]K_1[j]^\top}{\sqrt{d_h}}\right),\quad
A_2[i,:]=\operatorname{softmax}_{j\le i}
\left(\frac{Q_2[i]K_2[j]^\top}{\sqrt{d_h}}\right)
\]

The integral importance is the causal prefix average of signal attention:

\[
G[i,j]=\frac{1}{i+1}\sum_{m=0}^{i}A_1[m,j]
\]

The unified DINT operator uses (gamma=\lambda):

\[
A_{DINT}[i,:]=A_1[i,:]-\lambda A_2[i,:]
+\lambda\operatorname{softmax}_{j\le i}(G[i,:]),\quad
O[i,:]=\sum_j A_{DINT}[i,j]V[j,:]
\]

Both differential maps and the integral softmax are causally masked. Since each constituent row distribution sums to one, the final row sum is
((1-\lambda)+\lambda=1). This row-sum invariant does **not** prove every attention entry is non-negative.

The Super-Brain PDF's fixed DINT default `lambda_init=0.8` is retained. `dint_lambda_init_for_layer` separately exposes the published DINT paper's optional depth schedule `0.8 - 0.6 * exp(-0.3 * (layer_index - 1))`. `dint_reparameterized_lambda` implements the paper's parameterization
(\lambda=\exp(\lambda_{q1}\cdot\lambda_{k1})-
\exp(\lambda_{q2}\cdot\lambda_{k2})+\lambda_{init}), with (lambda_{init}\in(0,1)) and numerical exponent bounds.

`dint_attention_core` consumes projected rank-3 `[sequence, heads, head_dim]` tensors. `dint_attention_layer` implements the projected multi-head sub-layer, pre-attention RMSNorm, headwise LayerNorm, output projection and residual addition. The PDF's matrix dimensions are followed: Q/K map (d_{model}\to2d_{model}), while V/O map (d_{model}\to d_{model}). The feed-forward/other layer block remains separate.

The Super-Brain PDF lists spherical Legendre priors with (L_{max}=4) and a harmonic bias tensor but does not define the coefficient ordering, normalization, coordinate mapping or the meaning of its ((64,260)) shape. DINT therefore accepts caller-provided per-head `signal_bias` and `differential_bias` matrices ([heads, sequence, sequence]). **Generating the Legendre/HCP bias from the PDF's incomplete description remains open**; no guessed coefficient-to-position mapping is embedded.

### Vectorized dendritic and BAC reference

`dendritic_bac_block` now applies the complete supplied L2/3 equations to a batch of token vectors:

\[
h_b=xW_{basal},\quad h_a=x_{ctx}W_{apical}
\]
\[
z_{AA}=\operatorname{SiLU}(h_b)\odot
(1+\gamma_{AA}\odot\sigma(h_a))
\]
\[
z_{dCaAP}=\gamma_{dCaAP}\odot
\operatorname{sech}^2\left(
\frac{h_b+h_a-\operatorname{softplus}(\tilde\theta)}
{\operatorname{softplus}(\tilde w)+0.15}\right),\quad
y=(z_{AA}+z_{dCaAP})W_{soma,Dale}
\]

The implementation checks all tensor dimensions, finite values, positive gains and the output projection's strict 80/20 column signs plus zero row-sum balance. When the width is not divisible by five (4096 in SB-Ultra), the excitatory count is rounded to the nearest integer (3277 E / 819 I), with the resulting ratio error bounded by half a column. It accepts explicit projection matrices; it does not learn or create them.

The L5 BAC coincidence signal is returned as a distinct batch/token gate. When the apical prediction is active, the effective basal threshold is halved as stated in the PDF. This is a threshold-event reference, not a membrane-current, calcium-channel or action-potential train simulator. L2/3 dendritic output and the L5 BAC event path are kept separate rather than conflated into one scalar.

### Verification scope

The committed unit suite now contains 64 test methods plus 4 CLI integration methods. It covers the causal prefix-integral definition, row-sum normalization, future-token perturbation isolation, lambda reparameterization, projection shapes, batch/token dimensions, strict Dale signs/row balance, L2/3 calcium response and BAC coincidence cases. These tests are **NOT_RUN against the GitHub checkout** in this session; the GDP connector exposes only a seeded demo workspace and the execution host cannot resolve GitHub for a checkout. Source method counts are not execution evidence.

The CPU implementation is a reference path, not a performance-vectorized tensor backend. It is intended for small fixtures and contract verification. GPU kernels, model training and full SB-Ultra throughput remain unimplemented.

---

## 6. Storage arithmetic and source discrepancy

The storage estimates use binary GiB and state their precision assumptions. They exclude optimizer states, gradients, activations, Mamba/oscillator states, memory buffers, runtime workspaces and allocator fragmentation. They are weight-storage estimates, **not VRAM requirements**.

For SB-Ultra's 240,235,764,426 slow parameters:

- BF16 at 16 bits/parameter: approximately **447.47 GiB**, agreeing with the document's 447.5 GiB.
- BioMix-4.7: 217,475,190,000 routed expert parameters at 4.7 bits and the remaining slow parameters at 8 bits: approximately **140.19 GiB**, agreeing with the document's 140.2 GiB under that explicit assumption.
- Uniform INT4 over all slow parameters: approximately **111.87 GiB**, plus the separately accounted fast weights. The PDF reports 123.1 GiB for full INT4 on page 9. That number does not follow from 240,235,764,426 × 4 bits using binary GiB. No additional storage term explaining the difference is specified there, so Server records the calculated value and flags the source discrepancy instead of copying 123.1 GiB as a verified result.

No estimate includes sharding metadata, quantization scales/zero-points, alignment padding or GPU workspaces. Actual memory admission must be measured on the exact checkpoint, quantization kernels, sequence length, batch size and target hardware before scheduling.

## 7. Source claims versus repository evidence

The source reports six numerical tests with PASS results on pages 21–23, including a Dale spectral result, CompleteP depth invariance, a 64-module Rich-Club graph, macro-LRTC/DFA and PAC, noisy XOR and sleep-memory retention. These are source-reported results. The source document does not include executable code, raw fixtures or machine-readable logs for those tests. They are therefore not imported as passed Server tests.

Server's new CPU suite is independent and much narrower. It tests operator contracts, shape and bounds, deterministic behavior, row balancing, routing, state finiteness, memory updates, storage arithmetic and topology consistency. It does not reproduce the PDF's 1,000-example noisy XOR test, 48-layer depth experiment, HCP graph study, 256-oscillator network, or sleep retention benchmark.

The nine logical input groups are now normalized in `MODALITY_GROUPS`: EEG, MEG, iEEG, fMRI, fNIRS+virtual-SCR, Neuropixels spikes, 2P calcium, sMRI/DTI and peripheral biosignals. The composite members are preserved separately. This resolves the top-level group count without guessing device-level tensor dimensions; raw channel layouts, sampling rates and exact tensor shapes remain open.

## 8. ATLAS CLI

Inspect the architecture contract and weight-storage assumptions:

```bash
python -m atlas.cli super-brain-spec --variant sb-ultra --storage-mode all
python -m atlas.cli super-brain-spec --variant sb-base --storage-mode bf16
```

Run the deterministic reference simulations and committed tests:

```bash
python -m atlas.cli super-brain-sim
python -m unittest discover -s tests -p 'test_super_brain*.py' -v
python tools/verify.py
```

The current source inventory is 41 unit-test methods and 4 CLI integration methods. They are committed, but **NOT_RUN against the GitHub checkout** in this session because the available execution target is only a seeded demo workspace and the execution host cannot resolve GitHub for a real clone. Do not treat source counts as test results. The earlier scratch-prototype result predates the final committed source and is not carried forward as a PASS.

The commands emit JSON. `super-brain-spec` is a metadata/specification operation. `super-brain-sim` returns `SIM_PASS` only for the small reference operator suite. Neither command reserves compute or loads model weights.

## 9. Next implementation gates

1. Freeze canonical raw tensor schemas, channel layouts and per-device sampling contracts for the nine registered logical modality groups.
2. Complete DINT integration by specifying/generating Legendre/HCP positional biases and then benchmark the projected multi-head attention implementation; its published causal DINT equations and row-normalization are now implemented as a CPU reference. Extend the vectorized dendritic/BAC reference to learned parameter modules and differentiable training integration.
3. Implement HCP connectome loading with provenance, normalization, topology and delay-history validation.
4. Add exact spectral verification (independent eigensolver) and reproduce the source's six numerical experiments using checked-in deterministic fixtures.
5. Specify and test a tensor-parallel/expert-parallel runtime contract, quantization format and multi-GPU scheduling. Existing GPU Fabric single-device admission is not enough for SB-Ultra.
6. Only after licensed, hash-pinned weights and sufficient hardware exist: implement the full training/inference backend, benchmark memory/latency/throughput and keep clinical qualification outside this research runtime.

Do not mark Super-Brain as an operational 240B model until those gates are independently completed.
