# SpinForge analytical validation

SpinForge uses ideal, finite spin-1/2 density matrices. The reference checks in
`tests/spinforge/test_reference.py` compare signed matrix elements and complex
FIDs with independent analytical expressions. They do not generate expected
data using the simulator, its operator builders, an alternative propagation
engine, snapshots, or fitted phase/scaling. Test execution is evidence of the
specific cases exercised, not validation of arbitrary pulse sequences or
experimental hardware.

## Protocol frozen before evaluation

The initial analytical protocol was frozen before evaluating simulator
numerics as `spinforge-analytic-v1`, SHA-256
`321f2e5d8dfde98f1dea476bf0e5ea6461c0e29f2d5d814d1c877368026bdde8`.
The full JSON is retained verbatim in
`tests/spinforge/fixtures/analytic-v1.json`; private development evidence retains
its first freeze. The equations and tolerances below are its
public, reproducible specification. Later qualification must record its own
prospective specification; a failed historical check is retained as a failure.

For each spin, use

```text
Ix = [[0,1],[1,0]]/2
Iy = [[0,-i],[i,0]]/2
Iz = diag(1,-1)/2
H  = 2π [Σ f_i Iz_i + Σ J_ij Iz_i Iz_j]       (rad/s, weak coupling)
U(t) = exp(-i H t);  rho(t) = U rho(0) U†
Rφ(θ) = exp[-i θ (cosφ Ix + sinφ Iy)]
```

Tensor order follows the project's spin list, leftmost spin first. Initial
Cartesian terms with `k` occupied spins mean `2^(k-1)` times the product of
spin-half operators. Density matrices describe deviation from the identity;
they need not be positive or trace one. The receiver on selected spin I is

```text
s(t) = Tr[rho(t) (Ix+iIy)] / Tr[Ix²] × exp(-i receiver_phase).
```

The denominator includes identities on all spectator spins. Initial `Ix`
therefore emits unit amplitude `exp(+i2πft)`, while `Iy` emits `i exp(+i2πft)`.
Receiver phase is a declared rotation, never a fitted correction.

`offset_hz` is the already signed rotating-frame Hamiltonian coefficient.
Calibrated pulse angle has its declared sign for every isotope. In particular,
15N has negative magnetogyric ratio, but this does not invert a user-supplied
offset or calibrated pulse angle. Physical RF field in tesla would instead
require `Hrf=-γ B1 Iφ`; the calibrated nutation input is not a field in tesla.
Positive instrument observation frequency alone cannot determine a signed
rotating-frame offset or a ppm orientation.

## Signed reference cases

The rotation controls require `Rx(90°) Iz=-Iy`, `Ry(90°) Iz=+Ix`,
`Rx(180°) Iz=-Iz`, and `Rx(-90°) Iz=+Iy`; a full 360° pulse returns the density
matrix. Positive and negative free precession is checked for both 1H and 15N,
including a fixed receiver phase of 90°.

For two weakly coupled spins I and S, detecting I, initial `Ix` gives
`exp(i2πfI t) cos(πJt)`: two equal positive half-amplitude lines at `fI±J/2`.
Initial `2IxSz` instead gives `i exp(i2πfI t) sin(πJt)`: signed line amplitudes
`+1/2` at `fI+J/2` and `-1/2` at `fI-J/2`. Negative J leaves the in-phase FID
unchanged and reverses the antiphase FID. An offset echo starting from Ix,
`delay(T/2), Rx(180°), delay(T/2)`, returns Ix for arbitrary offset.

The refocused H→N INEPT control starts from H `Iz`, with `σ=sign(J)` and
`τ=1/(4|J|)`. Simultaneous pulses are listed together:

| Event | Operation | Exact checkpoint |
|---|---|---|
| 1 | H90x | `-Iy` |
| 2–4 | delay τ; H180y + N180x; delay τ | `σ 2IxSz` |
| 5 | H90y + N90x | `σ 2IzSy` |
| 6–8 | delay τ; H180x + N180x; delay τ | `-Sx` |

These signs follow the stated rotation and Hamiltonian conventions; both
offsets are refocused. The tests use fH=137 Hz, fN=-125 Hz and J=+90 and -90 Hz.
With receiver zero the final N signal is -1. Fixed receiver 180° gives +1 and
the coupled analytical FID is `exp(i2πfN t) cos(πJt)`. Ideal acquisition
decoupling of H would remove the cosine. The library's decoupled display
example and the coupled reference control are distinct acquisition settings.

Every stored sequence checkpoint is checked for Hermiticity, zero trace,
conserved Hilbert–Schmidt norm and eigenvalues. These invariants accompany
the signed analytical checks; invariants alone cannot establish the correct
evolution. Independently built Cartesian operators are orthogonal, and
`Tr(B†rho)/Tr(B†B)` reconstructs all of rho, including terms with zero
coefficients. Inspector coefficients and coherence blocks are compared with
these local definitions. For matrix element `|m><n|`, coherence order on spin
i is `q_i=m_i-n_i`. Computational state zero has m=+1/2. I+ has q=+1; the
receiver I+ reads density elements with q=-1. Complete coherence blocks must
reconstruct rho and their squared norms must sum to its squared norm. For
equivalent isotopes the inspector sums their spin orders by isotope.

## Native FFT coordinates and precision

All FIDs are complex128, states complex128, and times float64. Samples are
`t_k=k*dwell` beginning at zero. The analytical tests apply no apodization,
first-point weighting, zero filling, relaxation, arbitrary scale or phase fit.
The native forward FFT has a negative exponent, followed by fftshift:
positive complex precession appears at positive signed Hz.

For N=256 and dwell=0.0005 s the resolution is 7.8125 Hz. Initial Ix at +125 Hz
must give shifted bin 144, complex amplitude +256; -125 Hz gives bin 112. An
in-phase doublet centred at +125 Hz with J=62.5 Hz gives bins 140 and 148,
each +128. The antiphase version gives -128 and +128 at those same bins.
All other bins must be numerically zero. The test uses actual simulated FIDs
as native pipeline inputs, then compares with these literal complex peaks and
physical coordinates. Missing native support is not a passed native check.

The predeclared matrix absolute/relative tolerance is 2e-12; complex FID
absolute/relative tolerance is 3e-12; invariant absolute tolerance is 5e-12.
FFT relative amplitude tolerance is 2e-11 (absolute tolerance N×2e-11 for
zero bins); peak indices are exact. Signed complex comparisons enforce phase
without a separate, adjustable angle tolerance. These small, closed systems
use float64 calculations; the tolerances accommodate accumulated rounding,
not modelling error. A failing case must be diagnosed without changing its
expected sign, scale, coordinates or tolerance to match the output.

## Scope and supplementary qualification

The initial freeze qualifies hard selective pulses, weak secular coupling,
ideal closed-system propagation, and the listed one-dimensional controls.
Finite/shaped RF, isotropic coupling, spatial gradients, phase cycles and
ideal decoupling require separately frozen analytical controls before their
evaluation. Passing ideal controls does not establish experimental relaxation,
RF inhomogeneity, diffusion, hardware gradient calibration, or pulse-sequence
sensitivity in a real sample. A two-dimensional HSQC claim requires an explicit
coherence-selection/readback derivation and four independent quadratures;
the initial one-dimensional INEPT checks do not qualify HSQC.

The separately frozen `tests/spinforge/fixtures/analytic-supplement-v1.json`
(SHA-256 `432b56ddb415da4d8bff94033db6ad6fb5a3b9180ad82ad4fca604dbc646e863`)
defines the enabled tests in `test_extended_reference.py`. The finite RF
controls include a signed equal-area four-segment shape and an off-resonance
rectangle: f=150 Hz, nutation=200 Hz, duration=1 ms maps Iz to
`0.48 Ix - 0.8 Iy + 0.36 Iz` by the Rodrigues rotation formula. Isotropic
coupling is tested through its swap identity and conservation of total Iz.
Persistent spatial positions are checked separately and as a weighted
ensemble for signed physical gradients, including equal and opposite lobes.
Two physical scan trajectories test cancellation and fixed receiver addition.
Ideal heteronuclear acquisition decoupling collapses a weak doublet to the
declared complex carrier without changing prior sequence states.

Gradient constants are pinned to Table 1, p. 1798 of the
[IUPAC 2001 recommendations](https://nmr.chem.ucsb.edu/protocols/IUPAC_2001.pdf),
© 2001 IUPAC, *Pure and Applied Chemistry* 73, 1795–1818,
[DOI 10.1351/pac200173111795](https://doi.org/10.1351/pac200173111795).
The table gives γ/(10⁷ rad s⁻¹ T⁻¹): 1H 26.7522128, 13C 6.728284,
15N -2.71261804, 19F 25.18148, 31P 10.8394. These pinned tabulated values
are an explicit model choice. With physical `Hgradient=-γ G z Iz`, an initial
Ix emits `exp(-i γ G z T)`; H and N have opposite gradient phase signs.

The first evaluation passed all 13 tests in the two reference modules with
zero skips, including the native FFT checks. The source and protocol were
frozen before this evaluation. This is producer verification; independent
review and full application integration remain separate gates. The repository
also contains `hsqc-states-conditional-v1.json`: a prospective two-scan,
States readback derivation and literal four-channel FFT expectations. It is
explicitly unqualified until its sequence rows and full native 2D pipeline
are implemented and tested.

## Primary scientific context

The original [Morris and Freeman INEPT paper](https://doi.org/10.1021/ja00497a058)
establishes polarization transfer as a physical method. The
[Sørensen, Eich, Levitt, Bodenhausen and Ernst product-operator paper](https://infoscience.epfl.ch/entities/publication/182bcb44-fb80-43da-99c4-780903a72f0d)
provides the operator framework. Those references motivate the method; the
specific signs, receiver convention, ideal sequence and numerical acceptance
criteria here are explicitly derived for SpinForge and are not claimed to be
verbatim literature settings or a vendor simulator's golden output.
