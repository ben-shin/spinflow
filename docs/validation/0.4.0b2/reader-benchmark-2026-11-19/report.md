# SpinFlow reader timing cohort — finite-scope results

**Review status: PASS within the declared cohort.** Independent C recomputed all 98 observations, the 28 worker-RSS records and 364 scalar summaries, with no numeric correction. These results describe one controlled reader comparison; they do not establish a general speed or memory winner.

## Compared builds and input

The public SpinFlow 0.4.0b1 build was compared with a private, unreleased SpinFlow 0.4.0b2 candidate through the application reader API. The single processed real NMRPipe F32 plane is 2048 × 4096 (8,388,608 values; 33,556,480 bytes). All 98 worker output-hash receipts match the pinned payload hash. The accepted cohort includes full per-call metadata, axes/roles, clock and postguard records. No host-side sample-array reread was performed. Absolute chemical-shift authority is not established.

| Arm | Source commit | Wheel SHA-256 | Native module SHA-256 |
|---|---|---|---|
| A, public 0.4.0b1 | 0e3f896255a98dd766d73fa534951bf1ef6de725 | 226459e86b5dbe914f9fb160f455503b09cf1808b94ab57e7987ca456aba2cd3 | a7f91a4cb82d472b0bc25dab5c3d9fd6fa671b75f1ba799805182b292abbe99b |
| B, private 0.4.0b2 candidate | 9c09e89ae1d2928097640f8c55451c6916ed5b53 | b6106203841b0f9d2e3d592c1817b5ca4012fc10da7b8532df9a96c5a20b01b4 | 3d0e1b6a1bf1a21e6aad309c55baeeae54459d38732fd412cbfdb706966fd2fa |

Input SHA-256: 172884f2d6e88e14b1d50b2b458f86690fa55d075ae544f7934a34d14572021d; payload SHA-256: 709b199b07ede1a972092dc22de0c633cff69d95c9d4babecaa00d3909261784; metadata SHA-256: 72e93df8f3e265cd25df9ee6e29f72e5c0d4ffc1310275b4f0417513ffb18316. The preregistered 6,144 axis-coordinate checks used the unchanged 0.00002 ppm bound.

## Results

Each endpoint has seven matched A/B pairs. Arm columns show median [linear Q1–Q3]. Paired A−B is the median of seven pair differences; paired B-lower is the median of per-pair 100 × (A−B)/A, not a ratio of arm medians. Positive values mean B had lower elapsed time for that endpoint.

| Endpoint | A median [Q1–Q3] ms | B median [Q1–Q3] ms | Paired A−B median ms | Paired B-lower median | B lower pairs |
|---|---:|---:|---:|---:|---:|
| Fresh API read | 426.449 [417.599–468.532] | 426.192 [415.151–456.155] | 7.109 | 1.663% | 4/7 |
| Fresh dispatch to reader return | 487.866 [478.223–529.822] | 486.641 [475.726–518.453] | 7.377 | 1.512% | 4/7 |
| Warm worker first API read | 424.252 [421.177–518.975] | 420.686 [415.291–421.707] | 12.668 | 3.043% | 6/7 |
| Warm calls 1–5 median per worker | 35.120 [31.797–35.951] | 21.389 [21.269–21.847] | 13.055 | 37.612% | 7/7 |

The later-five warm reader median was 35.120 ms (A) and 21.389 ms (B), with a 13.055 ms median paired A−B and B lower in 7/7 pairs. This is descriptive for this endpoint and case, not a general application-speed claim. Fresh API medians were near equal; B was lower in 4/7 fresh pairs. All 14 fresh calls, 84 warm calls, all outliers and min/max values remain in the accompanying CSV and JSON. Warm calls are not treated as 35 independent observations per arm: calls 1–5 are reduced within each worker, then the seven worker pairs are summarized. No rows were filtered, and no p-values or confidence intervals were calculated.

![Four-panel paired timing and per-worker RSS plot. Every pair is shown; boxes span Q1–Q3 and whiskers span observed min–max.](timing-rss-paired.png)

Vector copy: [SVG figure](timing-rss-paired.svg); its [generator](plot_generator.py) reads the already frozen paired and RSS tables.

Companion data: [all 98 calls](all-raw.csv), [seven paired rows](paired.csv), [worker RSS](worker-rss.csv), [full summaries and limits](summary.json), and [source/method map](source-method-map.json).

## Clock and resource scope

There were 14 fresh reads (one per new worker) and 84 warm reads (six per worker). Warm call 0 is separate; calls 1–5 were reduced to one median per worker before A/B pairing. “Fresh” means a new worker process, not a cold OS file cache; filesystem cache state was uncontrolled.

Fresh API time runs from immediately before read_one to public read_dataset return. NumPy initialization is outside this clock; the version-specific nmrnext.io import inside read_one is included. Fresh dispatch-to-return adds worker startup and pre-API setup, then stops at reader return; result adaptation, persistence and validation are outside that interval.

The environment was Ubuntu 24.04 x86-64, kernel 6.8.0-149-generic and glibc 2.39 (carried same-boot runtime facts), CPython 3.12, one vCPU with CPU 0 affinity, and a 4 GiB WHPX VM. Wait4-reported per-worker lifetime peak RSS medians were fresh A 180,008 KiB (179,108–180,136), fresh B 155,236 KiB (154,508–155,352), warm A 188,144 KiB (187,880–188,300), and warm B 155,308 KiB (155,304–155,436). This wait4 measure spans the full worker lifetime, including setup/import/read/oracle work, and is the directly waited shell-lifetime maximum including descendants waited for; it is not a sum of per-command memory, aggregate cgroup or whole-app memory. Orphan-descendant peaks were not independently measured.

## Limits

This is one processed-file reader API comparison, not a comparison with the NMRPipe program or a full processing workflow. It does not measure vendor FID import, CLI/GUI task time, export, phase processing, independent consumer behavior, or absolute chemical referencing. It does not qualify large 3D/4D workloads. External lifecycle and clock evidence was accepted under stated normal OS/log assumptions; the worker does not itself enforce an elapsed-time TTL. No scientific precision or provenance checks were changed.
