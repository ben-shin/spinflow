# Try the exact SpinForge Linux candidate

Use the **`spinforge-user-test-cp312.zip`** artifact from the accepted
[`codex/spinforge` CI run](https://github.com/ben-shin/spinflow/actions/workflows/ci.yml?query=branch%3Acodex%2Fspinforge).
This is the default for Ubuntu 24.04's Python 3.12. Choose the separate
`cp313` ZIP only for ordinary CPython 3.13. Download requires GitHub sign-in;
the delivery handoff also supplies the same ZIP locally, with its SHA-256 and
size. Artifacts expire after seven days. No release or tag is created.

Choose a run for the exact supplied commit, with successful automated kit
checks. A moving branch name or the package version alone does not identify
the tested candidate. The ZIP's `manifest.json` records its commit, source
tree, ABI, wheel hash, dependency versions and originating CI run. Hashes
record byte identity; they are not a claim of signed authentication.

## One command on your Ubuntu desktop

Requirements are **Ubuntu 24.04, x86-64, CPython 3.12 or 3.13 with its standard
GIL, venv/ensurepip support, and an X11/Xwayland graphical desktop**. Other Linux
distributions, ARM, Windows and free-threaded Python are outside this kit's
binary support. Keep the extracted kit intact, in a folder you can read.

Extract the matching ZIP in your file manager, open a terminal in that folder,
and run:

```sh
python3 -I -B start-spinforge.py
```

For CP313, use `python3.13` in place of `python3`. The launcher checks the
platform, exact candidate, complete offline wheelhouse and hashes before
installation. It creates its own virtual environment, runs installed CLI and
array assertions, then opens the actual installed Workbench and SpinForge.
There is no activation, compiler, checkout import, shell modification or
automatic system-package installation.

Python dependencies, including Qt Essentials, are in the wheelhouse. Once
the ZIP is downloaded, installation uses `--no-index --require-hashes` and
needs no PyPI access. The GUI kit is larger than the ordinary core install;
the delivery lists its actual download size. Leave space for both the ZIP,
extracted wheelhouse and installed environment. Network is needed to obtain
the kit and, if missing, Ubuntu prerequisites. QuTiP is an optional validation
dependency in a separate CI environment; it is not installed by this kit.

If Ubuntu lacks system prerequisites, install its normal packages first:

```sh
sudo apt-get update
sudo apt-get install python3-venv libegl1 libopengl0 libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0
```

For a separately installed Python 3.13, its matching venv support must already
be available. The launcher reports missing prerequisites and retains its
failure record. It does not add repositories or change your interpreter.

## Automatic checks and your feedback

The first command prints two locations. The default installation is under
`~/.local/share/spinflow-user-tests/`, with commit, ABI and wheel identity in
the directory name. A new `~/spinforge-test-COMMIT-TIMESTAMP/` holds writable
examples, native files, screenshots and reports. Both are outside the kit.

Explicit modes are:

```sh
python3 -I -B start-spinforge.py --verify-only
python3 -I -B start-spinforge.py --gui-check
python3 -I -B start-spinforge.py --open-gui
```

`--verify-only` needs no display. `--gui-check` runs real widgets and closes
normally; the launcher selects Qt's `xcb` platform and needs `DISPLAY` from
X11 or Xwayland. Native Wayland is outside this acceptance path. `--open-gui` is the default
and leaves the windows open after the automated exercise. On CI, both modes
run from the actual uploaded-and-downloaded ZIP, with Xvfb/Openbox for X11.
The existing complete source/Qt tests and installed wheel/sdist checks remain
separate gates.

The objective checks cover:

- Installed package/native versions, module origins and every production
  member against the same wheel; no source checkout import.
- The signed H–N INEPT FID, all four ideal States channels, both existing
  SpinFlow FFT axes, native array/metadata round trips and occupied-output
  refusal. INEPT detects N at −125 Hz; the default States real maximum is
  at zero-based `(16, 144)` on its `(64, 256)` grid.
- A real Workbench → SpinForge workflow: open a specific project, change a
  scientific setting, inspect/predict/reveal, simulate, save/reopen, hand off
  the result and display the 2D output. GUI processing uses its existing NumPy
  FFT; the headless CLI also exercises the compiled native FFT.
- An exact signed self-comparison and zero residual, which check the plumbing
  and do not establish agreement with an experimental sample.

Successful runs write `objective-report.json` and detailed `automatic/report.json`;
GUI checks add `gui/gui-report.json`, screenshots and observations. Automatic
status is separate from **manual usability `NOT_EVALUATED`**. Fill in the blank
`MANUAL_FEEDBACK.md` for readability, control discoverability, physical desktop
interaction and your intended workflow. No human needs to repeat machine
assertions to complete that form. If a check fails, keep `failure.json` and
the partial evidence; no automatic success is inferred.

The kit README links its offline `GUI_EXERCISE.md`, also copied beside your
feedback form. It walks through real edit/predict/reveal controls, comparison
against a supplied synthetic spectrum, optional bounded Explore controls and
the 2D display. The same [exercise is readable here](spinforge-kit-exercise.md).

The States report keeps the original rounded-trigonometry/full-FFT comparison
as an explicit diagnostic, with its original threshold, discrepancy and any
FAIL. Near-zero bins can expose accumulated rounding already present in that
analytic input. Separate mandatory checks retain the raw signed physics gates,
strict transform parity using the identical actual samples, and the previously
frozen full ideal-spectrum gate, signed peak and zero-background measurement.
The [development record](DEVELOPMENT_LOG.md#spinforge-user-test-candidate--2026-12-01)
retains the first failed delivery and explains those distinct checks; a
diagnostic mismatch is not relabelled as an allclose pass.

This is a bounded educational candidate. Named small-spin analytical cases,
[independent coherent](spinforge-external-validation.md) and
[open-model QuTiP controls](spinforge-external-validation-open.md), public-data
processing controls and the exact candidate package have distinct automated
evidence. They do not certify arbitrary experiments, RF hardware, vendor parity,
concentrations or physical researcher acceptance. The earlier **S19 acquired
qualification still failed six of eighteen target checks** and remains
[separately recorded](bruker-qualification-results.md).

## Repeat, choose locations, or remove it

Rerunning the command reuses only the same owned candidate prefix and creates
a fresh report directory. An interrupted owned install may retry without
deleting foreign files. Existing outputs, unrelated directories, another
candidate's prefix and dangling links are refused. You can choose new paths:

```sh
python3 -I -B start-spinforge.py --verify-only --prefix "$HOME/spinforge-candidate" --output "$HOME/spinforge-check-01"
```

For another report, choose a new output name such as `spinforge-check-02`.
Keep the kit unchanged. To reclaim storage, close both windows and use your
file manager to move **only the printed owned installation directory** to
Trash. Remove the downloaded ZIP, extracted kit and report folders separately
if no longer useful. Other installations and system packages are unaffected.

For a lighter headless installation or a source build, the existing
[Linux build guide](linux-build.md) and bootstrap remain available. This kit
does not change the core's optional-dependency policy.
