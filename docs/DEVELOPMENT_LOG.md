# Development log

## Stage 10 — Linux user-testing preparation

The public [Linux CI record](public-validation.md) establishes Ubuntu 24.04 source, native wheel, sdist and offscreen Qt checks for published commit `17bc266d9f341836e553f38797f576b1572b6a78`. This stage adds a guided [synthetic desktop test](linux-user-testing.md), improves Linux GUI installation and error guidance, and adds a portable path to replay a GUI processing session through the CLI. Frozen executable tree `fa1e666bd9af6cc3ca6e6570b694919fbaa586cf` passed ten automated GUI workflow groups on a virtual Ubuntu X11 display with a fresh GUI-only installed wheel. A separately upgraded installed-wheel test environment passed the complete 168-test/100-subtest suite under QEMU TCG with the stated startup-timeout allowance. The private historical work log and detailed local validation artifacts are intentionally outside this repository.

Human desktop interaction on X11/Wayland, researcher usability, permitted real acquisition processing, independent external consumer reopening and NMRPipe parity require separate evidence. The [roadmap](../ROADMAP.md) retains those gates.

## Stage 11 — bounded public Bruker 1D and analysis candidate

The [public acquisition walkthrough](real-bruker-and-analysis.md) fetches hash-pinned BMRB files into an ignored local folder. It declares a positive recorded-delay correction and fixed reference, a bounded 1D automatic phase estimator, signed 1D/2D extrema and relative region integrations, and optional figures. The CLI keeps JSON/CSV analysis available without Qt or Matplotlib; figure rendering requires the optional plot extra. The frozen Stage 11 source passed 328 tests and 100 subtests on Windows with the public acquisition present. Its exact archived candidate then built a Linux wheel and source distribution; fresh core, Qt-free plot and GUI/plot installs passed their scoped checks, while a separately upgraded installed-wheel test environment passed 328 tests and 100 subtests on Ubuntu 24.04 under QEMU TCG with the documented startup allowance. The [validation record](public-validation.md) gives the exact tree, artifact hashes, methods and limits. The earlier [Linux CI result](https://github.com/ben-shin/spinflow/actions/runs/40773797213) validates Stage 10 source only; Stage 11 GitHub CI remains pending. The private historical work log retains detailed producer and reviewer findings.

The one archived acquisition checks eight peak positions only. Phase, amplitude, integral equivalence, general Bruker profiles, independent consumer reopening and NMRPipe parity are still open gates.


## Stage 12 — bounded public Bruker 2D (2026-10-29)

The [public 2D protocol](real-bruker-2d.md) adds fully sampled States-TPPI and Echo-AntiEcho imports, direct-axis recorded-delay correction across all quadratures, and bounded joint both-axis automatic phase with explicit replayable operations. GUI and CLI use the same processor; 2D phase requires the complete four-channel tensor. Fixed HSQC/TOCSY recipes target exponential damping of 1% at the original acquisition duration, with a separate first-point scale of 0.5. After correction trims 69 direct samples, the retained direct endpoint factors are 1.8623389% (HSQC) and 1.3642607% (TOCSY); indirect remains 1%. This damping broadens lines and sacrifices resolution. Twenty-five hash-pinned source/reference files stay outside Git.

Both acquired public datasets pass the fixed peak and signed physical-region ratio gates with NumPy and native backends. The 30% relative-volume tolerance is a predeclared engineering gate; observed non-anchor errors are 2.45%, 8.20%, 13.32% and 8.30%. The weak curated HSQC LR signal is not established as separately resolved. These checks do not establish absolute vendor amplitudes, concentrations or broad acquisition support. Targeted Windows controller/CLI checks passed 38 tests and 14 subtests, including both acquired controller cases; separate acquired CLI cases passed 2 tests. A Qt/Matplotlib import-blocked core check passed 82 tests. Full frozen-candidate, Linux-runtime and independent release review results are recorded in the [validation record](public-validation.md) when available; publication and Stage 12 hosted CI remain pending at this checkpoint.


Stage 12 consolidated repair batch 1 preserved the numerical recipes, ROIs and tolerances while rejecting explicit inconsistent DIGMOD/direct-sweep metadata, completing decoder fingerprints and clarifying damping endpoints. The repaired frozen Windows candidate passed **438 tests and 101 subtests in 29.27 seconds**, with **zero skips or failures**, Qt/Matplotlib and both public corpora present, project-local temporary paths and ordinary startup deadlines. All 95 public file hashes were identical before and after the run (SHA-256 of the recorded hash manifest `46b00640916b162a8e9ae54e0c8674733cea638c5ce12a7183efdad8bf590e97`). Only documentary evidence updates follow this test snapshot; Linux runtime validation and independent release closure remain pending at this checkpoint.


The frozen Stage 12 Linux wheel passed the full copied suite: **438 tests and 101 subtests, zero skips/failures, 250.82 seconds** under QEMU TCG. A fresh core environment excluded Qt and Matplotlib; three plot/GUI/test environments were reused and upgraded to the exact wheel. Actual acquired CLI processing, both-axis tensor/metadata replay, fixed volumes and a separate production peak-picker target check passed. Nine automated virtual-X11 workflow groups and normal installed-console window close passed. The [validation record](public-validation.md) identifies artifacts and the startup-only factor-3 allowance. Actual picker-to-curated HSQC errors are reported separately from tiny raw-versus-archive ROI-grid differences; weak LR recovery, general quantitative accuracy, human desktop use, GPU/Wayland behavior and NMRPipe parity remain unestablished. Stage 12 hosted CI remains pending.

## Stage 13 — controlled format coverage and difficult spectra (2026-10-29)

The [Varian/Agilent protocol](real-varian.md) adds controlled raw 1D and selected States 2D imports, checked against independently stored NMRPipe data and coordinates with explicit reference and frequency orientation. An experimental single-block real 1D JCAMP-DX Hz/AFFN reader has synthetic evidence only. A corrected quadrature-handedness record distinguishes coordinate reflection from sample reversal. Digest-bound [analysis regions](analysis-regions.md) provide optional phase anchors, separate noise samples and a reference-linear integration baseline, with a documented crop-first workflow for large spectra.

Executable tree `a9b26f124ca4cc201258a88c8c8d4bff58b85567` passed **644 tests and 101 subtests** in an installed Linux wheel under QEMU TCG, with no skips or failures. Thirteen installed-core CLI checks and nine automated virtual-X11 groups also passed; the [validation record](public-validation.md) describes the source, artifact hashes, environments and startup-only TCG allowance. An eight-pair integration benchmark and a separate Windows measurement show reduced time and traced allocations on the measured cases; neither establishes bare-metal, process-RSS or NMRPipe performance parity.

The fixed difficult-protein trial still refused automatic phase after correcting handedness: no candidate met the unchanged line-model gate. Masked and default noise estimates each recovered the five checked boxes; this is a neutral result, not general recovery or concentration validation. General vendor encodings, real JCAMP data, independent export reopening and human desktop use remain unverified. Publication and hosted CI are pending at this checkpoint.

## Stage 14 — experimental release preparation (2026-10-29)

The `0.2.0` candidate prepares a binary-first Ubuntu 24.04 x86-64 installation for CPython 3.12 and 3.13, with separate optional Qt and plotting dependencies. The installed `first-spectrum` command creates a reproducible synthetic workflow without a checkout or network after installation. The [beginner tutorials](tutorials/index.md) distinguish that example from the separately downloaded, hash-checked [public acquisition workflows](tutorials/public-data.md). The source-build route remains available.

This is an experimental prerelease candidate, not version 1 or a general Linux binary. The scientific and interoperability limitations recorded in the [validation record](public-validation.md) remain. Release assets, exact-commit hosted checks and publication are pending at this checkpoint.

The repaired candidate `b3c6452c7f0add2111dfa5634086dde75bceec07` passed a local Ubuntu 24.04 CPython 3.12 preflight under QEMU TCG: **666 tests and 101 subtests, no skips or failures**, plus actual interrupted-installer recovery, compiler-free installation, offline first spectrum, additive optional dependencies and five virtual-X11 groups. The [validation record](public-validation.md) identifies the earlier identical package/build inputs, harness retries, startup-only timeout allowance and evidence limits. The final release wheels must be rebuilt from the exact approved commit; hosted CPython 3.12/3.13 assets, checks and publication remain pending.

## Stage 15 — bounded laboratory workflow comparison (2026-10-29)

The unreleased source candidate was compared with the original scripts and NMRPipe 13 on one previously studied public Varian protein case. The original UCSF output missed the fixed coordinate limit; after an explicit correction to the predeclared sweep width, the unchanged signed arrays and repaired coordinates passed the fixed numerical checks. NMRDraw and Sparky reopened the selected outputs. The [results](laboratory-workflow-results.md) preserve the original failure and limits.

A single-case virtualized end-to-end benchmark found the candidate slower: median paired wall ratios versus NMRPipe were 5.463 for NMRPipe output and 3.905 for UCSF output. The [benchmark record](laboratory-workflow-results.md#end-to-end-benchmark-on-this-case) gives all observations and environment limits. These candidate features and measurements are not part of the published v0.2.0 prerelease; independent final review and publication of this source update are pending at this checkpoint.

After measurement, a separately built candidate with workflow-bundle cleanup changes passed **814 installed Linux tests and 101 subtests**; its numerical execution path is unchanged, but it is not the binary used for the benchmark. The [results record](laboratory-workflow-results.md#installed-regression) identifies both source archives and wheels. Final independent review was pending at that checkpoint.

The validation guest was shut down gracefully. Its earlier science seal predates an authorized shutdown-only append to the live serial log; the sealed prefix is preserved and the [closure record](evidence/laboratory-operational-closure.json) gives the qualification and hashes.

On 29 October 2026 the independent judge issued final scoped PASS for Stage 15 R1–R7 on published code commit `03cd13aa1517f19cd5f2f4933be9292c8020e061`; all five [exact-commit CI jobs](https://github.com/ben-shin/spinflow/actions/runs/40940807897) passed. The [results](laboratory-workflow-results.md#publication-and-independent-acceptance) record job counts, data-availability skips and the distinct measured v4 build. This is one previously studied public case; SpinFlow was slower in the virtualized benchmark, and broader parity remains unverified.

## Stage 16 — bounded execution and interactive reuse (2026-10-30)

The [performance protocol](performance-protocol.md) freezes clean baseline commit `62cac5c7e5074091c382aedb9eae154a8f8d996d` before optimization and separates fresh-command, warm recipe, import, export, digest and interactive measurements. On the acquired protein recipe, a separate instrumented baseline profile attributed 1.046 seconds to immutable sample copies and 0.830 seconds to deep copies, versus 0.309 seconds inside native FFT, within a 2.996-second profiled API call. Profiling overhead makes those diagnostic attribution values unsuitable as benchmark observations.

The candidate retains Python orchestration, public processing defaults and scientific conventions. It shares validated immutable sample owners for eligible metadata transitions, keeps reusable working buffers private, and removes duplicated internal scans/copies while preserving public validation boundaries. Interactive recipe-prefix reuse and exact numeric digest memoization apply only to exact built-in Dataset and Axis objects; customized classes retain their public behavior through uncached paths. The explicit cache cap shares the selected working-array budget's headroom. FFT implementation and thread policy are unchanged. The final profile supports the Python execution changes; no additional native kernel or large-dimensional block execution was added.

Two consolidated independent-review repair rounds addressed subclass compatibility and checkpoint selection under tight cache limits. The v2 measurements are retained as superseded evidence: repeated phase edits alternated prefix hits and misses because the new final checkpoint displaced its reusable predecessor. The v3 repair preserves predecessor priority without increasing the capacity or user budget. Its full Windows source suite passed **848 tests and 101 subtests in 38.05 seconds**, with 15 explicit skips: six need a configured public Varian root, eight need a configured public Bruker 2D root, and one needs host symlink capability. The earlier v2 suite passed 846 tests and 101 subtests with the same skips.

The final measured v3 build passed **863 installed Linux tests and 101 subtests, zero skips, in 24.91 seconds** under ordinary deadlines. All 12 acquired checkpoints, both isolated FFT transitions and five fixed signed ROIs passed the unchanged gates. All **63 measured pairs across nine cases** agreed; the [results](performance-results.md) retain full distributions, memory scope, exact archive/wheel/harness identities and superseded attempts. Pinned NMRDraw and Sparky applications opened and reopened the new final exports with unchanged input identities; the [consumer record](evidence/performance-consumers/consumer-record.md) preserves the scoped observations and 21 screenshots. The Windows skipped tests remain separate from these guest checks.

On this selected one-vCPU QEMU/WHPX case, median paired candidate/baseline wall ratios were 0.6961 and 0.7078 for the two cold endpoints, 0.3774 for the full warm recipe and about 0.260 for the declared 12-operation interactive prefix. Import/export show no consistent improvement. The final measured source and wheel are identified separately from the later documentary publication and remain outside the immutable v0.2.0 release. Final independent release adjudication and source publication remain pending at this checkpoint. This stage makes no general 3D/4D support, bare-metal performance or NMRPipe speed-parity claim.

## Stage 17 — bounded native file processing (2026-10-30)

The [block-processing protocol](block-processing-protocol.md) adds an explicit native-HDF5 file-to-file path and `plan/run --block-memory` mode while keeping the existing Dataset and eager APIs unchanged. The initial profile accepts uncompressed, unfiltered native float32/float64 data with one through four physical axes. Slabs retain all component channels and the complete active FFT axis; other dimensions are tiled. Scalar plans include minimum full-line memory, scratch/cache reserves and temporary-disk requirements. Input/output identities, finite validation, full-shape operation records and atomic owned-file cleanup remain explicit. Raw vendor 3D/4D import and high-dimensional interchange export are outside this profile.

The first frozen Windows source candidate passed **898 tests and 101 subtests in 37.41 seconds**, with 15 explicit skips: six need a configured public Varian root, eight need a configured public Bruker 2D root, and one needs host symlink capability. A producer integration smoke on the separately converted genuine WR41 3D native input matched eager native execution exactly in all samples, metadata/provenance and canonical numeric digest under a 64 MiB working-array policy. This checks the engine/API path; it is not independent validation of vendor conversion or biological interpretation.

Exact installed Linux validation, independent acquired 3D/4D conversion/scientific review, paired runtime/peak-memory distributions, final independent acceptance and source publication remain pending at this checkpoint. The eager reference and bounded execution may use different declared numerical working-array policies on identical physical CPU/RAM; the final evidence must preserve that distinction. Existing Stage 15/16 evidence and immutable v0.2.0 release assets are unchanged.

The first consolidated independent-review round found unbounded scan-iterator control storage and a scratch pathname replacement that could be truncated before ownership validation. The wrapper now traverses scan tiles with O(rank) state and writes every new HDF5 stage through its retained exclusive unbuffered descriptor. Its API elapsed field includes cleanup and declares its scope. The numerical engine and native FFT were unchanged. The repaired Windows source suite passed **912 tests and 101 subtests in 38.69 seconds**, with the same 15 qualified skips. The [new-mode tutorial](tutorials/bounded-block-processing.md) covers actual Python/CLI use and its native-only limits. Independent repaired-source lifecycle checks, final installed measurements and release adjudication remain pending; earlier v1 diagnostics are retained separately.

The focused independent v2 recheck closed all three wrapper findings and authorized final measurement. An installed Linux probe passed all nine checks, including four successful pathname replacements across empty and arithmetic writers: foreign bytes and source were preserved, no output was published, owned handles closed and structured refusals were reported. A fresh installed v2 build passed **927 tests and 101 subtests, zero skips**, with all 22 production module hashes pinned to the frozen source. Fourteen control prefixes and the seven isolated acquired-axis FFT comparisons passed the fixed checks. Only one of two Stage 17 repair rounds has been used.

The completed cohort retains **112 observations: 98 measured observations forming 49 pairs, plus 14 warmups**. All 56 paired comparisons including warmups match in samples, axes, metadata/provenance and the 42 fixed ROI anchors. On the full acquired 4D case at a 64 MiB block working-array policy, median endpoint wall was 2.7357 seconds eager versus 6.5190 seconds blocked; the median paired wall ratio was **2.3770**, slower. Median complete child-lifetime wait4 peak RSS was 1,252,536,320 versus 80,687,104 bytes. At 128 MiB, block wall was 5.3327 seconds, the paired ratio was 1.9867 and block lifetime RSS was 93,003,776 bytes. The fixed ordinary 2D eager-path median paired wall ratio was **1.00262**, passing its predeclared 1.20 regression limit. The [results](block-processing-results.md) give all distributions, source/build identities and the deliberate eager 8 GiB versus block 64/128 MiB numerical-policy difference on identical physical CPU/RAM.

The lifetime RSS includes the controller's inherited pre-exec resident floor, which can include retained earlier reports. It is a conservative upper bound for the large worker's post-exec peak, not a pure post-exec or incremental allocation measure, a hard budget/RSS equivalence, or evidence of small-control memory benefits or scaling. The frozen harness's broad exclusion of earlier resident state requires this qualification; its original bytes and all 112 observations are preserved. Separate instrumented API VmHWM observations corroborate the large 4D result and are not repeated CLI distributions. Raw vendor ND support, absolute-ppm interpretation and general scientific parity remain unestablished. Final publication mapping and independent release acceptance are pending.

## Stage 18 — scoped processing beta candidate (2026-10-30)

The `0.3.0b1` source candidate adds an ordered GUI recipe editor that retains every supported operation and unexposed parameter, separates pending edits from the applied result, and records automatic-phase corrections as editable operations. A saved session records the verified source identity, applied recipe, bounded analysis regions and cached reports; reopening replays and checks the result. The GUI uses the displayed applied Current frame for visible-region selection, and preserves the previous usable session if source or session installation fails. [GUI guidance](gui.md), the [processing-session tutorial](tutorials/processing-session.md) and the [bounded-region reference](analysis-regions.md) describe the user path and limits.

The clean baseline `2e632f075f7b7822345b0a3e9f8d27980e63001a` and frozen v1/v2 source archives remain distinct diagnostic cohorts in the [candidate results](v1-candidate-results.md). Independent review of v1 found session, GUI region-frame and packaging defects. A first consolidated repair added transactional GUI installation, strict cached-report checks, safe staged-file ownership and complete dependency notices. Review of v2 found a remaining nested cached-report validation defect; a second targeted session repair followed. The final repaired Windows source suite passed **963 tests and 101 subtests in 45.08 seconds**, with **16 qualified skips**: fourteen required unconfigured public-data paths and two required unavailable Windows symlink capability. These source checks include the acquired 14-operation GUI processing, bounded analysis on an 8,388,608-point result, session reopening and CLI replay. Earlier diagnostic Linux installs and selected replay checks belong to their exact archived builds, not to the final repair.

The repaired v3 **code diagnostic** was frozen separately from the earlier v1/v2 archives. Its exact Ubuntu 24.04 CPython 3.12.3 wheel passed **979 installed tests and 101 subtests, with zero skips, in 31.46 seconds**; all 25 production modules came from that wheel, and installed Python/native versions and project/PocketFFT/pybind11 notices were checked. One acquired Varian protein case completed the actual `xcb` GUI 14-operation process on 8,388,608 points, bounded point/ppm analysis, session close/reopen, CLI replay and current-result exports with exact sample and full metadata agreement. Independent decoders checked the NMRPipe/UCSF exports; NMRDraw 13 opened the full current output, and Sparky 3.115 displayed five fixed regions and reopened the UCSF with matching physical metadata. The [candidate results](v1-candidate-results.md) identify the source, installed artifacts, checks and limits. The selected region-allocation observation is not a process RSS limit or a performance distribution.

Publication wording and support-status metadata form a subsequent source revision; the v3 installed results remain attached to v3 rather than being relabeled as publication-artifact validation. Exact publication-source assets, final CI and release checks are pending at this checkpoint. Automated desktop checks do not establish independent researcher use; broader acquired-data acceptance, general scientific parity and a stable 1.0 claim remain open. The published v0.2.0 experimental prerelease is unchanged.

The later post-build checkpoint belongs to source commit `e51a31d7dc7d4586132e86ebfe6467b119babed7` (tree `e055ecca73190bfaaa9ee3c3b458655e816383f7`), mapped from the reviewed raw v5 ZIP to an explicit-LF Git archive SHA-256 `7d96a90ca8e3f2996c9d6a481ee0298e324ee02f68fcbc32611932314ad12de8`. All five ordinary CI jobs passed in [run 41131806913](https://github.com/ben-shin/spinflow/actions/runs/41131806913); both ABI wheels and asset assembly passed in [run 41132158906](https://github.com/ben-shin/spinflow/actions/runs/41132158906). The [post-build results](v1-candidate-results.md#post-build-validation-of-source-commit-a-october-30-2026) list all six downloaded asset hashes. The actual downloaded CPython 3.12 installer completed 11 fresh/repeated core and GUI/plot commands. Its Ubuntu 24.04.5 installed suite passed **979 tests and 101 subtests, zero skips, in 36.80 seconds**, with all 25 production modules loaded from that prefix. The acquired 14-operation desktop, region, session and CLI/export outputs matched the controlled v3 full matrices, axes, quadratures, metadata, provenance and per-format grids exactly. This carries the selected prior NMRDraw/Sparky observations; those applications were not rerun for commit A. The selected v0.2.0 synthetic artifact remained within its fixed tolerance.

After the actual artifact checks, the guest closed gracefully and a final S18 manifest sealed **3,086 stable evidence files totaling 642,268,307 bytes**; declared VM/cache/scratch exclusions and private post-seal publication records remain separate. This documentation checkpoint follows commit A without changing its processing or package bytes. The public tag, GitHub Release files and release-URL installer remain pending. CPython 3.13 has CI installer/optional GUI/plot smoke; full acquired desktop, human researcher acceptance, supported-user-machine resource distributions, general scientific parity and stable 1.0 remain unverified.

## Stage 19 — qualification candidate in progress (2026-10-30)

The [predeclared protocol](v1-qualification-protocol.md) limits this stage to one selected-region scientific figure repair, a separately frozen new Bruker holdout case, a lean human Ubuntu acceptance runner, and version alignment for an experimental `0.3.0b2` candidate. The published `v0.3.0b1` tag, assets and sealed S18 evidence remain unchanged. The GUI preflight reproduced two selected-region figure failures in the published beta: the acquired 8,388,608-point parent hit the existing four-million-sample figure guard despite a 201×201 selected analysis region, and a small parent paired with a local-region report failed digest matching. The same exact bounded region and its local report exported through the existing figure API. The separate large-data plot remains sampled after zoom; adaptive viewport rendering is outside this stage.

The source candidate now binds selected figures to the committed applied Current region and compatible local peak/integral reports. Parent-scale automatic-phase diagnostics stay in analysis JSON and the applied recipe; they are not plotted as region annotations. A changed selection, Original/Preview view or mixed report is refused before export. Preliminary Windows source-focused checks passed **115 tests and 14 subtests**, with **five qualified host/data skips**, and the acquired 8M-point source produced 201×201 SVG, PNG and PDF figures linked to a report of 286 local peaks and the signed regional integral (the figure labels at most 20 peaks). The Python/NumPy traced peak during ROI preparation was about 1.15 MiB after the parent was loaded; required parent identity hashing still reads its immutable bytes and this is not a process RSS cap. This host retained an ignored `0.3.0b1` native binary while checking `0.3.0b2` Python source; it is not an installed `0.3.0b2` artifact. Exact frozen source, independent review, Linux-built matching `0.3.0b2` artifacts, holdout observations and actual human acceptance remain pending; neither this stage nor the version number establishes stable 1.0 support.

The later [Stage 19 results](v1-qualification-results.md) distinguish the raw-source v1 ZIP from its private matching installed CPython 3.12.3 Ubuntu 24.04.5 wheel. That wheel's full installed suite passed **1,002 tests and 101 subtests, zero skips, in 34.61 seconds**. The acquired 14-step, 8,388,608-point GUI workflow, bounded reports, asynchronous selected SVG/PNG/PDF figure action, session reopening, CLI replay and exports passed their selected checks. The qualified independent figure-consumer check found two QtSvg empty-path warnings but no observed drawing loss; the original SVG and PDF rendered cleanly in the other checked readers. Genuine Ubuntu `0.3.0b1` full-workflow and two small sessions reopened under installed `0.3.0b2`; two Windows-created small diagnostic sessions refused under both Linux b1 and b2, so cross-platform session portability is unverified. The old v0.2.0 selected artifact passed its unchanged tolerance.

The new-acquisition Bruker Stage A scientific gate **failed**: 50 of 56 fixed checks passed, with six of 18 deposited 1H picked targets outside the unchanged strict threshold. Applying the same target selection to archived TopSpin reference data misses those same six, which is explanatory post-failure evidence, not a passing candidate gate. Five automated Ubuntu runner repetitions reproduced the full CLI output; their virtualized elapsed/RSS observations are descriptive. The human physical Ubuntu acceptance record remains blank. This is a **mixed experimental candidate**, with stable 1.0 promotion blocked by the failed scientific gate and remaining human evidence. The v2 publication-source revision adds only outcome documentation to the installed v1 code cohort; public commit, CI-built assets and release checks are pending at this source cut.

The later actual-artifact checkpoint is source commit `72fac40ae16ceaef38989ae3bd3e76232dec7b55` (tree `0378d2622c54f83f0310bf014dda20e59b9c3c37`), not the private installed v1 wheel. The raw reviewed v2 ZIP and committed Git-LF archive are distinct (SHA-256 `0e10fa5cf2066a0b49df5875a6b55a04ae64be9558c306ccd3d293f16928d946` and `756aeae77889772ae90b35461a1fd705e5346c78ddb096b2d7eed57a76767eb2`); the private index map records 55 newline-only transformations. Five source CI jobs passed in [run 41145222816](https://github.com/ben-shin/spinflow/actions/runs/41145222816), and the six assets were assembled in [run 41145523189](https://github.com/ben-shin/spinflow/actions/runs/41145523189). Their exact six SHA-256 pins are in the [postbuild results](v1-qualification-results.md#postbuild-check-of-the-actual-ci-artifact-october-31-2026). The downloaded CPython 3.12 wheel passed the fresh spaced-prefix installer and **1,002 installed tests, 101 subtests, zero skips in 29.48 seconds**. The acquired 14-step/8M Current-ROI figure, session, CLI and selected exports matched the private b2 cohort; Ubuntu b1 session replay and the selected v0.2 gate passed. The actual runner completed two required exact native CLI trials; the earlier five-trial private diagnostic is separate. Windows-created b1 diagnostic sessions still refused on Linux b1 and b2, so portability is unverified.

The raw preregistered Bruker manifest SHA-256 `1be1f662e258412eceb89c3369ecc68c222bc148b9462bf389b946bed070f7a3` and Git-LF SHA-256 `2a016ea1a98677c95c686a554f76024600fb3892547fadb4a1a42e42cc993af2` differ only by CRLF normalization; parsed JSON values and order match, and the scientific lock/gate did not change. Actual source A repeated the fixed magnitude-window 1H peak-target comparison once: report SHA-256 `722302c896a4971f49b0518b01f68bfc3674de6657c204ef67c899769f2266de`, **50 of 56 checks passed, six of 18 strict targets failed**, all 56 records matching private b2. The actual-A closed phase covers 106 stable files/118,333,518 bytes (receipt SHA-256 `ce4a36b6c4fa581df153bd6bb05650597d38f82044f250d4d86916f3e66dda1c`). The guest shut down normally; the final S19 producer seal covers **1,348 files/345,584,288 bytes**, manifest SHA-256 `e5ec4533d599c933c833bfccbfc0a5b79d8517aae7e36fcc3ce1be14c6fe739a`. The second-pass verification was produced with that seal; the independent actual-A judge accepted scoped experimental GUI/runner readiness while retaining scientific **FAIL** and physical-user acceptance **UNVERIFIED**. This later documentation commit records evidence for binaries from A and changes no scientific or package bytes. Public tag/release downloads and a returned human report remain pending at this checkpoint; no stable 1.0 claim follows.

## Stage 20 — bounded inspection and stored-spectrum engineering (2026-11-05)

Work begins after main `b5d4c39c61717253147ec3138fe93552a3c9f597` and published experimental `v0.3.0b2`; existing release tags/assets and sealed evidence remain unchanged. The [fixed protocol](stage20-protocol.md) adds bounded adaptive GUI display without changing processing, analysis, public API, numeric schemas, tolerances, precision, padding, quadratures or provenance. Zoom/pan now reslices original visible samples, with correct strided image pixel-center geometry and fixed signed color levels. Sampled overviews still can omit narrow peaks. Range updates coalesce, respect a conservative display-array estimate and retain stale-frame, ROI, component and session rollback checks. Independent usability review found that a one-line footer hid the final sampling warning at minimum window width; the second bounded stage repair enabled wrapping, with twelve visibility cases and screenshots at both supported window sizes. The affected GUI/helper suite passed **95 tests, 14 subtests, four qualified unconfigured-data skips in 9.76 s**.

The selected cached 8,388,608-point Windows source-host result yielded an exact 201×201 Current frame and physical sample-center mapping with the parent/file identities unchanged. Its original source snapshot, all fifteen raw preparation timing/allocation observations, a separate fresh-process lifetime working-set measure and the native-b1/Python-b2 host qualification are retained in the [Stage 20 results](stage20-results.md). This is not an installed Linux, human inspection or representative performance result. The footer-only repair carries the unchanged display mathematics without relabeling that original cohort.

The separate [stored-spectrum engineering protocol](stored-analysis-protocol.md) was fixed before an approved acquired analysis call. Independent pre-execution review found missing-report and lock-byte checks; the first bounded repair added complete sixteen-volume gates and falsification controls before invocation. One Windows source-host run then passed **38/38 engineering checks**, with exact complete independent-oracle agreement for 662 signed 1H and 1,887 signed HSQC extrema and all sixteen signed mathematical rectangle volumes inside the existing tolerance. All eighteen deposited targets matched distinct archived-real-component extrema under the descriptive fixed rule, retaining the other 644 detections rather than calling them false positives. The [full results](stored-analysis-results.md) identify the exact tool, manifest, protocol, runtime/compiled module locks and retained errors. This post-failure check on previously exposed TopSpin matrices establishes software/arithmetic behavior; S19's six failed raw-data magnitude targets and human/physical acceptance remain open. No stable support profile or new release is declared. Final source tests, independent adjudication, commit and Linux CI are separate checkpoints.

The integrated Windows source regression then passed **1,062 tests and 101 subtests, five qualified Windows symlink/POSIX-wait4 skips, in 57.21 s**, with cached public Varian/Bruker 2D cases enabled and matching local native/Python b2 versions. The native source-test module SHA-256 is `62d0614b4d9897ee8706ebaf8e2e5c221a0347dfdc0aea0a22b4882c0773c483`. A first complete attempt retained sixteen default-temporary-directory permission failures and the expected old native-b1/source-b2 version failure. Process-local workspace temporary paths and an ordinary unchanged-C++ rebuild corrected the environment; both restricted compiler-cache failures, the reviewed successful build and old binary copy were retained. No product or test criterion changed for this correction. The earlier acquired display allocation cohort remains attached to its original source/binary identities. Exact-commit Linux CI, publication and final integrated adjudication remain separate.


## Development update — performance and batch setup (2026-11-30)

The [performance record](performance-2026-11-30.md) identifies measured source-copy improvements to complete assignment measurement and actual cropped contour drawing, with exact result/geometry checks and explicit timing/memory limits. The [batch guide](batch-workflows.md) adds saved-recipe manifest creation without a further input-content scan. Explicit input-format constraints persist into future plan/run requests. Numerical criteria, processing parameters, output precision and display caps are unchanged; independent integrated review and Linux evidence are separate checkpoints.


The repaired R1 development candidate passed the independent numerical, robustness and usability checks. A controlled final-source Linux batch comparison (eight synthetic spectra, 64 labels each) measured 543.307 to 446.309 ms median over five alternating pairs, including source hashing, normal native outputs and durable receipts. All 512 scientific rows and all 49 files per run were byte-identical across ten runs; measured/missing/ambiguous outcomes remain explicit. Median process-lifetime peak RSS was 126672/126512 KiB, not operation-only storage or proof of memory savings. The [performance record](performance-2026-11-30.md) preserves the narrower API, synthetic contour and acquired ROI/trace scopes. A small orphan-numbered-receipt creation limitation is documented: a subsequent run refuses safely and new work should use a fresh manifest basename. No runtime or test edits follow R1; final native tests/publication/CI remain separate checkpoints. Existing S19 failed raw targets, physical/human Linux acceptance and stable-support gates remain open; no version promotion, main merge, tag or release is implied.


At the 2026-12-01 documentation cut, the additional WSL/Python 3.14 native build/import passed, but its first broad source-on-mounted-filesystem headless attempt failed: 1198 passed, 10 failed, three deselected, zero skips, 85 passing subtests. The [native checkpoint](evidence/perf-2026-11-30/native-checkpoint.json) preserves installation, filesystem, fixed-startup and unchanged-license CRLF diagnoses. Canonical Git license bytes remain untouched; no source/test/tolerance change was made. Normal installed/local-filesystem checks and exact-development-commit CI are still pending at this cut and will be reported separately.


The subsequent normal installed-wheel/native-Linux-filesystem check passed **1,206 tests and 87 subtests, three deselected and zero skips/failures in 42.27 s**; the [sanitized native result](evidence/perf-2026-11-30/native-linux-headless.md) retains the first failed observation and the combined environment correction. Product commit `2456d6bcaba5b062a4d14f4df4c9f2e62b2114d7` then reached four green jobs in [ordinary CI](https://github.com/ben-shin/spinflow/actions/runs/46543892316). The Qt source suite also passed (1,348 tests, 101 subtests, nine unconfigured-data skips), but installed X11 capture stopped before Qt at stale base-source hash literals. Bounded repair R2 updates exactly the GUI/viewport observer literals to the independently checked product Git blob hashes, retaining all other guards and criteria. Runtime, tests, workflow, benchmark and canonical license bytes remain unchanged. Follow-up CI and four verified screenshots remain pending at this documentation cut; the performance page records the other job counts and unchanged limitations.


## SpinForge development — 2026-12-01

Work begins on `codex/spinforge` from reviewed development commit `1971c4a1307ca2798d1aa1b9433776f20ac21057`. The [SpinForge guide](spinforge.md) describes the shared strict JSON project, finite spin-half density engine, signed state/operator inspection, explicit references, bounded sweeps and independent-system mixtures, native complex FIDs and optional Workbench editor. The [prospective analytical protocol](spinforge-validation.md) was frozen before evaluation; the separate [ideal H/N States record](spinforge-hsqc.md) qualifies its explicit physical scans and four-channel native FFT boundary. The 1D FID is never presented as 2D. Edited States sequences retain their parameters and lose the ideal-profile classification. No empirical phase, conjugation, intensity fitting or automatic magnetic-field calibration is added by integration.

Initial Windows integration passed 69 core/native-adapter tests and 16 subtests. Ordinary WSL Ubuntu/Python 3.14 source execution passed 74 tests and 16 subtests including real saved-project CLI, native reopen, negative 15N ppm coordinates and both-axis FFT. The GUI producer passed 46 focused Qt/Workbench tests and 14 subtests. These overlapping checks are not additive suite totals. The first GUI attempt retained twelve startup failures from stale library example names; synchronizing only those names made the original twelve tests pass before further UI checks. Existing baseline native modules were used for these source checks, with unchanged C++ inputs. A fresh installed Linux wheel and ordinary exact-commit Python 3.12/3.13 CI remain separate gates.

This is a bounded synthetic teaching model, not pulse-program hardware output, vendor parity or acquired-sample quantitative validation. Resource accounting is not a process RSS cap; reported timing distributions do not establish a speedup or interactive latency. S19's six failed acquired targets and physical researcher acceptance remain open. Main, versions, release tags and published assets are unchanged; final independent review, full regression, package provenance and feature-branch publication are separate checkpoints.


Independent robustness/usability review required one integrated R1. Generated States rows now pass the unchanged delay/duration limits at both monotone endpoints and both C/S phase variants before propagation or final-array allocation; each row already includes both physical scans. The public/CLI resource plan exposes that same whole-project work/storage/count calculation. Known-invalid CLI selectors now fail before simulation. Protected-order GUI moves show their validation error without modifying project/history. The ideal-HSQC guide explains per-sign contour autoscaling and restricts Positive-only display advice to the known positive fixture. Seventeen focused regressions failed before the repair and passed afterward; the combined SpinForge/API/CLI/Qt selection passed **109 tests and 16 subtests**, zero skips, in 15.74 s. Frozen scientific expectations, signs, limits and tolerances were not changed.

The repaired tree then built and installed in a fresh normal native-Linux-filesystem CPython 3.14 prefix under WSL. All **39 production Python members** match source, wheel and installation; all 425 canonical source files passed postguards. Actual installed `forge` example/validate/simulate/native-FFT/reopen and no-Qt/Matplotlib checks passed. The unchanged full headless command passed **1,297 tests and 103 subtests, three intended GUI-name deselections, zero skips or failures in 50.40 s**. Its first run retained six FileNotFound failures (1,291 passed) because the Bruker fixture-root environment was one directory too high; verifying all 25 files and correcting only that environment produced the passing repeat. No assertion, timeout, fixture or scientific criterion changed.

The [compact pipeline receipt](evidence/spinforge/pipeline-linux.json) records exact source/package hashes, raw seven-trial distributions and scopes. Median synthetic full-pipeline times were 5.234 ms for 1,024-point INEPT and 358.607 ms for 64×256 States, including native output close/hash. Lifetime peak RSS was 103,848/109,680 KiB, including imports/setup/checks. These are descriptive single-host measurements without a baseline, speedup, hard-RSS, fsync-durability or GUI-latency claim. Exact-commit ordinary Ubuntu 24.04 CPython 3.12/3.13 CI and final feature-branch publication remain pending at this source cut; no release, main merge or support-profile promotion is implied.

## SpinForge user-test candidate — 2026-12-01

The next candidate starts from feature commit `88cc650`, whose ordinary Ubuntu
CI passed both installed ABI lanes and the complete Qt suite. It adds a
[single-entry Ubuntu tester kit](spinforge-user-test.md), signed exact-grid
[comparison](spinforge-comparison.md), bounded
[pathway/grid exercises](spinforge-pathways-optimization.md) and opt-in
[local unital relaxation/two-site exchange and receiver noise](spinforge-open-dynamics.md).
The default coherent path is retained; States explicitly refuses open dynamics.
These are educational models, without acquired-data fitting, hardware or
concentration claims. Existing S19 failures and physical researcher acceptance
remain separate and open.

The kit records commit/tree, wheel, production members and dependency hashes,
and contains both portable projects and native FID/FFT files. CI is wired to
upload its exact per-ABI ZIP, download that artifact, verify its digest, install
the locked offline wheelhouse and invoke that downloaded launcher's CLI and
actual installed X11 GUI modes. Reports are written outside the immutable kit;
manual feedback remains blank. The ordinary source, Qt, native wheel/sdist and
public-data jobs remain in place. New kit/live-oracle steps are scoped to the
official feature branch; optional QuTiP remains in a separate CP313 environment.
Successful installed kit execution and download identities are **pending at
this source checkpoint**, rather than inferred from unit tests.

Producer Windows source checks passed **144 tests and 16 subtests**, zero skips,
in 2.85 s for science, signed comparison, shared bridges and tooling guards.
A separate CLI/consumer selection passed 38 tests in 37.63 s. The expanded
startup fault selection passed 19 tests in 0.49 s, including unsupported ABI/OS,
tampered/incomplete assets, ZIP traversal and links, occupied/unrelated outputs,
owned partial-install retry, missing interpreter and absent X11. Counts overlap
and are not a combined-suite total. The new CLI selection first failed seven
tests while parser hooks were absent; those tests passed after the hooks were
implemented. No numerical gate was loosened.

The external producer independently compared genuine QuTiP 5.2.2 in its own
process/environment: retained Windows witnesses passed 51 coherent checks and
82 open-model checks. The stdlib witness validators also passed on the assembled
source. Those structural checks do not recompute arrays. Actual live Ubuntu
coherent/open comparisons are separate prospective CI steps on the final tree.
Raw numerical witness and dependency-lock bytes are preserved, including their
original line endings. No public release, tag, merge or main-branch update is
part of this development candidate.

The first independent review required one integrated repair round. A stdlib
pre-import audit now checks the complete installed production inventory and
bytes, distribution/package origins and the native ABI before any product,
doctor or GUI invocation, on fresh installs and marked-prefix reuse. Benign
changed Python/native files, outside-prefix resolution, extra members and ABI
mismatch are refused before product imports. This assumes a trustworthy
interpreter/OS and is not a blanket tamper-proof claim. The kit now bundles a
tangible offline GUI exercise linked from its README and copied beside blank
human feedback; the noise command's positional output example was corrected
and checked against the existing parser. The targeted Windows selection passed
44 tests in 37.63 s, zero skips. Scientific code, models and numerical gates
were unchanged by these repairs; actual supported-ABI installed kit/X11 and
live Ubuntu external comparisons remain separate CI gates.

The [first exact-commit delivery CI run](https://github.com/ben-shin/spinflow/actions/runs/46615741370)
is retained as a failed observation: two jobs passed and three failed. Both
headless ABI suites passed 1,369 tests and 103 subtests (11 unavailable-public-data
skips, three GUI-name deselections), and both installed wheel/sdist smokes passed.
The Qt source suite passed 1,555 tests and 117 subtests with nine data skips;
one new offscreen source probe incorrectly hit the installed driver's Linux
X11 admission guard. That source-only probe now explicitly isolates only the
X11 admission check; the distributed driver's real xcb requirement is unchanged.
The CP312 artifact uploaded, but the runtime artifact-list lookup could not
match its finalized ID. Delivery now reads that exact ID through GitHub REST,
checks parent commit/run/name/size/digest, and preserves the raw body with normal
cross-host credential isolation. The original CP313 transfer and fresh offline
install succeeded, including the 48-member pre-import audit.

CP313 then exposed four near-zero cells in the worker's combined rounded-trig
oracle/FFT comparison: maximum discrepancy 7.612e-11 against its 2e-11 absolute
threshold. This original comparison remains explicitly evaluated and reported
as a diagnostic, including any FAIL and mismatch count. Independent diagnosis
found the rounded analytic oracle itself 6.827e-11 from the exact ideal delta.
The repair separates unchanged raw physics checks (3e-12 absolute/relative),
strict transform parity on exactly the same actual samples (2e-11), and the
already frozen full ideal-spectrum gate (2e-11 relative and 16,384×2e-11 absolute).
No scientific algorithm or gate changed. A Windows source probe measured raw
error 1.893e-14, same-input transform error 3.573e-13, signed peak
16,384.00000000003 and true zero-background maximum 3.189e-11; its original
joint diagnostic still failed four cells at 7.473e-11. These values describe
that source probe, not a replacement claim of installed Linux success.
The original live Ubuntu independent QuTiP comparisons passed all 51 coherent
and 82 open-model checks. Supported-ABI installed kit/X11 delivery is rerun
on the reviewed harness repair; the first failed run is not rewritten as green.

### 2026-12-01 — SpinForge performance development branch

`codex/spinforge-perf3` starts at `0ab9890`, preserves its tester kits and the
unrelated mixed-Qt source-test issue, and changes no scientific model or gate.
Bounded coherent/States and open-model preparation reuse and lazy CLI imports
were reviewed separately before the integrated measurements. The protocol was
frozen before formal comparisons; a small A=A pilot was kept separate.

Seven alternating Linux pairs per scope compared exact canonical exports on
one CPU/BLAS thread. All arrays, metadata/provenance, callback transcripts and
corresponding native output bytes matched across arms. States 64×256 warm
simulation was 344.04 → 76.29 ms; callback simulation was 348.87 → 222.38 ms;
fresh source CLI simulation/FFT/native save was 2550.91 → 1049.46 ms.
These are not rendered GUI or installed-console timings. The recorded platform
is WSL Ubuntu 26 / CP314, separate from supported-ABI hosted installation checks.

The original raw rusage values are retained with their inherited pre-exec peak
limitation. A separately frozen memory-only supplement measured three actual
`/proc/self/status` high-water samples per arm for five scopes without retiming.
The same existing native module served both arms: numerical C++/PocketFFT
inputs matched, while an initial full build-pin assertion correctly refused
older build-configuration hashes. That mismatch and lineage are retained.
The [report](spinforge-performance.md) records distributions, memory scopes,
reproduction commands and pending fresh-build/installed Ubuntu CI gates.
Historical S19 acquired-data failures remain unchanged.
