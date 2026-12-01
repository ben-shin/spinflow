# Optional SpinForge exploration

The ordinary sequence editor and FID/FFT views remain the default. After applying a closed 1D project, choose **Explore coherence / discrete parameters…**. This dialog uses the same bounded `analyze_pathways` and `optimize` APIs as the command line, in a cancellable worker. Changing controls clears previous results; editing the parent project invalidates the entire dialog. Neither analysis changes the original project or automatically applies a winner.

## One-checkpoint coherence filter

Choose **Initial state** or an event boundary, an isotope, and a signed order `q = m(row) − m(column)`. The allowed order range is the number of that isotope's spins. Run the exploration to see the physical total FID, selected algebraic component, and rejected component (`total − selected`). Toggle real/imaginary display; the table contains every complex sample with its acquisition time in seconds. No display threshold changes the calculation.

Selection is a mathematical finite-Fourier coherence projection. Its virtual z tags are not physical gradients or selection scans. The original sequence's receiver, phase-cycle, and ensemble weights remain in all calculations. The report exposes the checkpoint, phase grid, normalization, and complete resource plan. This GUI intentionally supports one checkpoint and one isotope; multiple-checkpoint chains remain available through `spinflow forge pathway PROJECT CHECKPOINTS.json --output NEW.json`. States and open-dynamics projects receive a clear unsupported message instead of an approximate result.

For a simple exercise, load **Single spin**, select **After excite**, and compare orders −1, 0 and +1 for 1H. Inspect which component reaches the declared complex receiver; the sign convention is shown explicitly in the selector.

## Declared discrete parameter search

Choose a pulse angle, pulse phase, or delay duration from the current sequence. Enter 1–64 explicit comma-separated finite values in the displayed units (degrees or seconds), select the signed real or imaginary first acquired sample, and choose maximum or minimum. The plot shows every tested value; the table retains real, imaginary, and magnitude responses for every row. The displayed winner comes directly from the shared API; ties select the first input row.

For H–N INEPT, try the H rotation angle in **transfer-pulses** at `0, 45, 90, 135, 180, 225, 270, 315`. Keep the N rotation and all other controls fixed, then compare the signed first receiver response. This is a finite nominal-model exercise, not continuous optimization, robust hardware calibration, or a fitted experimental spectrum. Changing only one delay changes only that delay: the GUI never silently groups refocusing intervals. The CLI's explicit field-path list can intentionally group same-unit delays.

Both calculations preserve the core's work and memory ceilings and cancellation checkpoints. Invalid or empty grids do not start a worker. A calculation that exceeds aggregate admission is refused; the GUI never reduces precision or drops values to make it run.

## Relaxation, CPMG and exchange

The example selector includes **cpmg t2**, **cpmg exchange**, and **two site exchange**. Open/save and ordinary spin/event edits preserve the complete validated `dynamics` record. The visible model summary names selected spins, T1/T2 in seconds, and, when present, A→B/B→A rates in s⁻¹, site B offsets in Hz, and explicit initial A/B populations. The initial deviation operator remains separately visible in the system tab.

**Edit local T1 / T2…** opens a compact editor for one- or two-spin 1D projects. Select the spins to relax and enter positive times in seconds. The core enforces `T2 <= 2*T1`; invalid or empty selected fields leave the project unchanged. Clearing all selections removes local relaxation; an existing exchange model is retained. Successful application is a normal undoable project edit. This is the local unital Lindblad model: traceless deviations relax toward zero, not an inferred Boltzmann density. Exchange rates, offsets and populations can be edited explicitly in Advanced JSON; no physical parameter is inferred from a plotted curve.

The CPMG example is a 90x excitation followed by sixteen τ–180y–τ echoes with τ = 2.5 ms. The core evolves relaxation/exchange throughout delays and acquisition; ideal pulses remain instantaneous. Inspect the `echo-XX-b` boundaries to follow the echo train. These examples do not establish a fitted relaxation-dispersion model.

## Explicit reproducible receiver noise

Receiver noise stays an explicit headless option so opening a GUI view cannot apply it twice:

```sh
spinflow forge simulate model.json new-noisy-fid.nmrh5 \
  --noise-std 0.01 --noise-seed 42
```

Both options are required together. Noise is applied once to the fresh, complete simulated FID, after physical ensemble/phase-cycle averaging and before FFT. Sigma is the standard deviation per stored real component in normalized simulation units; the explicit uint64 seed uses PCG64. It is a synthetic receiver model, not an instrument-noise estimate or noise within individual scans. The existing helper refuses processed or already-noised data, records seed/draw order/version in provenance, and leaves the noiseless source unchanged. Open the resulting native FID in Workbench for ordinary processing. Requesting the CLI's spectrum output processes that same once-noised FID through the existing FFT pipeline.

Actual Qt tests cover checkpoint controls and every plotted sample, search winners/all rows against the shared API, empty/nonfinite grids, cancellation and stale delivery, visible worker errors, unsupported projects, and CPMG/exchange edit/save/open preservation. The existing installed GUI driver's controls are unchanged.
