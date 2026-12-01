# Compare simulated and acquired spectra

SpinForge compares signed frequency-domain samples on a declared common coordinate grid. It reports the pointwise difference **simulation minus reference**, RMS difference, signed mean difference, maximum absolute difference, and relative L2 difference. These are descriptions of the supplied arrays, not a test of experimental agreement or concentration. Raw acquisition units and dimensionless spin-operator amplitudes usually differ.

## In Workbench

1. Open SpinForge, configure the model, and simulate. Choose **Compare spectrum with acquired / stored reference…**. The snapshot uses SpinFlow's existing FFT pipeline, even if the main SpinForge panel currently displays the FID.
2. Open a processed reference file. Native `.nmrh5` and the existing supported standard readers are available. The dialog reads the header first and shows shape, dtype, nuclei, and axes.
3. Confirm the complete axis map and Hz or ppm units. Declare point reversal explicitly if required. Full quadrature is the default; choose **Real only · component 0** explicitly for a real-only archive.
4. Select **Check grid and compare**. A 1D result shows simulation, reference, and signed residual together, without amplitude scaling. For 2D, the three buttons open each full selected-channel dataset in the existing Workbench contour view.

Changing options or editing the simulation invalidates the old result. File comparison runs off the UI thread. **Cancel delivery** discards its result and waits for the bounded file/array operation to finish safely; it does not terminate a reader halfway through a load.

## Coordinate and channel contract

Both inputs must have one or two frequency-domain spectral axes, the same lengths, and the same known nucleus on each mapped axis. An explicit bijective map resolves differing axis names and order. Reversal changes reference point order only; there is no implicit conjugation. Full comparison requires matching physical quadrature axes and compatible complex-index handedness after reversal. Component bits are permuted with the axis map. Real-only comparison discards other components explicitly and records that choice.

Hz comparison requires identical observation-frequency/reference triples. Uncalibrated relative Hz is accepted only with an explicit declaration that both inputs use the same carrier frame. Ppm requires explicit observation MHz and ppm referencing for both inputs. It can compare different field strengths when their ppm coordinates coincide. Reference offsets must come from declared acquisition/model information, not fitting these arrays.

Exact float64 coordinate arrays are required by default. An optional **float64-roundoff** policy allows only

`abs(x - y) <= 8 * float64_epsilon * max(1, abs(x), abs(y))`

at every corresponding point. This fixed bound covers rounding from equivalent affine coordinate calculations. It does not cover float32 header quantization, uncertain referencing, or a fraction of a frequency bin. It is not an adjustable tolerance. Every axis report includes the actual maximum difference and permitted bound. Neither policy moves or interpolates samples.

Different lengths or lattices are refused. Select the intended common physical region with existing processing tools, or construct the model acquisition on the independently declared reference lattice. The comparison never crops automatically, searches peaks, changes phase, fits an offset, normalizes intensity, subtracts a baseline, or adjusts thresholds.

## Python and command line

```python
from nmrnext.spinforge.compare import compare_files
from nmrnext.io import write_dataset

result = compare_files(
    "simulated-spectrum.nmrh5", "reference.ft2",
    axis_map={"N": "a0", "H": "a1"},
    units="ppm", channels="real",
    reverse_axes=["N", "H"],  # only when the recorded point orders require it
    memory_bytes=256 << 20,
)
print(result.report["metrics"])
write_dataset(result.residual, "new-signed-residual.nmrh5")
```

Use `compare_datasets(simulated, reference, **options)` for existing immutable datasets, or `compare_reference_file(simulated, path, **options)` for a simulation snapshot. `plan_comparison(header1, header2, **options)` performs admission without sample loads. The report is detached JSON; the returned paired views and residual are immutable. Views use the simulation coordinate frame after the declared check; original axis records and input numeric digests remain in the report. Source arrays are unchanged. Paired views preserve input float32/float64 values; subtraction uses float64.

```sh
spinflow forge compare simulated-spectrum.nmrh5 reference.nmrh5 \
  --axis-map t=a1 --units ppm --reverse-axis t --channels real \
  --coordinate-policy float64-roundoff \
  --output new-comparison.json --residual new-residual.nmrh5
```

The CLI defaults to exact coordinates and all channels, with no fit option. Output paths must be new. Omit roundoff/reversal flags when they are unnecessary. API units may also be a complete per-axis dictionary; the CLI applies its selected unit to all axes.

Admission checks both input headers before file sample loads. It limits each input to 16,777,216 component values, accepts a working-array budget up to 1 GiB (default 256 MiB), and reserves input/conversion, canonical views, residual, metric, and coordinate storage. This is a conservative array budget, not total-process RSS. Readers retain their existing expected-header/source-identity guards. Nonfinite inputs and overflowing signed subtraction are rejected. A zero reference norm produces a null relative L2 metric; an unrepresentable finite-input ratio also produces null, distinguished by `reference_l2_zero=false`.

## Fixed acquired-data demonstration

The local qualification used the previously acquired public nmrglue `plot_2d/nmrpipe_2d/test.ft2` fixture, SHA256 `7baaaf03137561a39a362ee35dfff0c5a7e480c3c2e0e9fdfe9befc7f6c503b8`. Its origin is the [nmrglue 2D plotting example](https://nmrglue.readthedocs.io/en/latest/examples/plot_2d_spectrum.html); the existing [public fixture manifest](../tests/fixtures/varian_public_manifest.json) records the exact archive URL, archive/member hashes and access terms. Data remain in the local validation cache and are not redistributed here. Its archived axes are 15N and 13C. Before reading amplitudes, the demonstration selected **15N row 1024 and 13C columns [2048, 2112)**. It retained the 64 signed float32 points unchanged, without averaging.

The 13C header has observation frequency 125.69100189208984 MHz and descending step −12.20703125 Hz. For an even-length, ascending FFT model grid, set `N=64`, `dwell=1/(N*abs(step))=0.00128 s`. Let `first_hz` be the archived coordinate of column 2048. Declare the model carrier as

```python
carrier_ppm = (first_hz - (N//2 - 1)*abs(step) - reference_hz) / observation_mhz + reference_ppm
```

This gives 51.989289918383946 ppm directly from the header. The model contains one 13C spin at zero Hz offset, initial +Cz with coefficient 1, a 90° y pulse, receiver phase 0°, and 64 acquired points. Existing simulation and FFT create the spectrum. No sample amplitudes, heights, or peak coordinates enter those choices. Compare component zero in ppm with the archived point order explicitly reversed.

Exact mode correctly refuses a 7.105427357601002e−15 ppm arithmetic construction difference. The predeclared float64-roundoff policy accepts it without changing samples. The actual comparison gives RMS difference **12854.93941222483**, signed mean **−6729.069169998168**, maximum absolute difference **37912.890625**, and relative L2 approximately **0.9999091613**. A separate exact comparison of the acquired slice with itself gives zero residual. These demonstrate a usable guarded comparison and honest raw differences, not a fitted or equivalent physical model. The archive remains unchanged; the local evidence includes every pointwise residual.

The analytic tests cover signed 1D and four-channel 2D data, axis and component permutations, explicit reversal, incompatible calibration/grids, roundoff rejection beyond the fixed bound, nonfinite/overflow refusal, memory admission before reads, and immutable inputs. Actual Qt tests exercise paired curves, 2D Workbench views, visible errors, stale-result rejection, and edits invalidating the comparison. The local screenshot is an actual offscreen Windows Qt rendering, separate from installed Linux/X11 acceptance.
