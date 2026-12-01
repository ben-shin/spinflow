# SpinFlow tutorials

SpinFlow is experimental. Start with the offline synthetic example, then try the optional desktop or public-data examples. Synthetic outputs demonstrate the workflow; they do not validate real NMR measurements.

For the `codex/spinforge` development branch, the [SpinForge walkthrough](../spinforge.md)
starts from an editable H–N INEPT project and follows its complex FID through
native save/reopen and ordinary FFT processing. It also covers the bounded
States example, calibrated coordinates and parameter sweeps. The published
beta installer below predates SpinForge.

The [processing-session walkthrough](processing-session.md) describes ordered recipe editing, bounded region analysis, save/reopen and CLI replay in the 0.3 beta line. This b3 experimental release includes selected-region scientific figures, bounded adaptive viewport inspection and persistent acceptance-runner records. See [Stage 21](../stage21-results.md) and the retained [b2 qualification status](../v1-qualification-results.md). To assess an installed build on your Ubuntu machine, use the [Linux acceptance runner](linux-acceptance.md) and complete its blank human record. Those controls are absent from the older v0.2.0 prerelease.

## 1. Your first spectrum, offline

On Ubuntu 24.04 x86-64 with CPython 3.12 or 3.13 and `python3-venv`, the commands below install the published **0.3.0b3 experimental beta**. Its exact CI and actual public-download checks are recorded in Stage 21. Installation needs network access for the wheel and dependencies. The core installation needs neither Qt nor Matplotlib. For a desktop and figures, rerun the installer with `--gui --plot`; existing extras are retained. A different Python version or SpinFlow version requires a different `--prefix`. See the [installation instructions](../../README.md) for details.

```sh
curl -fLO https://github.com/ben-shin/spinflow/releases/download/v0.3.0b3/install-spinflow.py
python3 install-spinflow.py --version 0.3.0b3
. "$HOME/.local/share/spinflow/0.3.0b3/bin/activate"
spinflow doctor
```

Check that the native backend reports `available: true`. The following workflow runs offline.

From any writable working directory, choose a **new** directory name:

```sh
spinflow first-spectrum first-spectrum
spinflow inspect first-spectrum/phased.nmrh5
```

The command creates `first-spectrum/` and prints a JSON list of files. It will refuse an existing directory, even an empty one. Its parent directory must already exist. If interrupted or an error occurs, the new directory may contain partial outputs: choose another new name after inspecting the error.

Open `analysis.csv` in a spreadsheet or read `analysis.json` for full peak, region and integration details. You should see two signed peaks at point indices 320 (positive) and 224 (negative), with two small integration regions. These are synthetic, not molecular assignments. The raw data are labelled synthetic and retained in `synthetic-raw.nmrh5`; `processed.nmrh5` is the transformed spectrum and `phased.nmrh5` is the corrected result. The processor deliberately adds +35° of phase in `process.json` and corrects it by −35° in `phase.json`. This is a known manual correction, not an automatic phase estimate. The original source stays unchanged.

To replay, edit copies of the recipes so their `output` fields name new files in the same folder; `input` and `output` paths are relative to the recipe's location. Then run:

```sh
spinflow plan first-spectrum/process-copy.json
spinflow run first-spectrum/process-copy.json
spinflow compare first-spectrum/processed.nmrh5 first-spectrum/processed-copy.nmrh5
```

For example, set the copied recipe's output to `processed-copy.nmrh5` before those commands. Repeat with a copy of `phase.json`, pointing its input at the replayed processed file and output at a new name. `run` refuses existing outputs. Comparison is a replay check, not an independent scientific validation.

With the optional plot extra installed, make a figure at a new path:

```sh
spinflow figure first-spectrum/phased.nmrh5 first-spectrum/spectrum.svg --analysis first-spectrum/analysis.json
```

## 2. Explore the workbench

Install the optional GUI extra using the [installation instructions](../../README.md), then run `spinflow gui` on a desktop with a display. Click **1D demo**, then **Process** to make a spectrum. In **Analysis / figures**, choose **Pick peaks**; use **Save current result…** to save a new native file. Alternatively, **Open spectrum…** opens `first-spectrum/phased.nmrh5` from the CLI example. Use **Open acquisition folder…** for a supported raw acquisition directory. Preview is not the applied result; click **Process** before saving. See the [workbench guide](../gui.md) for channel selection, workflows and export losses.

## 3. Optional public acquisitions

The [public-data walkthrough](public-data.md) uses separately downloaded, hash-checked Bruker and Varian data and the tagged source archive matching your installation. Its b3 source-tag commands match the published release; earlier versioned archives remain immutable. It requires internet access. Data are not redistributed with SpinFlow.

For a smaller acquired 1D example, follow the [ASU calibration walkthrough](asu-calibration.md): fixed processing, phase diagnostics, relative-Hz peaks/areas, figures and session/CLI replay, with scientific and human acceptance still unverified.

## Interpretation and troubleshooting

Automatic phase fits a restricted positive, separable line model and can refuse unsuitable data. Inspect its diagnostics and the resulting spectrum; manual phase is available in recipes and the GUI. Peak picking finds signed local extrema, not assignments. Integrals are signed relative intensity times Hz (or Hz² in 2D), not concentrations. Thresholds, bounds, baselines and referencing require scientific judgment.

Whole-spectrum analysis is capped at 2,000,000 points per component, including mask creation. In the older v0.2.0 flow, crop a frequency-domain spectrum first and then create masks for that grid. The 0.3 beta line can analyze a bounded region of the applied large result, retaining parent coordinates; see the [processing-session walkthrough](processing-session.md). Published b2 can save a scientific figure from that selected applied region; unselected figures retain the four-million-sample guard. Its display remains sampled after zoom; the b3 viewer refreshes bounded visible samples. Masks and reports stay tied to their dataset digest. See [analysis regions](../analysis-regions.md). For unsupported formats or acquisition modes, consult [format profiles](../formats.md). If `spinflow` is not found, activate the installation environment; if `doctor` reports the native backend unavailable, revisit installation. GUI and figure errors can indicate missing optional extras or a desktop display. `spinflow --help` lists commands; structured JSON errors identify refused operations.
