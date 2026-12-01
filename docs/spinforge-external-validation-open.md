# Independent comparison: local relaxation and two-site exchange

The second QuTiP comparison passed **82 of 82 checks on its first numerical
attempt**. A fresh coherent subject run also passed the original 51 checks
against the original independent QuTiP outputs. The original coherent
protocol, witness and failed-attempt history remain unchanged.

This stage has its own prospective
[`open_protocol-v1.json`](../tools/validation/spinforge_external/open_protocol-v1.json),
SHA-256 `0662e4ba7099efa3adb0df54d15990ffca1c0b12345b35f62e06e98edb208580`.
The [pre-run freeze](spinforge-external-fixtures/open-v1/freeze-before-run-v1.json)
pins the protocol, independent runners, comparison code and subject modules
before either new simulation was executed. It also identifies the core
author's earlier analytical protocol, SHA-256
`8803af2a6929f4b18e39e59676140e678900110aff61aad33111938e519a50c5`.
No gates, cases, signs, offsets, initial populations, phases or scales were
changed after the outputs were observed. There were no numerical retries.

## Distinct physical representations

SpinForge evolves traceless high-temperature spin deviations, using explicit
site blocks for exchange. The external process instead constructs positive,
normalized physical density matrices with QuTiP:
`rho = identity/2 + 0.2*deviation`. For two sites it uses an actual two-level
site Hilbert-space label, so each physical diagonal block is
`rho_site = p_site*identity/2 + 0.2*site_deviation`.

Its Hamiltonian is `|A><A| ⊗ HA + |B><B| ⊗ HB`. Exchange is implemented by
QuTiP collapse operators `sqrt(kAB)|B><A| ⊗ identity` and
`sqrt(kBA)|A><B| ⊗ identity`. The spin relaxation collapse operators are
`I+ / sqrt(2T1)`, `I- / sqrt(2T1)`, and
`sqrt[2(1/T2 - 1/(2T1))] Iz`, tensored with the site identity when needed.
This independently realizes spin-preserving stochastic jumps rather than
reconstructing or reusing SpinForge's vectorization or Liouvillian blocks.
The initial site populations are deliberately unequal in the exchange case.
No site coherences are initially present; the declared Hamiltonian and jumps
preserve this classical block-diagonal subspace.

QuTiP propagates with its density-matrix `mesolve` ODE solver, `vern9`,
`atol=1e-14`, `rtol=1e-13`, `nsteps=100000`, and
`normalize_output=False`. Ideal pulses use QuTiP `Qobj.expm`. Finite RF and
relaxation act simultaneously in the same generator. The normalized complex
signal is `Tr[rho (Ix+iIy)] / (0.2*Tr[Ix²])` with the declared receiver phase.
The identity contributes zero signal. The 0.2 factor is a frozen physical
initial-state choice, not a scale fitted to either result.

The unital spin model relaxes physical states to identity/2 and deviations
to zero. It does **not** implement recovery to an arbitrary thermal Boltzmann
state. T1 and T2 are independently supplied local Markov parameters satisfying
T2≤2T1. The comparison does not establish Redfield cross-relaxation, chemical
rate inference, diffusion, experimental relaxation parameters, multi-site
kinetics, or two-dimensional open-system simulation.

## Fixed cases, gates and measured errors

Both processes use float64/complex128, signed Hz multiplied by 2π in the
Hamiltonian, calibrated RF signs, zero-origin sample times, and fixed receiver
phases. There is no alignment, rephasing, amplitude fit or renormalization.
Physical site densities and populations have absolute/relative tolerance
2e-12; complex FIDs have absolute/relative tolerance 3e-12. Physical trace has
absolute tolerance 2e-12 and the allowed minimum eigenvalue is -2e-12. These
gates are at least as strict as the applicable existing analytical gates and
are substantially stricter than the core author's provisional 2e-10 external
comparison allowance.

Each acquisition has 129 points at 0.7 ms dwell. The density and population
checks cover every stored sequence checkpoint; the FID checks cover all
acquisition samples. Acquisition site-density trajectories are not exposed
by SpinForge and are not claimed as a separately compared output.

| Case | Parameters | Largest complex FID difference | Largest physical site-density difference | Largest population difference |
|---|---|---:|---:|---:|
| T1 readout | initial Iz; f=-125 Hz; T1=0.7 s, T2=0.3 s; wait 0.37 s then H90y | 2.176964830560318e-13 | 2.1815882433884326e-14 | 3.3306690738754696e-16 |
| Signed T2 FID | initial Ix; f=-125 Hz; T1=0.7 s, T2=0.3 s | 4.666941335920826e-13 | 0 | 0 |
| Finite RF with relaxation | initial Iz; offset zero; 80 Hz x irradiation for 1.7 ms; T1=0.4 s, T2=0.1 s | 1.7180701306074297e-13 | 1.8041124150158794e-16 | 0 |
| Asymmetric exchange | initial Ix; fA=37.5 Hz, fB=-83.25 Hz; kAB=3.7/s, kBA=11.2/s; populations 0.8/0.2; wait 23.1 ms; T1=0.7 s, T2=0.3 s | 1.9186077932300218e-13 | 3.2451126685723115e-15 | 2.220446049250313e-16 |
| CPMG | H90x, 16 echoes of τ–H180y–τ, τ=2.5 ms; f=125 Hz; T1=0.7 s, T2=0.1 s; receiver -90° | 1.43812600995427e-13 | 1.490399463452152e-14 | 0 |

Both outputs are also tested against independent scalar analytical laws:
exponential longitudinal/transverse decay; the damped two-component Bloch
solution during finite RF; the two-state population law and a closed-form
complex 2×2 exchange solution; and all 16 refocused echo amplitudes
`-Iy*exp(-2*n*tau/T2)`. The exchange formula uses scalar exponentials and
hyperbolic functions, not either simulator's matrix exponential or eigensolver.
The complete comparison includes Hermiticity, trace and positivity of all
physical site blocks. The smallest observed physical site eigenvalue was
approximately 0.08. Those invariants accompany the signed density and complex
signal comparisons; they are not substitutes for the physics checks.

The [82-check report](spinforge-external-fixtures/open-v1/comparison-open-windows-v1.json)
contains exact errors and gates. The
[summary](spinforge-external-fixtures/open-v1/summary-windows-v1.json) and
separate [external](spinforge-external-fixtures/open-v1/qutip-manifest-windows-v1.json)
and [subject](spinforge-external-fixtures/open-v1/spinforge-open-manifest-windows-v1.json)
manifests identify versions, source hashes and output hashes. The
[fresh coherent report](spinforge-external-fixtures/open-v1/comparison-coherent-openfinal-windows-v1.json)
and its [subject manifest](spinforge-external-fixtures/open-v1/spinforge-coherent-openfinal-manifest-windows-v1.json)
bind the original coherent checks to exactly the same relevant module hashes.
In particular, `open_dynamics.py` is pinned to
`335b0647b159b8812cc876daaa81357661835a2c11ee10408a7c64228b04b255`.

Measured platform and dependencies are the same as the
[coherent qualification](spinforge-external-validation.md): Windows AMD64,
CPython 3.13.15; QuTiP 5.2.2, NumPy 2.2.6, SciPy 1.15.3 in the isolated
external environment; NumPy 2.5.4 and SciPy 1.18.1 for the subject. Linux
execution remains unverified. The same platform-specific, hash-pinned Linux
and Windows optional dependency locks apply; no production dependency was
added. Both models share NumPy/SciPy infrastructure, but use independently
constructed physical representations and different dynamics algorithms.

## Reproduction and optional Ubuntu CI

Set up the pinned isolated environment as described in the coherent guide.
From the repository root, with the normal subject environment already ready,
run the following Linux commands using fresh output directories:

```sh
.artifacts/external-qutip/venv/bin/python tools/validation/spinforge_external/qutip_open_reference.py --protocol tools/validation/spinforge_external/open_protocol-v1.json --output .artifacts/external-qutip/qutip-open-run
.venv/bin/python tools/validation/spinforge_external/spinforge_open_subject.py --source . --protocol tools/validation/spinforge_external/open_protocol-v1.json --output .artifacts/external-qutip/subject-open-run
.venv/bin/python tools/validation/spinforge_external/compare_open.py --protocol tools/validation/spinforge_external/open_protocol-v1.json --external .artifacts/external-qutip/qutip-open-run --subject .artifacts/external-qutip/subject-open-run --report .artifacts/external-qutip/comparison-open.json
python3.13 tools/validation/spinforge_external/verify_open_witness.py --report .artifacts/external-qutip/comparison-open.json
```

Use `Scripts/python.exe` instead of `bin/python` on Windows. The comparison
returns nonzero on a failed gate. Preserve both manifests, fresh raw synthetic
outputs, and the report even on failure. Never overwrite a previous witness
or adjust the frozen tolerance to fit a failed output.

The retained witness is machine-checkable without NumPy or QuTiP:

```sh
python tools/validation/spinforge_external/verify_open_witness.py --report docs/spinforge-external-fixtures/open-v1/comparison-open-windows-v1.json
```

It verifies all 82 expected check names, five cases, the protocol digest,
unchanged gate values and passing finite records. It checks report integrity
and completeness, not recomputation of raw arrays. The live commands above
perform the numerical comparison. QuTiP's
[official solver documentation](https://qutip.readthedocs.io/en/qutip-5.2.x/apidoc/solver.html)
describes the master-equation interface and collapse-operator inputs; the
actual external wheel and its license remain pinned as in the coherent guide.
