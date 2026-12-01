# SpinForge ideal H/N States experiment

The first 2D SpinForge profile is a closed-system, two-spin **ideal** H→N→H
States experiment. It uses the same schema-1 pulse, delay, phase-cycle and
acquisition events as the 1D simulator. It models hard selective pulses, one
weak secular 1H–15N coupling, explicit States C and S readbacks, two physical
selection scans for each readback, and ideal heteronuclear decoupling during H
acquisition. It does not model relaxation, gradients, diffusion, pulse
imperfections or experimental sensitivity.

## Project and run

`example_states_project()` returns ordinary `kind: spinforge_project` JSON
with an added `indirect` object. Its 15 ordinary events are the full pulse
train. The indirect descriptor names two **real zero-duration delay events**
that receive `t1/2` for each increment, plus one N90x readback event and two
N180x selection events. The C row uses N90x; the S row changes that event's
N phase by +90 degrees. Scan A uses N180x then N180x; scan B changes the
second selection phase by +90 degrees, giving N180x then N180y. Both scans
have equal weight and the same receiver phase. Each C/S increment is run
through the validated 1D density-matrix engine with those ordinary events;
no analytic FID or selected intermediate matrix is injected.

Python API:

```python
from nmrnext.spinforge.states import (
    example_states_project, simulate_states, states_dataset, states_spectrum,
    inspect_states,
)

project = example_states_project()
result = simulate_states(project)
raw = states_dataset(result)                 # four channels, [N, H]
spectrum = states_spectrum(result, backend="native")
selected = inspect_states(result, 1, "S", 1, 11)  # increment, C/S, scan A/B, event
```

The `indirect` object requires exactly `encoding`, `spin`, `points`, `dwell_s`,
`half_delay_event_ids`, `readback_event_id`, and `selection_event_ids`. The
current profile uses `encoding="states"` and `spin="N"`, with 2–256 indirect
increments. The project validator checks named event order, protected
readback/selection pulse phases, zero base duration for the variable half
delays, core spin/acquisition constraints and a whole-2D work and memory
admission estimate. It rejects unknown JSON fields, duplicate JSON keys,
nonfinite inputs and unsupported encodings. It does not silently replace a
user-provided t1 delay. Progress emits one report per C/S row; cancellation
checks between and within rows and returns no partial result. Only the final
four-channel array is retained. `inspect_states` reruns one selected row and
scan so the full trajectory history is not saved for every increment.

Ordinary transfer delays and pulse settings remain editable, and supported
ordinary events may be added. These changes execute as physical
**user-defined States teaching calculations**. The result's
`ideal_hsqc_profile` provenance is true only when the entire event train,
initial state and receiver match the frozen ideal example. A mistimed
transfer with both first INEPT delays set to zero has essentially zero
selected signal; the saved project and result preserve that edit. The
protected readback and selection pulses stay fixed for this profile so C/S
and two-scan interpretation remains defined.

## Quadratures, processing and evidence

The raw data are `float64[4, n1, n2]`, with logical axes `[N, H]` and
quadrature bit order `(N, H)`: `RR=Re(C)`, `IR=Re(S)`, `RI=Im(C)`,
`II=Im(S)`. The native `Dataset` retains all four components and the complete
project in metadata. `states_spectrum` calls the existing processing engine
for the H and then N forward FFT, each with `fftshift`, without windowing,
padding, first-point weighting, phase fitting or normalization. HDF5 native
write/read preserves all four channels and provenance. Export to a real-only
format would require an explicit projection and loss report.

Workbench scales positive and negative contour thresholds independently to
each sign's extremum. The ideal fixture has a known positive RR peak, but its
tiny negative floating-point residuals can therefore appear as visible rings.
For this **known positive ideal fixture**, select **Sign → Positive** when
viewing it. This is a display choice; it does not alter the native arrays or
other quadrature channels. Keep **Both** for signed comparisons, edited
sequences and experimental data, where negative features may be meaningful.
The sign display is not evidence of a changed simulation or acquisition.

The two frequency axes remain signed offset Hz unless the project explicitly
supplies isotope references such as
`"references": {"1H": {"observation_mhz": 500, "carrier_ppm": 4.7},
"15N": {"observation_mhz": 50, "carrier_ppm": 120}}`. Those values enable
`dataset.coordinates(axis, "ppm")`; an absent reference stays uncalibrated.
The negative 15N gyromagnetic ratio is not applied again to these declared
offsets. `shift_ppm` may be entered in place of a spin's `offset_hz` only with
the matching explicit isotope reference, as defined by the shared core
schema. No magnetic field, carrier or experimental acquisition setting is
inferred.

The [frozen prospective fixture](../tests/spinforge/fixtures/hsqc-states-conditional-v1.json)
has SHA-256 `20208e16a1a7cf2b7e3c677edbcfa56839803683610bf9ce32a85cc4edf41309`.
It specifies H +125 Hz, N −125 Hz, J +90 Hz, 64 × 256 samples and
`dwell1=0.002 s`, `dwell2=0.0005 s`. Independent closed-form expected rows
are `C=cos(2π fN t1) exp(i 2π fH t2)` and
`S=sin(2π fN t1) exp(i 2π fH t2)`. With the declared component order, the
full two-axis FFT has one signed RR peak at bin `(16, 144)` of `+16384`; the
other channels and bins are zero within the predeclared relative tolerance
`2e-11`. The tests also check each raw channel against the formulas at
absolute/relative tolerance `3e-12`, physical scan selection matrices, both
signs of J, off-grid offsets, cancellation, strict schema and HDF5 roundtrip.
No scale, phase or axis fit is used to make the comparison pass.

The exact ideal fixture is a qualified **simulation profile**, not an
experimental HSQC validation. References and external NMRPipe comparisons
remain separate evidence gates. Timing from an interactive run is not a
performance benchmark.

## Stage record — 2026-12-01

The prospective fixture was read before implementation and its SHA-256
verified. A separate physical-scan check found the frozen C/S signs at
`t1=0.002 s`, including the N −125 Hz offset; no oracle change was needed.
The full 64 × 256 run then matched each closed-form raw channel with maximum
error below `1.9e-14`. Both NumPy and the existing native FFT produced the
declared `(16, 144)` RR peak with amplitude `16384` within the frozen
tolerance; the largest other-bin magnitude was below `3.2e-11`. HDF5 native
readback preserved all components. The focused tests also covered editable
transfer timing, both signs of J, off-grid offsets, cancellation, resource
admission and malformed result bridging. The producer ran
`tests/spinforge/test_states.py` together with the existing two SpinForge
reference modules: **23 tests passed, 16 subtests passed, zero skips**.
The isolated Windows source used the existing compiled native extension from
the main workspace; no rebuild or new dependency was required. These are
producer checks; independent review and the public application entrypoint
remain separate gates. No end-to-end performance benchmark or experimental
data comparison was run.
