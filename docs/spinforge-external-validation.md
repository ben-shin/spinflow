# Independent QuTiP comparison

The first Windows comparison passed **51 of 51 checks** across five fixed
cases. The external reference is genuine QuTiP 5.2.2, running in a separate
process and isolated environment. It constructs spin-half operators using
QuTiP `jmat` and `tensor`, hard pulses using `Qobj.expm`, and free evolution
and acquisition using the QuTiP density-matrix `mesolve` ODE solver. It does
not import SpinForge or reuse its matrices, propagation routine, project
builder, States expansion or generated outputs.

This is a bounded ideal-model comparison. It provides independent numerical
corroboration for the listed observables and processing conventions. It does
not validate acquired data, RF hardware, relaxation, diffusion, arbitrary
pulse programs or experimental sensitivity. Both systems depend on NumPy and
SciPy, so independence is at the simulator/operator and dynamics-algorithm
level, rather than complete independence of the numerical software stack.
SpinForge uses Hermitian eigendecomposition; the external free evolution is
an adaptive Liouvillian ODE integration.

## Prospective contract

The complete scalar case specification and acceptance criteria are in
[`protocol-v1.json`](../tools/validation/spinforge_external/protocol-v1.json),
SHA-256 `2577b0ca80ea517ff0c73613d58615c3de776c46615e6cf030a4c9cec6f15b9e`.
The [pre-run freeze](spinforge-external-fixtures/freeze-before-run-v1.json)
was written before either simulator was executed for this comparison. No
case, tolerance, phase, scale, alignment or coordinate convention was changed
after seeing either output. The initial sandbox DNS failure, subsequent
approved official PyPI download, and successful isolated offline installation
are retained in that record. There were no failed numerical attempts.

The Hamiltonian is `2π(fH Iz + fN Sz + J IzSz)` in rad/s, with signed Hz.
Rotations are `exp[-i θ(cosφ Ix+sinφ Iy)]`; calibrated angles do not acquire
another isotope-dependent sign. The normalized receiver is
`Tr[rho(Ix+iIy)]/Tr[Ix²] × exp(-i receiver_phase)`. Samples begin at zero,
`t=k*dwell` seconds. States components are `[ReC, ReS, ImC, ImS]`, with
indirect N as the first quadrature bit and direct H as the second. The
forward negative-exponent FFT and fftshift preserve positive-frequency
complex precession at positive signed Hz. No window, first-point weighting,
zero filling, reflection, peak alignment, fitted scale or rephasing is used.

The gates preserve the previously frozen analytical tolerances: complex
observables have absolute and relative tolerance 3e-12; checkpoint Cartesian
coefficients have absolute and relative tolerance 2e-12. FFT comparison has
relative tolerance 2e-11 and absolute tolerance `N1*N2*2e-11` (N1=1 for 1D).
On-grid peak bins must match exactly. Both simulator outputs are also checked
against the independent analytical formulas, not only against each other.
Full complex off-grid spectra are compared without selecting or aligning peaks.

QuTiP uses its `vern9` integrator with `atol=1e-14`, `rtol=1e-13`,
`nsteps=100000`, `store_states=True`, and `normalize_output=False`. The last
setting preserves traceless deviation operators instead of normalizing them
as physical density matrices. All states and FIDs are complex128; the four
raw States components are float64.

## Cases and measured errors

| Case | Fixed physical calculation | Largest raw observable difference | Largest checkpoint/selection difference | Largest native FFT difference |
|---|---|---:|---:|---:|
| 1H FID | Iz, H90y; +125 Hz; 256 points, 0.5 ms dwell | 7.166958121038234e-13 | — | 2.264933698629468e-11 |
| INEPT +J | fH=137 Hz, fN=-125 Hz, J=+90 Hz | 4.668861563271887e-13 | 9.659030040898447e-15 | 2.8038938278840486e-11 |
| INEPT -J | Same offsets, J=-90 Hz | 2.9330657221883615e-13 | 5.7732264477989684e-15 | 2.7161880644816658e-11 |
| States on-grid | fH=+125 Hz, fN=-125 Hz, J=+90 Hz; 64×256; dwells 2 ms/0.5 ms | 7.521760991835436e-13 | 3.640067581179947e-13 | 3.878085408359766e-09 |
| States off-grid | fH=127.25 Hz, fN=-123.4 Hz, J=-90 Hz; asymmetric 7×11; same dwells | 2.9898306053155466e-13 | 2.2930271245385226e-13 | 3.5456082514429e-12 |

The INEPT train, with `τ=1/(4|J|)`, is H90x; τ; H180y/N180x; τ;
H90y/N90x; τ; H180x/N180x; τ. The signed checkpoints are `-Iy`,
`sign(J)2IxSz`, `sign(J)2IzSy`, and finally `-Sx`. With fixed N receiver
180°, coupled acquisition gives `exp(i2πfN t)cos(πJt)` for either J sign.
Comparison uses these Cartesian coefficients and normalized complex signals,
which have physical labels rather than relying on matrix element ordering.

For each States increment and C/S readback, both simulators execute two actual
scan trajectories. Their selection pulses are N180x followed by N180x or
N180y, with equal scan weights. The average selects
`-sign(J)2IzSz*cos(2πfN t1)` or its sine counterpart. Reverse INEPT, fixed H
receiver -90°, and ideal N acquisition decoupling give
`C=cos(2πfN t1)exp(i2πfH t2)` and
`S=sin(2πfN t1)exp(i2πfH t2)`. No state is set from these formulas in the
external simulation. All four quadratures and both scan selection
coefficients are compared over every increment: 256 on-grid physical scans
and 28 off-grid physical scans. The on-grid native peak is RR=+16384 at
indices `[16,144]`, coordinates `[-125,+125]` Hz. The 1H FID gives +256 at
bin 144, +125 Hz. The other on-grid quadratures and all other bins are checked
through the complete analytical and external array comparisons.

The compact [51-check result](spinforge-external-fixtures/comparison-windows-v1.json)
contains every error, gate, shape and synthetic output hash. The
[summary](spinforge-external-fixtures/summary-windows-v1.json) and separate
[QuTiP](spinforge-external-fixtures/qutip-manifest-windows-v1.json) and
[SpinForge](spinforge-external-fixtures/spinforge-manifest-windows-v1.json)
manifests pin versions, runner hashes, subject source hashes and the native
extension. Raw outputs are reproducible synthetic arrays retained in ignored
development evidence; no acquired dataset or private runtime log is published.

Measured environment: Windows AMD64, CPython 3.13.15. External packages were
QuTiP 5.2.2, NumPy 2.2.6, SciPy 1.15.3, packaging 25.0; the subject used NumPy
2.5.4 and SciPy 1.18.1. Runner elapsed times were 5.336 s external and 1.944 s
subject, including subject native FFT and scan inspections. These are single
qualification-run timings, not a performance benchmark. QuTiP warned that
optional matplotlib was absent; graphics were not used.

## Reproduce or run in optional CI

The verifier is optional validation tooling, with no production dependency on
QuTiP. Start from the repository root with the normal developer environment
and a built native extension (`.venv/bin/python tools/build_native.py` on Linux,
or the corresponding Windows command). Use a fresh output directory on each
run; existing result folders and comparison reports are deliberately refused.

On Ubuntu x86-64 with CPython 3.13, the following is a dedicated optional job.
The hash lock and filenames are specifically for Linux CPython 3.13 x86-64;
they are not Windows wheel hashes. This platform has not yet been executed
for this external comparison.

```sh
python3.13 -m venv .artifacts/external-qutip/venv
.artifacts/external-qutip/venv/bin/python -m pip install --only-binary=:all: --require-hashes -r tools/validation/spinforge_external/requirements-linux-cp313.lock
.artifacts/external-qutip/venv/bin/python tools/validation/spinforge_external/qutip_reference.py --protocol tools/validation/spinforge_external/protocol-v1.json --output .artifacts/external-qutip/qutip-run
.venv/bin/python tools/validation/spinforge_external/spinforge_subject.py --source . --protocol tools/validation/spinforge_external/protocol-v1.json --output .artifacts/external-qutip/subject-run
.venv/bin/python tools/validation/spinforge_external/compare.py --protocol tools/validation/spinforge_external/protocol-v1.json --external .artifacts/external-qutip/qutip-run --subject .artifacts/external-qutip/subject-run --report .artifacts/external-qutip/comparison.json
python3.13 tools/validation/spinforge_external/verify_witness.py --report .artifacts/external-qutip/comparison.json
```

On Windows CPython 3.13 AMD64, use `python -m venv` and the same commands with
`venv/Scripts/python.exe`, `.venv/Scripts/python.exe`, and
`requirements-win-cp313.lock`. The measured source worktree did not contain
its own built extension, so its subject invocation additionally used
`--native-package` pointing at the existing package containing the reviewed
native extension. This path is unnecessary after building the extension into
the checkout. Its exact binary SHA-256 is retained in the subject manifest.

The lightweight retained-witness check needs only Python's standard library:

```sh
python tools/validation/spinforge_external/verify_witness.py --report docs/spinforge-external-fixtures/comparison-windows-v1.json
```

It checks the protocol digest, all 51 expected check names, five cases,
unchanged gate values and passing finite error records. It does not replace
recomputing the raw arrays with the live commands above. A live comparison
returns nonzero for a failed gate; archive the fresh report and both runner
manifests even on failure. Do not overwrite the original witness or turn a
failed numerical result into a new golden output.

## Sources, distributions and license

[QuTiP's official release page](https://qutip.org/download.html) recommends
installation through pip or conda. The
[official PyPI 5.2.2 distribution](https://pypi.org/project/qutip/5.2.2/)
provides the pinned Windows wheel used here. Exact filenames, byte sizes and
SHA-256 values are retained separately for
[Windows](../tools/validation/spinforge_external/distributions-win-cp313.json)
and [Linux](../tools/validation/spinforge_external/distributions-linux-cp313.json).
Linux hashes were read from official PyPI JSON metadata; those wheels were
not downloaded or executed during this Windows qualification.

The [official solver documentation](https://qutip.readthedocs.io/en/qutip-5.2.x/apidoc/solver.html)
describes density-matrix evolution and solver interfaces. The exact installed
wheel source, rather than an unpinned current installation, determines this
run. QuTiP is distributed under its BSD license; installation retains its
copyright, license conditions and disclaimer. No QuTiP code or binary is
vendored into SpinForge, and no external dependency is added to runtime
requirements. The general analytical physics and its scope are documented in
[SpinForge validation](spinforge-validation.md).
