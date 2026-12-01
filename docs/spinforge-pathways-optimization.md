# SpinForge coherence projection and discrete search

These teaching actions operate on the validated **closed, direct-acquisition** SpinForge project. They do not alter the physical FID produced by `simulate`.

## Coherence orders at event boundaries

`analyze_pathways(project, checkpoints)` returns the original complex FID, the selected mathematical component, and the rejected remainder. A checkpoint names an existing event or `initial` and an integer order for each requested isotope:

```python
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.pathways import analyze_pathways

p = example_project("single-spin")
p["spins"][0]["offset_hz"] = 0.0
p["acquisition"]["points"] = 8
answer = analyze_pathways(p, [
    {"after_event": "excite", "orders": {"1H": -1}}
])
assert abs(answer.selected_fid[0] - 1) < 3e-12
assert abs(answer.rejected_fid[0]) < 3e-12
```

For a density element with `q = m_row − m_col`, a positive z rotation by φ multiplies it by `exp(−i q φ)`. The projection coefficient is therefore the mean of phase-tagged signals multiplied by `exp(+i q φ)`. For `K` spins of an isotope, the exact grid uses `2K+1` phases. Each tag is three ideal, instantaneous pulses on all spins of that isotope: chronological `−90° x`, `φ y`, `+90° x`. The ordinary simulator propagates every tagged sequence, including its coupling, physical phase cycle, receiver, and spatial ensemble. The phase tags are a **mathematical probe**, not an experimental gradient, phase-selection scan, or claim that individual pulse-by-pulse coherence paths have been enumerated.

The original FID is simulated separately. `selected_fid + rejected_fid == total_fid` up to floating-point rounding. Checkpoints must be unique and in sequence order. The action accepts at most three checkpoints and 81 tagged runs; it checks the complete estimated serial work and peak retained memory before the first simulation. It rejects States 2D and open/noisy dynamics. Results preserve signed complex values as NumPy arrays; `to_dict()` emits each point as `[real, imag]`. Resource estimates cover the dense engine and retained FIDs, not full process RSS.

### Why a signal cancels

Start with the one-spin project above and add two *physical* phase-cycle rows:

```python
p["phase_cycle"] = [
    {"weight": 1.0, "receiver_phase_deg": 0.0, "phase_offsets_deg": {}},
    {"weight": 1.0, "receiver_phase_deg": 0.0,
     "phase_offsets_deg": {"excite": {"H": 180.0}}},
]
from nmrnext.spinforge.engine import simulate
physical = simulate(p)
assert abs(physical.fid[0]) < 3e-12
assert abs(physical.trajectory_states[0, 0, 1][0, 1] +
           physical.trajectory_states[1, 0, 1][0, 1]) < 3e-12
filtered = analyze_pathways(p, [
    {"after_event": "excite", "orders": {"1H": -1}}
])
assert abs(filtered.selected_fid[0]) < 3e-12
```

The two raw density trajectories contain opposite transverse terms because the actual excitation pulse phases differ by 180°. Their physical sum cancels. The algebraic `q=-1` filter cannot restore a term after those physical scans cancel; removing the phase cycle gives a nonzero selected component. `inspect(simulate(p), 1, cycle=0, position=0)` and the same call with `cycle=1` show each raw trajectory before averaging.

For two homonuclear spins initially in `2 IₓSₓ`, `q=-2` is double quantum and `q=0` includes zero quantum. After a 90° y pulse on S and a half-J delay, each contributes half the observable first H response; the tested fixture also verifies that the sum over all five orders reconstructs the total. The selected number is an algebraic contribution to the eventual receiver, not a separately acquired FID.

## Bounded parameter search

`optimize` evaluates the **entire explicit grid** with the existing `sweep` admission rules, then picks the first tied optimum. The objective is the nominal first complex receiver sample, with `real`, `imag`, or `magnitude` and `max` or `min` chosen explicitly. It is not a continuous fit, hardware calibration, or worst-case offset search.

```python
from nmrnext.spinforge.optimize import optimize

p_without_cycle = example_project("single-spin")
p_without_cycle["spins"][0]["offset_hz"] = 0.0
p_without_cycle["acquisition"]["points"] = 8
angle = [["events", 0, "rotations", 0, "angle_deg"]]
answer = optimize(p_without_cycle, angle, [0.0, 90.0, 180.0, 270.0],
                  metric="real", sense="max").to_dict()
assert answer["winner"]["parameter"] == 90.0
assert answer["winner"]["index"] == 1
```

`to_dict()["sweep"]["rows"]` retains every tested value and its signed real, imaginary, and magnitude response. A 90° y excitation of initial Iᶻ produces `sin(angle) Iₓ`, giving first-sample real values `[0, 1, 0, −1]` for this zero-offset example. The sweep accepts up to 64 finite values, whitelisted numeric paths with the same units, and a complete work/memory budget. Cancellation is honored; no partial result is returned as a completed optimum.
