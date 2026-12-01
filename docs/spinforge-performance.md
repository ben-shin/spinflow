# SpinForge performance experiment

This development comparison measures the unchanged SpinForge tasks on baseline
`0ab989058c08363c23ae700b80cdb65377764178` and the optimized source tree
`e4005615da3bb9b42234fa4172966b05d75b4233`. The final documentation adds no
runtime changes to that measured tree. The [protocol](spinforge-performance-protocol.md)
was frozen before formal measurements; [compact results](evidence/spinforge-perf3-linux.json)
include every timed sample and the separate memory samples.

On this one Linux environment, warm HSQC States 64×256 simulation fell from
344.04 to 76.29 ms. A fresh source CLI simulation, including startup, native
FFT, HDF5 writing and hashing, fell from 2550.91 to 1049.46 ms. Callback-enabled
simulation fell from 348.87 to 222.38 ms. These are different scopes: none is a
measurement of rendered GUI latency or a whole experimental study.

## What changed

The coherent engine reuses bounded preparation within an experiment. The
headless States path processes four quadrature rows together; supplying a
progress or cancellation callback retains scalar row order and boundaries.
The open-model path reuses admitted propagators and acquisition preparation.
Lazy package and command imports avoid numerical and I/O imports for help and
ordinary 1D JSON validation. Scientific models, precision, normalization,
resource limits and numerical gates remain unchanged.

## Timing results

One warmup per arm preceded seven alternating AB/BA pairs for each scope.
Values below are medians in milliseconds, before → after. Warm simulation
includes validation and the complete public simulation API. Warm pipeline adds
the existing native FFT and native HDF5 output with its writer's file hash.
Independent hashing and roundtrip checks follow outside the warm timer.
Fresh CLI includes process startup and the full simulation pipeline.

| Task | Warm simulation | Warm pipeline | Fresh CLI pipeline |
| --- | ---: | ---: | ---: |
| H–N INEPT, 1024 points | 4.008 → 3.483 | 5.452 → 4.825 | 2165.85 → 968.23 |
| CPMG-T2, 1024 points | 8.630 → 4.487 | 10.557 → 6.045 | 2155.03 → 984.68 |
| CPMG exchange, 1024 points | 9.967 → 4.647 | 12.431 → 6.712 | 2177.24 → 962.37 |
| HSQC States 64×256 | 344.041 → 76.286 | 343.101 → 78.613 | 2550.91 → 1049.46 |
| HSQC States 128×512 | 1122.686 → 246.202 | 1134.754 → 253.445 | 3327.43 → 1223.74 |

The separate States 64×256 callback simulation was 348.871 → 222.377 ms.
Both arms produced the same ordered 128 progress calls and 10,114 cancellation
checks. Recording these callbacks is included; Qt rendering is absent.

Fresh `forge validate` for the 1D INEPT JSON was 2185.48 → 62.68 ms;
`spinflow --help` was 274.08 → 61.44 ms. A fresh Python no-op was
19.19 → 19.25 ms. These commands use a source-package bootstrap with the normal
CLI entry function, **not an installed console script**. Package imports are
part of fresh command costs and excluded from already-running warm workers.

## Memory supplement

The original `wait4`/`ru_maxrss` observations are retained unchanged. They can
inherit a pre-exec parent high-water floor: the original no-op reported
74,756 KiB. Consequently they cannot establish the no-op's own peak or a
precise memory reduction. A prospective, separate memory-only supplement used
`/proc/self/status` `VmHWM` immediately after the task, before verification,
with three fresh processes per arm and no retiming.

| Scope | Before VmHWM KiB, all three | After VmHWM KiB, all three | Median MiB before → after |
| --- | --- | --- | ---: |
| Warm States 64×256 simulation | 115240, 115192, 115044 | 69812, 70072, 70016 | 112.5 → 68.4 |
| Warm States 64×256 pipeline | 119180, 118732, 119084 | 74064, 74224, 74284 | 116.3 → 72.5 |
| Fresh States 64×256 CLI | 118844, 118972, 118824 | 73176, 73288, 73164 | 116.1 → 71.5 |
| Fresh 1D validation | 111892, 111868, 111820 | 18716, 18708, 18628 | 109.2 → 18.3 |
| Instrumented Python no-op | 11716, 11636, 11652 | 11688, 11696, 11664 | 11.4 → 11.4 |

These are process lifetime peaks including imports, input setup and the task,
not incremental kernel allocation or a hard memory cap. Raw `VmRSS`,
`ru_maxrss`, and final peaks after verification are also retained. The optimized
fresh validation imported neither NumPy, SciPy nor h5py. A GUI process may
already have those modules loaded; these rows do not imply GUI memory savings.

## Correctness and platform limits

Every timed output was checked outside the timer: all available FIDs, times,
event and trajectory densities, site populations, four States channels, native
spectra, complete project/provenance/metadata and callback transcripts. The
corresponding arrays and serialized native files were byte-identical across
arms in this cohort. Each native file was reopened; inputs and immutable result
behavior were checked. Existing raw-density/FID/FFT gates were unchanged.

The platform was WSL Ubuntu 26 with CPython 3.14.4, NumPy 2.5.4, SciPy 1.18.1
and h5py 3.16.0. Both arms used CPU 0 and one BLAS thread, verified through both
loaded OpenBLAS libraries. Source and outputs were on Linux temporary storage;
the unchanged dependency environment was on the mounted workspace. OS/code
caches were warm or uncontrolled; a common external bytecode cache was primed
by the warmups. No environment changed during either experiment. An A=A pilot
checked the driver and is not a performance claim.

Both arms used the same fingerprinted existing native module. Its C++ and
PocketFFT numerical inputs match the baseline; its older build's CMake and
package-configuration raw hashes differ. This is no native-kernel speedup or
fresh-build qualification claim. Official Ubuntu 24.04 CP312/313 installed
wheel, external QuTiP and kit/X11 checks are separate topic-branch CI gates.
At this documentation checkpoint they are pending. The baseline's unrelated
mixed-Qt source-test failure remains unchanged and separately disclosed; these
results do not turn the known four-of-five-job baseline into a full green run.
The historical S19 six-of-18 acquired peak-target failures also remain separate.

## Reproduce

Use exact canonical source exports for the two revisions, an unchanged matching
native extension in a separate directory, and a Python environment containing
the recorded dependencies. Choose an available CPU and unused output paths.
Run from the candidate source root on Linux; the paths below are examples.

```bash
python benchmarks/spinforge_perf3.py \
  --before-root /tmp/perf-before --after-root /tmp/perf-after \
  --native-package /tmp/perf-native --work-dir /tmp/perf-trials \
  --output /tmp/perf-results.json --cpu 0
python benchmarks/spinforge_perf3_memory.py \
  --driver /tmp/perf-after/benchmarks/spinforge_perf3.py \
  --before-root /tmp/perf-before --after-root /tmp/perf-after \
  --native-package /tmp/perf-native --cache /tmp/perf-trials/pycache \
  --protocol benchmarks/fixtures/spinforge-perf3-memory.json \
  --work-dir /tmp/perf-memory --output /tmp/perf-memory.json --cpu 0
```

The default timing protocol is
`benchmarks/fixtures/spinforge-perf3.json` (SHA-256
`5c0742e0fd60dd12b88f75a4d53a8e21f3e7b42d7bf6d48305a4d2ac075b52a1`).
The supplement protocol is
`benchmarks/fixtures/spinforge-perf3-memory.json` (SHA-256
`0cef5620c9a2bb30db1f9bee26c3937b2fce628b7113ab855d557b02dd2badbd`).
Benchmark scripts are developer tools; normal startup gains require no extra
production dependency. Existing tester kits remain baseline kits. Optimized
topic-branch kits must be identified by their own exact commit and checksums.
