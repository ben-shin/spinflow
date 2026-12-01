# SpinForge: simulate, inspect and process a pulse sequence

SpinForge is an experimental teaching workspace within SpinFlow. A saved JSON
project is the same input to the Python API, command line and optional Qt editor.
It computes finite spin-1/2 density matrices; its examples are simulations, not
acquired data, hardware pulse programs or concentration predictions. This feature
is on the `codex/spinforge` development branch, not the published beta installer.

Use the existing [source installation](linux-build.md) with the normal scientific
dependencies. The headless API and CLI need neither Qt nor Matplotlib. Install
the existing `gui` extra to use the editor, then open **SpinForge** from Workbench.
The editor supports sequence selection, signed parameters, event insertion and
reordering, undo, strict project open/save, state inspection and cancellation.
Advanced JSON edits use the same validator. Apply edits before simulation; an
edited project invalidates its previous result. Sending a result to Workbench
loads the actual native Dataset for normal processing and viewing.

## First H–N INEPT experiment

Run these commands in a new working directory after installing this branch:

```bash
mkdir inept-study
cd inept-study
spinflow forge example inept.json --name inept-hn
spinflow forge validate inept.json
spinflow forge simulate inept.json inept-fid.nmrh5
spinflow forge inspect inept.json
spinflow forge simulate inept.json inept-spectrum.nmrh5 --spectrum --backend native
spinflow inspect inept-spectrum.nmrh5 --json
```

Outputs are created exclusively. Choose new filenames for another run; occupied
files, directories and dangling output links are refused. Validation checks the
schema and resource limits without running a simulation. Inspection defaults to
the final event; use `--event 0` for the initial state. `--cycle N --position N`
selects an individual retained trajectory instead of the weighted density. Both
indices must be supplied together. These are density states and coherence-order
weights, not resolved individual coherence pathways.

The example transfers initial H longitudinal order to N transverse order using
explicit ideal pulses and signed `J=-90 Hz`. Both transfer delays use
`1/(4*abs(J))`. The final state is `-Nx`; the declared 180-degree receiver phase
makes the first complex FID sample +1. Ideal H decoupling during acquisition is
explicit. The N offset is -125 Hz, so its unnormalized forward FFT has its peak
at -125 Hz. No fitted phase, conjugation, amplitude correction or absolute field
is added by the Dataset adapter. The [independent analytical protocol and
tests](spinforge-validation.md) specify the signed matrix/FID/bin checks.

To process the saved FID separately, save the following as `fft.json` next to it:

```json
{
  "schema_version": "1",
  "input": "inept-fid.nmrh5",
  "output": "processed-spectrum.nmrh5",
  "backend": "native",
  "threads": 1,
  "memory_bytes": 67108864,
  "operations": [{"op": "fft", "axis": "t"}]
}
```

Then run `spinflow plan fft.json`, `spinflow run fft.json`, and open
`processed-spectrum.nmrh5` in Workbench. This uses SpinFlow's existing FFT and
provenance path. It adds no window, first-point weighting, zero fill or phase.
Further processing choices should be saved explicitly as ordinary operations.
The checked-in [project](../examples/spinforge/inept-hn.json) and
[recipe](../examples/spinforge/fft.json) provide editable starting points.

## Python and conventions

```python
from nmrnext.spinforge import (
    example_project, simulate, inspect, result_to_dataset, spectrum_dataset,
)

project = example_project("inept-hn")
result = simulate(project)
state = inspect(result, len(result.event_ids) - 1)
fid = result_to_dataset(result)
spectrum = spectrum_dataset(result, backend="numpy")
```

The FID is immutable complex128; native datasets store its real and imaginary
parts as two float64 channels. The time axis `t` uses seconds and a positive
dwell. Offsets are already signed Hz relative to the model carrier. The receiver
is `Tr(rho I+)/Tr(Ix²)` with `exp(-i*receiver_phase)`; initial single-spin `Ix`
has unit amplitude. SpinFlow's negative-exponent FFT is unnormalized and shifted;
`exp(+2πift)` therefore appears at +f Hz. Without an explicitly supplied
calibration, axes remain Hz-only; no spectrometer frequency or ppm reference is
guessed. Optional explicit isotope references enable ppm coordinates:

```json
"references": {"15N": {"observation_mhz": 60.0, "carrier_ppm": 120.0}}
```

With this reference, a spin may specify `shift_ppm` instead of `offset_hz`.
Validation converts it once as `(shift_ppm-carrier_ppm)*observation_mhz`.
The two fields are mutually exclusive; a shift without its reference is refused.
For the -125 Hz N line above, the native FFT peak is at
`120-125/60 = 117.9166667 ppm`. The positive observation frequency and declared
offset already define the spectroscopic coordinate sign; negative 15N gamma
does not reverse it again. References and normalized offsets are retained.
Full normalized project parameters, a canonical JSON SHA-256 and the
engine's model/convention/resource provenance survive native save and reopen.

`EXAMPLE_NAMES` lists the available editable examples: H–N/H–C INEPT, a single
spin, spin echo, weak AX and isotropic AB coupling, a gradient echo, a shaped
pulse and a phase cycle. Pulse angles and nutation rates are calibrated signed
inputs; gyromagnetic-ratio signs are not reapplied to them. Gradient evolution
uses the declared positions, weights and isotope constants. Spatial and phase
cycles are explicitly bounded ensembles, not a continuum or a pathway filter.

The validator currently caps spins, events, points, ensemble sizes, dense work
and accounted storage. `resource_plan(project)` reports the same admission
calculation used by validation. For States projects this includes all indirect
increments, both readbacks and both physical scans, plus final array storage.
Generated-row delay/duration limits are checked at both monotone endpoints and
for both phase variants before physics or final-array allocation begins.
CLI `--memory` can only lower the engine ceiling. Accounting is not a process
RSS guarantee. The default closed model has no relaxation or exchange; a
separate opt-in [local unital relaxation/two-site exchange model](spinforge-open-dynamics.md)
is qualified for the named small 1D cases. RF hardware calibration, diffusion
and experimental quantitative accuracy remain outside the scope. Two-dimensional output
requires a separately qualified encoding/sequence; a 1D FID is never relabelled
as a 2D experiment. The separately qualified [ideal H/N States
profile](spinforge-hsqc.md) provides four real quadrature channels and both-axis
processing. Its independent qualification is narrower than arbitrary HSQC.

## States projects and bounded exploration

The facade dispatches a project's explicit `indirect` descriptor to the States
validator and simulator. It never removes that field to make a 1D run succeed.
Use the checked-in [States project](../examples/spinforge/hsqc-states.json), or:

```bash
spinflow forge example hsqc.json --name hsqc-states
spinflow forge validate hsqc.json
spinflow forge simulate hsqc.json hsqc-time.nmrh5
spinflow forge simulate hsqc.json hsqc-spectrum.nmrh5 --spectrum --backend native
spinflow forge inspect hsqc.json --increment 1 --quadrature S --scan 1 --event 11
```

The native file retains `float64[4,n1,n2]`, axes `[N,H]` and bit order `(N,H)`.
Processing applies H then N FFT through the existing engine. Inspection reruns
the selected physical C/S row and A/B scan. Changing ordinary transfer events
is allowed but makes the provenance a user-defined States teaching calculation;
only the protected ideal profile has the frozen HSQC qualification. Unsupported
encoding, custom States phase cycles and ensembles are refused. References
calibrate each axis only when explicitly supplied.

`sweep` evaluates a finite list of values on whitelisted numeric fields of a 1D
project. It reports the signed complex first FID sample and magnitude, without
selecting or fitting an optimum. Save `paths.json` as
`[["events",0,"rotations",0,"angle_deg"]]` and `values.json` as `[0,90,180]`:

```bash
spinflow forge example single.json --name single-spin
spinflow forge sweep single.json --paths paths.json --values values.json --output sweep.json
```

Grouped paths must use the same physical units. The engine admits all jobs
before simulation, caps the sweep at 64 values and never evaluates expressions
or shell code. The Python `sweep(project, paths, values)` API returns an immutable
report with `to_dict()`. `simulate_mixture([project_a, project_b], [1,3])` returns
the complex FID average of up to eight independent compatible systems, with
nonnegative weights normalized to one and full project provenance. Mixtures
must share acquisition, isotope, receiver and reference settings. They model
neither exchange nor persistent spatial isochromats and have no dedicated GUI
or native Dataset adapter in this slice.

| Area | Implemented and tested here | Deferred or outside this model |
| --- | --- | --- |
| Spin dynamics | At most four spin-1/2 nuclei; weak J and bounded isotropic coupling; signed Cartesian and ladder operators | Higher-spin quadrupolar nuclei, large spin systems, experimental accuracy |
| RF and gradients | Ideal calibrated rotations, finite rectangular/piecewise-constant RF, persistent finite weighted positions and physical gradient phases | Hardware RF calibration, pulse imperfections, diffusion |
| Detection | Explicit receiver phase, phase-cycle weights, ideal heteronuclear acquisition decoupling; explicit seeded modeled receiver noise | Real decoupling pulse trains, instrument-noise inference |
| Inspection | Actual density matrices, product coefficients, coherence-order weights, selected trajectories and bounded mathematical pathway projection | Complete physical coherence-tree solver |
| Workflow | Strict JSON, immutable arrays, native complex files, existing processing, bounded sweep/grid objective and independent-system mixture API | Hardware export, arbitrary multidimensional sequences, fitting experimental data |
| Evidence | Prospective signed analytical cases and the specific ideal States sequence | Vendor simulator parity, acquired-sample validation, physical researcher acceptance |

The [validation protocol](spinforge-validation.md#primary-scientific-context)
links the original INEPT and product-operator publications and pinned IUPAC
isotope constants. Those primary references motivate the method; the declared
SpinForge signs, receiver and teaching sequences have their own explicit tests.

For a ready-to-run Ubuntu desktop candidate, start with the
[offline user-test kit](spinforge-user-test.md). Further bounded exercises cover
[signed comparison](spinforge-comparison.md),
[pathways and grid optimization](spinforge-pathways-optimization.md), and
[open dynamics and explicit receiver noise](spinforge-open-dynamics.md).
The independent [coherent QuTiP comparison](spinforge-external-validation.md)
and [open-model comparison](spinforge-external-validation-open.md) distinguish
their retained Windows observations from the live Ubuntu CI checks.

The headless teaching commands take JSON files, without evaluating expressions.
For the single-spin project above, save `checkpoints.json` as
`[{"after_event":"excite","orders":{"1H":-1}}]`, then choose fresh output names:

```sh
spinflow forge pathway single.json checkpoints.json --output pathway.json
spinflow forge optimize single.json paths.json values.json --metric magnitude --sense max --output optimum.json
spinflow forge simulate single.json noisy-spectrum.nmrh5 --noise-std 0.01 --noise-seed 123 --spectrum --backend native
```

Pathway selection is an algebraic coherence projection. The grid objective is
the declared nominal first receiver sample, with the first grid point winning
an exact tie; neither command fits experimental data or exports a physical
pulse program. Noise requires both flags, uses the stated PCG64 seed and adds
independent Gaussian components after scan/ensemble averaging and before FFT.
Its standard deviation is per stored real component, not complex magnitude.
Omitting both flags preserves the deterministic original simulation route.

## Reproduce a bounded pipeline measurement

```bash
python benchmarks/spinforge_workload.py --example inept-hn --backend native --repeats 7 --output NEW_RESULTS.json
```

The driver times the normal simulation, native bridge, existing FFT, native
write and output hashing. Imports, temporary setup, reopening/equality checks
and cleanup are outside the clock. One warmup precedes repeated same-process
measurements. It records every duration and exact scientific digest, without
timing gates or a speedup claim. Lifetime RSS, where available, includes imports
and setup and is not incremental simulation memory. These synthetic observations
do not establish interactive response times or representative laboratory scale.

The [recorded Linux observation](evidence/spinforge/pipeline-linux.json) used the
exact repaired source and a fresh installed CPython 3.14 native wheel on the
native Linux filesystem under WSL. One warmup and seven same-process trials per
workload included normal validation, simulation, native bridge, existing native
FFT, file close and output hashing; setup/imports/reopen checks were excluded.

| Synthetic pipeline | Median | Recorded range | Process-lifetime peak RSS |
| --- | ---: | ---: | ---: |
| H–N INEPT, 1,024 acquired points | 5.234 ms | 5.127–5.890 ms | 103,848 KiB |
| Ideal States, 64 × 256 acquired points | 358.607 ms | 350.968–362.806 ms | 109,680 KiB |

Each file was reopened with complete array/metadata equality checks outside the
clock. These are descriptive observations on one host, without a before/after
comparison. The RSS values include imports, setup and checks; they do not
measure incremental engine storage. The native writer was not benchmarked for
fsync durability. Normal Ubuntu 24.04 CPython 3.12/3.13 CI remains a separate
qualification step.
