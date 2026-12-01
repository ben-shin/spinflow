# Local relaxation, chemical exchange and a CPMG echo train

The default SpinForge engine remains the closed-system model described in the
[H–N tutorial](spinforge.md). An explicit `dynamics` object enables a small,
one- or two-spin open-system model. It uses local, unital Lindblad relaxation
and optionally two-site chemical exchange. This is a declared phenomenological
high-temperature model, not a molecular relaxation calculation, temperature
calibration, Redfield model, NOESY/TROSY prediction or fitting engine. The
qualified ideal States/HSQC workflow refuses this option.

## Observe T2 decay at refocused echoes

From an installed checkout, use new output filenames:

```bash
spinflow forge example cpmg.json --name cpmg-t2
spinflow forge validate cpmg.json
spinflow forge simulate cpmg.json cpmg-fid.nmrh5
spinflow forge inspect cpmg.json --event 4
spinflow forge inspect cpmg.json --event 49
spinflow forge simulate cpmg.json cpmg-spectrum.nmrh5 --spectrum --backend native
```

The same editable project is checked in as
[cpmg-t2.json](../examples/spinforge/cpmg-t2.json). It contains a 90x excitation
followed by sixteen `tau–180y–tau` echoes, with `tau=2.5 ms`. The 180-degree pulses
are instantaneous and ideal. The nonzero 125 Hz static offset refocuses at each
echo. There is no relaxation during an instantaneous pulse, but the local
relaxation generator acts throughout every delay and acquired dwell.

The initial deviation is `Hz`; excitation gives `-Hy`. Echo number `n` has
state `-Hy exp(-2 n tau/T2)`, with `T2=0.1 s`. The first echo is event index 4;
the last is event 49 at 80 ms. A fixed -90-degree receiver phase makes the final
first FID point `exp(-0.08/0.1)`, approximately 0.449329. The subsequent complex
FID is this amplitude times `exp(-t/T2) exp(+i 2 pi 125 t)`.

Try changing `t2_s` while keeping the sequence fixed. The echo amplitudes change
even though the static offset still refocuses. Changing all delays while
keeping the number of pulses fixed also changes total evolution time; that is
not a fixed-time relaxation-dispersion experiment. No dispersion fit or
extracted exchange rate is reported by this example.

## The relaxation model and its equilibrium

```json
"dynamics": {
  "model": "local_unital_lindblad_v1",
  "relaxation": [{"spin": "H", "t1_s": 0.7, "t2_s": 0.1}]
}
```

The stored spin state is a traceless high-temperature **deviation**, not a
normalized positive density matrix. The model's normalized equilibrium is
`identity/D`; its equilibrium deviation is exactly zero. For an isolated spin,
longitudinal deviation obeys `Hz(t)=Hz(0) exp(-t/T1)`. There is no hidden source
term that restores an arbitrary initial or Boltzmann magnetization. A physical
density can be constructed as `identity/D + epsilon*deviation`, provided the
chosen initial epsilon makes it positive. The generator preserves its trace
and positivity; an arbitrary large product-operator coefficient alone is not
a positive physical density.

The master equation is

```text
d rho/dt = -i[H,rho] + sum(C rho C† - (C†C rho + rho C†C)/2)
C+ = I+ / sqrt(2 T1)
C- = I- / sqrt(2 T1)
Cz = sqrt(2 Rphi) Iz
Rphi = 1/T2 - 1/(2 T1) >= 0
```

This gives longitudinal rate `1/T1` and transverse rate `1/T2`. The validator
requires `T2 <= 2*T1`, finite T1/T2 from 10 microseconds to 1 million seconds,
and distinct existing spin IDs. Unlisted spins have no local relaxation; an
empty list is useful for coherent/exchange controls. For two spins, these are
independent local collapse operators, not correlated relaxation mechanisms.

The [QuTiP master-equation documentation](https://qutip.readthedocs.io/en/stable/guide/dynamics/dynamics-master.html)
describes this collapse-operator form. SpinForge constructs its bounded dense
Liouvillian and uses the existing SciPy matrix exponential; QuTiP is not a
product dependency. H and the dissipator act **simultaneously** during finite
RF, shaped-pulse segments, gradients, delays and every acquisition dwell. This
is not unitary propagation followed by a fitted decay multiplier.

## Distinguish two-site exchange from a static mixture

```bash
spinflow forge example exchange.json --name two-site-exchange
spinflow forge simulate exchange.json exchange-fid.nmrh5
spinflow forge example exchange-cpmg.json --name cpmg-exchange
spinflow forge simulate exchange-cpmg.json exchange-cpmg-fid.nmrh5
```

Saved examples are [two-site-exchange.json](../examples/spinforge/two-site-exchange.json)
and [cpmg-exchange.json](../examples/spinforge/cpmg-exchange.json). In both,
the ordinary spin offset defines site A (+25 Hz); site B is explicitly -25 Hz.
The exchange block is:

```json
"exchange": {
  "k_ab_per_s": 40.0,
  "k_ba_per_s": 40.0,
  "offsets_b_hz": {"H": -25.0},
  "initial_populations": [0.5, 0.5]
}
```

It belongs inside `dynamics`. The two site-density deviations evolve as
`A_dot = LA A - kAB A + kBA B` and `B_dot = LB B + kAB A - kBA B`.
Both sites use the same spins, J couplings, RF, gradients and local relaxation;
only their declared offsets differ. This is classical chemical exchange of
the whole spin system, not an artificial transfer between spin operators.
Detection sums the two site deviations. Initial site deviations are the
declared populations times the common initial deviation.

Rates are finite and nonnegative, bounded by 100,000/s; exact zero is supported.
Populations must be nonnegative and sum to one within floating-point input
roundoff; their sum is explicitly normalized. With both rates zero, populations
stay fixed and the result is a static mixture. With nonzero total rate, the
stationary A population is `kBA/(kAB+kBA)`, regardless of the initial population.
For equal initial populations, offsets ±f, rates k in both directions and no
relaxation, the exact FID is
`exp(-k t) [cos(Omega t) + k sin(Omega t)/Omega]`, where
`Omega=sqrt((2 pi f)^2-k^2)` in the underdamped example. Local transverse
relaxation multiplies this particular commuting free-acquisition case by
`exp(-t/T2)`; arbitrary finite-RF cases are solved together instead.

The CPMG example uses real exchange throughout the pulse train. It demonstrates
how changing environments can prevent perfect refocusing; it does not claim
an instrument-specific dispersion curve or infer kinetic parameters.

Python results expose immutable `site_event_states` with axes
`[cycle, position, event, site, row, column]` and `site_populations[event, site]`.
Their site sum is the ordinary `trajectory_states`. Site populations are
tracked separately because the deviations have zero trace. The physical site
density is `population*identity/D + epsilon*site_deviation`; the sum over sites
has unit trace when initialized that way. Ensemble/cycle averaging and receiver
phase retain their existing meanings.

## Limits and reproducible receiver noise

Open dynamics is admitted before dense allocation. It is restricted to one or
two spins, one or two sites, and Liouville dimension at most 32. The existing
finite project/sequence/history caps remain, with a conservative full-work
estimate for coupled matrix exponentials and a project-local 32-entry cache.
The memory plan includes total and individual-site histories; it is not a
whole-process RSS guarantee. Callers may lower the work/memory ceilings.
Cancellation does not return a partial success.

`add_receiver_noise(dataset, sigma=0.01, seed=123)` is an optional Dataset-level
step after physical ensemble/receiver averaging and before any FFT. It accepts
fresh SpinForge complex 1D or four-channel States time-domain outputs. The
standard deviation is per stored real component, so one complex pair has
mean-square noise `2*sigma**2`. A local PCG64 generator draws every component in
C-order: channel first, then logical axes, last axis varying fastest. The seed
is an unsigned 64-bit integer; sigma is finite from zero to 1e6 in normalized
signal units. Sigma zero returns the validated original unchanged. Noise-free
projects and defaults are unchanged. Repeating noise on an already processed
or noisy Dataset is refused; this is modeled receiver noise, not measured noise.

The analytical protocol in
[open-dynamics-analytic-v1.json](../tests/spinforge/fixtures/open-dynamics-analytic-v1.json)
was frozen before evaluating the open engine. Tests cover signed T1/T2 laws,
noncommuting finite RF, product decay, physical gradients, zero-duration and
zero-rate controls, site populations, trace/positivity, signed INEPT controls
and the complete CPMG echo train. The eleven existing closed examples also
retained exact arrays and complete provenance on the same runtime. Independent
external validation is reported separately; analytical tests alone are not a
claim of agreement with experimental relaxation data.
