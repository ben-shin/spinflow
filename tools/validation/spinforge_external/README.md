# Optional independent QuTiP validation

This tooling is outside the product dependency graph. `qutip_reference.py`
must run in the isolated, pinned QuTiP environment; `spinforge_subject.py`
must run with the reviewed SpinForge source and its normal dependencies.
They communicate only through frozen scalar cases and NPZ results. Neither
runner imports the other. `compare.py` is analysis, not a simulator.

See `docs/spinforge-external-validation.md` for exact commands and scope.
