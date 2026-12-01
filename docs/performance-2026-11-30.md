# Development performance and batch setup, 2026-11-30

This development candidate improves repeated label measurement and cropped contour preparation, and adds a CLI helper for creating batch manifests. The initial comparisons below use source copies of base `515bb90203fb4a0056a279e5af865c90417ca477` on one Windows host. A separate [Linux contour follow-up](evidence/perf-2026-11-30/contour-linux.md) records the unchanged aggregation kernel under WSL/Python 3.14; it does not measure Qt or qualify Ubuntu 24.04 CPython 3.12/3.13 release wheels. Installed-wheel and general backend performance remain separate checks. No numerical tolerance, processing recipe, point cap or output precision was relaxed.

## Final combined batch throughput

A controlled Linux `run_batch` workload on the actual frozen R1 candidate processed eight synthetic F64 four-quadrature spectra with 64 fixed labels each. Median elapsed time was **543.307 to 446.309 ms: 1.22x throughput, 17.85% less time**, approximately 14.72 to 17.92 spectra/second. This includes ordinary preflight and input hashing, one reference operation, assignment measurement, native output writes and hashing, and all immutable JSON/CSV/journal generations with existing fsync behavior. It is a complete batch-call measurement, rather than a projection from the isolated API speedups below.

Five alternating AB/BA pairs used fresh processes, the same absolute inputs/outputs/manifest, one CPU and five thread settings of one, NumPy backend, one thread and a 64 MiB array-memory budget. Before samples ranged from 532.758 to 565.740 ms; after samples from 443.332 to 454.699 ms. No warmup batch, replacement or extra timed run was used. Imports, fixture construction, preserving completed runs and independent comparison were outside the clock. Input files and manifests were precreated on the normal Linux `/tmp` filesystem; page-cache state was uncontrolled and preconditioned by setup. No cold-disk or large acquired-study throughput claim follows.

Each run retained **432 measured, 48 missing (`not_found`) and 32 ambiguous rows**. Complete rows, returned identities and native arrays/axes/metadata/provenance agree. The post-clock audit also found all **49 files per run byte-identical across all ten runs**, including native outputs, every receipt generation and commit markers, and verified 880 recorded native-output hash fields. Although the driver permits comparison substitution of independently verified HDF5 output-hash fields, no such variation occurred. The published driver strengthens post-clock historical-hash verification without changing the timed product call.

Median process-lifetime peak RSS was **126,672 versus 126,512 KiB**, roughly 124 MiB in both arms. This includes imports, fixture and report state, not incremental operation memory or aggregate host memory; the small difference is not evidence of memory savings. The 64 MiB array budget is not an RSS ceiling. Raw samples, source/archive identities and validation details are in [batch-final-linux.json](evidence/perf-2026-11-30/batch-final-linux.json). Reproduce with the same existing Linux environment and explicitly selected roots:

```bash
python benchmarks/batch_workload.py compare --before-root BASE_515_SOURCE --after-root FINAL_R1_SOURCE --output RESULTS_JSON
```

The measured runtime is frozen R1 archive SHA-256 `01c73da53fa2c2fa3f6b1114a5873280be38997c81fe9a02073f0ae80dba6595`, compared with base `515bb90203fb4a0056a279e5af865c90417ca477`. Later publication supplements change evidence, documentation and the standalone post-clock benchmark driver, with runtime and tests held identical to R1.

## Repeated assignment measurements

The complete `measure_assignments` API previously copied normalized metadata repeatedly, tested every pair of integration boxes and built separate immutable views for matching search/integration support. The candidate uses an ordered overlap sweep, avoids repeated owned metadata copies and shares the immutable view when its support matches. Subclasses retain their public-property behavior. There is no persistent cache.

| Full API workload | Before median | After median | Ratio |
| --- | ---: | ---: | ---: |
| One isolated 2D label | 0.676 ms | 0.457 ms | 1.48x |
| 1,000 isolated 2D labels | 806.326 ms | 397.039 ms | 2.03x |
| 300 overlapping labels, all rejected | 41.459 ms | 34.732 ms | 1.19x |
| Five fixed acquired-data boxes | 5.044 ms | 2.704 ms | 1.87x |

These are medians of seven alternating before/after fresh-worker pairs with one warmup. Small-case workers timed 31 calls and the others timed three. Calls include the full API entry through complete result return; input reading/construction, imports, equality checks and serialization are excluded. Workers used one CPU and five thread-environment settings of one before scientific imports. All complete canonical result bytes matched, including statuses, errors, warnings, coordinates, heights and volumes. In the acquired case, W43 remains ambiguous; no stronger candidate was substituted. Exact equivalence does not independently certify concentration or volume accuracy.

The [compact assignment evidence](evidence/perf-2026-11-30/assignment.json) records versions, raw timings, distributions, source hashes and separate allocation observations. Tracemalloc peaks are allocation observations, not RSS; process-lifetime peaks include imports and source construction. The dense rejected case adds 168 traced bytes in this host observation. Existing assignment limits remain in force.

Reproduce using the same interpreter and dependencies for both source roots, an exclusive timing window and the existing hash-pinned public processed input (the driver does not download it):

```bash
python benchmarks/assignment_workload.py compare --before-root BEFORE --after-root AFTER --input-path PUBLIC_TEST_FT2 --output-dir NEW_OUTPUT_DIR
```

The acquired input is the existing nmrglue `plot_2d/nmrpipe_2d/test.ft2` fixture, SHA-256 `7baaaf03137561a39a362ee35dfff0c5a7e480c3c2e0e9fdfe9befc7f6c503b8`, 33,556,480 bytes, with the five existing `tests/fixtures/lab_workflow_case.json` boxes. The driver also provides fresh-worker memory observations; its help lists their scope and arguments.

The assignment table above measures intermediate candidate **A1**, before the following picker change. The separate [Linux A1 record](evidence/perf-2026-11-30/assignment-linux.json) used seven alternating fresh-worker pairs: 1,000 labels improved from 717.516 to 428.884 ms (1.67x); five acquired boxes from 3.990 to 2.808 ms (1.42x). These endpoint measurements exclude disk reads, receipt serialization and durable output writes. They are not whole-study throughput results. The final combined source retains the locked complete 1,000-label and acquired-five outputs in [untimed equivalence checks](evidence/perf-2026-11-30/combined-assignment-equivalence.json); no final combined assignment timing is inferred from A1.

## Subsequent picker change A2

A2 builds on A1 and avoids per-candidate array construction for isolated extrema while retaining the original plateau resolver. It also skips a mask-neighborhood filter only when no mask is supplied. The [Linux picker record](evidence/perf-2026-11-30/picker-linux.json) compares A1 with A2 over seven alternating pairs and fourteen cases, preserving complete canonical reports or typed errors byte for byte.

| Full public picker workload | Before A2 | After A2 | Ratio |
| --- | ---: | ---: | ---: |
| Synthetic 512x512 signed plane, 3,971 peaks including plateaus | 119.94 ms | 54.29 ms | 2.21x |
| Fixed acquired 256x512 ROI | 7.610 ms | 6.781 ms | 1.12x |
| Fixed trace of that acquired 2D dataset | 283.4 us | 248.7 us | 1.14x |

The acquired trace is not a separately validated 1D acquisition. Inputs, module loading and report equality/serialization are outside the clock. Caps, mask/edge rules, tie order, plateau handling and mathematical results are unchanged. Separate untimed traced peaks for the synthetic plane were 16,289,416 versus 16,021,254 bytes; the retained lifetime RSS covers one shared process and all fixtures, so it is not an arm-specific memory comparison. Reproduce with the generic driver and explicitly selected source roots:

```bash
python benchmarks/picker_workload.py --before-root A1 --after-root FINAL --input-path PUBLIC_TEST_FT2 --output RESULTS_JSON
```

## Cropped signed contours

The irregular viewport fallback previously reduced each displayed block in a Python loop. Four vectorized source views now cover full blocks, the last row, last column and corner, while retaining exact extrema, positive-zero bits and geometry. Display resolution is unchanged; the optimization does not reduce the data presented.

The contour aggregation and Qt timings use deterministic synthetic float32 planes; the separate acquired-plane equivalence check was untimed. A partial 1794x3509 synthetic zoom improved from 170.49 to 14.41 ms median (11.83x) for aggregation, and the actual offscreen Qt contour draw improved from 198.98 to 41.77 ms (4.76x), including path construction. The unchanged fast path measured 18.62 versus 19.89 ms in this run; no fast-path improvement or guaranteed regression bound is claimed. Qt draw timings are not event-to-screen latency or frame rate. Separate traced zoom peaks were 291,304 versus 335,252 bytes, bounded by output-grid storage, with no retained cache. Full raw timings, byte/geometry checks, allocation limits and reproduction commands are in the [contour record](evidence/perf-2026-11-30/contour.md) and [JSON](evidence/perf-2026-11-30/contour.json).

## Create a batch from a saved recipe

The [batch guide](batch-workflows.md) now uses `batch-create` to preserve a saved recipe's operation order and resource settings across an explicit list of inputs. The creator performs path/manifest checks without inspecting, hashing or decoding the spectra. Actual compatibility and source identity checks remain in `batch-plan` and `batch-run`.

```bash
mkdir results
spinflow batch-create series.json --recipe processing.json --output-dir results inputs/run-01.nmrh5 inputs/run-02.nmrh5
spinflow batch-plan series.json
spinflow batch-run series.json
```

Explicit input-format constraints remain enforced on future plans/runs. Native output, exclusive manifest creation, collision refusal, optional explicit label mappings and indexed names preserve separate identities for equal basenames. No automatic fitting, alignment or processing is added to creation.

Independent scientific, robustness and usability reviews accepted the repaired R1 scope. Numerical equivalence, focused regressions and the functional CLI smoke are separate evidence from the comparative timings. Final native runtime results and exact-commit CI are recorded as separate checkpoints. No release or support-profile promotion follows from these timings. The earlier S19 raw-acquisition gate still has six failed targets, and human physical Linux acceptance remains open; these optimizations do not close those scientific or usability gaps.

A separate [Linux CLI correctness smoke](evidence/perf-2026-11-30/batch-cli-linux.json) created a manifest from an existing native recipe, planned and processed twelve small synthetic spectra with one fixed label and CSV output. All three commands exited zero; six shifted unique signals were measured, three were ambiguous and three were missing. Native arrays/metadata matched unchanged inputs, expected heights/volumes and CSV statuses matched, and all source hashes were preserved. This is a functional workflow check, without a whole-study speed comparison; source reading, output durability and receipt costs remain outside the API speedup claims above.

## Native validation checkpoint, 2026-12-01

An additional local Ubuntu 26/WSL Python 3.14 native build and import succeeded with unchanged baseline C++ inputs and matching headers extracted privately, without a system package change. The first broad headless source-tree attempt on the Windows-mounted filesystem **failed: 1,198 passed, 10 failed, three deselected, zero skips and 85 passing subtests** in 313.43 pytest seconds (316.53 seconds diagnostic wall time). All 390 source files and the native module were unchanged during that run. This is retained failure evidence, not a full-suite pass.

The diagnosed groups are six isolated CLI cases lacking a normally installed package, two file-replacement/inode checks on the mounted filesystem, one fixed subprocess startup timeout and an unchanged vendor-license export hash. The canonical `third_party/pybind11/LICENSE` Git blob is 1,684 LF bytes (SHA-256 `83965b843b98f670d3a85bd041ed4b372c8ec50d7b4a5995a83ac697ba675dcb`); the Windows working copy and R1 archive contain 1,713 bytes with 29 CRLF endings (SHA-256 `5494773a5dcf654c0c3c844fbb11cfc4f898ea0ea44cf467f29e5c99097da6e7`). Normalized text is identical, and the outgoing change leaves that original Git blob untouched. No license, numerical criterion, timeout or test rule was changed to pass the attempt.

The [initial compact checkpoint](evidence/perf-2026-11-30/native-checkpoint.json) remains preserved. The later normal installed-wheel run on a native Linux temporary filesystem passed **1,206 tests and 87 subtests, three deselected, zero failures or skips, in 42.27 seconds**. Runtime/tests and their criteria stayed unchanged; the original canonical Git license bytes were restored in the isolated build. All 29 Python package members matched source, wheel and installation, and source/native post-run guards passed. The [corrected native record](evidence/perf-2026-11-30/native-linux-headless.md) and [JSON](evidence/perf-2026-11-30/native-linux-headless.json) preserve both observations. This combined environment correction is not a controlled one-variable causal experiment, and its elapsed time is not benchmark evidence. Qt was absent.

Development product commit [`2456d6b`](https://github.com/ben-shin/spinflow/commit/2456d6bcaba5b062a4d14f4df4c9f2e62b2114d7) contains the tested R1 runtime/tests. Its [first ordinary CI run](https://github.com/ben-shin/spinflow/actions/runs/46543892316) finished with four successful jobs and one failed job. CPython 3.12 and 3.13 headless jobs each passed 1,195 tests and 87 subtests, with 11 unconfigured-data skips and three GUI-name deselections; both wheel and sdist installed smokes passed. The plot-only job passed four tests, and the public-data job passed 1 + 16 + 11 tests with its existing NumPy/native validation steps. The Qt source suite passed 1,348 tests and 101 subtests with nine unconfigured-data skips. Its subsequent installed X11 capture failed at the pre-Qt reviewed-source hash assertion: two observer literals still named base `515bb90`, while the reviewed GUI and viewport bytes had changed. The follow-up changes only those two literals in the capture tool, preserving all provenance, screenshot and scientific assertions. Exact-follow-up CI and four-image capture are pending at this cut. These development checks do not close S19's failed scientific gate or physical-user acceptance, and do not promote a release or support profile.
