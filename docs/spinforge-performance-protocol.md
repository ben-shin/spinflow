# SpinForge performance comparison protocol

This protocol is prospective: inputs, timing boundaries, thread policy, trial
order and agreement gates are frozen before the controlled comparison. The
baseline is commit `0ab989058c08363c23ae700b80cdb65377764178`, tree
`9425261e779b1eac2a12f5af94586863ad102041`. The
[machine-readable protocol](../benchmarks/fixtures/spinforge-perf3.json) includes
complete normalized synthetic projects and their canonical SHA-256 values.
Its initial SHA-256 is `5c0742e0fd60dd12b88f75a4d53a8e21f3e7b42d7bf6d48305a4d2ac075b52a1`.

The intended question is how much a bounded simulation optimization helps both
an already-running process and an ordinary fresh CLI task. An API speedup does
not establish a proportional GUI latency, startup or full-workflow improvement.
The previous developer candidate's mixed-Qt source-probe failure remains a
separate known issue. Its published kits and original evidence are retained;
this performance task does not silently repair or erase that result.

## Fixed cases and lanes

| Case | Frozen size and model |
| --- | --- |
| INEPT control | H–N refocused INEPT, 1,024 complex acquired points |
| States reference | Ideal H/N States, all four channels, 64×256 points |
| CPMG T2 | One-spin local unital T1/T2 model, 16 echoes, 1,024 points |
| CPMG exchange | Two-site offsets/rates with relaxation, 16 echoes, 1,024 points |
| Longer States | The same ideal sequence and dwell times, 128×512 points |

For every case, measure the public `simulate(project)` call in a warm worker,
including its normal validation/preparation. Separately measure the same
already-imported full API task: simulate, bridge, existing native forward FFT,
native file close and mandatory writer hash. Imports and initial JSON reads are
outside those two clocks; mandatory public validation remains inside.

Measure a separate 64×256 simulation with both GUI-style progress and
`cancel() → False` callbacks. Record the complete ordered interleaving of
progress records and cancel calls, with exact transcript/digest agreement.
The simple recording callback body is inside the clock. This tests callback
simulation, without Qt signal delivery, rendering or human interaction.

Fresh-process lanes run the actual CLI full simulation/spectrum endpoint for
each case. Additional controls run actual `--help`, actual `forge validate` on
the frozen 1D INEPT project, and the same Python interpreter's no-op. Parent
timing starts before process creation and ends at process exit, including normal
imports, input read/validation, processing, requested output/hash and stdout.
No-op/control medians are reported separately rather than subtracted.

## Controlled execution

Use one existing Linux environment for both arms, with one logical CPU affinity,
one BLAS/OpenMP thread and one native FFT thread. Fix `PYTHONHASHSEED=0` and the
recorded numerical-library thread environment before imports. Query loaded
NumPy/SciPy OpenBLAS thread counts in numerical workers. Record interpreter,
library, kernel, CPU and binary fingerprints; no environment installation or
upgrade occurs between arms. WSL observations describe this host, not all
Ubuntu desktops or CPUs. Official Ubuntu 24.04 CP312/CP313 installed validation
is a separate CI cohort.

Deploy both exact source snapshots to matching native Linux filesystem paths.
Use one external Python cache prefix and excluded warmups for both arms, so a
pristine baseline without bytecode is not compared with an already-cached live
checkout. Source snapshots stay immutable and pass before/after hash guards.
Filesystem/code caches are primed and otherwise uncontrolled: “fresh CLI” means
a fresh process, not a cold filesystem, fresh installation or first import.

Each case/lane has one excluded warmup per arm and seven measured pairs ordered
`AB, BA, AB, BA, AB, BA, AB`. Trials are sequential; other comparative workloads
must not overlap. Keep every raw observation, failure and interruption. Never
drop outliers or silently substitute retries. Publish milliseconds, ranges,
medians, paired ratios and exact timing boundaries. A new cohort must identify
why it was run and preserve the old one.

The local comparison reuses the same fingerprinted CP314 native extension for
both arms. Its numerical `native.cpp` and PocketFFT sources match the baseline;
its older build receipt has different raw CMake/package-file hashes. This
limitation is recorded explicitly rather than claiming a fresh build of that
extension. No native-kernel speedup is claimed. Final topic-branch CI builds and
tests the actual installed native wheel independently.

## Agreement and memory

Compare every returned FID, time vector, density/trajectory/site history,
population and States channel in every measured trial. Raw complex FIDs use
the unchanged 3e-12 absolute/relative gate; density histories use 2e-12. Time
vectors, axes, normalized project, complete metadata and provenance must match
exactly. Processed spectra retain the existing unnormalized FFT convention:
2e-11 relative and point-count×2e-11 absolute. Each arm also checks its existing
FFT against the identical actual raw samples with the strict 2e-11 transform
gate. No alignment, rephasing, amplitude fit or precision reduction is allowed.

Every native round trip must preserve its own complete arrays exactly and all
serialized metadata/provenance. Record file SHA-256 independently; cross-arm
file-byte identity cannot replace full numerical/semantic comparisons. Callback
transcripts are compared completely, not only by their digest. All result
arrays must retain their immutable public behavior, and input projects must
remain unchanged.

For warm operation memory, run additional fresh single-task workers and report
the lifetime high-water mark immediately after the task, before postchecks;
imports/fixture setup remain included. Also disclose final lifetime peaks after
verification. Fresh CLI memory is the individual child process's `wait4`
high-water RSS. Linux values are KiB. None is a hard RSS cap or an incremental
operation-only allocation measurement. Resource-admission estimates remain
accounting policies and are not relabelled as measured RSS.

Validation after the final source freeze includes relevant regression,
acquired-processing controls and independent simulations, plus normal installed
topic-branch CI/kit checks. Numerical gates and the existing unrelated Qt test
remain unchanged. No release, tag, merge or main update is part of this task.

## Prospective memory-only supplement

After the original clocks finished, an inherited pre-exec `ru_maxrss` floor was
identified. Those original observations remain unchanged. Before any additional
memory measurements, `benchmarks/fixtures/spinforge-perf3-memory.json` was frozen
with SHA-256 `0cef5620c9a2bb30db1f9bee26c3937b2fce628b7113ab855d557b02dd2badbd`.
It specifies three fresh processes per arm, alternating AB/BA/AB, for States
64×256 simulation, its native pipeline, fresh States CLI, fresh 1D validation
and an instrumented Python no-op. No timings are collected again. The separate
runner reads the actual process's `/proc/self/status` VmHWM and VmRSS before
verification, retaining raw rusage and final verification peaks too. Imports
and setup remain included. Source, inputs, CPU, dependencies and scientific
checks are the same as the original experiment.
