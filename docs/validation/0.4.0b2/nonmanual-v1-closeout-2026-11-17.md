# Non-manual validation status — 0.4.0b2 development checkpoint

**As of 17 November 2026.** This is a status update, not a V1 or release decision. The current public release remains experimental 0.4.0b1. Source candidate [0.4.0b2, commit 9c09e89](https://github.com/ben-shin/spinflow/commit/9c09e89ae1d2928097640f8c55451c6916ed5b53) is unreleased. Its [Ubuntu validation run](https://github.com/ben-shin/spinflow/actions/runs/43348788727) passed five jobs, and its [release-build run](https://github.com/ben-shin/spinflow/actions/runs/43348956935) passed three. The Ubuntu CPython 3.12 installed suite passed 1,280 tests and 101 subtests; 16 explicitly cache-gated tests were skipped, with no failures or errors. CPython 3.13 evidence is installer and GUI/plot smoke, not the same installed full-suite run. These engineering checks do not establish scientific acceptance.

## New reference result and preserved failure

A separately reviewed analysis of the archived real reference found one-to-one matches for all 18 deposited targets using a preregistered positive local-extrema detector and the strict 0.002 ppm comparison. The maximum absolute difference was 0.000347 ppm. This is a result about the archived reference and that detector. It did not run the candidate processing pipeline, create an independent holdout, establish chemical assignments, or qualify phase or absolute coordinates.

The historical locked S19 magnitude-window result remains **FAIL: 50/56**, with six of 18 targets failing its original criterion. The new detector comparison does not replace, relabel, or pass that gate.

## Remaining acceptance work

| Area | Status | Evidence needed next |
|---|---|---|
| Full original protein processing method | **Unqualified.** The selected case's authentic conversion and processing scripts and cached input exist. The converter's declared metadata conflicts with acquisition headers; LP/POLY and multiple command semantics remain unsupported or unqualified. | Resolve header and conversion behavior, qualify every original processing stage and parser meaning, and freeze complete numerical/header/axis references and independent target regions before any candidate output is examined. |
| Canonical input and output headers | **Input-policy eligibility only; G1 remains HOLD.** Four prospective input fixtures and the canonical header policy were reviewed for input eligibility. Output-header transitions and all 512 PS output transitions remain unverified. | Independently close the output/header and transition ledger under the unchanged strict whole-file rules. |
| Profile-specific science | **Selected cases only.** General profile support, acquired phase, signed heights, coordinates, volumes, and export-loss behavior are not certified across every profile. | Build an evidence map for each profile actually claimed, then validate missing acquired references under the existing criteria. |
| S19 legacy qualification | **FAIL preserved.** 50/56, six strict target failures. | Keep the historical result intact; any different scientific question needs its own preregistered reference and acceptance rule. |
| Loader timing and resources | **Unmeasured.** The corrected read-only guest preflight passed after recovery on 17 November. No matched fresh or warm timing cohort has started. | Obtain the required execution authorization, then run the frozen paired cohort and report its complete distributions. Measure processing and interactive resource use separately on the final binary. |
| Independent consumer reopen | **Unverified.** No independent application has reopened exact-candidate outputs in the current revision. | Qualify a permitted consumer and reopen both intended output formats; compare dimensions, axes, signs, and fixed regions against separate references. |
| Final distribution and documentation | **Pending.** The 0.4.0b2 candidate is not a final 1.0 build. | Freeze one final source/build, run the required installed CPython 3.12/3.13 workflows and compatibility checks, then reconcile the support registry and docs with that exact artifact. |

## Separate human acceptance

Later, a researcher must run the physical Ubuntu desktop workflow on the selected installed candidate, complete the acceptance record, and judge usability with an acquisition relevant to their work. No human acceptance is recorded here. Virtual display automation does not substitute for it.

The candidate's scoped profile set is 1D/2D; this is not a validated stable claim. Native HDF5 1–4-axis processing remains experimental; raw vendor 3D/4D imports are not established. This checkpoint makes no V1, stable, broad NMRPipe-parity, concentration-accuracy, or human-acceptance claim.

