"""Editable, finite teaching sequences using the same public project IR."""
from ..errors import NMRNextError
from .project import validate_project


EXAMPLE_NAMES = (
    "inept-hn", "inept-hc", "single-spin", "spin-echo", "ax", "ab",
    "gradient-echo", "shaped-pulse", "phase-cycle", "hnc", "methyl",
    "cpmg-t2", "cpmg-exchange", "two-site-exchange", "inept-unrefocused",
)


def _pulse(event_id, *rotations):
    return {"id": event_id, "kind": "pulse", "rotations": [
        {"spin": spin, "angle_deg": angle, "phase_deg": phase}
        for spin, angle, phase in rotations
    ]}


def _delay(event_id, duration):
    return {"id": event_id, "kind": "delay", "duration_s": duration}


def example_project(name="inept-hn"):
    """Return independent JSON data, including explicit signs and units.

    Refocused INEPT transfers H Iz to -Xx for either sign of J; the fixed
    180-degree receiver phase makes the acquired in-phase signal positive.
    Ideal heteronuclear acquisition decoupling is explicit in that example.
    """
    if not isinstance(name, str) or name not in EXAMPLE_NAMES:
        raise NMRNextError("UNKNOWN_SPINFORGE_EXAMPLE", "Select a declared SpinForge example")
    if name == "inept-unrefocused":
        project = example_project("inept-hn")
        project['name'] = name
        project['events'] = project['events'][:5]
        project['acquisition'].update(receiver_phase_deg=0., decouple=[])
        project['description'] = "INEPT stopped at signed 2Hz Ny antiphase transfer; no final refocusing block. The first detected point is zero, not an in-phase maximum."
        return validate_project(project)
    project = {
        "schema_version": "1", "kind": "spinforge_project", "name": name,
        "spins": [{"id": "H", "isotope": "1H", "offset_hz": 125.}],
        "couplings": [],
        "initial": [{"coefficient": 1., "operators": {"H": "z"}}],
        "events": [_pulse("excite", ("H", 90., 90.))],
        "acquisition": {"spin": "H", "points": 1024, "dwell_s": .0005,
                        "receiver_phase_deg": 0., "decouple": []},
    }
    if name in ("inept-hn", "inept-hc"):
        target, isotope, coupling = ("N", "15N", -90.) if name == "inept-hn" else ("C", "13C", 140.)
        project["spins"][0]["offset_hz"] = 137.
        project["spins"].append({"id": target, "isotope": isotope, "offset_hz": -125.})
        project["couplings"] = [{"spins": ["H", target], "j_hz": coupling, "model": "weak"}]
        tau = 1. / (4. * abs(coupling))
        project["events"] = [
            _pulse("excite-h", ("H", 90., 0.)),
            _delay("transfer-a", tau),
            _pulse("refocus-a", ("H", 180., 90.), (target, 180., 0.)),
            _delay("transfer-b", tau),
            _pulse("transfer-pulses", ("H", 90., 90.), (target, 90., 0.)),
            _delay("refocus-transfer-a", tau),
            _pulse("refocus-b", ("H", 180., 0.), (target, 180., 0.)),
            _delay("refocus-transfer-b", tau),
        ]
        project["acquisition"].update(spin=target, receiver_phase_deg=180., decouple=["H"])
        project["description"] = "Refocused INEPT with signed J and explicit ideal heteronuclear acquisition decoupling. Closed-system deviation density; no relaxation."
    elif name in ("cpmg-t2", "cpmg-exchange", "two-site-exchange"):
        project['dynamics'] = {
            'model': 'local_unital_lindblad_v1',
            'relaxation': [{'spin': 'H', 't1_s': .7, 't2_s': .1}],
        }
        if name != "cpmg-t2":
            project['spins'][0]['offset_hz'] = 25.
            project['dynamics']['exchange'] = {
                'k_ab_per_s': 40., 'k_ba_per_s': 40.,
                'offsets_b_hz': {'H': -25.}, 'initial_populations': [.5, .5],
            }
        if name == "two-site-exchange":
            project['description'] = "Two-site chemical exchange FID with equal initial occupancies, explicit signed site offsets and local unital T1/T2. No rate fitting."
        else:
            project['events'] = [_pulse('excite', ('H', 90., 0.))]
            for echo in range(1, 17):
                project['events'] += [
                    _delay(f'echo-{echo:02d}-a', .0025),
                    _pulse(f'echo-{echo:02d}-180y', ('H', 180., 90.)),
                    _delay(f'echo-{echo:02d}-b', .0025),
                ]
            project['acquisition']['receiver_phase_deg'] = -90.
            project['description'] = "CPMG: 90x then sixteen tau-180y-tau echoes, tau=2.5ms. Inspect each echo-b event. Local unital relaxation runs continuously; ideal RF is instantaneous. No fitted relaxation-dispersion claim."
    elif name == "spin-echo":
        project["events"] += [_delay("dephase", .003), _pulse("refocus", ("H", 180., 0.)), _delay("rephase", .003)]
    elif name in ("ax", "ab"):
        project["spins"] = [
            {"id": "H", "isotope": "1H", "offset_hz": 125.},
            {"id": "B", "isotope": "1H", "offset_hz": -125. if name == "ax" else 140.},
        ]
        project["couplings"] = [{"spins": ["H", "B"], "j_hz": 12., "model": "weak" if name == "ax" else "isotropic"}]
        project["initial"].append({"coefficient": 1., "operators": {"B": "z"}})
        project["events"] = [_pulse("excite", ("H", 90., 90.), ("B", 90., 90.))]
        project["description"] = "Two homonuclear spins; acquisition detects the explicitly selected H spin."
    elif name == "hnc":
        project["spins"] += [
            {"id": "N", "isotope": "15N", "offset_hz": -125.},
            {"id": "C", "isotope": "13C", "offset_hz": 80.},
        ]
        project["couplings"] = [
            {"spins": ["H", "N"], "j_hz": -90., "model": "weak"},
            {"spins": ["N", "C"], "j_hz": -15., "model": "weak"},
        ]
        project["description"] = "Three-spin H-N-C weak-coupling network with selective H excitation; this is a system example, not a triple-resonance assignment sequence."
    elif name == "methyl":
        project["spins"] = [{"id": "C", "isotope": "13C", "offset_hz": 125.}] + [
            {"id": spin, "isotope": "1H", "offset_hz": 80.} for spin in ("H1", "H2", "H3")
        ]
        project["couplings"] = [
            {"spins": ["C", spin], "j_hz": 140., "model": "weak"} for spin in ("H1", "H2", "H3")
        ]
        project["initial"] = [{"coefficient": 1., "operators": {"C": "z"}}]
        project["events"] = [_pulse("excite", ("C", 90., 90.))]
        project["acquisition"]["spin"] = "C"
        project["description"] = "Equivalent-proton methyl model: carbon detection gives the 1:3:3:1 quartet. No relaxation or molecular motion model."
    elif name == "gradient-echo":
        project["spins"][0]["offset_hz"] = 0.
        project["ensemble"] = {"positions_m": [-.0002, .0001, .0003], "weights": [.2, .3, .5]}
        project["events"] += [
            {"id": "gradient-a", "kind": "gradient", "duration_s": .0008, "strength_T_per_m": .007},
            {"id": "gradient-b", "kind": "gradient", "duration_s": .0008, "strength_T_per_m": -.007},
        ]
    elif name == "shaped-pulse":
        project["spins"][0]["offset_hz"] = 0.
        project["events"] = [{"id": "shape", "kind": "shaped", "segments": [
            {"duration_s": .0005, "channels": [{"spin": "H", "nutation_hz": value, "phase_deg": 90.}]}
            for value in (100., 200., -50., 250.)
        ]}]
    elif name == "phase-cycle":
        project["phase_cycle"] = [
            {"weight": 1., "receiver_phase_deg": 0., "phase_offsets_deg": {}},
            {"weight": 1., "receiver_phase_deg": 180., "phase_offsets_deg": {"excite": {"H": 180.}}},
        ]
    return validate_project(project)
