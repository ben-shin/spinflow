# Signed contour aggregation, 2026-11-30

The viewport fallback previously made one Python iteration per displayed block, up to 36,864 iterations, with separate extrema reductions. Cropped and irregular views now reduce four source views: full blocks, the last column, the last row, and their corner. Reductions write directly to output views. Explicit zero clamping preserves the scalar fallback's positive-zero bits. The contiguous/divisible fast path, display cap192x192, precision, source block boundaries, physical coordinates, levels, signs, and path construction are unchanged. No cache or new dependency is introduced.

The timed aggregation planes and offscreen Qt workload are deterministic synthetic float32 arrays. The separate acquired-plane geometry check is untimed.

Single Windows host, sequential interleaved reference/candidate calls after one warmup, nine aggregation pairs and seven offscreen Qt draw pairs:

| Workload | Reference median | Candidate median | Ratio |
|---|---:|---:|---:|
| Full irregular2048x4096 float32 |135.43ms|12.58ms|10.77x|
| Partial zoom1794x3509 |170.49ms|14.41ms|11.83x|
| Existing fast2304x4608 |18.62ms|19.89ms|0.94x|
| Workbench contour draw of partial zoom |198.98ms|41.77ms|4.76x|

The unchanged fast path ranged from1.05x in the initial run to0.94x in the final run; do not claim a fast-path improvement or guaranteed regression bound from these samples. Qt numbers measure the actual `_draw_contours` call, including path construction, not event-to-screen latency or frame rate. This is Windows evidence, not Linux qualification. Raw samples, versions and exact geometry checks are in [contour.json](contour.json).

Separate untimed tracemalloc calls measured reference/candidate peaks of304328/351368 bytes for the full irregular frame,291304/335252 for zoom, and444148/444228 for the existing fast path. These are traced allocations, not process RSS. Input planes and opaque Qt allocations are outside that estimate. The fallback owns two result grids and at most two transient boolean grids while clamping; its source block reshapes are views. Temporary/output storage scales with the requested output grid, not source plane area. The default cap bounds each grid by192x192; callers choosing larger `max_samples` increase that bound. Nothing is retained between calls. Fresh-process working-set/RSS capture is available in the driver and must be labeled lifetime peak including imports and source construction, rather than kernel-only storage.

Validation:58 byte-exact reference/candidate frame cases (float32/64, zero ties, singletons, empty/partial views, reversed axes, unchanged source),24 exact QPainterPath geometry cases across both signs and axis orientations, and48 focused existing/new viewport/GUI tests pass. One existing session-rollback GUI test fails on both reference and candidate because this Windows source runtime has no native FFT extension; it was explicitly deselected for the48-test rerun. It is not a contour failure or a claimed full-suite PASS. The new15 regression cases independently check scalar extrema and source-sharing reshape views. No assignment/batch code changed.

## Repeat on Linux

Use an existing environment with the project's pinned NumPy and dependencies. Both source roots must contain `src/nmrnext` (or pass each `src` directory). Run in an exclusive timing window:

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
  python -I -B benchmarks/contour_workload.py \
  --reference /absolute/reference-checkout --candidate /absolute/candidate-checkout \
  --output contour-linux.json --repeats 9
```

No Qt is needed for aggregation. Add `--qt` with existing PySide6/pyqtgraph and `QT_QPA_PLATFORM=offscreen` for the separate actual draw measurement. For two separately launched lifetime memory observations, run the same driver once with `--memory-arm reference --output contour-rss-reference.json`, then once with `--memory-arm candidate --output contour-rss-candidate.json`. Linux uses `getrusage(RUSAGE_SELF).ru_maxrss`; Windows uses `GetProcessMemoryInfo.PeakWorkingSetSize`. Source generation can dominate these lifetime peaks. The driver never installs anything or fetches acquired data, verifies both source hashes and exact output bytes, and emits sanitized relative source labels.
