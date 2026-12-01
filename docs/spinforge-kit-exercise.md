# Offline SpinForge desktop exercise

This is a usability exercise, not a blank scientific test to carry out by hand.
The launcher already checks signed arrays, FFTs, native files and package
identity. Keep your human observations in `MANUAL_FEEDBACK.md`; automatic
success does not fill that form. No network or acquisition download is needed.

Start with the windows left open by `python3 -I -B start-spinforge.py`.
All `examples/...` paths below are relative to the original extracted kit.
Use the printed report directory for new files, never the kit's examples.
The report contains a copy of this exercise for convenience.

## Open, change, predict and display

1. In the **SpinForge** window, choose **Open…** and open
   `examples/inept-hn.json`. This supplied model transfers H magnetization to N.
2. On **Spin system**, find N in the spins table. Change its **Shift / offset**
   from `-125` to `-100`, keep **Units** as `Hz`, then choose
   **Apply system changes**. Notice that old results are cleared. Use **Save as…**
   to save `my-inept.json` in the printed writable report directory; choose a
   new name on another attempt.
3. Choose an event on **Sequence**, tick **Predict before reveal** and type a
   short prediction in the text box. Choose **Simulate**, wait for completion,
   then **Reveal**. Use **← Previous** and **Next →** to inspect other events.
   Describe whether the signs, units and product-operator text are understandable.
4. Select **Spectrum · existing FFT** in the view selector, then
   **Send shown data to Workbench**. Observe the signed spectrum in the ordinary
   Workbench. Switch back to **FID · time domain** to inspect the complex trace.
   This changed project is your teaching model; it is not experimental validation.

## Compare against a supplied offline spectrum

1. Reopen the unedited `examples/inept-hn.json`, choose **Simulate**, then
   **Spectrum · existing FFT**. This resets your earlier offset edit.
2. Choose **Compare spectrum with acquired / stored reference…**, then
   **Open reference spectrum…** and select `examples/inept-spectrum.nmrh5`.
   This is the supplied synthetic reference, not an acquired sample.
3. Keep matching axis `t` and **Hz**, **All quadrature channels**, and no axis
   reversal. Explicitly tick **I declare that both uncalibrated Hz inputs use
   the same relative carrier frame**: both files here are offsets from the
   same specified model carrier. Leave the optional coordinate-roundoff box off.
4. Choose **Check grid and compare**. Inspect the signed traces, residual and
   descriptive report. Very small FFT rounding differences can remain between
   backends; the automatic checks already apply their frozen numerical gates.
   Record whether you can distinguish simulated, reference and residual views.
   This same-model exercise checks interaction, not agreement with real data.

## Optional bounded exploration or 2D display

- Load **Single spin** from the **Example** selector using **Load example**.
  Choose **Explore coherence / discrete parameters…**. On **Coherence filter**,
  select **After excite**, isotope **1H**, and order `-1`. Choose
  **Run declared exploration**, then try `0` or `+1`. Use the **Real / Imaginary**
  selector. Describe whether the physical total, mathematically selected and
  rejected components are distinguishable. This is algebraic projection, not
  a physical gradient/phase selection experiment.
- On **Discrete parameter search**, choose `excite · H angle (degrees)`, enter
  `0, 90, 180, 270`, choose signed `real` and `max`, then
  **Run declared exploration**. The table keeps every row; the winner index is
  zero-based and is not automatically applied to the project. This bounded
  nominal objective is not fitting or hardware calibration.
- To inspect 2D, close Explore, open `examples/hsqc-states.json`, choose
  **Simulate**, **Spectrum · existing FFT**, then
  **Send shown data to Workbench**. Choose Workbench's contour view if needed.
  The file retains all four quadratures; a selected displayed component does
  not discard the others. Both signs have independent display scaling, so do
  not infer an amplitude ratio from their visual prominence.

The launcher also supplies `examples/hsqc-fid.nmrh5` and
`examples/hsqc-spectrum.nmrh5` for ordinary Workbench reopening. Keep the kit
immutable; use your new report/native files for further work. Manual readability,
discoverability and physical desktop usability remain your observations. The
earlier S19 acquired-data failures are unchanged by these synthetic exercises.
